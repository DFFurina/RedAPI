"""RedAPI —— 红石/投影社区大一统接口。"""
from .models import Category, Dim, Item, Page, SourceInfo, Stats, WikiArticle, WikiPage

__version__ = "1.0.0"
__all__ = [
    "Category", "Dim", "Item", "Page", "SourceInfo", "Stats",
    "WikiArticle", "WikiPage", "__version__",
]
