"""冒烟测试。跑之前先把服务起起来，或者直接跑 pytest（内部用 TestClient）。"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from redapi.server import app

client = TestClient(app)


def test_health():
    r = client.get("/v1/health")
    assert r.status_code == 200
    j = r.json()
    assert j["ok"] is True
    assert "mcschematic" in j["ids"]


def test_sources():
    r = client.get("/v1/sources")
    assert r.status_code == 200
    ids = {s["id"] for s in r.json()}
    assert {"mcschematic", "mcimg", "library"} <= ids


def _library_items(limit: int = 3) -> list:
    r = client.get("/v1/items", params={"source": "library", "limit": limit})
    if r.status_code != 200:
        pytest.skip(f"投影库索引取不到（{r.status_code}），远端仓库或镜像未就绪")
    return r.json()["items"]


def test_library_list():
    items = _library_items()
    if not items:
        pytest.skip("library 索引为空")
    assert items[0]["uid"].startswith("library:")


def test_library_detail_and_download():
    items = _library_items(1)
    if not items:
        pytest.skip("library 索引为空")
    uid = items[0]["uid"]
    d = client.get(f"/v1/items/{uid}")
    assert d.status_code == 200
    assert d.json()["source"] == "library"
    f = client.get(f"/v1/items/{uid}/download")
    assert f.status_code == 200
    assert len(f.content) > 0


def test_unknown_source():
    r = client.get("/v1/items", params={"source": "nope"})
    assert r.status_code == 404


def test_unknown_item():
    r = client.get("/v1/items/nosuchsource:123")
    assert r.status_code == 404


@pytest.mark.network
def test_mcschematic_live():
    r = client.get("/v1/items", params={"source": "mcschematic", "limit": 2})
    if r.status_code != 200:
        pytest.skip("上游不可用")
    j = r.json()
    assert j["total"] and j["total"] > 100
    assert j["items"][0]["download_url"]


@pytest.mark.network
def test_mcimg_live():
    r = client.get("/v1/items", params={"source": "mcimg", "limit": 2})
    if r.status_code != 200:
        pytest.skip("上游不可用")
    assert r.json()["total"] and r.json()["total"] > 100
