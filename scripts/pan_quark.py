# -*- coding: utf-8 -*-
"""夸克免登录下载 —— 分块并发 Range，支持断点续传。

单连接被限速到 ~30KB/s，靠并发把带宽拼回来。
用法: python scripts/pan_quark.py [--workers 32] [--out PATH]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import httpx

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
QUARK = "https://pan.quark.cn/s/be99cf0f78b6"
PARSERS = ["https://lz.qaiu.top/json/parser", "https://lz0.qaiu.top/json/parser",
           "https://lz1.qaiu.top/json/parser"]
DEF_OUT = r"D:\RedAPI\_probe\raw\pan\projection_full.exe"
BLOCK = 2 << 20

_lock = threading.Lock()
_done = 0


def get_link() -> tuple[str, int]:
    with httpx.Client(headers={"User-Agent": UA}, timeout=40) as c:
        for p in PARSERS:
            try:
                j = c.get(p, params={"url": QUARK}).json()
                d = j.get("data") or {}
                if d.get("directLink"):
                    return d["directLink"], int((d.get("fileInfo") or {}).get("size") or 0)
            except Exception as e:
                print(f"[parser] {p} {type(e).__name__}", flush=True)
    raise SystemExit("no link")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=32)
    ap.add_argument("--out", default=DEF_OUT)
    ap.add_argument("--no-resume", action="store_true")
    a = ap.parse_args()

    out = a.out
    os.makedirs(os.path.dirname(out), exist_ok=True)
    state_path = out + ".state.json"
    link, size = get_link()
    if not size:
        raise SystemExit("unknown size")
    print(f"[link] size={size} ({size/1048576:.1f} MB)", flush=True)

    blocks = [(i, i * BLOCK, min((i + 1) * BLOCK, size) - 1)
              for i in range((size + BLOCK - 1) // BLOCK)]
    done: set[int] = set()
    if os.path.exists(state_path) and not a.no_resume:
        try:
            done = set(json.load(open(state_path)).get("done") or [])
            print(f"[resume] {len(done)}/{len(blocks)} blocks", flush=True)
        except Exception:
            done = set()

    if not os.path.exists(out):
        with open(out, "wb") as f:
            f.truncate(size)

    todo = [b for b in blocks if b[0] not in done]
    total = len(todo)
    t0 = time.time()
    global _done
    _done = 0
    failed: list[int] = []

    def grab(b: tuple[int, int, int]) -> int:
        global _done
        idx, st, en = b
        for attempt in range(4):
            try:
                with httpx.Client(headers={"User-Agent": UA, "Referer": "https://pan.quark.cn/"},
                                  timeout=httpx.Timeout(180.0, connect=30.0)) as c:
                    r = c.get(link, headers={"Range": f"bytes={st}-{en}"})
                    if r.status_code not in (200, 206) or len(r.content) != en - st + 1:
                        raise IOError(f"status={r.status_code} len={len(r.content)}")
                with open(out, "r+b") as f:
                    f.seek(st)
                    f.write(r.content)
                with _lock:
                    _done += 1
                    if _done % 8 == 0 or _done == total:
                        got = (len(done) + _done) * BLOCK
                        el = time.time() - t0
                        sp = _done * BLOCK / el / 1048576 if el else 0
                        print(f"  {got/1048576:.1f}/{size/1048576:.1f} MB  "
                              f"{sp:.2f} MB/s  [{_done}/{total}]", flush=True)
                return idx
            except Exception as e:
                if attempt == 3:
                    print(f"  [fail] block {idx}: {type(e).__name__} {e}", flush=True)
                    return -1
                time.sleep(1.5 * (attempt + 1))

    with ThreadPoolExecutor(a.workers) as ex:
        futs = [ex.submit(grab, b) for b in todo]
        for fu in as_completed(futs):
            idx = fu.result()
            if idx >= 0:
                done.add(idx)
            else:
                failed.append(idx)
            if len(done) % 16 == 0:
                json.dump({"done": sorted(done), "size": size}, open(state_path, "w"))

    json.dump({"done": sorted(done), "size": size}, open(state_path, "w"))
    if failed:
        print(f"[warn] {len(failed)} blocks failed, rerun to resume", flush=True)
    else:
        print(f"[done] {os.path.getsize(out)} bytes -> {out}", flush=True)
        os.remove(state_path)


if __name__ == "__main__":
    main()
