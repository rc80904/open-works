"""扫描 Boss 合集 (BossSkin) 与先古之民 (Ancients) 的所有候选皮肤与当前现用皮肤。"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Dict, List, Optional

from pck_utils import read_pck_bytes, read_pck_index, resolve_import_refs

DEFAULT_GAME_DIR = os.getenv("STS2_GAME_DIR", r"C:\Program Files (x86)\Steam\steamapps\common\Slay the Spire 2")
DEFAULT_WORKSHOP_DIR = os.getenv("STS2_WORKSHOP_DIR", r"C:\Program Files (x86)\Steam\steamapps\workshop\content\2868840")

BOSS_DEFS = [
    ("ceremonial_beast", "仪式兽"),
    ("kin_follower", "同族信徒"),
    ("kin_priest", "同族神官"),
    ("lagavulin_matriarch", "乐加维林族母"),
    ("soul_fysh", "噬魂鱼"),
    ("vantom", "墨影幻灵"),
    ("waterfall_giant", "瀑布巨兽"),
]

ANCIENT_DEFS = [
    ("neow", "涅奥 (Neow)"),
    ("darv", "达尔夫 (Darv)"),
    ("nonupeipe", "诺努佩佩 (Nonupeipe)"),
    ("orobas", "欧罗巴斯 (Orobas)"),
    ("pael", "佩尔 (Pael)"),
    ("tanx", "坦克斯 (Tanx)"),
    ("tezcatara", "特兹卡塔拉 (Tezcatara)"),
    ("vakuu", "瓦库 (Vakuu)"),
]


def _find_bossskin_pcks(mods_dir: str, workshop_dir: str) -> List[str]:
    found = []
    candidates = [
        os.path.join(mods_dir, "test", "BossSkin", "BossSkin.pck"),
        os.path.join(workshop_dir, "3795439955", "BossSkin.pck"),
    ]
    for c in candidates:
        if os.path.isfile(c):
            found.append(c)
    return found


def _pick_main_ctex_for_boss(pck_path: str, idx: dict, boss_id: str) -> Optional[str]:
    """选出 BossSkin 中代表该 Boss 的主贴图 .ctex。"""
    preferred = f"animations/monsters/{boss_id}/{boss_id}.png.import"
    candidates = [preferred] + sorted(
        k
        for k in idx
        if k.startswith(f"animations/monsters/{boss_id}/") and k.endswith(".png.import")
    )
    for imp in candidates:
        if imp in idx:
            refs = resolve_import_refs(pck_path, idx, imp)
            ctex = next((r for r in refs if r.endswith(".ctex")), None)
            if ctex:
                return ctex
    return None


def _find_existing_boss_preview(
    boss_id: str, boss_zh: str, mods_dir: str
) -> Optional[dict]:
    """查找玩家当前白猫整合包或 HalfHealthSkinMerged 中该 Boss 已有的皮肤预览。"""
    bm_dir = os.path.join(mods_dir, "白猫杀戮尖塔2怪物娘化整合包(授权完整版)")
    if os.path.isdir(bm_dir):
        for folder in os.listdir(bm_dir):
            if boss_zh in folder:
                sub = os.path.join(bm_dir, folder)
                for root, _, files in os.walk(sub):
                    for fn in files:
                        if fn == "预览图.png":
                            return {
                                "source_label": f"白猫整合包: {os.path.basename(root)}",
                                "kind": "file",
                                "path": os.path.join(root, fn),
                            }
                    for fn in files:
                        if fn.lower().endswith(".pck"):
                            pck = os.path.join(root, fn)
                            idx = read_pck_index(pck)
                            ctex = _pick_main_ctex_for_boss(pck, idx, boss_id)
                            if ctex:
                                return {
                                    "source_label": f"白猫整合包: {os.path.basename(root)}",
                                    "kind": "pck_ctex",
                                    "pck_path": pck,
                                    "ctex": ctex,
                                }

    hh_pck = os.path.join(mods_dir, "HalfHealthSkinMerged", "HalfHealthSkinMerged.pck")
    if os.path.isfile(hh_pck):
        idx = read_pck_index(hh_pck)
        ctex = _pick_main_ctex_for_boss(hh_pck, idx, boss_id)
        if ctex:
            return {
                "source_label": "HalfHealthSkinMerged (当前已用半血爆衣)",
                "kind": "pck_ctex",
                "pck_path": hh_pck,
                "ctex": ctex,
            }

    # 检查外层对应小包（例如 vantom 可能在 mods\test\... 但这里一般都在白猫或 HalfHealth）
    return None


def scan_bosses(mods_dir: str, workshop_dir: str) -> dict:
    pcks = _find_bossskin_pcks(mods_dir, workshop_dir)
    if not pcks:
        return {"source_pck": None, "duplicate_pcks": [], "items": []}

    primary_pck = pcks[0]
    idx = read_pck_index(primary_pck)
    items: List[dict] = []

    for boss_id, boss_zh in BOSS_DEFS:
        imports = sorted(
            k
            for k in idx
            if not k.startswith(".godot/")
            and k.endswith(".import")
            and (
                k.startswith(f"animations/monsters/{boss_id}/")
                or k.startswith(f"images/ui/run_history/{boss_id}_")
            )
        )
        # 如果是同族，顺带记录 the_kin_boss 图标提示
        if boss_id in ("kin_follower", "kin_priest"):
            for k in sorted(idx):
                if k.startswith("images/ui/run_history/the_kin_boss") and k.endswith(".import"):
                    imports.append(k)

        main_ctex = _pick_main_ctex_for_boss(primary_pck, idx, boss_id)
        all_png_ctex = []
        for imp in imports:
            if imp.endswith(".png.import") and "outline" not in imp:
                refs = resolve_import_refs(primary_pck, idx, imp)
                ct = next((r for r in refs if r.endswith(".ctex")), None)
                if ct:
                    all_png_ctex.append({"label": os.path.basename(imp)[:-7], "ctex": ct})

        existing = _find_existing_boss_preview(boss_id, boss_zh, mods_dir)
        items.append(
            {
                "boss_id": boss_id,
                "name_zh": boss_zh,
                "import_paths": imports,
                "file_count": len(imports),
                "preview_ctex": main_ctex,
                "all_textures": all_png_ctex,
                "existing_skin": existing,
                # 若当前白猫/半血爆衣里没有它，默认推荐勾选（例如同族信徒/同族神官/族母/噬魂鱼/瀑布巨兽）
                "default_selected": existing is None,
            }
        )

    return {
        "source_pck": primary_pck,
        "duplicate_pcks": pcks,
        "items": items,
    }


def _scan_ancient_sources(mods_dir: str, workshop_dir: str) -> dict:
    sources: List[dict] = []
    dll_template: Optional[str] = None

    known_ws = [
        ("3788855255", "先古全娘化（暂未完成）"),
        ("3747627739", "先古之民汉化美化 (AzusaX)"),
    ]
    for ws_id, label in known_ws:
        base = os.path.join(workshop_dir, ws_id)
        img_dir = os.path.join(base, "images")
        if os.path.isdir(img_dir):
            sources.append({"id": f"ws_{ws_id}", "name": label, "dir": base, "img_dir": img_dir})
            if not dll_template:
                for fn in os.listdir(base):
                    if fn.lower().endswith(".dll"):
                        dll_template = os.path.join(base, fn)
                        break

    # 检查本地涅奥动态版
    neow_dir = os.path.join(mods_dir, "涅奥皮肤动态版nsfw")
    neow_pck = os.path.join(neow_dir, "neowSkin.pck")
    neow_ctex: Optional[str] = None
    if os.path.isfile(neow_pck):
        idx = read_pck_index(neow_pck)
        refs = resolve_import_refs(
            neow_pck, idx, "animations/backgrounds/neow_room/neow.png.import"
        )
        neow_ctex = next((r for r in refs if r.endswith(".ctex")), None)

    ancients: List[dict] = []
    for anc_id, anc_zh in ANCIENT_DEFS:
        options: List[dict] = []

        if anc_id == "neow" and neow_ctex:
            options.append(
                {
                    "option_id": "keep_dynamic_neow",
                    "label": "保留本地动态涅奥 (neowSkin)",
                    "kind": "pck_ctex",
                    "pck_path": neow_pck,
                    "ctex": neow_ctex,
                    "file_path": None,
                    "skip_copy": True,
                }
            )

        for src in sources:
            img_dir = src["img_dir"]
            for fn in sorted(os.listdir(img_dir)):
                low = fn.lower()
                if not low.endswith((".png", ".webp", ".jpg")):
                    continue
                stem = os.path.splitext(low)[0]
                if stem == anc_id or stem.startswith(anc_id + "-"):
                    variant = fn[len(anc_id) :].lstrip("-").rsplit(".", 1)[0]
                    lbl = src["name"] + (f" [{variant}]" if variant else "")
                    options.append(
                        {
                            "option_id": f"{src['id']}::{fn}",
                            "label": lbl,
                            "kind": "file",
                            "file_path": os.path.join(img_dir, fn),
                            "skip_copy": False,
                        }
                    )

        # 默认选择：涅奥优先动态版，其余优先选第一个可用立绘
        default_opt = options[0]["option_id"] if options else "none"
        ancients.append(
            {
                "ancient_id": anc_id,
                "name_zh": anc_zh,
                "options": options,
                "default_option_id": default_opt,
            }
        )

    return {
        "dll_template": dll_template,
        "source_dirs": [s["dir"] for s in sources],
        "neow_dynamic_dir": neow_dir if os.path.isdir(neow_dir) else None,
        "items": ancients,
    }


def scan_all(
    game_dir: Optional[str] = None, workshop_dir: Optional[str] = None
) -> dict:
    game_dir = game_dir or os.environ.get("STS2_GAME_DIR", DEFAULT_GAME_DIR)
    workshop_dir = workshop_dir or os.environ.get("STS2_WORKSHOP_DIR", DEFAULT_WORKSHOP_DIR)
    mods_dir = os.path.join(game_dir, "mods")
    return {
        "game_dir": game_dir,
        "mods_dir": mods_dir,
        "workshop_dir": workshop_dir,
        "bosses": scan_bosses(mods_dir, workshop_dir),
        "ancients": _scan_ancient_sources(mods_dir, workshop_dir),
    }
