# -*- coding: utf-8 -*-
"""扫 library 目录生成 index.json。会顺手解析 litematic / schem 的 NBT 头拿尺寸和方块数。

用法: python scripts/build_index.py [--root library] [--out library/index.json]
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import struct
import sys
import time
from pathlib import Path
from typing import Any

SUFFIX = {".litematic", ".schem", ".schematic", ".nbt"}

# 合集自带的 13 个分组 -> 稳定的英文键
DIR_SLUG = {
    "d地形建筑": "terrain",
    "d雕像": "statue",
    "f房屋,建筑大类": "building",
    "g构建包": "bundle",
    "h红石机械,功能性建筑等": "redstone",
    "j节日": "festival",
    "s树木,绿植": "plant",
    "s水相关建筑": "water",
    "t天空建筑": "sky",
    "w往期视频": "video",
    "w武器武装,机甲,军事类 等": "military",
    "z装饰,街区美化": "decor",
    "z载具类": "vehicle",
}

# 这些键体积大又没有元数据，解析时整段跳过
HEAVY = {
    "Regions", "BlockStates", "BlockStatePalette", "Palette", "BlockData",
    "Entities", "TileEntities", "PendingBlockTicks", "PendingFluidTicks",
    "ScheduledBlockTicks", "ScheduledFluidTicks", "Data",
}
CATEGORY_HINT = {
    "红石": "redstone", "redstone": "redstone",
    "建筑": "building", "building": "building",
    "机器": "machine", "machine": "machine",
    "世界": "world-eater", "世吞": "world-eater",
    "像素": "pixel-art", "pixel": "pixel-art",
    "农场": "farm", "farm": "farm",
    "门": "door", "door": "door",
    "音乐": "music", "music": "music",
}


# ---------- 极简 NBT 读取 ----------
class NBT:
    __slots__ = ("buf", "p")

    def __init__(self, buf: bytes) -> None:
        self.buf = buf
        self.p = 0

    def u1(self) -> int:
        v = self.buf[self.p]
        self.p += 1
        return v

    def i1(self) -> int:
        v = struct.unpack_from(">b", self.buf, self.p)[0]
        self.p += 1
        return v

    def i2(self) -> int:
        v = struct.unpack_from(">h", self.buf, self.p)[0]
        self.p += 2
        return v

    def i4(self) -> int:
        v = struct.unpack_from(">i", self.buf, self.p)[0]
        self.p += 4
        return v

    def i8(self) -> int:
        v = struct.unpack_from(">q", self.buf, self.p)[0]
        self.p += 8
        return v

    def f4(self) -> float:
        v = struct.unpack_from(">f", self.buf, self.p)[0]
        self.p += 4
        return v

    def f8(self) -> float:
        v = struct.unpack_from(">d", self.buf, self.p)[0]
        self.p += 8
        return v

    def s(self) -> str:
        n = struct.unpack_from(">H", self.buf, self.p)[0]
        self.p += 2
        v = self.buf[self.p:self.p + n].decode("utf-8", "replace")
        self.p += n
        return v

    def skip(self, n: int) -> None:
        self.p += n

    # 只移动指针，不构造对象；大头（BlockStates / Palette）全靠它绕过
    def skip_payload(self, t: int) -> None:
        if t in (1, 2, 3, 4, 5, 6):
            self.p += {1: 1, 2: 2, 3: 4, 4: 8, 5: 4, 6: 8}[t]
        elif t == 7:
            self.skip(self.i4())
        elif t == 8:
            self.skip(struct.unpack_from(">H", self.buf, self.p)[0] + 2)
        elif t == 9:
            et = self.u1()
            n = self.i4()
            for _ in range(max(0, n)):
                self.skip_payload(et)
        elif t == 10:
            while True:
                ct = self.u1()
                if ct == 0:
                    return
                self.skip(struct.unpack_from(">H", self.buf, self.p)[0] + 2)
                self.skip_payload(ct)
        elif t == 11:
            self.skip(max(0, self.i4()) * 4)
        elif t == 12:
            self.skip(max(0, self.i4()) * 8)
        else:
            raise ValueError(f"bad tag {t}")

    def payload(self, t: int) -> Any:
        if t == 1:
            return self.i1()
        if t == 2:
            return self.i2()
        if t == 3:
            return self.i4()
        if t == 4:
            return self.i8()
        if t == 5:
            return self.f4()
        if t == 6:
            return self.f8()
        if t == 7:
            self.skip(max(0, self.i4()))
            return None
        if t == 8:
            return self.s()
        if t == 9:
            et = self.u1()
            n = self.i4()
            if et == 8:
                return [self.s() for _ in range(max(0, n))]
            for _ in range(max(0, n)):
                self.skip_payload(et)
            return None
        if t == 10:
            out: dict[str, Any] = {}
            while True:
                ct = self.u1()
                if ct == 0:
                    break
                name = self.s()
                if name in HEAVY:
                    self.skip_payload(ct)
                    continue
                out[name] = self.payload(ct)
            return out
        if t == 11:
            self.skip(max(0, self.i4()) * 4)
            return None
        if t == 12:
            self.skip(max(0, self.i4()) * 8)
            return None
        raise ValueError(f"bad tag {t}")


def nbt_root(path: Path) -> dict[str, Any] | None:
    """读文件根 compound，失败返回 None。"""
    try:
        raw = path.read_bytes()
        if raw[:2] == b"\x1f\x8b":
            raw = gzip.decompress(raw)
        r = NBT(raw)
        t = r.u1()
        if t != 10:
            return None
        r.s()
        v = r.payload(10)
        return v if isinstance(v, dict) else None
    except Exception:
        return None


def meta_of(path: Path) -> dict[str, Any]:
    """从 NBT 里抠出尺寸 / 方块数 / 作者 / 名称。"""
    root = nbt_root(path)
    out: dict[str, Any] = {}
    if not root:
        return out
    md = root.get("Metadata") or {}
    es = md.get("EnclosingSize") or {}
    if es:
        out["dim"] = {"x": abs(int(es.get("x", 0) or 0)),
                      "y": abs(int(es.get("y", 0) or 0)),
                      "z": abs(int(es.get("z", 0) or 0))}
    if md.get("TotalBlocks") is not None:
        out["block_count"] = int(md["TotalBlocks"])
    if md.get("Name"):
        out["title"] = str(md["Name"]).strip()
    if md.get("Author"):
        out["author"] = str(md["Author"]).strip()
    if md.get("Description"):
        out["description"] = str(md["Description"]).strip()[:600]
    # .schem / .schematic 走扁平字段
    for kx, ky, kz in (("Width", "Height", "Length"), ("width", "height", "length")):
        if root.get(kx) is not None:
            out.setdefault("dim", {
                "x": abs(int(root[kx])), "y": abs(int(root[ky])), "z": abs(int(root[kz]))})
            break
    if root.get("Palette") is not None and not out.get("block_count"):
        try:
            out["block_count"] = int(root.get("BlockCount") or root.get("BlockDataCount") or 0) or None
        except Exception:
            pass
    if root.get("DataVersion") is not None:
        out["data_version"] = root["DataVersion"]
    return out


def sha1_of(p: Path) -> str:
    h = hashlib.sha1()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def guess_cat(rel: str) -> str:
    """合集自带的顶层目录就是分类，原样保留。"""
    parts = rel.split("/")
    if len(parts) > 1:
        return parts[0]
    return "未分类"


def cat_slug(name: str) -> str:
    """中文目录名转一个稳定的英文键，给 Rust 侧当枚举用。"""
    if name in DIR_SLUG:
        return DIR_SLUG[name]
    for k, v in DIR_SLUG.items():
        if k.strip() == name.strip():
            return v
    return "misc"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="library")
    ap.add_argument("--out", default=None)
    ap.add_argument("--no-hash", action="store_true")
    a = ap.parse_args()
    root = Path(a.root)
    out = Path(a.out) if a.out else root / "index.json"
    if not root.exists():
        raise SystemExit(f"no such dir: {root}")

    files = [p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in SUFFIX]
    files.sort(key=lambda p: str(p).lower())
    print(f"scan {len(files)} files under {root}", flush=True)

    items: list[dict[str, Any]] = []
    seen: dict[str, int] = {}
    t0 = time.time()
    for i, p in enumerate(files, 1):
        rel = p.relative_to(root).as_posix()
        try:
            st = p.stat()
        except OSError:
            continue
        rec: dict[str, Any] = {
            "path": rel,
            "title": p.stem,
            "size": st.st_size,
            "mtime": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(st.st_mtime)),
            "category": guess_cat(rel),
            "tags": [],
        }
        rec["category_slug"] = cat_slug(rec["category"])
        # NBT 里的 Name 常被上传者塞广告，只留作 meta_title，标题一律用文件名
        meta = meta_of(p)
        if meta.get("title"):
            meta["meta_title"] = meta.pop("title")
        if meta.get("author") in ("AUTHER", "Author", "author", "作者"):
            meta.pop("author", None)
        rec.update({k: v for k, v in meta.items() if v not in (None, "", {})})
        if not a.no_hash:
            rec["sha1"] = sha1_of(p)
        # id 去重：同名不同目录加序号
        base = Path(rel).stem
        n = seen.get(base, 0) + 1
        seen[base] = n
        rec["id"] = base if n == 1 else f"{base}~{n}"
        items.append(rec)
        if i % 500 == 0 or i == len(files):
            print(f"  {i}/{len(files)}  {time.time()-t0:.0f}s", flush=True)

    payload = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "source": "https://www.bilibili.com/video/BV1AkkwBDEwf/",
        "note": "投影文件完整版，免登录从夸克网盘下载并解包",
        "total": len(items),
        "total_bytes": sum(x.get("size") or 0 for x in items),
        "items": items,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[done] {len(items)} items, {payload['total_bytes']/1048576:.1f} MB -> {out}", flush=True)


if __name__ == "__main__":
    main()
