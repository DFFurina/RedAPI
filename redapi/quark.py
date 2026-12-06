"""夸克网盘专用接口的底层实现。

先说清楚为什么非图片文件一定要账号。夸克游客通道还在，`file/download` 把
`pwd_id` 和 `stoken` 同时放进 query 和 body 就能过参数校验，然后撞下一关：

    401 require login [pc web guest only allows single image]

pc / drive / drive-m 三个入口、PC 和移动 UA 都试过，一样的报错，连分享根目录
里的单个 .exe 也是这个错。拿公共解析服务逐文件试同一个分享更直观：

    jpg        79136 字节  -> 302   拿到直链
    litematic  16714 字节  -> 500   未登录或 Cookie 已失效

跟体积无关，是类型。图片和视频有 H5 预览文件地址可以白嫖，投影没有预览。

所以正常路径是带 cookie 转存再取直链：

    token -> detail 递归找文件 -> save 转存 -> 轮询 task
      -> file/sort 找回新 fid -> file/download -> download_url

直链带 auth_key，约 6 小时过期，这里缓存 5 小时。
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
LINK_TTL = 5 * 3600
DIR_TTL = 600

PARSERS = [
    "https://lz.qaiu.top/json/parser",
    "https://lz0.qaiu.top/json/parser",
]

_re_share = re.compile(r"pan\.quark\.cn/s/([0-9a-zA-Z]+)")

_cache: dict[str, tuple[float, dict[str, Any]]] = {}
_dir_fid: tuple[float, str] | None = None


class QuarkError(RuntimeError):
    pass


def cookie() -> str:
    return os.environ.get("REDAPI_QUARK_COOKIE", "").strip()


def available() -> bool:
    return bool(cookie())


def pwd_id(share_url: str) -> str:
    m = _re_share.search(share_url or "")
    if not m:
        raise QuarkError(f"不是夸克分享链接: {share_url}")
    return m.group(1)


def looks_like_share(url: str) -> bool:
    try:
        return "quark.cn" in (urlparse(url).hostname or "") and "/s/" in url
    except ValueError:
        return False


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


async def _json(r: httpx.Response, what: str) -> dict[str, Any]:
    if r.status_code != 200:
        raise QuarkError(f"{what}: HTTP {r.status_code} {r.text[:160]}")
    j = r.json()
    if j.get("code") not in (0, None) or (j.get("status") not in (200, None)):
        raise QuarkError(f"{what}: {j.get('message') or j.get('msg') or j}")
    return j


async def share_token(c: httpx.AsyncClient, pwd: str, passcode: str = "") -> str:
    r = await c.post(f"{BASE}/share/sharepage/token", params=Q,
                     json={"pwd_id": pwd, "passcode": passcode,
                           "support_visit_limit_private_share": True})
    j = await _json(r, "sharepage/token")
    st = (j.get("data") or {}).get("stoken")
    if not st:
        raise QuarkError("分享失效或提取码不对")
    return st


async def list_share(share_url: str, *, passcode: str = "",
                     pdir: str = "0") -> list[dict[str, Any]]:
    """列分享目录。不需要账号。"""
    pwd = pwd_id(share_url)
    async with _client() as c:
        st = await share_token(c, pwd, passcode)
        return await _list(c, pwd, st, pdir)


async def _list(c: httpx.AsyncClient, pwd: str, st: str, pdir: str) -> list[dict]:
    r = await c.get(f"{BASE}/share/sharepage/detail",
                    params={**Q, "pwd_id": pwd, "stoken": st, "pdir_fid": pdir,
                            "force": "0", "_page": 1, "_size": 200, "_fetch_total": 1})
    j = await _json(r, "sharepage/detail")
    return ((j.get("data") or {}).get("list")) or []


async def find_file(c: httpx.AsyncClient, pwd: str, st: str,
                    want: str | None = None, ext: str | None = None,
                    fid: str | None = None, depth: int = 3) -> dict:
    """递归找文件。fid 精确命中，want 按名字，ext 优先后缀，都没有取第一个。"""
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
            if fid:
                if it.get("fid") == fid:
                    return it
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
    if fid:
        raise QuarkError(f"分享里没有这个 fid: {fid}")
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
    j = await _json(r, "file(建目录)")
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


async def resolve(share_url: str, *, passcode: str = "", want: str | None = None,
                  ext: str | None = None, fid: str | None = None) -> dict[str, Any]:
    """分享页 -> 直链。有 cookie 走转存，没有就试公共解析。"""
    if not cookie():
        if fid or want or ext:
            raise QuarkError(
                "没配账号时只能按整个分享去问公共解析，指定 fid / 文件名 / 后缀都需要 cookie"
                "（REDAPI_QUARK_COOKIE）。公共解析另有一层限制：夸克游客只放图片和视频，"
                "投影这类文件即使体积很小也拿不到"
            )
        return await _via_parser(share_url)

    pwd = pwd_id(share_url)
    key = f"{pwd}:{passcode}:{want or ''}{ext or ''}{fid or ''}"
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < LINK_TTL:
        return {**hit[1], "cached": True}

    async with _client() as c:
        st = await share_token(c, pwd, passcode)
        item = await find_file(c, pwd, st, want, ext, fid)
        await _save(c, pwd, st, item)
        own = await _own_fid(c, item["file_name"])
        meta = await _download_url(c, own)

    out = {
        "url": meta.get("download_url"),
        "file_name": meta.get("file_name") or item.get("file_name"),
        "size": meta.get("size") or item.get("size"),
        "pwd_id": pwd,
        "fid": own,
        "share_fid": item.get("fid"),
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

    对投影基本不会成功。实测同一个分享、同一时刻 jpg 79KB 给直链、
    litematic 16KB 报未登录——差别在类型不在体积。留着只是万一哪天放开了。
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
    if not cookie():
        raise QuarkError("没有夸克登录态，没什么可清的")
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


def status() -> dict[str, Any]:
    return {
        "enabled": available(),
        "save_dir": SAVE_DIR,
        "cache_entries": len(_cache),
        "link_ttl": LINK_TTL,
        "parsers": [p.split("/")[2] for p in PARSERS],
        "note": "没配 cookie 时只对图片/视频可能拿到直链，投影类文件必须带账号",
    }
