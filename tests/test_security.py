"""出站白名单、路径校验、限流、文件名编码。"""
from __future__ import annotations

import pytest

from redapi import gh, security
from redapi.security import Blocked, RateLimiter, check_outbound, safe_path


def test_check_outbound_rejects_unknown_host():
    with pytest.raises(Blocked):
        check_outbound("https://example.com/a.litematic")


def test_check_outbound_rejects_file_scheme():
    with pytest.raises(Blocked):
        check_outbound("file:///etc/passwd")


def test_check_outbound_allows_known_host():
    # 只校验规则，不发请求
    assert check_outbound("https://raw.githubusercontent.com/x/y/main/z") == \
        "raw.githubusercontent.com"


def test_check_outbound_rejects_localhost_alias():
    with pytest.raises(Blocked):
        check_outbound("http://127.0.0.1:8080/x")


def test_allowed_hosts_env_extension(monkeypatch):
    monkeypatch.setenv("REDAPI_ALLOWED_HOSTS", "my.mirror.test")
    assert "my.mirror.test" in security.allowed_hosts()


def test_safe_path_blocks_traversal(tmp_path):
    (tmp_path / "ok.litematic").write_bytes(b"x")
    assert safe_path(tmp_path, "ok.litematic").name == "ok.litematic"
    for bad in ("../etc/passwd", "..\\..\\boot.ini", "/etc/passwd", "a/../../b",
                "C:/Windows/win.ini", "a\x00b"):
        with pytest.raises(Blocked):
            safe_path(tmp_path, bad)


def test_rate_limiter():
    rl = RateLimiter(per_min=3, burst=3)
    assert all(rl.allow("a") for _ in range(3))
    assert not rl.allow("a")
    assert rl.allow("b")  # 别人不受影响


def test_gh_urls_order_and_placeholders():
    urls = gh.urls("o/r", "main", "a/b.litematic")
    assert len(urls) == len(gh.mirror_names())
    assert urls[0] == "https://raw.githubusercontent.com/o/r/main/a/b.litematic"
    assert any("cdn.jsdelivr.net" in u for u in urls)
    assert all("{" not in u for u in urls)


def test_gh_mirror_override(monkeypatch):
    monkeypatch.setenv("REDAPI_GH_MIRRORS",
                       "only=https://x.test/{repo}/{ref}/{path}")
    assert gh.mirror_names() == ["only"]
    assert gh.urls("a/b", "m", "p") == ["https://x.test/a/b/m/p"]
