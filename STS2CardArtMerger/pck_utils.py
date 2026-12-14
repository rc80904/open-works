"""Godot 4.5 PCK (GDPC v2/v3) 解析、纹理提取与精选卡图合并打包工具。"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import struct
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

_IMPORT_PATH_RE = re.compile(r'path="res://([^"]+)"')
_IMPORT_UID_RE = re.compile(r'uid="(uid://[^"]+)"')
_PNG_SIG = b"\x89PNG\r\n\x1a\n"
_DEFAULT_GAME_DIR = os.getenv("STS2_GAME_DIR", r"C:\Program Files (x86)\Steam\steamapps\common\Slay the Spire 2")


def get_ctex_dimensions(ctex_bytes: bytes) -> Optional[Tuple[int, int]]:
    """从 Godot GST2 .ctex 头部读取纹理宽高 (width, height)。"""
    if len(ctex_bytes) >= 16 and ctex_bytes[:4] == b"GST2":
        w, h = struct.unpack("<II", ctex_bytes[8:16])
        if w > 0 and h > 0:
            return w, h
    return None


def load_vanilla_atlas_uids(main_pck_path: str) -> Dict[str, str]:
    """从游戏主包读取全部 images/atlases/card_atlas.sprites/*.tres 的路径与 uid 映射。"""
    atlas_uids: Dict[str, str] = {}
    if not main_pck_path or not os.path.isfile(main_pck_path):
        return atlas_uids
    idx = read_pck_index(main_pck_path)
    with open(main_pck_path, "rb") as f:
        for vpath, (ofs, sz) in idx.items():
            if not vpath.startswith("images/atlases/card_atlas.sprites/") or not vpath.endswith(".tres"):
                continue
            f.seek(ofs)
            txt = f.read(sz).decode("utf-8", errors="replace")
            m = _IMPORT_UID_RE.search(txt)
            atlas_uids[vpath] = m.group(1) if m else ""
    return atlas_uids


def build_atlas_tres_bytes(
    portrait_res_path: str,
    width: int,
    height: int,
    uid: Optional[str] = None,
) -> bytes:
    """生成覆盖小卡面图集的 AtlasTexture .tres 资源文本。"""
    uid_attr = f' uid="{uid}"' if uid else ""
    lines = [
        f'[gd_resource type="AtlasTexture" load_steps=2 format=3{uid_attr}]',
        "",
        f'[ext_resource type="Texture2D" path="res://{portrait_res_path}" id="1"]',
        "",
        "[resource]",
        'atlas = ExtResource("1")',
        f"region = Rect2(0, 0, {width}, {height})",
        "",
    ]
    return ("\n".join(lines)).encode("utf-8")


def _build_private_cards_index_bytes(file_map: Dict[str, bytes]) -> bytes:
    """生成 private_cards_index.txt，记录包内每张卡图的 <pool>/<snake>|res://images/packed/card_portraits/... 映射。"""
    prefix = "images/packed/card_portraits/"
    lines: List[str] = []
    for vpath in sorted(file_map.keys()):
        if not vpath.startswith(prefix) or not vpath.endswith(".import"):
            continue
        res_path = vpath[:-7]  # e.g. images/packed/card_portraits/ironclad/defend_ironclad.png
        rel_img = res_path[len(prefix) :]
        key = os.path.splitext(rel_img)[0]
        lines.append(f"{key}|res://{res_path}")
    return ("\n".join(lines) + "\n").encode("utf-8")


def _get_native_patch_dll() -> Optional[str]:
    dll = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "native_patch",
        "bin",
        "Release",
        "net9.0",
        "PrivateCARDS.dll",
    )
    return dll if os.path.isfile(dll) else None


def read_pck_index(pck_path: str) -> Dict[str, Tuple[int, int]]:
    """读取 .pck 目录表，返回 {虚拟路径: (文件绝对偏移, 字节长度)}。"""
    entries: Dict[str, Tuple[int, int]] = {}
    with open(pck_path, "rb") as f:
        if f.read(4) != b"GDPC":
            raise ValueError(f"非法的 PCK 文件头: {pck_path}")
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
            raw_path = f.read(plen)
            path = raw_path.rstrip(b"\x00").decode("utf-8", errors="replace")
            ofs, sz = struct.unpack("<qq", f.read(16))
            f.seek(20, 1)  # 16 bytes md5 + 4 bytes entry flags
            real_ofs = (file_base + ofs) if (flags & 2) else ofs
            entries[path] = (real_ofs, sz)
    return entries


def read_pck_bytes(pck_path: str, offset: int, size: int) -> bytes:
    """从 .pck 指定偏移读取指定长度字节。"""
    with open(pck_path, "rb") as f:
        f.seek(offset)
        return f.read(size)


def resolve_import_to_ctex(
    pck_path: str,
    idx: Dict[str, Tuple[int, int]],
    import_path: str,
) -> Optional[str]:
    """解析 .import 文件，返回其在同一 .pck 中对应的 .ctex 路径。"""
    item = idx.get(import_path)
    if item is None:
        return None
    text = read_pck_bytes(pck_path, *item).decode("utf-8", errors="replace")
    m = _IMPORT_PATH_RE.search(text)
    if not m:
        return None
    target = m.group(1)
    return target if target in idx else None


def extract_image_from_ctex(data: bytes) -> Optional[Tuple[bytes, str]]:
    """从 Godot .ctex (GST2) 或原始图片字节中提取 WebP / PNG / JPEG 数据。"""
    if not data:
        return None

    # 原始 PNG
    if data.startswith(_PNG_SIG):
        return data, "image/png"
    # 原始 WebP
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        riff_sz = struct.unpack("<I", data[4:8])[0]
        return data[: 8 + riff_sz], "image/webp"
    # 原始 JPEG
    if data[:3] == b"\xff\xd8\xff":
        return data, "image/jpeg"

    # Godot GST2 .ctex：通常在头部 56 字节之后直接内嵌 RIFF/WEBP 或 PNG
    search_pos = 0
    while True:
        riff_idx = data.find(b"RIFF", search_pos)
        if riff_idx == -1:
            break
        if riff_idx + 12 <= len(data) and data[riff_idx + 8 : riff_idx + 12] == b"WEBP":
            riff_sz = struct.unpack("<I", data[riff_idx + 4 : riff_idx + 8])[0]
            end_pos = min(len(data), riff_idx + 8 + riff_sz)
            return data[riff_idx:end_pos], "image/webp"
        search_pos = riff_idx + 4

    png_idx = data.find(_PNG_SIG)
    if png_idx != -1:
        return data[png_idx:], "image/png"

    return None


def _build_import_text(
    ctex_res_path: str,
    orig_import_text: Optional[str],
    forced_uid: Optional[str] = None,
) -> bytes:
    """构造重写后的 .import 文本，优先写入 forced_uid，否则回退读取 orig_import_text 的 UID。"""
    uid = forced_uid
    if not uid and orig_import_text:
        m = _IMPORT_UID_RE.search(orig_import_text)
        if m:
            uid = m.group(1)

    lines = [
        "[remap]",
        "",
        'importer="texture"',
        'type="CompressedTexture2D"',
    ]
    if uid:
        lines.append(f'uid="{uid}"')
    lines.extend(
        [
            f'path="res://{ctex_res_path}"',
            "",
            "[deps]",
            "",
            f'source_file="res://{ctex_res_path}"',
            "",
            "metadata={",
            '"vram_texture": false',
            "}",
            "",
        ]
    )
    return ("\n".join(lines)).encode("utf-8")


def write_pck_v3(output_pck_path: str, file_map: Dict[str, bytes]) -> None:
    """将 {虚拟路径: 文件字节} 打包为 Godot 4.5.1 格式 v3 (PACK_REL_FILEBASE) 的 .pck 文件。"""
    file_base = 112
    sorted_paths = sorted(file_map.keys())
    entries_meta: List[Tuple[bytes, int, int, bytes]] = []

    os.makedirs(os.path.dirname(output_pck_path), exist_ok=True)
    with open(output_pck_path, "wb") as f:
        # 占位 112 字节头部，最后回填 dir_offset
        f.write(b"\x00" * file_base)

        cur_offset = file_base
        for vpath in sorted_paths:
            payload = file_map[vpath]
            # 16 字节对齐
            pad = (16 - (cur_offset % 16)) % 16
            if pad:
                f.write(b"\x00" * pad)
                cur_offset += pad

            rel_ofs = cur_offset - file_base
            f.write(payload)
            cur_offset += len(payload)

            md5 = hashlib.md5(payload).digest()
            path_bytes = vpath.encode("utf-8") + b"\x00"
            # Godot 路径长度按 4 字节对齐
            path_pad = (4 - (len(path_bytes) % 4)) % 4
            padded_path = path_bytes + (b"\x00" * path_pad)
            entries_meta.append((padded_path, rel_ofs, len(payload), md5))

        # 目录表也按 16 字节对齐
        pad = (16 - (cur_offset % 16)) % 16
        if pad:
            f.write(b"\x00" * pad)
            cur_offset += pad

        dir_offset = cur_offset
        f.write(struct.pack("<I", len(entries_meta)))
        for padded_path, rel_ofs, sz, md5 in entries_meta:
            f.write(struct.pack("<I", len(padded_path)))
            f.write(padded_path)
            f.write(struct.pack("<qq", rel_ofs, sz))
            f.write(md5)
            f.write(struct.pack("<I", 0))  # entry flags = 0

        # 回写 Godot 4.5.1 PCK v3 头部
        f.seek(0)
        f.write(b"GDPC")
        f.write(struct.pack("<5I", 3, 4, 5, 1, 2))  # format=3, godot=4.5.1, flags=2 (rel filebase)
        f.write(struct.pack("<qq", file_base, dir_offset))


def build_merged_pck(
    selections: List[dict],
    output_dir: str,
    mod_id: str = "MergedCardArt",
    mod_name: str = "精选卡图合集",
    mod_author: str = "STS2CardArtMerger",
    mod_version: str = "1.0.0",
    main_pck_path: Optional[str] = None,
) -> dict:
    """根据用户精选卡图列表合并生成单个纯资源 .pck + manifest .json Mod。"""
    os.makedirs(output_dir, exist_ok=True)
    if not main_pck_path:
        main_pck_path = os.path.join(
            os.environ.get("STS2_GAME_DIR", _DEFAULT_GAME_DIR), "SlayTheSpire2.pck"
        )
    atlas_uids = load_vanilla_atlas_uids(main_pck_path)

    pck_indices: Dict[str, Dict[str, Tuple[int, int]]] = {}
    file_map: Dict[str, bytes] = {}
    packed_cards = 0
    packed_atlas = 0
    skipped: List[str] = []

    for item in selections:
        source_pck = item.get("source_pck") or ""
        source_ctex = item.get("source_ctex_path") or ""
        source_import = item.get("source_import_path") or ""
        target_import = item.get("target_import_path") or ""
        card_id = item.get("card_id") or target_import

        if not source_pck or not source_ctex or not target_import:
            skipped.append(f"{card_id}: 缺少源或目标路径")
            continue
        if not os.path.exists(source_pck):
            skipped.append(f"{card_id}: 找不到源文件 {source_pck}")
            continue

        if source_pck not in pck_indices:
            pck_indices[source_pck] = read_pck_index(source_pck)
        idx = pck_indices[source_pck]

        ctex_entry = idx.get(source_ctex)
        if ctex_entry is None:
            skipped.append(f"{card_id}: 找不到纹理 {source_ctex}")
            continue

        ctex_bytes = read_pck_bytes(source_pck, *ctex_entry)
        orig_import_text: Optional[str] = None
        if target_import in idx and source_import == target_import:
            orig_import_text = read_pck_bytes(source_pck, *idx[target_import]).decode(
                "utf-8", errors="replace"
            )
        elif source_import and source_import in idx:
            orig_import_text = read_pck_bytes(source_pck, *idx[source_import]).decode(
                "utf-8", errors="replace"
            )

        target_uid = item.get("target_uid")

        # 构造唯一的 .godot/imported/<name>-<hash>.ctex 路径
        base_img_name = os.path.basename(target_import)
        if base_img_name.endswith(".import"):
            base_img_name = base_img_name[:-7]
        digest = hashlib.md5(
            (target_import + "|" + source_ctex).encode("utf-8")
        ).hexdigest()
        dest_ctex_path = f".godot/imported/{base_img_name}-{digest}.ctex"

        file_map[dest_ctex_path] = ctex_bytes
        file_map[target_import] = _build_import_text(
            dest_ctex_path, orig_import_text, forced_uid=target_uid
        )
        packed_cards += 1

    file_map["private_cards_index.txt"] = _build_private_cards_index_bytes(file_map)

    out_pck = os.path.join(output_dir, f"{mod_id}.pck")
    out_json = os.path.join(output_dir, f"{mod_id}.json")
    write_pck_v3(out_pck, file_map)

    dll_src = _get_native_patch_dll()
    has_dll = False
    if dll_src:
        shutil.copy2(dll_src, os.path.join(output_dir, f"{mod_id}.dll"))
        has_dll = True

    manifest = {
        "id": mod_id,
        "name": mod_name,
        "author": mod_author,
        "description": f"由 STS2CardArtMerger 合并导出的精选卡图合集（共 {packed_cards} 张卡牌）。",
        "version": mod_version,
        "has_pck": True,
        "has_dll": has_dll,
        "dependencies": [],
        "affects_gameplay": False,
    }
    Path(out_json).write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    pck_size_mb = round(os.path.getsize(out_pck) / (1024 * 1024), 2)
    return {
        "output_dir": output_dir,
        "pck_path": out_pck,
        "manifest_path": out_json,
        "packed_cards": packed_cards,
        "packed_atlas": packed_atlas,
        "total_entries": len(file_map),
        "pck_size_mb": pck_size_mb,
        "skipped": skipped,
    }


def _collect_vanilla_uids(pck_path: str, pool_filter: Optional[str] = None) -> Dict[str, str]:
    """从主包或扩展包中收集非 beta 卡图 .import 的 {路径: uid} 映射。"""
    uids: Dict[str, str] = {}
    idx = read_pck_index(pck_path)
    with open(pck_path, "rb") as f:
        for path, (ofs, sz) in idx.items():
            if (
                not path.startswith("images/packed/card_portraits/")
                or not path.endswith(".import")
                or "/beta/" in path.lower()
            ):
                continue
            if pool_filter:
                parts = path.split("/")
                pool = parts[3].lower() if len(parts) > 4 else "other"
                if pool != pool_filter:
                    continue
            f.seek(ofs)
            txt = f.read(sz).decode("utf-8", errors="replace")
            m = _IMPORT_UID_RE.search(txt)
            if m:
                uids[path] = m.group(1)
    return uids


def sync_pck_uids_with_vanilla(
    pck_path: str,
    game_dir: str,
    workshop_dir: Optional[str] = None,
    install_pck_path: Optional[str] = None,
) -> dict:
    """将已合并 .pck 中每张卡图的 .import UID 与当前原版（含 Watcher）逐一对齐，并保留所有纹理字节。"""
    if not os.path.isfile(pck_path):
        raise FileNotFoundError(f"找不到目标 PCK 文件: {pck_path}")

    main_pck = os.path.join(game_dir, "SlayTheSpire2.pck")
    if not os.path.isfile(main_pck):
        raise FileNotFoundError(f"找不到游戏主资源包: {main_pck}")

    vanilla_uids = _collect_vanilla_uids(main_pck)

    # 若存在 Watcher.pck，也补充 watcher 职业的 UID 映射
    mods_dir = os.path.join(game_dir, "mods")
    for root_dir in (mods_dir, workshop_dir):
        if not root_dir or not os.path.isdir(root_dir):
            continue
        found = False
        for dirpath, _, filenames in os.walk(root_dir):
            if "Watcher.pck" in filenames:
                wpck = os.path.join(dirpath, "Watcher.pck")
                for k, v in _collect_vanilla_uids(wpck, pool_filter="watcher").items():
                    vanilla_uids.setdefault(k, v)
                found = True
                break
        if found:
            break

    src_idx = read_pck_index(pck_path)
    file_map: Dict[str, bytes] = {}
    with open(pck_path, "rb") as f:
        for vpath, (ofs, sz) in src_idx.items():
            f.seek(ofs)
            file_map[vpath] = f.read(sz)

    total_imports = 0
    already_ok = 0
    fixed_missing_uid = 0
    updated_uid = 0
    added_atlas_tres = 0
    missing_in_vanilla: List[str] = []

    atlas_uids = load_vanilla_atlas_uids(main_pck)

    for vpath in sorted(list(file_map.keys())):
        if not vpath.endswith(".import"):
            continue
        total_imports += 1
        target_uid = vanilla_uids.get(vpath)
        if not target_uid:
            missing_in_vanilla.append(vpath)
            continue

        cur_text = file_map[vpath].decode("utf-8", errors="replace")
        cur_m = _IMPORT_UID_RE.search(cur_text)
        cur_uid = cur_m.group(1) if cur_m else None

        path_m = _IMPORT_PATH_RE.search(cur_text)
        if not path_m:
            missing_in_vanilla.append(f"{vpath} (缺少 path=res://)")
            continue
        ctex_rel = path_m.group(1)

        if cur_uid == target_uid:
            already_ok += 1
        else:
            file_map[vpath] = _build_import_text(ctex_rel, cur_text, forced_uid=target_uid)
            if cur_uid is None:
                fixed_missing_uid += 1
            else:
                updated_uid += 1

    # 移除不再使用的冗余 card_atlas.sprites/*.tres（改由 PrivateCARDS.dll 拦截 AtlasManager.GetSprite）
    removed_tres = 0
    for k in [k for k in list(file_map.keys()) if k.startswith("images/atlases/card_atlas.sprites/")]:
        del file_map[k]
        removed_tres += 1

    idx_bytes = _build_private_cards_index_bytes(file_map)
    idx_updated = file_map.get("private_cards_index.txt") != idx_bytes
    if idx_updated:
        file_map["private_cards_index.txt"] = idx_bytes

    changed = (fixed_missing_uid + updated_uid + removed_tres) > 0 or idx_updated
    if changed:
        parent_dir = os.path.dirname(os.path.abspath(pck_path))
        fd, tmp_path = tempfile.mkstemp(prefix=".tmp_sync_", suffix=".pck", dir=parent_dir)
        os.close(fd)
        try:
            write_pck_v3(tmp_path, file_map)
            os.replace(tmp_path, pck_path)
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)

    # 同步 DLL 与 manifest 的 has_dll 标记
    dll_src = _get_native_patch_dll()
    pck_stem = Path(pck_path).stem
    pck_dir = Path(pck_path).parent
    if dll_src:
        shutil.copy2(dll_src, str(pck_dir / f"{pck_stem}.dll"))
        m_path = pck_dir / f"{pck_stem}.json"
        if m_path.is_file():
            m_data = json.loads(m_path.read_text(encoding="utf-8"))
            if not m_data.get("has_dll"):
                m_data["has_dll"] = True
                m_path.write_text(json.dumps(m_data, ensure_ascii=False, indent=2), encoding="utf-8")

    installed_synced = False
    if install_pck_path:
        abs_src = os.path.abspath(pck_path)
        abs_dst = os.path.abspath(install_pck_path)
        if abs_src != abs_dst:
            dst_dir = os.path.dirname(abs_dst)
            os.makedirs(dst_dir, exist_ok=True)
            shutil.copy2(abs_src, abs_dst)
            if dll_src:
                dst_stem = Path(abs_dst).stem
                shutil.copy2(dll_src, os.path.join(dst_dir, f"{dst_stem}.dll"))
                dst_json = os.path.join(dst_dir, f"{dst_stem}.json")
                if os.path.isfile(dst_json):
                    d_data = json.loads(Path(dst_json).read_text(encoding="utf-8"))
                    if not d_data.get("has_dll"):
                        d_data["has_dll"] = True
                        Path(dst_json).write_text(json.dumps(d_data, ensure_ascii=False, indent=2), encoding="utf-8")
            installed_synced = True

    return {
        "pck_path": pck_path,
        "install_pck_path": install_pck_path,
        "installed_synced": installed_synced,
        "total_imports": total_imports,
        "already_ok": already_ok,
        "fixed_missing_uid": fixed_missing_uid,
        "updated_uid": updated_uid,
        "index_updated": idx_updated,
        "changed": changed,
        "missing_in_vanilla": missing_in_vanilla,
        "pck_size_mb": round(os.path.getsize(pck_path) / (1024 * 1024), 2),
    }
