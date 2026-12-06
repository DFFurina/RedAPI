"""RedAPI 统一数据模型。所有适配器输出都收敛到这里。"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

SourceId = Literal[
    "mcschematic", "mcimg", "redstonearchive", "redenmc", "openstmc", "konata", "library"
]


class Stats(BaseModel):
    views: int | None = None
    downloads: int | None = None
    likes: int | None = None
    favourites: int | None = None


class Dim(BaseModel):
    x: int | None = None
    y: int | None = None
    z: int | None = None


class Item(BaseModel):
    """统一投影条目。缺字段一律 None，不抛异常。"""
    id: str
    uid: str = ""          # source:id，跨源唯一
    source: str
    title: str = ""
    description: str = ""
    category: str | None = None
    category_id: str | None = None
    tags: list[str] = Field(default_factory=list)
    cover_url: str | None = None
    preview_urls: list[str] = Field(default_factory=list)
    author: str | None = None
    author_url: str | None = None
    page_url: str | None = None
    download_url: str | None = None
    file_format: str | None = None
    file_size: int | None = None
    dim: Dim | None = None
    block_count: int | None = None
    game_version: str | None = None
    license: str | None = None
    stats: Stats = Field(default_factory=Stats)
    created_at: str | None = None
    updated_at: str | None = None
    extra: dict[str, Any] = Field(default_factory=dict)

    def with_uid(self) -> "Item":
        self.uid = f"{self.source}:{self.id}"
        return self


class Page(BaseModel):
    items: list[Item] = Field(default_factory=list)
    total: int | None = None
    page: int = 1
    limit: int = 24
    has_more: bool = False
    source: str | None = None


class Category(BaseModel):
    id: str
    source: str
    name: str
    slug: str | None = None
    parent_id: str | None = None
    description: str | None = None
    count: int | None = None
    cover_url: str | None = None


class WikiArticle(BaseModel):
    id: str
    title: str
    url: str
    category: str | None = None
    summary: str | None = None
    content: str | None = None
    tags: list[str] = Field(default_factory=list)
    updated_at: str | None = None
    extra: dict[str, Any] = Field(default_factory=dict)


class WikiPage(BaseModel):
    items: list[WikiArticle] = Field(default_factory=list)
    total: int | None = None
    page: int = 1
    limit: int = 24
    has_more: bool = False


class SourceInfo(BaseModel):
    id: str
    name: str
    base_url: str
    capabilities: list[str]
    note: str | None = None
