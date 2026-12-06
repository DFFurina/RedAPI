"""RedAPI 服务入口。`redapi` 或 `uvicorn redapi.server:app --port 8787`。

默认只听 127.0.0.1，出站只允许已知上游域名，代取的东西有体积上限。
要对外暴露就设 REDAPI_TOKEN 再套反代，别直接把端口开出去。
"""
from __future__ import annotations

import os
import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from . import gh, quark, registry, security
from .adapters.konata import KonataAdapter
from .adapters.library import LibraryAdapter
from .adapters.mcimg import McimgAdapter
from .adapters.mcschematic import McschematicAdapter
from .adapters.openstmc import OpenStmcAdapter
from .adapters.redenmc import RedenMcAdapter
from .adapters.redstonearchive import RedstoneArchiveAdapter
from .http import close_client
from .index_page import render as render_index

VERSION = "1.0.0"
HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent / "assets"


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await close_client()


app = FastAPI(
    title="RedAPI",
    version=VERSION,
    description="红石与投影社区的大一统接口。",
    docs_url="/docs",
    redoc_url=None,
    lifespan=lifespan,
)

_cors = [o.strip() for o in os.environ.get(
    "REDAPI_CORS", "http://localhost,http://127.0.0.1,tauri://localhost").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors,
    allow_origin_regex=r"^(https?://(localhost|127\.0\.0\.1)(:\d+)?|tauri://localhost)$",
    allow_methods=["GET"],
    allow_headers=["*"],
    max_age=600,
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


if ASSETS.is_dir():
    app.mount("/assets", StaticFiles(directory=str(ASSETS)), name="assets")

_lib = Path(os.environ["REDAPI_LIBRARY"]).expanduser() if os.environ.get("REDAPI_LIBRARY") else None
if _lib and _lib.is_dir():
    app.mount("/library", StaticFiles(directory=str(_lib), html=False), name="library")


# ---------- 中间件 ----------

@app.middleware("http")
async def guard(request: Request, call_next):
    """鉴权 + 限流 + 安全响应头。"""
    path = request.url.path
    guarded = path.startswith("/v1")

    if guarded and security.TOKEN:
        auth = request.headers.get("authorization", "")
        given = auth[7:].strip() if auth.lower().startswith("bearer ") else (
            request.query_params.get("token") or "")
        if given != security.TOKEN:
            return JSONResponse({"detail": "unauthorized"}, status_code=401)

    if guarded:
        key = request.client.host if request.client else "?"
        if not security.limiter.allow(key):
            return JSONResponse({"detail": "too many requests"}, status_code=429,
                                headers={"Retry-After": "60"})

    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "no-referrer")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    return resp


# ---------- 首页：调用手册 ----------

@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def index() -> str:
    return render_index(
        version=VERSION,
        sources=[a.info().model_dump() for a in registry.all_adapters()],
        token_required=bool(security.TOKEN),
        rate=security.RATE_PER_MIN,
        library_repo=f"{gh.DEFAULT_REPO}",
    )


@app.get("/robots.txt", include_in_schema=False)
async def robots() -> Response:
    return Response("User-agent: *\nDisallow: /\n", media_type="text/plain")


# ---------- 接口 ----------

@app.get("/v1/health")
async def health() -> dict[str, Any]:
    return {
        "ok": True,
        "version": VERSION,
        **registry.stats(),
        "library": "local" if _lib and _lib.is_dir() else "remote",
        "mirrors": gh.mirror_names(),
        "auth": bool(security.TOKEN),
    }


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
    page: int = Query(1, ge=1),
    limit: int = Query(24, ge=1, le=200),
) -> dict[str, Any]:
    try:
        p = await registry.unified_list(
            source=source, q=q, category=category, sort=sort, fmt=format, page=page, limit=limit
        )
    except KeyError as e:
        raise HTTPException(404, str(e)) from e
    except RuntimeError as e:
        raise HTTPException(502, str(e)) from e
    return p.model_dump()


@app.get("/v1/items/{uid:path}/download")
async def v1_download(uid: str) -> Response:
    try:
        cands = await registry.download_candidates(uid)
    except KeyError as e:
        raise HTTPException(404, str(e)) from e

    errs: list[str] = []
    for url in cands:
        if url.startswith("file://"):
            p = _safe_local(url[7:])
            if p:
                return FileResponse(p, filename=p.name)
            errs.append("本地文件不存在")
            continue
        try:
            r = await security.bounded_get(url, limit=security.MAX_DOWNLOAD)
        except security.Blocked as e:
            errs.append(str(e))
            continue
        except Exception as e:
            errs.append(f"{type(e).__name__}")
            continue
        if r.status_code not in (200, 206):
            errs.append(f"HTTP {r.status_code}")
            continue
        fmt = None
        try:
            fmt = (await registry.get_item(uid)).file_format
        except Exception:
            pass
        name = _filename(uid, r.headers.get("content-disposition", ""), r.content[:8], fmt)
        return Response(content=r.content,
                        media_type=_ctype(r.headers.get("content-type")),
                        headers={"Content-Disposition": _cd(name), "X-RedAPI-Source": uid.split(":")[0]})

    raise HTTPException(502, "上游都失败了: " + "; ".join(errs[:4]))


