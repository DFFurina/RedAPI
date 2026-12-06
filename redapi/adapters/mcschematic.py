"""MCS 蓝图站适配器。全部走 /api/v1，免登录，直出 .litematic。"""
from __future__ import annotations

from typing import Any

from ..http import abs_url, fetch_json
from ..models import Category, Dim, Item, Page, Stats
from .base import BaseAdapter

B = "https://www.mcschematic.top"
API = f"{B}/api/v1"

SORTS = {"latest", "oldest", "popular", "least_popular", "featured"}
# 站点接受的 format 值
FORMATS = {"litematica", "mcedit", "building_gadgets", "create", "schematic", "nbt"}


def _parse(it: dict[str, Any]) -> Item:
    cv = it.get("currentVersion") or {}
    author = it.get("author") or {}
    cat = it.get("category") or {}
    eng = it.get("engagement") or {}
    gv = it.get("sourceGameVersion") or {}
    bid = it.get("id") or ""
    num = cv.get("number") or 1
    return Item(
        id=bid,
        source="mcschematic",
        title=it.get("title") or "",
        description=it.get("description") or "",
        category=cat.get("name"),
        category_id=cat.get("slug"),
        tags=list(it.get("contentTags") or []),
        cover_url=abs_url(B, it.get("previewUrl")),
        preview_urls=[abs_url(B, it.get("previewUrl"))] if it.get("previewUrl") else [],
        author=author.get("displayName"),
        author_url=(f"{B}/creators/{it['creatorHandle']}" if it.get("creatorHandle") else None),
        page_url=f"{B}/blueprints/{bid}",
        download_url=f"{API}/blueprints/{bid}/versions/{num}/download",
        file_format=cv.get("sourceFormat"),
        game_version=gv.get("family") or gv.get("release"),
        license="free",
        stats=Stats(
            views=eng.get("viewCount"),
            downloads=eng.get("downloadCount"),
            likes=eng.get("likeCount"),
            favourites=eng.get("favouriteCount"),
        ),
        created_at=it.get("createdAt"),
        updated_at=it.get("updatedAt"),
        extra={"slug": it.get("slug"), "attribution": it.get("attribution"),
               "featured": it.get("featured"), "version": num},
    )


def _parse_detail(d: dict[str, Any]) -> Item:
    it = _parse(d)
    ta = d.get("trustedAnalysis") or {}
    dm = ta.get("dimensions") or {}
    if dm:
        it.dim = Dim(x=dm.get("x"), y=dm.get("y"), z=dm.get("z"))
    it.block_count = ta.get("sourceBlockCount")
    it.file_size = d.get("originalSourceByteSize")
    if d.get("downloadUrl"):
        it.download_url = abs_url(B, d["downloadUrl"])
    imgs = d.get("previewImages") or []
    if imgs:
        it.preview_urls = [abs_url(B, i["url"]) for i in imgs if i.get("url")]
        cover = next((i for i in imgs if i.get("role") == "cover"), imgs[0])
        it.cover_url = abs_url(B, cover.get("url"))
    if d.get("description"):
        it.description = d["description"]
    if d.get("contentMarkdown"):
        it.description = d["contentMarkdown"] or it.description
    it.extra.update({
        "materials": (ta.get("materials") or [])[:64],
        "palette_size": ta.get("paletteSize"),
        "entity_count": ta.get("entityCount"),
        "validation": (d.get("currentVersion") or {}).get("validationState"),
        "source_url": abs_url(B, d.get("sourceUrl")),
    })
    return it


class McschematicAdapter(BaseAdapter):
    id = "mcschematic"
    name = "MCS 蓝图站"
    base_url = B
    capabilities = ["list", "detail", "categories", "download", "preview", "search"]
    note = "官方公开 API，v1，免登录下载"

    async def list_items(self, page=1, limit=24, *, category=None, q=None, sort=None,
                         fmt=None, extra=None) -> Page:
        limit = max(1, min(int(limit), 60))
        params: dict[str, Any] = {"page": int(page), "limit": limit}
        if q:
            params["q"] = q
        if category:
            params["category"] = category
        if sort and sort in SORTS:
            params["sort"] = sort
        if fmt and fmt in FORMATS:
            params["format"] = fmt
        if extra:
            for k in ("contentTag", "mod", "gameVersion", "featured", "extra"):
                if extra.get(k):
                    params[k] = extra[k]
        # 站点参数校验严格，未知 key 直接 400，因此只放白名单
        j = await fetch_json(f"{API}/blueprints", params=params)
        items = [_parse(x).with_uid() for x in j.get("items", [])]
        total = j.get("totalCount")
        return Page(
            items=items,
            total=total,
            page=int(page),
            limit=limit,
            has_more=bool(total and int(page) * limit < total),
            source=self.id,
        )

    async def get_item(self, item_id: str) -> Item:
        j = await fetch_json(f"{API}/blueprints/{item_id}")
        return _parse_detail(j)

    async def categories(self) -> list[Category]:
        j = await fetch_json(f"{API}/categories")
        return [
            Category(
                id=c.get("slug") or c.get("id") or "",
                source=self.id,
                name=c.get("name") or "",
                slug=c.get("slug"),
                parent_id=c.get("parentId"),
                description=c.get("description"),
                count=c.get("blueprintCount"),
                cover_url=abs_url(B, c.get("coverUrl")),
            )
            for c in j.get("items", [])
        ]

    async def resolve_download(self, item_id: str) -> str:
        j = await fetch_json(f"{API}/blueprints/{item_id}")
        if j.get("downloadUrl"):
            return abs_url(B, j["downloadUrl"])  # type: ignore[return-value]
        num = (j.get("currentVersion") or {}).get("number") or 1
        return f"{API}/blueprints/{item_id}/versions/{num}/download"

    async def resolve_preview(self, item_id: str, index: int = 0) -> str:
        j = await fetch_json(f"{API}/blueprints/{item_id}")
        imgs = j.get("previewImages") or []
        if imgs:
            idx = min(index, len(imgs) - 1)
            return abs_url(B, imgs[idx].get("url"))  # type: ignore[return-value]
        if j.get("previewUrl"):
            return abs_url(B, j["previewUrl"])  # type: ignore[return-value]
        raise KeyError("no preview")
