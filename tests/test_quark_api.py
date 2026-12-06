"""夸克专用接口的路由层。不碰网络。"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from redapi.server import app

client = TestClient(app)


def test_status_shape():
    r = client.get("/v1/quark/status")
    assert r.status_code == 200
    j = r.json()
    assert set(j) >= {"enabled", "save_dir", "cache_entries", "link_ttl"}
    assert isinstance(j["enabled"], bool)


@pytest.mark.parametrize("path", ["/v1/quark/list", "/v1/quark/parse",
                                  "/v1/quark/redirect", "/v1/quark/fetch"])
def test_rejects_non_quark_url(path):
    r = client.get(path, params={"url": "https://example.com/s/abc"})
    assert r.status_code == 400
    assert "pan.quark.cn" in r.json()["detail"]


def test_rejects_missing_url():
    assert client.get("/v1/quark/parse").status_code == 422


def test_fid_needs_cookie(monkeypatch):
    """没账号还指定 fid，直接告诉他要账号，别去撞公共解析。"""
    monkeypatch.delenv("REDAPI_QUARK_COOKIE", raising=False)
    from redapi import quark

    quark._cache.clear()
    import asyncio

    with pytest.raises(quark.QuarkError) as e:
        asyncio.run(quark.resolve("https://pan.quark.cn/s/05746cdf208c",
                                  fid="deadbeef"))
    assert "cookie" in str(e.value)


def test_direct_route_removed():
    """/direct 已经拆成 /v1/quark/*，老的别留着。"""
    r = client.get("/v1/items/library:x/direct")
    assert r.status_code == 404


def test_openapi_has_quark():
    spec = client.get("/openapi.json").json()
    paths = {p for p in spec["paths"] if "quark" in p}
    assert paths == {"/v1/quark/status", "/v1/quark/list", "/v1/quark/parse",
                     "/v1/quark/redirect", "/v1/quark/fetch", "/v1/quark/clean"}
