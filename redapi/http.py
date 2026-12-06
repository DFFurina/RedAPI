"""共享 httpx 客户端：UA、限速、退避重试、缓存。"""
from __future__ import annotations

import asyncio
import hashlib
import time
from typing import Any

import httpx

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

DEFAULT_HEADERS = {
    "User-Agent": UA,
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Accept": "application/json, text/plain, */*",
}

_client: httpx.AsyncClient | None = None

# 每个 host 的最小请求间隔（秒），别把人站打挂
_HOST_GAP: dict[str, float] = {}
_last_hit: dict[str, float] = {}
_gap_lock: asyncio.Lock | None = None


def set_gap(host: str, gap: float) -> None:
    _HOST_GAP[host] = gap


async def _throttle(url: str) -> None:
    global _gap_lock
    if _gap_lock is None:
        _gap_lock = asyncio.Lock()
    host = httpx.URL(url).host or ""
    gap = _HOST_GAP.get(host, 0.2)
    async with _gap_lock:
        now = time.monotonic()
        wait = _last_hit.get(host, 0.0) + gap - now
        if wait > 0:
            await asyncio.sleep(wait)
        _last_hit[host] = time.monotonic()


def get_client() -> httpx.AsyncClient:
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(
            headers=DEFAULT_HEADERS,
            timeout=httpx.Timeout(30.0, connect=15.0),
            follow_redirects=True,
            limits=httpx.Limits(max_connections=32, max_keepalive_connections=16),
        )
    return _client


async def close_client() -> None:
    global _client
    if _client is not None and not _client.is_closed:
        await _client.aclose()
    _client = None


async def fetch(
    url: str,
    *,
    method: str = "GET",
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    json_body: Any = None,
    data: Any = None,
    retries: int = 3,
    backoff: float = 0.8,
    follow: bool = True,
) -> httpx.Response:
    """带限速与退避的请求。429/5xx 会重试。follow=False 用于看原始 302。"""
    c = get_client()
    last: Exception | None = None
    for i in range(retries + 1):
        await _throttle(url)
        try:
            r = await c.request(
                method, url, params=params, headers=headers, json=json_body, data=data,
                follow_redirects=follow,
            )
            if r.status_code in (429, 500, 502, 503, 504) and i < retries:
                await asyncio.sleep(backoff * (2**i))
                continue
            return r
        except (httpx.TransportError, httpx.TimeoutException) as e:
            last = e
            if i < retries:
                await asyncio.sleep(backoff * (2**i))
                continue
            raise
    if last:
        raise last
    raise RuntimeError("fetch failed")


async def fetch_json(
    url: str, *, params: dict[str, Any] | None = None, headers: dict[str, str] | None = None,
    method: str = "GET", json_body: Any = None, data: Any = None,
) -> Any:
    r = await fetch(url, method=method, params=params, headers=headers, json_body=json_body, data=data)
    r.raise_for_status()
    return r.json()


def abs_url(base: str, path: str | None) -> str | None:
    """相对路径补全。"""
    if not path:
        return None
    if path.startswith("http://") or path.startswith("https://"):
        return path
    return base.rstrip("/") + "/" + path.lstrip("/")


def cache_key(*parts: Any) -> str:
    raw = "|".join(str(p) for p in parts)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()
