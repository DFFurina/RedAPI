"""OpenST 适配器。归档页是 SSR，数据嵌在 vike_pageContext 里；下载走 /api/download?id=。"""
from __future__ import annotations

import json
import re
from typing import Any

from ..http import abs_url, fetch
from ..models import Category, Item, Page
from .base import BaseAdapter

B = "https://openstmc.com"
_RE_CTX = re.compile(
    r'<script id="vike_pageContext" type="application/json">(.*?)</script>', re.S
)


def _parse(r: dict[str, Any]) -> Item:
    rel = r.get("category") or ""
    cat = rel.split("/")[-1] if rel else None
    sub = r.get("sub_id") or ""
    fname = r.get("filename") or ""
    return Item(
        id=sub or r.get("id") or "",
        source="openstmc",
        title=r.get("name") or r.get("id") or "",
        description=r.get("description") or "",
        category=cat,
        category_id=rel,
        tags=list(r.get("tags") or []),
        cover_url=abs_url(B, r.get("thumb") or r.get("preview")),
        preview_urls=[abs_url(B, x) for x in (r.get("preview"), r.get("display")) if x],
        author=r.get("author"),
        author_url=None,
        page_url=f"{B}/archive?search={r.get('name') or ''}",
        download_url=(f"{B}/api/download?id={sub}" if sub else None),
        file_format=(fname.rsplit(".", 1)[-1].lower() if "." in fname else None),
        license="free",
        extra={"filename": fname, "path": rel, "sub_id": sub},
    )


class OpenStmcAdapter(BaseAdapter):
    id = "openstmc"
    name = "OpenST 开源生电库"
    base_url = B
    capabilities = ["list", "detail", "categories", "download", "preview", "search"]
    note = "单页全量归档，站点对高频请求限流"

    def __init__(self) -> None:
        self._rows: list[dict[str, Any]] | None = None

    async def _load(self) -> list[dict[str, Any]]:
        if self._rows is not None:
            return self._rows
        r = await fetch(f"{B}/archive", headers={"Referer": B + "/"})
        if r.status_code != 200:
            raise RuntimeError(f"openstmc archive {r.status_code}")
        m = _RE_CTX.search(r.text)
        if not m:
            raise RuntimeError("openstmc: pageContext not found")
        j = json.loads(m.group(1))
        self._rows = (j.get("data") or {}).get("items") or []
        return self._rows

    async def list_items(self, page=1, limit=24, *, category=None, q=None, sort=None,
                         fmt=None, extra=None) -> Page:
        rows = await self._load()
        if category:
            rows = [r for r in rows if (r.get("category") or "").find(category) >= 0]
        if q:
            ql = q.lower()
            rows = [
                r for r in rows
                if ql in (r.get("name") or "").lower()
                or ql in (r.get("description") or "").lower()
                or any(ql in t.lower() for t in (r.get("tags") or []))
            ]
        if fmt:
            rows = [r for r in rows
                    if (r.get("filename") or "").lower().endswith("." + fmt.lstrip("."))]
        total = len(rows)
        page = max(1, int(page))
        limit = max(1, min(int(limit), 100))
        chunk = rows[(page - 1) * limit: page * limit]
        return Page(items=[_parse(r).with_uid() for r in chunk], total=total, page=page,
                    limit=limit, has_more=page * limit < total, source=self.id)

    async def get_item(self, item_id: str) -> Item:
        for r in await self._load():
            if (r.get("sub_id") or r.get("id")) == item_id:
                return _parse(r)
        raise KeyError(f"openstmc item not found: {item_id}")

    async def categories(self) -> list[Category]:
        cnt: dict[str, int] = {}
        for r in await self._load():
            c = (r.get("category") or "").split("/")[-1] or "未分类"
            cnt[c] = cnt.get(c, 0) + 1
        return [Category(id=k, source=self.id, name=k, slug=k, count=v)
                for k, v in sorted(cnt.items(), key=lambda kv: -kv[1])]

    async def resolve_download(self, item_id: str) -> str:
        it = await self.get_item(item_id)
        if not it.download_url:
            raise KeyError("no sub_id")
        return it.download_url

    async def resolve_preview(self, item_id: str, index: int = 0) -> str:
        it = await self.get_item(item_id)
        if it.preview_urls:
            return it.preview_urls[min(index, len(it.preview_urls) - 1)]
        if it.cover_url:
            return it.cover_url
        raise KeyError("no preview")
