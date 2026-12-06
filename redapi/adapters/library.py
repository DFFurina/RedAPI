"""本地投影库适配器。读 library/index.json（由 scripts/build_index.py 生成）。"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from ..models import Category, Dim, Item, Page
from .base import BaseAdapter

ROOT = Path(os.environ.get("REDAPI_LIBRARY")
            or (Path(__file__).resolve().parents[2] / "library"))
INDEX = ROOT / "index.json"


class LibraryAdapter(BaseAdapter):
    id = "library"
    name = "RedAPI 投影库"
    base_url = "https://github.com/DFFurina/RedAPI"
    capabilities = ["list", "detail", "categories", "download", "search"]
    note = "仓库内置投影归档，来源 https://www.bilibili.com/video/BV1AkkwBDEwf/"

    def __init__(self) -> None:
        self._cache: dict[str, Any] | None = None

    def _load(self) -> dict[str, Any]:
        if self._cache is None:
            if INDEX.exists():
                self._cache = json.loads(INDEX.read_text(encoding="utf-8"))
            else:
                self._cache = {"items": [], "total": 0}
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
        data = self._load()
        rows: list[dict[str, Any]] = data.get("items", [])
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
            rows = sorted(rows, key=lambda r: r.get("mtime") or "")
        elif sort == "popular":
            rows = sorted(rows, key=lambda r: r.get("size") or 0, reverse=True)
        else:
            rows = sorted(rows, key=lambda r: r.get("mtime") or "", reverse=True)
        total = len(rows)
        page = max(1, int(page))
        limit = max(1, min(int(limit), 200))
        chunk = rows[(page - 1) * limit: page * limit]
        return Page(
            items=[self._to_item(r).with_uid() for r in chunk],
            total=total,
            page=page,
            limit=limit,
            has_more=page * limit < total,
            source=self.id,
        )

    async def get_item(self, item_id: str) -> Item:
        for r in self._load().get("items", []):
            if (r.get("id") or r.get("path")) == item_id:
                return self._to_item(r)
        raise KeyError(f"library item not found: {item_id}")

    async def categories(self) -> list[Category]:
        cnt: dict[str, int] = {}
        slug: dict[str, str] = {}
        for r in self._load().get("items", []):
            c = r.get("category") or "未分类"
            cnt[c] = cnt.get(c, 0) + 1
            slug.setdefault(c, r.get("category_slug") or c)
        return [
            Category(id=slug[k], source=self.id, name=k, slug=slug[k], count=v)
            for k, v in sorted(cnt.items(), key=lambda kv: -kv[1])
        ]

    async def resolve_download(self, item_id: str) -> str:
        it = await self.get_item(item_id)
        p = (it.extra.get("path") or "").replace("\\", "/")
        return f"file://{ROOT / p}"

    async def resolve_source(self, item_id: str) -> tuple[str, str]:
        """给出静态路由，比绝对磁盘路径可移植。"""
        it = await self.get_item(item_id)
        p = (it.extra.get("path") or "").replace("\\", "/")
        return "/library/" + p, "file"

    async def resolve_preview(self, item_id: str, index: int = 0) -> str:
        it = await self.get_item(item_id)
        if it.preview_urls:
            return it.preview_urls[min(index, len(it.preview_urls) - 1)]
        raise KeyError("no preview")


def local_path(item_id: str) -> Path | None:
    """给 /download 路由用：直接返回磁盘路径。"""
    data_path = INDEX
    if not data_path.exists():
        return None
    data = json.loads(data_path.read_text(encoding="utf-8"))
    for r in data.get("items", []):
        if (r.get("id") or r.get("path")) == item_id:
            p = ROOT / (r.get("path") or "")
            return p if p.exists() else None
    return None
