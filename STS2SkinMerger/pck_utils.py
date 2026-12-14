"""Godot 4.5 PCK (GDPC v2/v3) 读写、纹理提取与子集打包工具。"""

from __future__ import annotations

import hashlib
import json
import os
import re
import struct
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

_RES_REF_RE = re.compile(r'res://([^"\s\]]+)')
_PNG_SIG = b"\x89PNG\r\n\x1a\n"


def read_pck_index(pck_path: str) -> Dict[str, Tuple[int, int]]:
    """读取 .pck 目录表，返回 {虚拟路径: (绝对偏移, 字节长度)}。"""
    entries: Dict[str, Tuple[int, int]] = {}
    with open(pck_path, "rb") as f:
        if f.read(4) != b"GDPC":
            raise ValueError(f"非法 PCK 头: {pck_path}")
        ver, _maj, _min, _pat, flags = struct.unpack("<5I", f.read(20))
        file_base = struct.unpack("<q", f.read(8))[0]
        if ver >= 3:
            dir_offset = struct.unpack("<q", f.read(8))[0]
            f.seek(dir_offset)
        else:
            f.seek(16 * 4, 1)
        count = struct.unpack("<I", f.read(4))[0]
        for _ in range(count):
            plen = struct.unpack("<I", f.read(4))[0]
            p = f.read(plen).rstrip(b"\x00").decode("utf-8", errors="replace")
            ofs, sz = struct.unpack("<qq", f.read(16))
            f.seek(20, 1)
            real_ofs = (file_base + ofs) if (flags & 2) else ofs
            entries[p] = (real_ofs, sz)
    return entries


def read_pck_bytes(pck_path: str, offset: int, size: int) -> bytes:
    with open(pck_path, "rb") as f:
        f.seek(offset)
        return f.read(size)


def resolve_import_refs(
    pck_path: str, idx: Dict[str, Tuple[int, int]], import_path: str
) -> List[str]:
    """提取 .import 文件内引用的所有存在于同一 .pck 中的资源路径（.ctex/.spatlas/.spskel/.md5）。"""
    entry = idx.get(import_path)
    if not entry:
        return []
    text = read_pck_bytes(pck_path, *entry).decode("utf-8", errors="replace")
    refs: List[str] = []
    for m in _RES_REF_RE.finditer(text):
        rel = m.group(1)
        if rel in idx and rel not in refs:
            refs.append(rel)
    return refs


def extract_image_from_bytes(data: bytes) -> Optional[Tuple[bytes, str]]:
    """从 .ctex 或原始图像文件提取 WebP / PNG / JPEG 字节。"""
    if not data:
        return None
    if data.startswith(_PNG_SIG):
        return data, "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        riff_sz = struct.unpack("<I", data[4:8])[0]
        return data[: 8 + riff_sz], "image/webp"
    if data[:3] == b"\xff\xd8\xff":
        return data, "image/jpeg"

    pos = 0
    while True:
        ri = data.find(b"RIFF", pos)
        if ri == -1:
            break
        if ri + 12 <= len(data) and data[ri + 8 : ri + 12] == b"WEBP":
            riff_sz = struct.unpack("<I", data[ri + 4 : ri + 8])[0]
            return data[ri : min(len(data), ri + 8 + riff_sz)], "image/webp"
        pos = ri + 4

    pi = data.find(_PNG_SIG)
    if pi != -1:
        return data[pi:], "image/png"
    return None


def write_pck_v3(output_pck_path: str, file_map: Dict[str, bytes]) -> None:
    """将 {虚拟路径: 字节} 写入 Godot 4.5.1 PCK v3 格式文件。"""
    file_base = 112
    sorted_paths = sorted(file_map.keys())
    entries_meta: List[Tuple[bytes, int, int, bytes]] = []

    os.makedirs(os.path.dirname(output_pck_path), exist_ok=True)
    with open(output_pck_path, "wb") as f:
        f.write(b"\x00" * file_base)
        cur = file_base
        for vpath in sorted_paths:
            payload = file_map[vpath]
            pad = (16 - (cur % 16)) % 16
            if pad:
                f.write(b"\x00" * pad)
                cur += pad
            rel_ofs = cur - file_base
            f.write(payload)
            cur += len(payload)

            md5 = hashlib.md5(payload).digest()
            pb = vpath.encode("utf-8") + b"\x00"
            ppad = (4 - (len(pb) % 4)) % 4
            entries_meta.append((pb + (b"\x00" * ppad), rel_ofs, len(payload), md5))

        pad = (16 - (cur % 16)) % 16
        if pad:
            f.write(b"\x00" * pad)
            cur += pad

        dir_offset = cur
        f.write(struct.pack("<I", len(entries_meta)))
        for padded_path, rel_ofs, sz, md5 in entries_meta:
            f.write(struct.pack("<I", len(padded_path)))
            f.write(padded_path)
            f.write(struct.pack("<qq", rel_ofs, sz))
            f.write(md5)
            f.write(struct.pack("<I", 0))

        f.seek(0)
        f.write(b"GDPC")
        f.write(struct.pack("<5I", 3, 4, 5, 1, 2))
        f.write(struct.pack("<qq", file_base, dir_offset))


def pack_pck_subset(
    source_pck: str,
    include_imports: Iterable[str],
    output_dir: str,
    mod_id: str,
    mod_name: str,
    description: str,
) -> dict:
    """从源 .pck 中提取指定 .import 及其依赖的 .ctex/.spatlas/.spskel 打包为独立纯资源 Mod。"""
    os.makedirs(output_dir, exist_ok=True)
    idx = read_pck_index(source_pck)
    file_map: Dict[str, bytes] = {}
    selected_imports = 0

    for imp in sorted(set(include_imports)):
        if imp not in idx:
            continue
        file_map[imp] = read_pck_bytes(source_pck, *idx[imp])
        selected_imports += 1
        for ref in resolve_import_refs(source_pck, idx, imp):
            if ref not in file_map:
                file_map[ref] = read_pck_bytes(source_pck, *idx[ref])

    out_pck = os.path.join(output_dir, f"{mod_id}.pck")
    out_json = os.path.join(output_dir, f"{mod_id}.json")
    write_pck_v3(out_pck, file_map)

    manifest = {
        "id": mod_id,
        "name": mod_name,
        "author": "STS2SkinMerger",
        "description": description,
        "version": "1.0.0",
        "has_pck": True,
        "has_dll": False,
        "dependencies": [],
        "affects_gameplay": False,
    }
    Path(out_json).write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return {
        "output_dir": output_dir,
        "pck_path": out_pck,
        "manifest_path": out_json,
        "import_count": selected_imports,
        "total_entries": len(file_map),
        "pck_size_mb": round(os.path.getsize(out_pck) / (1024 * 1024), 2),
    }
