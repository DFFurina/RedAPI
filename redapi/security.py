"""安全相关的小工具：出站地址白名单、限流、路径校验、体积上限。

默认配置按"跑在本机给启动器用"来：只听 127.0.0.1，出站只允许已知的上游域名。
要对外暴露就设 REDAPI_TOKEN，并且自己套一层反代。
"""
from __future__ import annotations

import ipaddress
import os
import re
import socket
import time
from collections import defaultdict, deque
from pathlib import Path
from urllib.parse import urlparse

import httpx

from . import gh
from .http import UA

# 上游站点 + 镜像，出站只认这些
_ALLOWED_HOSTS = {
    "www.mcschematic.top",
    "mcschematic.top",
    "mcimg.com",
    "www.mcimg.com",
    "www.redstonearchive.top",
    "redstonearchive.top",
    "redenmc.com",
    "static.redenmc.com",
    "openstmc.com",
    "www.openstmc.com",
    "cdn.openstmc.com",
    "www.konata.cn",
    "konata.cn",
    "r.jina.ai",
    "pan.quark.cn",
    "drive-pc.quark.cn",
    "drive.quark.cn",
    "lz.qaiu.top",
    "lz0.qaiu.top",
    "lz1.qaiu.top",
    "raw.githubusercontent.com",
    "cdn.jsdelivr.net",
    "gh-proxy.com",
    "ghfast.top",
}

MAX_DOWNLOAD = int(os.environ.get("REDAPI_MAX_DOWNLOAD", 128 << 20))
MAX_PREVIEW = int(os.environ.get("REDAPI_MAX_PREVIEW", 16 << 20))
MAX_JSON = int(os.environ.get("REDAPI_MAX_JSON", 32 << 20))
TOKEN = os.environ.get("REDAPI_TOKEN", "").strip()

# 整个域下的子域都放行。夸克的直链在 dl-c-*.drive.quark.cn 这种地方，
# 一个个列不现实，这几个域本身可控。
_ALLOWED_SUFFIXES = (
    ".drive.quark.cn",
    ".quark.cn",
    ".openstmc.com",
)

RATE_PER_MIN = int(os.environ.get("REDAPI_RATE_PER_MIN", 240))
RATE_BURST = int(os.environ.get("REDAPI_RATE_BURST", 60))

_PRIVATE_NETS = [
    ipaddress.ip_network(n)
    for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8",
              "169.254.0.0/16", "100.64.0.0/10", "::1/128", "fc00::/7", "fe80::/10")
]


class Blocked(Exception):
    """出站地址不合规。"""


def allowed_hosts() -> set[str]:
    extra = os.environ.get("REDAPI_ALLOWED_HOSTS", "")
    return _ALLOWED_HOSTS | {h.strip().lower() for h in extra.split(",") if h.strip()}


def _host_ok(host: str) -> bool:
    if host in allowed_hosts():
        return True
    return any(host.endswith(s) for s in _ALLOWED_SUFFIXES)


def check_outbound(url: str, *, allow_scheme: tuple[str, ...] = ("http", "https")) -> str:
    """校验一个要代取的地址。返回 host，不合规直接抛 Blocked。"""
    p = urlparse(url)
    if p.scheme not in allow_scheme:
        raise Blocked(f"scheme 不允许: {p.scheme}")
    host = (p.hostname or "").lower()
    if not host:
        raise Blocked("没有 host")
    if not _host_ok(host):
        raise Blocked(f"host 不在白名单: {host}")
    # 白名单里的域名也可能被 DNS 指到内网，再挡一层
    for ip in _resolve(host):
        if any(ip in net for net in _PRIVATE_NETS):
            raise Blocked(f"{host} 解析到内网地址 {ip}")
    return host


def _resolve(host: str) -> list[ipaddress.IPv4Address | ipaddress.IPv6Address]:
    try:
        infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        return []
    out = []
    for info in infos:
        try:
            out.append(ipaddress.ip_address(info[4][0]))
        except ValueError:
            continue
    return out


def safe_path(root: Path, rel: str) -> Path:
    """把用户给的相对路径钉死在 root 里，挡住 ../、绝对路径和盘符。"""
    rel = (rel or "").replace("\\", "/")
    if "\x00" in rel:
        raise Blocked("路径含 NUL")
    if rel.startswith("/") or re.match(r"^[A-Za-z]:", rel):
        raise Blocked("不接受绝对路径")
    p = (Path(root) / rel).resolve()
    r = Path(root).resolve()
    if p != r and r not in p.parents:
        raise Blocked("路径越界")
    return p


class RateLimiter:
    """滑动窗口，按 key（一般是客户端 IP）计数。够用就行，不做分布式。"""

    def __init__(self, per_min: int = RATE_PER_MIN, burst: int = RATE_BURST) -> None:
        self.per_min = per_min
        self.burst = burst
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        q = self._hits[key]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= min(self.per_min, self.burst):
            return False
        q.append(now)
        return True

    def reset(self) -> None:
        self._hits.clear()


limiter = RateLimiter()


async def bounded_get(url: str, *, limit: int, timeout: float = 60.0,
                      max_hops: int = 1) -> httpx.Response:
    """代取一个上游文件。重定向自己跟，每一跳都重新过白名单。"""
    return await _bounded_get(url, limit=limit, timeout=timeout, max_hops=max_hops)


async def _bounded_get(url: str, *, limit: int, timeout: float,
                       max_hops: int) -> httpx.Response:
    check_outbound(url)
    # 上游 CDN（OpenST 那套）对非浏览器 UA 直接 429，这里统一用浏览器 UA + 同源 Referer
    u = httpx.URL(url)
    headers = {
        "User-Agent": UA,
        "Accept": "*/*",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Referer": f"{u.scheme}://{u.host}/",
    }
    async with httpx.AsyncClient(
        follow_redirects=False,
        timeout=httpx.Timeout(timeout, connect=15.0),
        headers=headers,
    ) as c:
        async with c.stream("GET", url) as r:
            if r.status_code in (301, 302, 303, 307, 308):
                loc = r.headers.get("location") or ""
                if not loc or max_hops <= 0:
                    return httpx.Response(r.status_code)
                nxt = str(httpx.URL(url).join(loc))
                await r.aclose()
                return await _bounded_get(nxt, limit=limit, timeout=timeout,
                                          max_hops=max_hops - 1)
            if r.status_code not in (200, 206):
                return httpx.Response(r.status_code, content=await r.aread())
            # 先看声明长度，超了立刻断，别真去下几百兆才发现
            cl = r.headers.get("content-length")
            if cl and cl.isdigit() and int(cl) > limit:
                raise Blocked(f"文件 {int(cl)} 字节，超过 {limit} 字节上限")
            buf = bytearray()
            async for chunk in r.aiter_bytes(1 << 16):
                buf.extend(chunk)
                if len(buf) > limit:
                    raise Blocked(f"响应超过 {limit} 字节上限")
            return httpx.Response(200, content=bytes(buf),
                                  headers={"content-type": r.headers.get("content-type", "")})


def github_candidates(path: str, repo: str | None = None, ref: str | None = None) -> list[str]:
    return gh.urls(repo or gh.DEFAULT_REPO, ref or gh.DEFAULT_REF, path)
