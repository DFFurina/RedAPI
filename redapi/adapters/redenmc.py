"""RedenMC 适配器。投影是按参数现场生成的（LitematicaGen），下载要带 xSize/zSize。"""
from __future__ import annotations

import os
import re
from typing import Any

from .. import quark
from ..http import fetch, fetch_json
from ..models import Category, Dim, Item, Page, Stats
from .base import BaseAdapter

B = "https://redenmc.com"
API = f"{B}/api/mc-services"

ORDERS = {"downloads", "createdAt", "random-extra", "upVotes"}

# redenmc 把生成好的投影放在夸克网盘，302 过去；用这个把分享换成直链
QUARK_PARSERS = ["https://lz.qaiu.top/json/parser", "https://lz0.qaiu.top/json/parser"]

# 条件表达式：站点只用到 max / min / mod 三种
_RE_MAX = re.compile(r"max\((\d+)\)")
_RE_MIN = re.compile(r"min\((\d+)\)")
_RE_MOD = re.compile(r"mod\((\d+),\s*(\d+)\)")


def _pred(s: str):
    if m := _RE_MAX.fullmatch(s.strip()):
        n = int(m.group(1))
        return lambda v: v <= n
    if m := _RE_MIN.fullmatch(s.strip()):
        n = int(m.group(1))
        return lambda v: v >= n
    if m := _RE_MOD.fullmatch(s.strip()):
        mod, rem = int(m.group(1)), int(m.group(2))
        return lambda v, M=mod, R=rem: v % M == R
    return lambda v: True


def _pick_size(conds: list[str] | None, default: int = 128) -> int:
    """挑一个同时满足全部条件的尺寸。从较小值往上试，第一个满足的就用。"""
    if not conds:
        return default
    preds = [_pred(c) for c in conds]
    lows = [int(m.group(1)) for c in conds if (m := _RE_MIN.fullmatch(c.strip()))]
    highs = [int(m.group(1)) for c in conds if (m := _RE_MAX.fullmatch(c.strip()))]
    start = max([default, *lows])
    cap = min(highs) if highs else start + 4096
    for v in range(start, max(start, cap) + 1):
        if all(p(v) for p in preds):
            return v
    return start


def _parse(r: dict[str, Any]) -> Item:
    conds = r.get("conditions") or {}
    xs = _pick_size(conds.get("x"))
    zs = _pick_size(conds.get("z"))
    author = r.get("author") or {}
    key = r.get("key") or ""
    tags = [ft.get("name") for ft in (r.get("featureTags") or []) if ft.get("name")]
    imgs = list(r.get("images") or [])
    return Item(
        id=key,
        source="redenmc",
        title=r.get("name") or "",
        description=(r.get("description") or r.get("summary") or ""),
        category=((r.get("featureTags") or [{}])[0].get("name") if r.get("featureTags") else None),
        tags=tags,
        cover_url=r.get("imageUrl") or r.get("thumbnailUrl"),
        preview_urls=imgs or ([r["imageUrl"]] if r.get("imageUrl") else []),
        author=author.get("username"),
        author_url=(f"{B}/creators/{author['id']}" if author.get("id") else None),
        page_url=f"{B}/zh_cn/litematica/{key}",
        download_url=f"{API}/yisibite/{key}?xSize={xs}&zSize={zs}",
        file_format="litematica",
        dim=Dim(x=xs, z=zs),
        game_version=",".join(r.get("versions") or []) or None,
        license="free",
        stats=Stats(views=None, downloads=r.get("downloads"),
                    likes=r.get("upVotes"), favourites=None),
        created_at=(str(r["updatedAt"]) if r.get("updatedAt") else None),
        extra={
            "type": r.get("type"),
            "conditions": conds,
            "generated_size": {"xSize": xs, "zSize": zs},
            "video": r.get("link"),
            "status": r.get("status"),
            "down_votes": r.get("downVotes"),
            "source": r.get("source"),
        },
    )


