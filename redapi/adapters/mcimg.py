"""MCIMG 适配器。若依后端 /shimu/api/forum/*，附件走 /profile/upload/ 直链，免登录。"""
from __future__ import annotations

import re
from typing import Any

from ..http import abs_url, fetch_json, set_gap
from ..models import Category, Item, Page, Stats
from .base import BaseAdapter

B = "https://mcimg.com"
API = f"{B}/shimu/api/forum"
set_gap("mcimg.com", 0.6)  # 站点礼仪：实测免 Referer

# 正文里的附件节点：<div class="re-file" ... data-url="/profile/upload/xxx.litematic">
_RE_FILE = re.compile(
    r'<div[^>]*class="[^"]*re-file[^"]*"[^>]*>.*?</div>', re.S | re.I
)
_ATTR = re.compile(r'data-(name|size|url|tag)="([^"]*)"')
_IMG = re.compile(r'<img[^>]+src="([^"]+)"', re.I)


def _files(content: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for block in _RE_FILE.findall(content or ""):
        attrs = {k: v for k, v in _ATTR.findall(block)}
        if attrs.get("url"):
            out.append({
                "name": attrs.get("name") or "",
                "size": int(attrs["size"]) if attrs.get("size", "").isdigit() else None,
                "url": abs_url(B, attrs["url"]),
                "tag": attrs.get("tag"),
            })
    if not out:
        # 兜底：正文里裸的附件链接
        for m in re.findall(r'["\'](/profile/upload/[^"\']+\.(?:litematic|schem|schematic|nbt))["\']', content or "", re.I):
            out.append({"name": m.rsplit("/", 1)[-1], "size": None, "url": abs_url(B, m), "tag": None})
    return out


def _plain(html: str) -> str:
    t = re.sub(r"<[^>]+>", " ", html or "")
    t = re.sub(r"\s+", " ", t).strip()
    return t


def _parse(r: dict[str, Any]) -> Item:
    content = r.get("content") or ""
    files = _files(content)
    imgs = [abs_url(B, x) for x in (r.get("images") or "").split(",") if x.strip()]
    cover = r.get("cover")
    tag_names = r.get("tagNameList") or []
    if isinstance(tag_names, str):
        tag_names = [t.strip() for t in tag_names.split(",") if t.strip()]
    pid = str(r.get("postId") or "")
    f0 = files[0] if files else {}
    return Item(
        id=pid,
        source="mcimg",
        title=r.get("title") or "",
        description=r.get("summary") or _plain(content)[:400],
        category=r.get("categoryName"),
        category_id=str(r.get("categoryId") or ""),
        tags=list(tag_names),
        cover_url=abs_url(B, cover) if cover else (imgs[0] if imgs else None),
        preview_urls=imgs,
        author=r.get("authorName") or r.get("createBy"),
        author_url=(f"{B}/user/{r['userId']}" if r.get("userId") else None),
        page_url=f"{B}/post/{pid}",
        download_url=f0.get("url"),
        file_format=(f0.get("name", "").rsplit(".", 1)[-1].lower() if f0.get("name") else None),
        file_size=f0.get("size"),
        license=("paid" if str(r.get("isPaid")) == "1" else "free"),
        stats=Stats(
            views=r.get("viewCount"),
            downloads=r.get("purchaseCount"),
            likes=r.get("likeCount"),
            favourites=r.get("collectCount"),
        ),
        created_at=r.get("createTime"),
        updated_at=r.get("updateTime"),
        extra={
            "files": files,
            "ip_location": r.get("ipLocation"),
            "origin_url": r.get("originUrl"),
            "origin_author": r.get("originAuthor"),
            "comment_count": r.get("commentCount"),
            "hot_score": r.get("hotScore"),
            "is_featured": str(r.get("isFeatured")) == "1",
        },
    )


class McimgAdapter(BaseAdapter):
    id = "mcimg"
    name = "MCIMG"
    base_url = B
    capabilities = ["list", "detail", "categories", "download", "preview", "search"]
    note = "若依论坛接口，附件直链免登录"

    async def list_items(self, page=1, limit=24, *, category=None, q=None, sort=None,
                         fmt=None, extra=None, size: int | None = None) -> Page:
        limit = max(1, min(int(size or limit), 100))
        params: dict[str, Any] = {"pageNum": int(page), "pageSize": limit}
        if category:
            params["categoryId"] = category
        if q:
            params["keyword"] = q
        if sort == "popular":
            params["orderByColumn"] = "hotScore"
            params["isAsc"] = "desc"
        elif sort == "oldest":
            params["orderByColumn"] = "createTime"
            params["isAsc"] = "asc"
        j = await fetch_json(f"{API}/post/list", params=params)
        rows = j.get("rows") or []
        items = [_parse(x).with_uid() for x in rows]
        if fmt:
            items = [i for i in items if (i.file_format or "") == fmt.lstrip(".")]
        total = j.get("total")
        return Page(items=items, total=total, page=int(page), limit=limit,
                    has_more=bool(total and int(page) * limit < total), source=self.id)

    async def search(self, q: str, page: int = 1, size: int = 24) -> Page:
        """站内搜索：/post/list?keyword=，searchType 可选 content/title/author。"""
        return await self.list_items(page=page, limit=size, q=q)

    async def get_item(self, item_id: str) -> Item:
        j = await fetch_json(f"{API}/post/{item_id}")
        d = j.get("data") or {}
        if not d:
            raise KeyError(f"post not found: {item_id}")
        return _parse(d)

    async def categories(self) -> list[Category]:
        j = await fetch_json(f"{API}/category/list")
        out: list[Category] = []
        for c in j.get("data") or []:
            out.append(Category(
                id=str(c.get("categoryId")),
                source=self.id,
                name=c.get("name") or "",
                slug=str(c.get("categoryId")),
                parent_id=str(c.get("parentId") or ""),
                count=c.get("postCount"),
            ))
        return out

    async def resolve_download(self, item_id: str) -> str:
        it = await self.get_item(item_id)
        files = (it.extra or {}).get("files") or []
        if files:
            return files[0]["url"]
        if it.download_url:
            return it.download_url
        raise KeyError("no attachment")

    async def resolve_preview(self, item_id: str, index: int = 0) -> str:
        it = await self.get_item(item_id)
        if it.preview_urls:
            return it.preview_urls[min(index, len(it.preview_urls) - 1)]
        if it.cover_url:
            return it.cover_url
        raise KeyError("no preview")
