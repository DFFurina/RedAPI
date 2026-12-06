"""夸克分享转直链。

先说清楚为什么必须带账号。夸克的游客通道还在，`file/download` 把 `pwd_id` 和
`stoken` 同时放进 query 和 body 就能过参数校验，但下一关是：

    401 require login [pc web guest only allows single image]

游客只放图片。litematic 不是图，pc / drive / drive-m 三个入口、PC 和移动 UA
全试过，一样的报错。所以匿名直链这条路没有。

带 cookie 才走得通，流程是转存到自己盘再取直链：

    stoken -> detail 递归找文件 -> save 转存 -> 轮询 task -> file/download -> download_url

直链带 auth_key，大约 6 小时过期，所以结果缓存一会儿，过期了重取。
"""
from __future__ import annotations

import asyncio
import os
import re
import time
from typing import Any
from urllib.parse import urlparse

import httpx

BASE = "https://drive-pc.quark.cn/1/clouddrive"
Q = {"pr": "ucpro", "fr": "pc", "uc_param_str": ""}
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
SAVE_DIR = os.environ.get("REDAPI_QUARK_SAVE_DIR", "redapi")
LINK_TTL = 5 * 3600      # 直链缓存 5 小时，比 auth_key 的 6 小时保守
DIR_TTL = 600            # 目标目录 fid 缓存 10 分钟

_re_share = re.compile(r"pan\.quark\.cn/s/([0-9a-zA-Z]+)")

PARSERS = [
    "https://lz.qaiu.top/json/parser",
    "https://lz0.qaiu.top/json/parser",
]


class QuarkError(RuntimeError):
    pass


_cache: dict[str, tuple[float, dict[str, Any]]] = {}
_dir_fid: tuple[float, str] | None = None


def cookie() -> str:
    return os.environ.get("REDAPI_QUARK_COOKIE", "").strip()


def available() -> bool:
    return bool(cookie())


def pwd_id(share_url: str) -> str:
    m = _re_share.search(share_url or "")
    if not m:
        raise QuarkError(f"不是夸克分享链接: {share_url}")
    return m.group(1)


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        headers={
            "User-Agent": UA,
            "Referer": "https://pan.quark.cn/",
            "Origin": "https://pan.quark.cn",
            "Content-Type": "application/json",
            "Cookie": cookie(),
        },
        timeout=httpx.Timeout(45.0, connect=15.0),
        follow_redirects=False,
    )


def _need_cookie() -> str:
    c = cookie()
    if not c:
        raise QuarkError(
            "没有夸克登录态。夸克游客只放图片，litematic 这类文件必须带账号，"
            "设 REDAPI_QUARK_COOKIE 后再试"
        )
    return c


async def _json(r: httpx.Response, what: str) -> dict[str, Any]:
    if r.status_code != 200:
        raise QuarkError(f"{what}: HTTP {r.status_code} {r.text[:160]}")
    j = r.json()
    if j.get("code") not in (0, None) or (j.get("status") not in (200, None)):
        raise QuarkError(f"{what}: {j.get('message') or j.get('msg') or j}")
    return j


async def stoken(c: httpx.AsyncClient, pwd: str) -> str:
    r = await c.post(f"{BASE}/share/sharepage/token", params=Q,
                     json={"pwd_id": pwd, "passcode": "",
                           "support_visit_limit_private_share": True})
    j = await _json(r, "sharepage/token")
    st = (j.get("data") or {}).get("stoken")
    if not st:
        raise QuarkError("分享失效或需要提取码")
    return st


async def _list(c: httpx.AsyncClient, pwd: str, st: str, pdir: str) -> list[dict]:
    r = await c.get(f"{BASE}/share/sharepage/detail",
                    params={**Q, "pwd_id": pwd, "stoken": st, "pdir_fid": pdir,
                            "force": "0", "_page": 1, "_size": 200, "_fetch_total": 1})
    j = await _json(r, "sharepage/detail")
    return ((j.get("data") or {}).get("list")) or []


