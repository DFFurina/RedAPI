"""GitHub 资源访问。

国内直连 raw.githubusercontent.com 时灵时不灵，所以按顺序试镜像，谁先通用谁。
失败的镜像进冷却期，期间跳过，冷却结束后自动复活。
"""
from __future__ import annotations

import os
import time
from typing import Iterable

import httpx

from .http import get_client

DEFAULT_REPO = "DFFurina/RedAPI-Library"
DEFAULT_REF = "main"

# 顺序就是优先级。raw 最快，jsDelivr 有 CDN 但单文件限 20MB，后两个是反代。
# 实测可用性见 docs/MIRRORS.md。
_MIRRORS: list[tuple[str, str]] = [
    ("raw", "https://raw.githubusercontent.com/{repo}/{ref}/{path}"),
    ("jsdelivr", "https://cdn.jsdelivr.net/gh/{repo}@{ref}/{path}"),
    ("gh-proxy", "https://gh-proxy.com/https://raw.githubusercontent.com/{repo}/{ref}/{path}"),
    ("ghfast", "https://ghfast.top/https://raw.githubusercontent.com/{repo}/{ref}/{path}"),
]

COOLDOWN = 300.0  # 失败后冷却 5 分钟
_state: dict[str, float] = {}


def _mirrors() -> list[tuple[str, str]]:
    env = os.environ.get("REDAPI_GH_MIRRORS", "").strip()
    if not env:
        return _MIRRORS
    out: list[tuple[str, str]] = []
    for i, item in enumerate(p for p in env.split(",") if p.strip()):
        name, _, tpl = item.partition("=")
        if tpl:
            out.append((name.strip(), tpl.strip()))
    return out or _MIRRORS


def _alive(name: str) -> bool:
    until = _state.get(name, 0.0)
    return time.monotonic() >= until


def _mark(name: str, ok: bool) -> None:
    if ok:
        _state.pop(name, None)
    else:
        _state[name] = time.monotonic() + COOLDOWN


def urls(repo: str, ref: str, path: str) -> list[str]:
    """按优先级给出全部候选地址，热冷却中的排到最后。"""
    alive: list[str] = []
    cold: list[str] = []
    for name, tpl in _mirrors():
        u = tpl.format(repo=repo, ref=ref, path=path.lstrip("/"))
        (alive if _alive(name) else cold).append(u)
    return alive + cold


def mirror_names() -> list[str]:
    return [n for n, _ in _mirrors()]


async def fetch(
    repo: str,
    ref: str,
    path: str,
    *,
    max_bytes: int = 64 << 20,
    timeout: float = 45.0,
) -> tuple[bytes, str]:
    """按镜像顺序取一个文件，返回 (内容, 用的镜像名)。"""
    c = get_client()
    last: Exception | None = None
    for name, tpl in _mirrors():
        if not _alive(name):
            continue
        url = tpl.format(repo=repo, ref=ref, path=path.lstrip("/"))
        try:
            r = await c.get(url, timeout=timeout)
            if r.status_code != 200:
                _mark(name, False)
                last = RuntimeError(f"{name}: HTTP {r.status_code}")
                continue
            if len(r.content) > max_bytes:
                _mark(name, False)
                last = RuntimeError(f"{name}: 超过 {max_bytes} 字节上限")
                continue
            _mark(name, True)
            return r.content, name
        except (httpx.TransportError, httpx.TimeoutException) as e:
            _mark(name, False)
            last = e
            continue
    raise RuntimeError(f"所有 GitHub 镜像都失败: {last}")


async def head_ok(url: str, timeout: float = 15.0) -> bool:
    try:
        r = await get_client().head(url, timeout=timeout)
        return r.status_code == 200
    except Exception:
        return False


def probe_names(entries: Iterable[tuple[str, str]]) -> dict[str, bool]:
    """给 /health 用的静态快照，不主动发请求。"""
    return {n: _alive(n) for n, _ in entries}
