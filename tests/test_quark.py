"""夸克直链解析的纯逻辑部分。要网络的用例单列。"""
from __future__ import annotations

import pytest

from redapi import quark


def test_pwd_id_from_share():
    assert quark.pwd_id("https://pan.quark.cn/s/05746cdf208c") == "05746cdf208c"
    assert quark.pwd_id("https://pan.quark.cn/s/be99cf0f78b6?extra=1") == "be99cf0f78b6"


def test_pwd_id_rejects_others():
    for bad in ("https://pan.baidu.com/s/abc", "https://example.com", "", "pan.quark.cn"):
        with pytest.raises(quark.QuarkError):
            quark.pwd_id(bad)


def test_looks_like_share():
    assert quark.looks_like_share("https://pan.quark.cn/s/05746cdf208c")
    assert not quark.looks_like_share("https://pan.quark.cn/list")
    assert not quark.looks_like_share("https://redenmc.com/x")


def test_unavailable_without_cookie(monkeypatch):
    monkeypatch.delenv("REDAPI_QUARK_COOKIE", raising=False)
    assert quark.available() is False


def test_available_with_cookie(monkeypatch):
    monkeypatch.setenv("REDAPI_QUARK_COOKIE", "__pus=abc; __kps=def")
    assert quark.available() is True


def test_find_file_prefers_extension():
    """ext 优先挑后缀，挑不到退回第一个文件。"""
    import asyncio

    class FakeClient:
        def __init__(self, tree):
            self.tree = tree

        async def get(self, url, params=None):
            class R:
                status_code = 200

                def __init__(self, data):
                    self._d = data

                def json(self):
                    return self._d

            return R({"code": 0, "status": 200,
                      "data": {"list": self.tree.get((params or {}).get("pdir_fid"), [])}})

    tree = {
        "0": [{"fid": "d1", "dir": True, "file_name": "folder"}],
        "d1": [
            {"fid": "f1", "dir": False, "file_name": "材料列表.txt"},
            {"fid": "f2", "dir": False, "file_name": "某投影.litematic"},
        ],
    }
    got = asyncio.run(quark.find_file(FakeClient(tree), "pwd", "st", ext=".litematic"))
    assert got["fid"] == "f2"

    got2 = asyncio.run(quark.find_file(FakeClient(tree), "pwd", "st", ext=".rar"))
    assert got2["fid"] == "f1"  # 没有 rar，退回第一个