async def find_file(c: httpx.AsyncClient, pwd: str, st: str,
                    want: str | None = None, ext: str | None = None,
                    depth: int = 3) -> dict:
    """递归找文件。给 want 按名字匹配，给 ext 优先挑这个后缀，都没有就取第一个。"""
    queue = ["0"]
    seen = 0
    fallback: dict | None = None
    while queue and seen < 60:
        pdir = queue.pop(0)
        for it in await _list(c, pwd, st, pdir):
            seen += 1
            if it.get("dir"):
                if depth > 0:
                    queue.append(it["fid"])
                continue
            name = it.get("file_name") or ""
            if want and want not in name:
                continue
            if ext:
                if name.lower().endswith(ext.lower()):
                    return it
                fallback = fallback or it
                continue
            return it
    if fallback:
        return fallback
    raise QuarkError("分享里没找到可下载的文件")


async def _ensure_dir(c: httpx.AsyncClient) -> str:
    """自己盘里准备一个收转存的文件夹。"""
    global _dir_fid
    if _dir_fid and time.monotonic() - _dir_fid[0] < DIR_TTL:
        return _dir_fid[1]
    r = await c.get(f"{BASE}/file/sort",
                    params={**Q, "pdir_fid": "0", "_page": 1, "_size": 200,
                            "_fetch_total": 1, "_sort": "file_name:asc"})
    j = await _json(r, "file/sort")
    for it in ((j.get("data") or {}).get("list")) or []:
        if it.get("dir") and it.get("file_name") == SAVE_DIR:
            _dir_fid = (time.monotonic(), it["fid"])
            return it["fid"]
    r = await c.post(f"{BASE}/file", params=Q,
                     json={"pdir_fid": "0", "file_name": SAVE_DIR, "dir_init_lock": False})
    j = await _json(r, "file(create dir)")
    fid = (j.get("data") or {}).get("fid")
    if not fid:
        raise QuarkError("建目录失败")
    _dir_fid = (time.monotonic(), fid)
    return fid


async def _wait_task(c: httpx.AsyncClient, task_id: str, tries: int = 24) -> None:
    for _ in range(tries):
        await asyncio.sleep(0.5)
        r = await c.get(f"{BASE}/task", params={**Q, "task_id": task_id, "retry_index": 0})
        j = await _json(r, "task")
        status = (j.get("data") or {}).get("status")
        if status == 2:
            return
        if status == 3:
            raise QuarkError("转存任务失败")
    raise QuarkError("转存超时")


async def _save(c: httpx.AsyncClient, pwd: str, st: str, item: dict) -> None:
    target = await _ensure_dir(c)
    body = {
        "fid_list": [item["fid"]],
        "fid_token_list": [item.get("share_fid_token") or ""],
        "to_pdir_fid": target,
        "pwd_id": pwd,
        "stoken": st,
        "pdir_fid": "0",
        "pdir_save_all": False,
        "exclude_fids": [],
        "scene": "link",
    }
    r = await c.post(f"{BASE}/share/sharepage/save", params=Q, json=body)
    j = await _json(r, "sharepage/save")
    d = j.get("data") or {}
    if d.get("finish"):
        return
    if not d.get("task_id"):
        raise QuarkError("转存没返回 task_id")
    await _wait_task(c, d["task_id"])


async def _own_fid(c: httpx.AsyncClient, file_name: str) -> str:
    """转存完在自己盘里按名字找回来。"""
    target = await _ensure_dir(c)
    r = await c.get(f"{BASE}/file/sort",
                    params={**Q, "pdir_fid": target, "_page": 1, "_size": 200,
                            "_fetch_total": 1, "_sort": "updated_at:desc"})
    j = await _json(r, "file/sort(找转存结果)")
    for it in ((j.get("data") or {}).get("list")) or []:
        if it.get("file_name") == file_name and not it.get("dir"):
            return it["fid"]
    raise QuarkError("转存后在盘里没找到文件")


async def _download_url(c: httpx.AsyncClient, fid: str) -> dict[str, Any]:
    r = await c.post(f"{BASE}/file/download", params=Q, json={"fids": [fid]})
    j = await _json(r, "file/download")
    arr = j.get("data") or []
    if not arr:
        raise QuarkError("没拿到下载地址")
    return arr[0]


