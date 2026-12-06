"""适配器注册表 + 跨源聚合查询。"""
from __future__ import annotations

import asyncio
from typing import Any

from .adapters.base import BaseAdapter
from .models import Category, Item, Page

_reg: dict[str, BaseAdapter] = {}


def register(a: BaseAdapter) -> BaseAdapter:
    _reg[a.id] = a
    return a


def get(source: str) -> BaseAdapter:
    a = _reg.get(source)
    if a is None:
        raise KeyError(f"unknown source: {source}")
    return a


def all_adapters() -> list[BaseAdapter]:
    return list(_reg.values())


def sources() -> list[str]:
    return list(_reg.keys())


async def unified_list(
    *,
    source: str | None = None,
    q: str | None = None,
    category: str | None = None,
    sort: str | None = None,
    fmt: str | None = None,
    page: int = 1,
    limit: int = 24,
) -> Page:
    """单源直查；不指定 source 时并发拉全部源再归并。"""
    if source:
        p = await get(source).list_items(
            page=page, limit=limit, category=category, q=q, sort=sort, fmt=fmt
        )
        for it in p.items:
            it.with_uid()
        return p

    targets = [a for a in all_adapters() if "list" in a.capabilities]
    res = await asyncio.gather(
        *[
            a.list_items(page=page, limit=limit, category=category, q=q, sort=sort, fmt=fmt)
            for a in targets
        ],
        return_exceptions=True,
    )
    merged: list[Item] = []
    total = 0
    for a, r in zip(targets, res):
        if isinstance(r, Exception) or not isinstance(r, Page):
            continue
        for it in r.items:
            merged.append(it.with_uid())
        total += r.total or len(r.items)
    merged.sort(key=lambda i: (i.created_at or ""), reverse=True)
    return Page(
        items=merged[:limit],
        total=total,
        page=page,
        limit=limit,
        has_more=len(merged) > limit,
        source=None,
    )


async def unified_categories(source: str | None = None) -> list[Category]:
    targets = [a for a in all_adapters() if "categories" in a.capabilities]
    if source:
        targets = [a for a in targets if a.id == source]
    res = await asyncio.gather(*[a.categories() for a in targets], return_exceptions=True)
    out: list[Category] = []
    for r in res:
        if isinstance(r, Exception):
            continue
        out.extend(r)
    return out


async def get_item(uid: str) -> Item:
    """uid 形如 mcschematic:01a2... 或裸 id（自动逐个源试）。"""
    if ":" in uid:
        src, iid = uid.split(":", 1)
        return (await get(src).get_item(iid)).with_uid()
    errs: list[str] = []
    for a in all_adapters():
        if "detail" not in a.capabilities:
            continue
        try:
            return (await a.get_item(uid)).with_uid()
        except Exception as e:  # 源之间 id 格式不同，试下一个
            errs.append(f"{a.id}:{type(e).__name__}")
    raise KeyError(f"item not found: {uid} ({'; '.join(errs)})")


async def resolve_download(uid: str) -> tuple[str, BaseAdapter, str]:
    if ":" not in uid:
        raise KeyError("download 需要带 source 前缀的 uid")
    src, iid = uid.split(":", 1)
    a = get(src)
    return await a.resolve_download(iid), a, iid


async def download_candidates(uid: str) -> list[str]:
    """按优先级返回全部候选下载地址，镜像源会有多个。"""
    if ":" not in uid:
        raise KeyError("download 需要带 source 前缀的 uid")
    src, iid = uid.split(":", 1)
    return await get(src).download_candidates(iid)


async def resolve_preview(uid: str, index: int = 0) -> tuple[str, BaseAdapter]:
    if ":" not in uid:
        raise KeyError("preview 需要带 source 前缀的 uid")
    src, iid = uid.split(":", 1)
    a = get(src)
    return await a.resolve_preview(iid, index), a


async def resolve_source(uid: str) -> tuple[str, str, BaseAdapter]:
    if ":" not in uid:
        raise KeyError("source 需要带 source 前缀的 uid")
    src, iid = uid.split(":", 1)
    a = get(src)
    url, kind = await a.resolve_source(iid)
    return url, kind, a


async def resolve_direct(uid: str) -> tuple[str, str, BaseAdapter]:
    """(直链, 模式, 适配器)。拿不到直链的适配器会抛 KeyError 说明原因。"""
    if ":" not in uid:
        raise KeyError("direct 需要带 source 前缀的 uid")
    src, iid = uid.split(":", 1)
    a = get(src)
    url, mode = await a.resolve_direct(iid)
    return url, mode, a


def stats() -> dict[str, Any]:
    return {"sources": len(_reg), "ids": list(_reg.keys())}
