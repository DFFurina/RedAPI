"""红石档案馆适配器。/api/doors 列表，/api/doors/{id}/file/{kind} 直出文件。"""
from __future__ import annotations

from typing import Any

from ..http import abs_url, fetch_json
from ..models import Category, Dim, Item, Page, Stats
from .base import BaseAdapter

B = "https://www.redstonearchive.top"
API = f"{B}/api"

# 分类 id -> 中文名（站点 stats 里给的固定 6 个）
CATS = {
    "me": "机械与装置",
    "di": "数字电路",
    "mo": "移动机械",
    "sd": "存储与物流",
    "gm": "游戏机制",
    "cs": "客户端与工具",
}
SORTS = {"latest", "downloads", "likes", "favorites", "views"}


def _order(sort: str | None) -> str:
    return sort if sort in SORTS else "latest"


def _parse(r: dict[str, Any]) -> Item:
    size = r.get("size") or []
    dim = Dim(x=size[0], y=size[1], z=size[2]) if len(size) >= 3 else None
    formats = r.get("file_formats") or {}
    kinds = r.get("files") or []
    main_kind = next((k for k in ("close", "open") if k in kinds), None)
    fmt = formats.get(main_kind) if main_kind else None
    st = r.get("stats") or {}
    tags = list(r.get("tags") or [])
    for ft in r.get("feature_tags") or []:
        if isinstance(ft, dict) and ft.get("name"):
            tags.append(ft["name"])
    did = r.get("id") or ""
    return Item(
        id=did,
        source="redstonearchive",
        title=r.get("name") or "",
        description=r.get("description") or r.get("summary") or "",
        category=CATS.get(r.get("category") or "", r.get("category")),
        category_id=r.get("category"),
        tags=tags,
        cover_url=abs_url(B, r.get("thumb_url")),
        preview_urls=[abs_url(B, r.get("thumb_url"))] if r.get("thumb_url") else [],
        author=r.get("author"),
        author_url=(f"{B}/creator/{r['user_id']}" if r.get("user_id") else None),
        page_url=f"{B}/gallery/{did}",
        download_url=(f"{API}/doors/{did}/file/{main_kind}" if main_kind else None),
        file_format=fmt,
        dim=dim,
        block_count=r.get("block_count"),
        game_version=",".join(r.get("tested_versions") or []) or None,
        license="free",
        stats=Stats(views=st.get("views"), downloads=st.get("downloads"),
                    likes=st.get("likes"), favourites=st.get("favorites")),
        created_at=r.get("created_at"),
        extra={
            "edition": r.get("edition"),
            "two_state": r.get("two_state"),
            "moving_blocks": r.get("moving_blocks"),
            "files": kinds,
            "file_formats": formats,
            "approval_pct": st.get("approval_pct"),
            "shares": st.get("shares"),
        },
    )


class RedstoneArchiveAdapter(BaseAdapter):
    id = "redstonearchive"
    name = "红石档案馆"
    base_url = B
    capabilities = ["list", "detail", "categories", "download", "preview", "search"]
    note = "nbt 结构文件，免登录"

    async def list_items(self, page=1, limit=24, *, category=None, q=None, sort=None,
                         fmt=None, extra=None) -> Page:
        limit = max(1, min(int(limit), 60))
        params: dict[str, Any] = {"page": int(page), "per_page": limit, "sort": _order(sort)}
        if category:
            params["category"] = category
        if q:
            params["q"] = q
        if extra:
            for k in ("edition", "tag", "version", "user_id"):
                if extra.get(k):
                    params[k] = extra[k]
        j = await fetch_json(f"{API}/doors", params=params)
        items = [_parse(x).with_uid() for x in j.get("doors", [])]
        if fmt:
            items = [i for i in items if (i.file_format or "") == fmt.lstrip(".")]
        total = j.get("total")
        return Page(items=items, total=total, page=int(page), limit=limit,
                    has_more=bool(j.get("has_more")), source=self.id)

    async def get_item(self, item_id: str) -> Item:
        j = await fetch_json(f"{API}/doors/{item_id}")
        if j.get("error"):
            raise KeyError(j.get("error"))
        return _parse(j)

    async def categories(self) -> list[Category]:
        # 站点没有分类接口，用 stats 里的计数拼
        try:
            j = await fetch_json(f"{API}/stats")
        except Exception:
            j = {}
        cnt = {c.get("id"): c.get("count") for c in j.get("categories", [])}
        return [
            Category(id=k, source=self.id, name=v, slug=k, count=cnt.get(k))
            for k, v in CATS.items()
        ]

    async def resolve_download(self, item_id: str) -> str:
        it = await self.get_item(item_id)
        kinds = (it.extra or {}).get("files") or []
        kind = next((k for k in ("close", "open", "bundle") if k in kinds), None)
        if not kind:
            raise KeyError("no file")
        return f"{API}/doors/{item_id}/file/{kind}"

    async def resolve_preview(self, item_id: str, index: int = 0) -> str:
        it = await self.get_item(item_id)
        if it.cover_url:
            return it.cover_url
        raise KeyError("no preview")