async def resolve(share_url: str, *, want: str | None = None,
                  ext: str | None = None) -> dict[str, Any]:
    """分享页 -> 直链。

    有 cookie 走转存，没有就试公共解析服务。公共服务的限制见 _via_parser 的注释。
    """
    if not cookie():
        return await _via_parser(share_url)
    pwd = pwd_id(share_url)
    key = f"{pwd}:{want or ''}{ext or ''}"
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < LINK_TTL:
        return {**hit[1], "cached": True}

    async with _client() as c:
        st = await stoken(c, pwd)
        item = await find_file(c, pwd, st, want, ext)
        await _save(c, pwd, st, item)
        fid = await _own_fid(c, item["file_name"])
        meta = await _download_url(c, fid)

    out = {
        "url": meta.get("download_url"),
        "file_name": meta.get("file_name") or item.get("file_name"),
        "size": meta.get("size") or item.get("size"),
        "pwd_id": pwd,
        "fid": fid,
        "expire_at": int(time.time()) + LINK_TTL,
        "cached": False,
        "mode": "save+download",
    }
    if not out["url"]:
        raise QuarkError("下载地址为空")
    _cache[key] = (time.time(), out)
    return out


async def _via_parser(share_url: str) -> dict[str, Any]:
    """没有 cookie 时的兜底：试公共解析服务。

    但要先说清楚它为什么多半没用。实测同一个分享、同一时刻：

        file  蒙古上单（原高清）.jpg   79136 字节  -> 302  拿到了直链
        file  xxx.litematic              16714 字节  -> 500  未登录或 Cookie 已失效

    不是大小的问题——jpg 79KB 能过、litematic 16KB 过不去，差在类型。图片和视频
    有 H5 预览文件地址可以白嫖，litematic 没有预览，只能走账号。所以这里对投影
    基本不会成功，留着只是万一哪天放开了。
    """
    pwd = pwd_id(share_url)
    key = f"{pwd}:parser"
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < LINK_TTL:
        return {**hit[1], "cached": True}

    last = ""
    async with httpx.AsyncClient(headers={"User-Agent": UA}, timeout=40) as c:
        for p in PARSERS:
            try:
                r = await c.get(p, params={"url": share_url})
                j = r.json()
                d = j.get("data") or {}
                link = d.get("directLink")
                if link:
                    out = {
                        "url": link,
                        "file_name": (d.get("fileInfo") or {}).get("fileName"),
                        "size": (d.get("fileInfo") or {}).get("size"),
                        "pwd_id": pwd,
                        "expire_at": int(time.time()) + 1800,
                        "cached": bool(d.get("cacheHit")),
                        "mode": f"parser:{p.split('/')[2]}",
                    }
                    _cache[key] = (time.time(), out)
                    return out
                last = str(j.get("msg") or "")[:160]
            except Exception as e:
                last = f"{type(e).__name__}"
                continue
    raise QuarkError(
        "夸克游客拿不到非图片文件的直链"
        + (f"（解析服务：{last}）" if last else "")
        + "。设 REDAPI_QUARK_COOKIE 后走转存再取直链"
    )


async def clean() -> int:
    """清掉转存目录里的东西。"""
    _need_cookie()
    async with _client() as c:
        target = await _ensure_dir(c)
        r = await c.get(f"{BASE}/file/sort",
                        params={**Q, "pdir_fid": target, "_page": 1, "_size": 200,
                                "_fetch_total": 1})
        j = await _json(r, "file/sort")
        fids = [it["fid"] for it in ((j.get("data") or {}).get("list")) or []]
        if not fids:
            return 0
        r = await c.post(f"{BASE}/file/delete", params=Q,
                         json={"action_type": 2, "filelist": fids, "exclude_fids": []})
        await _json(r, "file/delete")
    _cache.clear()
    return len(fids)


def looks_like_share(url: str) -> bool:
    try:
        return "quark.cn" in (urlparse(url).hostname or "") and "/s/" in url
    except ValueError:
        return False