class RedenMcAdapter(BaseAdapter):
    id = "redenmc"
    name = "RedenMC"
    base_url = B
    capabilities = ["list", "detail", "categories", "download", "preview", "search"]
    note = "投影按 xSize/zSize 参数现场生成，不是静态文件"

    async def list_items(self, page=1, limit=24, *, category=None, q=None, sort=None,
                         fmt=None, extra=None) -> Page:
        limit = max(1, min(int(limit), 100))
        if q:
            j = await fetch_json(f"{API}/litematica/search",
                                 params={"q": q, "lang": "zh_cn",
                                         "page": int(page), "pageSize": limit})
            rows = j.get("d") or []
            total = j.get("count")
        else:
            params: dict[str, Any] = {"lang": "zh_cn", "page": int(page), "pageSize": limit,
                                      "order": sort if sort in ORDERS else "downloads"}
            if extra and extra.get("version"):
                params["version"] = extra["version"]
            j = await fetch_json(f"{API}/yisibite/", params=params)
            rows = j.get("d") or []
            total = j.get("count")
        items = [_parse(x).with_uid() for x in rows]
        if category:
            items = [i for i in items if category in (i.tags or []) or i.category == category]
        return Page(items=items, total=total, page=int(page), limit=limit,
                    has_more=bool(total and int(page) * limit < total), source=self.id)

    async def get_item(self, item_id: str) -> Item:
        j = await fetch_json(f"{API}/yisibite/{item_id}/info/0", params={"lang": "zh_cn"})
        rows = j.get("d") or []
        for r in rows:
            if r.get("key") == item_id:
                return _parse(r)
        if rows:
            return _parse(rows[0])
        raise KeyError(f"redenmc item not found: {item_id}")

    async def categories(self) -> list[Category]:
        j = await fetch_json(f"{API}/tags", params={"page": 1, "pageSize": 200})
        out: list[Category] = []
        for t in j.get("data") or []:
            if t.get("type") != "Category":
                continue
            out.append(Category(
                id=t.get("tag") or str(t.get("id")),
                source=self.id,
                name=t.get("name") or t.get("tag") or "",
                slug=t.get("tag"),
                parent_id=(str(t["parent"]) if t.get("parent") else None),
                description=t.get("description"),
            ))
        return out

    async def resolve_download(self, item_id: str) -> str:
        it = await self.get_item(item_id)
        xs = it.extra["generated_size"]["xSize"]
        zs = it.extra["generated_size"]["zSize"]
        url = f"{API}/yisibite/{item_id}?xSize={xs}&zSize={zs}"
        r = await fetch(url, follow=False, headers={"Referer": f"{B}/zh_cn/litematica"})
        if r.status_code in (200, 206):
            return url
        if r.status_code != 302:
            body = r.text[:120]
            raise KeyError(f"redenmc {r.status_code}: {body}")
        loc = r.headers.get("location") or ""
        if "pan.quark.cn" in loc:
            return await _quark_direct(loc)
        return loc

    async def resolve_source(self, item_id: str) -> tuple[str, str]:
        """redenmc 的文件在夸克网盘，返回分享页而不是直链。"""
        it = await self.get_item(item_id)
        xs = it.extra["generated_size"]["xSize"]
        zs = it.extra["generated_size"]["zSize"]
        r = await fetch(f"{API}/yisibite/{item_id}?xSize={xs}&zSize={zs}", follow=False,
                        headers={"Referer": f"{B}/zh_cn/litematica"})
        if r.status_code == 302:
            loc = r.headers.get("location") or ""
            return loc, ("pan" if "pan.quark.cn" in loc else "file")
        return f"{API}/yisibite/{item_id}?xSize={xs}&zSize={zs}", "file"

    async def resolve_direct(self, item_id: str) -> tuple[str, str]:
        """把夸克分享换成直链。没 cookie 时公共解析大概率解不开投影，见 quark._via_parser。"""
        url, kind = await self.resolve_source(item_id)
        if kind == "file":
            return url, "direct"
        if not quark.looks_like_share(url):
            raise KeyError(f"不认识的网盘分享: {url}")
        got = await quark.resolve(url, ext=".litematic")
        return got["url"], got["mode"]

    async def resolve_preview(self, item_id: str, index: int = 0) -> str:
        it = await self.get_item(item_id)
        if it.preview_urls:
            return it.preview_urls[min(index, len(it.preview_urls) - 1)]
        if it.cover_url:
            return it.cover_url
        raise KeyError("no preview")


async def _quark_direct(share_url: str) -> str:
    """夸克分享页 -> 真实直链。

    夸克对非图片文件强制登录（`401 require login`），解析器支持传 `auth` 参数，
    所以有 REDAPI_QUARK_COOKIE 时能通；没有就把分享链接抛出去，让调用方自己开浏览器。
    """
    cookie = os.environ.get("REDAPI_QUARK_COOKIE", "").strip()
    for p in QUARK_PARSERS:
        try:
            params: dict[str, str] = {"url": share_url}
            if cookie:
                params["auth"] = cookie
            j = await fetch_json(p, params=params)
            d = j.get("data") or {}
            link = d.get("directLink")
            if link:
                return link
        except Exception:
            continue
    raise KeyError(
        "该条目的投影存放在夸克网盘，匿名下载被拒（quark 401 require login）。"
        f"设置 REDAPI_QUARK_COOKIE 后重试，或手动打开 {share_url}"
    )
