"""Konata（刻萌百科）适配器。

站点对本机 IP 直接 reset，所以默认走 r.jina.ai 读取代理拿 Markdown；
如果哪天直连能通（REDAPI_KONATA_DIRECT=1），会优先直连。
"""
from __future__ import annotations

import os
import re
from typing import Any

from ..http import fetch
from ..models import Category, Item, Page
from .base import BaseAdapter

B = "https://www.konata.cn"
JINA = "https://r.jina.ai/"

CATS = {
    "redstone": "红石",
    "mechanics": "游戏机制",
    "mobs": "生物与种植",
    "machines": "机器",
    "tools": "工具与排错",
    "basics": "新手入门",
}

_RE_LINK = re.compile(r"\[([^\]]+)\]\((https://www\.konata\.cn/wiki/([a-z0-9\-]+)/)\)")
# 分类页里只有"列表项"是加粗锚点，正文交叉引用是普通锚点，靠这个区分归属
_RE_BOLD_LINK = re.compile(
    r"\[\*\*(.+?)\*\*([^\]]*)\]\((https://www\.konata\.cn/wiki/([a-z0-9\-]+)/)\)"
)
_RE_CAT = re.compile(r"\((https://www\.konata\.cn/wiki/category/([a-z\-]+)/)\)")
_RE_H2 = re.compile(r"^##\s+(.+)$", re.M)
# jina 会在开头加 Title/URL Source/Markdown Content 三行，去掉
_RE_JINA_HEAD = re.compile(r"^(Title:.*?\n|URL Source:.*?\n|Markdown Content:\s*\n)+", re.M)
SKIP_SLUG = {"category", "about", "principles", "learning-path", "getting-started"}


def _clean(md: str) -> str:
    return _RE_JINA_HEAD.sub("", md or "", count=3)


def _slug(url: str) -> str:
    return url.rstrip("/").rsplit("/", 1)[-1]


def _plain(md: str) -> str:
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", md or "")
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"[#>*`_\-]{2,}", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _summarize(md: str, limit: int = 220) -> str:
    """取正文第一段非导航文本当摘要。"""
    lines = [ln.strip() for ln in (md or "").splitlines()]
    buf: list[str] = []
    for ln in lines:
        if not ln or ln.startswith(("[", "!", "#", ">", "-", "|", "©")):
            if buf:
                break
            continue
        buf.append(ln)
        if sum(len(x) for x in buf) > limit:
            break
    s = _plain(" ".join(buf))
    return s[:limit]


class KonataAdapter(BaseAdapter):
    id = "konata"
    name = "刻萌百科 Konata Wiki"
    base_url = B
    capabilities = ["list", "detail", "categories", "search"]
    note = "本机 IP 被站点重置，默认经 r.jina.ai 读取"

    def __init__(self) -> None:
        self._cache: dict[str, dict[str, Any]] | None = None
        self._direct = os.environ.get("REDAPI_KONATA_DIRECT") == "1"

    async def _get_md(self, url: str) -> str:
        if self._direct:
            r = await fetch(url, headers={"Referer": B + "/"})
            if r.status_code == 200:
                return r.text
        r = await fetch(JINA + url, headers={"Accept": "text/plain"})
        if r.status_code != 200:
            raise RuntimeError(f"konata fetch failed: {r.status_code}")
        return r.text

    async def _build(self) -> dict[str, dict[str, Any]]:
        if self._cache is not None:
            return self._cache
        store: dict[str, dict[str, Any]] = {}

        # 先拿首页，条目名和摘要这里最全
        try:
            md = _clean(await self._get_md(f"{B}/wiki/"))
        except Exception:
            md = ""
        for title, link, slug in _RE_LINK.findall(md):
            if slug in SKIP_SLUG:
                continue
            store[slug] = {"id": slug, "title": _plain(title), "url": link,
                           "category": None, "summary": None, "tags": []}

        # 再用分类页的加粗列表项确定归属
        for ckey in CATS:
            try:
                cmd = _clean(await self._get_md(f"{B}/wiki/category/{ckey}/"))
            except Exception:
                continue
            for title, _rest, link, slug in _RE_BOLD_LINK.findall(cmd):
                rec = store.setdefault(slug, {"id": slug, "title": _plain(title), "url": link,
                                              "category": None, "summary": None, "tags": []})
                rec["category"] = ckey
                if not rec["summary"]:
                    rec["summary"] = _plain(_rest)[:220]
        self._cache = store
        return store

    async def list_items(self, page=1, limit=24, *, category=None, q=None, sort=None,
                         fmt=None, extra=None) -> Page:
        store = await self._build()
        rows = list(store.values())
        if category:
            want = CATS.get(category, category)
            rows = [r for r in rows if r["category"] == category or r["category"] == want
                    or r["category"] == _cat_key(want)]
        if q:
            ql = q.lower()
            rows = [r for r in rows
                    if ql in r["title"].lower() or ql in (r["summary"] or "").lower()
                    or ql in r["id"].lower()]
        total = len(rows)
        page = max(1, int(page))
        limit = max(1, min(int(limit), 200))
        chunk = rows[(page - 1) * limit: page * limit]
        items = [
            Item(
                id=r["id"], source=self.id, title=r["title"],
                description=r["summary"] or "",
                category=CATS.get(r["category"], r["category"]),
                category_id=r["category"],
                tags=list(r["tags"]),
                page_url=r["url"],
                license="free",
                extra={"kind": "wiki"},
            ).with_uid()
            for r in chunk
        ]
        return Page(items=items, total=total, page=page, limit=limit,
                    has_more=page * limit < total, source=self.id)

    async def get_item(self, item_id: str) -> Item:
        store = await self._build()
        rec = store.get(item_id)
        if not rec:
            # 允许直接传 slug 抓未知条目
            rec = {"id": item_id, "title": item_id, "url": f"{B}/wiki/{item_id}/",
                   "category": None, "summary": None, "tags": []}
        md = _clean(await self._get_md(rec["url"]))
        heads = _RE_H2.findall(md)
        return Item(
            id=rec["id"], source=self.id, title=rec["title"],
            description=_summarize(md, 600),
            category=CATS.get(rec["category"] or "", rec["category"]),
            category_id=rec["category"],
            tags=list(rec["tags"]),
            page_url=rec["url"],
            license="free",
            extra={"kind": "wiki", "content": md, "sections": heads,
                   "content_format": "markdown"},
        )

    async def categories(self) -> list[Category]:
        store = await self._build()
        cnt: dict[str, int] = {}
        for r in store.values():
            c = r["category"] or "misc"
            cnt[c] = cnt.get(c, 0) + 1
        return [
            Category(id=k, source=self.id, name=CATS.get(k, k), slug=k, count=v)
            for k, v in sorted(cnt.items(), key=lambda kv: -kv[1])
        ]


def _cat_key(name: str) -> str:
    for k, v in CATS.items():
        if v == name:
            return k
    return name
