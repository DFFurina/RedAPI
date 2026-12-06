"""RedAPI 服务入口。uvicorn redapi.server:app --port 8787"""
from __future__ import annotations

import os
import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from . import registry
from .adapters.konata import KonataAdapter
from .adapters.library import LibraryAdapter, local_path
from .adapters.mcimg import McimgAdapter
from .adapters.mcschematic import McschematicAdapter
from .adapters.openstmc import OpenStmcAdapter
from .adapters.redenmc import RedenMcAdapter
from .adapters.redstonearchive import RedstoneArchiveAdapter
from .http import close_client, get_client

VERSION = "1.0.0"


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await close_client()


app = FastAPI(
    title="RedAPI",
    version=VERSION,
    description="红石/投影社区大一统接口。聚合 MCS 蓝图站、MCIMG、红石档案馆、RedenMC、OpenSTMC、Konata Wiki，并内置本地投影库。",
    docs_url="/docs",
    redoc_url=None,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


ADAPTERS = (
    McschematicAdapter,
    McimgAdapter,
    RedstoneArchiveAdapter,
    RedenMcAdapter,
    OpenStmcAdapter,
    KonataAdapter,
    LibraryAdapter,
)

for _a in ADAPTERS:
    registry.register(_a())


@app.get("/", include_in_schema=False)
async def root() -> dict[str, Any]:
    return {
        "name": "RedAPI",
        "version": VERSION,
        "docs": "/docs",
        "sources": registry.sources(),
        "endpoints": [
            "GET /v1/sources",
            "GET /v1/items",
            "GET /v1/items/{uid}",
            "GET /v1/items/{uid}/download",
            "GET /v1/items/{uid}/preview",
            "GET /v1/items/{uid}/source",
            "GET /v1/categories",
            "GET /v1/wiki/articles",
            "GET /v1/wiki/articles/{id}",
            "GET /v1/wiki/categories",
        ],
    }


@app.get("/v1/health")
async def health() -> dict[str, Any]:
    return {"ok": True, "version": VERSION, **registry.stats()}


@app.get("/v1/sources")
async def v1_sources() -> list[dict[str, Any]]:
    return [a.info().model_dump() for a in registry.all_adapters()]


@app.get("/v1/items")
async def v1_items(
    source: str | None = None,
    q: str | None = None,
    category: str | None = None,
    sort: str | None = None,
    format: str | None = None,
    page: int = 1,
    limit: int = Query(24, ge=1, le=200),
) -> dict[str, Any]:
    try:
        p = await registry.unified_list(
            source=source, q=q, category=category, sort=sort, fmt=format, page=page, limit=limit
        )
    except KeyError as e:
        raise HTTPException(404, str(e)) from e
    return p.model_dump()


@app.get("/v1/items/{uid:path}/download")
async def v1_download(uid: str) -> Response:
    try:
        url, adapter, iid = await registry.resolve_download(uid)
    except KeyError as e:
        raise HTTPException(404, str(e)) from e
    if url.startswith("file://"):
        p = local_path(iid)
        if not p:
            raise HTTPException(404, "local file missing")
        return FileResponse(p, filename=p.name)
    r = await get_client().get(url)
    if r.status_code not in (200, 206):
        raise HTTPException(502, f"upstream {r.status_code}")
    fmt = None
    try:
        fmt = (await registry.get_item(uid)).file_format
    except Exception:
        pass
    name = _filename(adapter.id, iid, r.headers.get("content-disposition", ""),
                     r.content[:8], fmt)
    return Response(
        content=r.content,
        media_type=r.headers.get("content-type", "application/octet-stream"),
        headers={"Content-Disposition": _cd(name), "X-RedAPI-Source": adapter.id},
    )


def _cd(name: str) -> str:
    """RFC5987：非 ASCII 文件名走 filename*，HTTP 头只能是 latin-1。"""
    try:
        name.encode("latin-1")
        return f'attachment; filename="{name}"'
    except UnicodeEncodeError:
        ext = "." + name.rsplit(".", 1)[-1] if "." in name else ""
        fallback = "projection" + ext
        return (f'attachment; filename="{fallback}"; '
                f"filename*=UTF-8''{quote(name, safe='')}")


@app.get("/v1/items/{uid:path}/preview")
async def v1_preview(uid: str, index: int = 0) -> Response:
    try:
        url, adapter = await registry.resolve_preview(uid, index)
    except KeyError as e:
        raise HTTPException(404, str(e)) from e
    if url.startswith("file://"):
        p = Path(url[7:])
        if not p.exists():
            raise HTTPException(404, "preview missing")
        return FileResponse(p)
    r = await get_client().get(url)
    if r.status_code != 200:
        raise HTTPException(502, f"upstream {r.status_code}")
    return Response(content=r.content,
                    media_type=r.headers.get("content-type", "image/webp"),
                    headers={"Cache-Control": "public, max-age=86400",
                             "X-RedAPI-Source": adapter.id})


@app.get("/v1/items/{uid:path}/source")
async def v1_source(uid: str) -> dict[str, Any]:
    """拿到条目内容的原始位置。kind=file 能直接 GET，kind=pan 是网盘分享页，得人来点。"""
    try:
        url, kind, adapter = await registry.resolve_source(uid)
    except KeyError as e:
        raise HTTPException(404, str(e)) from e
    return {"uid": uid, "source": adapter.id, "kind": kind, "url": url}


@app.get("/v1/items/{uid:path}")
async def v1_item(uid: str) -> dict[str, Any]:
    try:
        return (await registry.get_item(uid)).model_dump()
    except KeyError as e:
        raise HTTPException(404, str(e)) from e


@app.get("/v1/categories")
async def v1_categories(source: str | None = None) -> list[dict[str, Any]]:
    cats = await registry.unified_categories(source)
    return [c.model_dump() for c in cats]


def _filename(src: str, iid: str, cd: str, body: bytes = b"", fmt: str | None = None) -> str:
    """优先用上游给的文件名；给的不像话就按内容头猜扩展名。"""
    name = _from_cd(cd)
    if name and "." in name and len(name) < 200:
        return name
    ext = _sniff(body) or (("." + fmt.lstrip(".")) if fmt else ".bin")
    if name and len(name) < 120:
        return name + ext
    return f"{src}_{iid[:24]}{ext}"


def _from_cd(cd: str) -> str:
    """解析 Content-Disposition，优先 RFC5987 的 filename*。"""
    if not cd:
        return ""
    m = re.search(r"filename\*\s*=\s*(?:UTF-8|utf-8)''([^;]+)", cd)
    if m:
        try:
            return unquote(m.group(1).strip().strip('"'))
        except Exception:
            pass
    m = re.search(r'filename\s*=\s*"([^"]+)"', cd) or re.search(r"filename\s*=\s*([^;]+)", cd)
    if m:
        return m.group(1).strip().strip('"')
    return ""


def _sniff(b: bytes) -> str | None:
    if not b:
        return None
    if b[:4] == b"Rar!":
        return ".rar"
    if b[:2] == b"PK":
        return ".zip"
    if b[:2] == b"\x1f\x8b":
        return None  # gzip，具体是 litematic 还是 nbt 由 fmt 决定
    if b[:3] == b"7z\xbc":
        return ".7z"
    return None


@app.get("/v1/wiki/categories", include_in_schema=True)
async def v1_wiki_categories() -> list[dict[str, Any]]:
    try:
        a = registry.get("konata")
    except KeyError as e:
        raise HTTPException(404, "konata adapter unavailable") from e
    return [c.model_dump() for c in await a.categories()]


@app.get("/v1/wiki/articles")
async def v1_wiki_articles(
    q: str | None = None,
    category: str | None = None,
    page: int = 1,
    limit: int = Query(24, ge=1, le=200),
) -> dict[str, Any]:
    try:
        a = registry.get("konata")
    except KeyError as e:
        raise HTTPException(404, "konata adapter unavailable") from e
    p = await a.list_items(page=page, limit=limit, q=q, category=category)
    return p.model_dump()


@app.get("/v1/wiki/articles/{aid:path}")
async def v1_wiki_article(aid: str) -> dict[str, Any]:
    try:
        a = registry.get("konata")
        return (await a.get_item(aid)).model_dump()
    except KeyError as e:
        raise HTTPException(404, str(e)) from e


# 静态：暴露 library 目录便于直链取文件
_lib = Path(os.environ.get("REDAPI_LIBRARY") or (Path(__file__).resolve().parents[1] / "library"))
if _lib.exists():
    app.mount("/library", StaticFiles(directory=str(_lib)), name="library")
