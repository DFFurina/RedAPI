"""本地/远端投影库适配器。

两种跑法：
- 本地有 clone：设 `REDAPI_LIBRARY=<目录>`，直接读盘，最快；
- 没有：从 `DFFurina/RedAPI-Library` 取 index.json（缓存到 `~/.cache/redapi`），
  下载时再按镜像顺序去捞具体文件。
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

from .. import gh
from ..models import Category, Dim, Item, Page
from .base import BaseAdapter

LOCAL = Path(os.environ["REDAPI_LIBRARY"]).expanduser() if os.environ.get("REDAPI_LIBRARY") else None
CACHE_DIR = Path(
    os.environ.get("REDAPI_CACHE") or (Path.home() / ".cache" / "redapi")
)
CACHE = CACHE_DIR / "library-index.json"
REPO = os.environ.get("REDAPI_LIBRARY_REPO", gh.DEFAULT_REPO)
REF = os.environ.get("REDAPI_LIBRARY_REF", gh.DEFAULT_REF)
TTL = int(os.environ.get("REDAPI_LIBRARY_TTL", 86400))


def _local_root() -> Path | None:
    if LOCAL and LOCAL.is_dir():
        return LOCAL
    return None


def _read_index() -> dict[str, Any] | None:
    root = _local_root()
    if root and (root / "index.json").exists():
        return json.loads((root / "index.json").read_text(encoding="utf-8"))
    if CACHE.exists() and time.time() - CACHE.stat().st_mtime < TTL:
        try:
            return json.loads(CACHE.read_text(encoding="utf-8"))
        except Exception:
            return None
    return None


async def _load_index() -> dict[str, Any]:
    data = _read_index()
    if data is not None:
        return data
    raw, _ = await gh.fetch(REPO, REF, "index.json", max_bytes=64 << 20)
    data = json.loads(raw.decode("utf-8"))
    try:
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass  # 缓存写不进去不影响用
    return data


class LibraryAdapter(BaseAdapter):
    id = "library"
    name = "RedAPI 投影库"
    base_url = "https://github.com/DFFurina/RedAPI-Library"
    capabilities = ["list", "detail", "categories", "download", "preview", "search"]
    note = "10049 个 litematic，来源 https://www.bilibili.com/video/BV1AkkwBDEwf/"

    def __init__(self) -> None:
        self._cache: dict[str, Any] | None = None

    async def _load(self) -> dict[str, Any]:
        if self._cache is None:
            self._cache = await _load_index()
        return self._cache

    def _to_item(self, r: dict[str, Any]) -> Item:
        rel = r.get("path") or ""
        return Item(
            id=r.get("id") or rel,
            source=self.id,
            title=r.get("title") or Path(rel).stem,
            description=r.get("description") or "",
            category=r.get("category"),
            category_id=r.get("category_slug") or r.get("category"),
            tags=list(r.get("tags") or []),
            cover_url=r.get("cover_url"),
            preview_urls=list(r.get("preview_urls") or []),
            author=r.get("author") or "B站 BV1AkkwBDEwf 合集",
            page_url="https://www.bilibili.com/video/BV1AkkwBDEwf/",
            download_url=f"/v1/items/{self.id}:{r.get('id') or rel}/download",
            file_format=(Path(rel).suffix.lstrip(".") or None),
            file_size=r.get("size"),
            dim=Dim(**r["dim"]) if r.get("dim") else None,
            block_count=r.get("block_count"),
            game_version=r.get("game_version"),
            license="free",
            created_at=r.get("mtime"),
            extra={"path": rel, "sha1": r.get("sha1")},
        )

    async def list_items(self, page=1, limit=24, *, category=None, q=None, sort=None,
                         fmt=None, extra=None) -> Page:
        rows: list[dict[str, Any]] = list((await self._load()).get("items", []))
        if category:
            rows = [r for r in rows
                    if category in (r.get("category"), r.get("category_slug"))]
        if fmt:
            rows = [r for r in rows if (r.get("path") or "").endswith("." + fmt.lstrip("."))]
        if q:
            ql = q.lower()
            rows = [
                r for r in rows
                if ql in (r.get("title") or "").lower()
                or ql in (r.get("path") or "").lower()
                or any(ql in t.lower() for t in (r.get("tags") or []))
            ]
        if sort == "oldest":
            rows.sort(key=lambda r: r.get("mtime") or "")
        elif sort == "popular":
            rows.sort(key=lambda r: r.get("size") or 0, reverse=True)
        else:
            rows.sort(key=lambda r: r.get("mtime") or "", reverse=True)
        total = len(rows)
        page = max(1, int(page))
        limit = max(1, min(int(limit), 200))
        chunk = rows[(page - 1) * limit: page * limit]
        return Page(items=[self._to_item(r).with_uid() for r in chunk], total=total,
                    page=page, limit=limit, has_more=page * limit < total, source=self.id)

    async def get_item(self, item_id: str) -> Item:
        for r in (await self._load()).get("items", []):
            if (r.get("id") or r.get("path")) == item_id:
                return self._to_item(r)
        raise KeyError(f"library item not found: {item_id}")

    async def categories(self) -> list[Category]:
        cnt: dict[str, int] = {}
        slug: dict[str, str] = {}
        for r in (await self._load()).get("items", []):
            c = r.get("category") or "未分类"
            cnt[c] = cnt.get(c, 0) + 1
            slug.setdefault(c, r.get("category_slug") or c)
        return [Category(id=slug[k], source=self.id, name=k, slug=slug[k], count=v)
                for k, v in sorted(cnt.items(), key=lambda kv: -kv[1])]

    async def _rel(self, item_id: str) -> str:
        it = await self.get_item(item_id)
        return (it.extra.get("path") or "").replace("\\", "/")

    async def resolve_download(self, item_id: str) -> str:
        rel = await self._rel(item_id)
        root = _local_root()
        if root and (root / rel).exists():
            return f"file://{root / rel}"
        return gh.urls(REPO, REF, rel)[0]

    async def download_candidates(self, item_id: str) -> list[str]:
        """本地有就用本地，否则把所有镜像都排上，前面挂了自动下一个。"""
        rel = await self._rel(item_id)
        root = _local_root()
        if root and (root / rel).exists():
            return [f"file://{root / rel}"]
        return gh.urls(REPO, REF, rel)

    async def resolve_preview(self, item_id: str, index: int = 0) -> str:
        it = await self.get_item(item_id)
        if it.preview_urls:
            return it.preview_urls[min(index, len(it.preview_urls) - 1)]
        raise KeyError("no preview")

    async def resolve_source(self, item_id: str) -> tuple[str, str]:
        rel = await self._rel(item_id)
        root = _local_root()
        if root and (root / rel).exists():
            return "/library/" + rel, "file"
        first = gh.urls(REPO, REF, rel)[0]
        return first, "file"


def local_path(item_id: str) -> Path | None:
    """给 /download 用：本地模式直接给磁盘路径。"""
    root = _local_root()
    if not root:
        return None
    try:
        data = json.loads((root / "index.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    for r in data.get("items", []):
        if (r.get("id") or r.get("path")) == item_id:
            p = root / (r.get("path") or "")
            return p if p.exists() else None
    return None
