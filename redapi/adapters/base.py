"""适配器基类。子类只需实现能力里声明的方法。"""
from __future__ import annotations

from typing import Any

from ..models import Category, Item, Page, SourceInfo


class BaseAdapter:
    id: str = ""
    name: str = ""
    base_url: str = ""
    capabilities: list[str] = []
    note: str | None = None

    def info(self) -> SourceInfo:
        return SourceInfo(
            id=self.id,
            name=self.name,
            base_url=self.base_url,
            capabilities=self.capabilities,
            note=self.note,
        )

    async def list_items(
        self,
        page: int = 1,
        limit: int = 24,
        *,
        category: str | None = None,
        q: str | None = None,
        sort: str | None = None,
        fmt: str | None = None,
        extra: dict[str, Any] | None = None,
    ) -> Page:
        raise NotImplementedError

    async def get_item(self, item_id: str) -> Item:
        raise NotImplementedError

    async def categories(self) -> list[Category]:
        raise NotImplementedError

    async def resolve_download(self, item_id: str) -> str:
        """返回可直接 GET 的真实下载地址。"""
        raise NotImplementedError

    async def download_candidates(self, item_id: str) -> list[str]:
        """候选下载地址，按优先级。默认只有一个，镜像源会覆盖成多个。"""
        return [await self.resolve_download(item_id)]

    async def resolve_preview(self, item_id: str, index: int = 0) -> str:
        raise NotImplementedError

    async def resolve_source(self, item_id: str) -> tuple[str, str]:
        """(地址, 类型)。类型 file=能直接下，pan=网盘分享页需要人在浏览器里点。

        默认就走下载链路；redenmc 这种落到网盘的会覆盖。
        """
        return await self.resolve_download(item_id), "file"

    async def resolve_direct(self, item_id: str) -> tuple[str, str]:
        """(直链, 模式)。能拿到可直接 GET 的地址就给，拿不到抛 KeyError 说明原因。

        默认和 resolve_download 一样；走了网盘的会覆盖。
        """
        url, kind = await self.resolve_source(item_id)
        if kind != "file":
            raise KeyError(f"这条只有网盘分享页，没有直链: {url}")
        return url, "direct"
