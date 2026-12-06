"""夸克网盘专用接口。

跟 `/v1/items` 分开：那边只负责告诉你东西在哪（返回地址），要真的把夸克分享
变成能直接下的链接，走这组接口。

    GET  /v1/quark/status      是否配了账号、缓存了几条
    GET  /v1/quark/list        列分享目录（不需要账号）
    GET  /v1/quark/parse       分享 -> 直链
    GET  /v1/quark/redirect    同上，直接 302
    GET  /v1/quark/fetch       代下，直链不外露
    POST /v1/quark/clean       清空转存目录
"""
from __future__ import annotations

from typing import Any

import httpx
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse, RedirectResponse, Response

from . import quark, security

router = APIRouter(prefix="/v1/quark", tags=["quark"])


def _share(url: str) -> str:
    """只收夸克分享链接。这既是参数校验也是 SSRF 边界。"""
    if not quark.looks_like_share(url):
        raise HTTPException(400, "只接受 pan.quark.cn/s/<id> 形式的分享链接")
    return url


def _quark_err(e: Exception) -> JSONResponse:
    return JSONResponse({"kind": "unavailable", "reason": str(e)}, status_code=409)


@router.get("/status")
async def status() -> dict[str, Any]:
    return quark.status()


@router.get("/list")
async def list_dir(
    url: str = Query(..., description="夸克分享链接"),
    passcode: str = Query("", description="提取码，没有就留空"),
    dir: str = Query("0", description="目录 fid，0 是根"),
) -> dict[str, Any]:
    """列目录。不需要账号，只有列表和 fid，没有下载地址。"""
    url = _share(url)
    try:
        items = await quark.list_share(url, passcode=passcode, pdir=dir)
    except quark.QuarkError as e:
        return _quark_err(e)
    out = []
    for it in items:
        out.append({
            "fid": it.get("fid"),
            "name": it.get("file_name"),
            "is_dir": bool(it.get("dir")),
            "size": it.get("size"),
            "share_fid_token": it.get("share_fid_token"),
            "updated_at": it.get("updated_at"),
        })
    return {"pwd_id": quark.pwd_id(url), "dir": dir, "count": len(out), "items": out}


@router.get("/parse")
async def parse(
    url: str = Query(..., description="夸克分享链接"),
    passcode: str = Query("", description="提取码"),
    fid: str | None = Query(None, description="指定文件 fid，不传就挑一个"),
    want: str | None = Query(None, description="按文件名片段挑"),
    ext: str | None = Query(None, description="按后缀挑，比如 .litematic"),
) -> Response:
    """分享 -> 直链。要账号，没账号只能碰运气看公共解析认不认。"""
    url = _share(url)
    try:
        got = await quark.resolve(url, passcode=passcode, want=want, ext=ext, fid=fid)
    except quark.QuarkError as e:
        return _quark_err(e)
    return JSONResponse({**got, "kind": "direct"})


@router.get("/redirect")
async def redirect(
    url: str = Query(..., description="夸克分享链接"),
    passcode: str = Query(""),
    fid: str | None = Query(None),
    want: str | None = Query(None),
    ext: str | None = Query(None),
) -> Response:
    """同 parse，但直接 302 过去，适合丢给下载器。"""
    url = _share(url)
    try:
        got = await quark.resolve(url, passcode=passcode, want=want, ext=ext, fid=fid)
    except quark.QuarkError as e:
        return _quark_err(e)
    return RedirectResponse(got["url"], status_code=302)


@router.get("/fetch")
async def fetch(
    url: str = Query(..., description="夸克分享链接"),
    passcode: str = Query(""),
    fid: str | None = Query(None),
    want: str | None = Query(None),
    ext: str | None = Query(None),
) -> Response:
    """解析完直接代下，直链不外露，省得客户端还要处理 Referer。"""
    url = _share(url)
    try:
        got = await quark.resolve(url, passcode=passcode, want=want, ext=ext, fid=fid)
    except quark.QuarkError as e:
        return _quark_err(e)

    try:
        r = await security.bounded_get(got["url"], limit=security.MAX_DOWNLOAD)
    except security.Blocked as e:
        raise HTTPException(400, str(e)) from e
    except httpx.HTTPError as e:
        raise HTTPException(502, f"取直链失败: {type(e).__name__}") from e
    if r.status_code != 200:
        raise HTTPException(502, f"上游 {r.status_code}")

    name = got.get("file_name") or "quark.bin"
    return Response(content=r.content,
                    media_type=r.headers.get("content-type") or "application/octet-stream",
                    headers={"Content-Disposition": _cd(name)})


@router.post("/clean")
async def clean() -> dict[str, Any]:
    """删掉转存到自己盘里的文件。转存会占空间，用完记得清。"""
    try:
        n = await quark.clean()
    except quark.QuarkError as e:
        return _quark_err(e)
    return {"deleted": n}


def _cd(name: str) -> str:
    """RFC5987：非 ASCII 名走 filename*，HTTP 头只能装 latin-1。"""
    from urllib.parse import quote

    try:
        name.encode("latin-1")
        return f'attachment; filename="{name}"'
    except UnicodeEncodeError:
        ext = "." + name.rsplit(".", 1)[-1] if "." in name else ""
        return (f'attachment; filename="quark{ext}"; '
                f"filename*=UTF-8''{quote(name, safe='')}")