@app.get("/v1/items/{uid:path}/preview")
async def v1_preview(uid: str, index: int = Query(0, ge=0, le=16)) -> Response:
    try:
        url, adapter = await registry.resolve_preview(uid, index)
    except KeyError as e:
        raise HTTPException(404, str(e)) from e
    if url.startswith("file://"):
        p = _safe_local(url[7:])
        if not p:
            raise HTTPException(404, "preview missing")
        return FileResponse(p)
    try:
        r = await security.bounded_get(url, limit=security.MAX_PREVIEW)
    except security.Blocked as e:
        raise HTTPException(400, str(e)) from e
    if r.status_code != 200:
        raise HTTPException(502, f"upstream {r.status_code}")
    return Response(content=r.content, media_type=_ctype(r.headers.get("content-type"), "image/webp"),
                    headers={"Cache-Control": "public, max-age=86400",
                             "X-RedAPI-Source": adapter.id})


@app.get("/v1/items/{uid:path}/direct")
async def v1_direct(uid: str, redirect: bool = False) -> Response:
    """直链解析。夸克那种落网盘的，有 cookie 才解得开。"""
    try:
        url, mode, adapter = await registry.resolve_direct(uid)
    except KeyError as e:
        raise HTTPException(404, str(e)) from e
    except quark.QuarkError as e:
        return JSONResponse(
            {"uid": uid, "source": uid.split(":", 1)[0], "kind": "unavailable",
             "reason": str(e)},
            status_code=409,
        )
    if redirect:
        return RedirectResponse(url, status_code=302)
    return JSONResponse({"uid": uid, "source": adapter.id, "kind": "direct",
                         "mode": mode, "url": url})


@app.get("/v1/items/{uid:path}/source")
async def v1_source(uid: str) -> dict[str, Any]:
    """内容的原始位置。kind=file 能直接取，kind=pan 是网盘分享页，得人来点。"""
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
    return [c.model_dump() for c in await registry.unified_categories(source)]


@app.get("/v1/wiki/categories")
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
    page: int = Query(1, ge=1),
    limit: int = Query(24, ge=1, le=200),
) -> dict[str, Any]:
    try:
        a = registry.get("konata")
    except KeyError as e:
        raise HTTPException(404, "konata adapter unavailable") from e
    return (await a.list_items(page=page, limit=limit, q=q, category=category)).model_dump()


@app.get("/v1/wiki/articles/{aid:path}")
async def v1_wiki_article(aid: str) -> dict[str, Any]:
    try:
        a = registry.get("konata")
        return (await a.get_item(aid)).model_dump()
    except KeyError as e:
        raise HTTPException(404, str(e)) from e


# ---------- 工具 ----------

_CTYPE_SAFE = re.compile(r"^[a-z]+/[a-z0-9.+\-]+$")


def _ctype(raw: str | None, default: str = "application/octet-stream") -> str:
    v = (raw or "").split(";")[0].strip().lower()
    return v if _CTYPE_SAFE.match(v) else default


def _safe_local(path: str) -> Path | None:
    """只允许读 library 根目录下的文件。"""
    root = _lib
    if not root:
        return None
    try:
        p = security.safe_path(root, os.path.relpath(Path(path), root))
    except (security.Blocked, ValueError):
        return None
    return p if p.is_file() else None


def _filename(uid: str, cd: str, body: bytes = b"", fmt: str | None = None) -> str:
    name = _from_cd(cd)
    if name and "." in name and len(name) < 200:
        return name
    ext = _sniff(body) or (("." + fmt.lstrip(".")) if fmt else ".bin")
    if name and len(name) < 120:
        return name + ext
    src, _, iid = uid.partition(":")
    return f"{src}_{iid[:24]}{ext}"


def _from_cd(cd: str) -> str:
    if not cd:
        return ""
    m = re.search(r"filename\*\s*=\s*(?:UTF-8|utf-8)''([^;]+)", cd)
    if m:
        try:
            return unquote(m.group(1).strip().strip('"'))
        except Exception:
            pass
    m = re.search(r'filename\s*=\s*"([^"]+)"', cd) or re.search(r"filename\s*=\s*([^;]+)", cd)
    return m.group(1).strip().strip('"') if m else ""


def _sniff(b: bytes) -> str | None:
    if not b:
        return None
    if b[:4] == b"Rar!":
        return ".rar"
    if b[:2] == b"PK":
        return ".zip"
    if b[:3] == b"7z\xbc":
        return ".7z"
    if b[:2] == b"\x1f\x8b":
        return None
    return None


def _cd(name: str) -> str:
    """RFC5987：非 ASCII 文件名走 filename*，HTTP 头只能是 latin-1。"""
    try:
        name.encode("latin-1")
        return f'attachment; filename="{name}"'
    except UnicodeEncodeError:
        ext = "." + name.rsplit(".", 1)[-1] if "." in name else ""
        return (f'attachment; filename="projection{ext}"; '
                f"filename*=UTF-8''{quote(name, safe='')}")
