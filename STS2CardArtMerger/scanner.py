"""扫描 STS2 原版卡图、本地与创意工坊卡图 Mod，以及 SkinChanger 当前选择。"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from pck_utils import read_pck_bytes, read_pck_index, resolve_import_to_ctex

DEFAULT_GAME_DIR = os.getenv("STS2_GAME_DIR", r"C:\Program Files (x86)\Steam\steamapps\common\Slay the Spire 2")
DEFAULT_WORKSHOP_DIR = os.getenv("STS2_WORKSHOP_DIR", r"C:\Program Files (x86)\Steam\steamapps\workshop\content\2868840")
DEFAULT_SKIN_CHANGER_JSON = os.path.expandvars(
    r"%APPDATA%\SlayTheSpire2\Gurio.SkinChanger\skin_changer.json"
)

POOL_LABELS: Dict[str, str] = {
    "ironclad": "铁甲战士",
    "silent": "静默猎手",
    "defect": "故障机器人",
    "regent": "储君",
    "necrobinder": "亡灵契约师",
    "watcher": "观者",
    "colorless": "无色",
    "curse": "诅咒",
    "status": "状态",
    "event": "事件",
    "token": "衍生牌",
    "quest": "任务",
    "fool": "愚者",
    "other": "其他",
}

POOL_ORDER = [
    "ironclad",
    "silent",
    "defect",
    "regent",
    "necrobinder",
    "watcher",
    "colorless",
    "curse",
    "status",
    "event",
    "token",
    "quest",
    "fool",
    "other",
]

_IMG_EXT_RE = re.compile(r"\.(png|webp|jpe?g)$", re.IGNORECASE)
_UID_RE = re.compile(r'uid="(uid://[^"]+)"')


def normalize_card_key(filename: str) -> str:
    """将各种卡图文件名规范化为统一的匹配键（小写无下划线）。"""
    name = os.path.basename(filename)
    if name.lower().endswith(".import"):
        name = name[:-7]
    name = _IMG_EXT_RE.sub("", name)
    if name.lower().endswith("_card_art"):
        name = name[:-9]
    if "." in name:
        name = name.rsplit(".", 1)[-1]
    return re.sub(r"[_\-\s]+", "", name).lower()


def _extract_uid_from_import(pck_path: str, idx: dict, imp_path: str) -> Optional[str]:
    entry = idx.get(imp_path)
    if not entry:
        return None
    text = read_pck_bytes(pck_path, *entry).decode("utf-8", errors="replace")
    m = _UID_RE.search(text)
    return m.group(1) if m else None


def _load_zhs_titles(pck_path: str, idx: dict, loc_path: str) -> Dict[str, str]:
    entry = idx.get(loc_path)
    if not entry:
        return {}
    try:
        data = json.loads(read_pck_bytes(pck_path, *entry).decode("utf-8"))
    except Exception:
        return {}
    titles: Dict[str, str] = {}
    for k, v in data.items():
        if isinstance(k, str) and k.endswith(".title") and isinstance(v, str):
            raw_id = k[:-6]
            norm = re.sub(r"[_\-\s]+", "", raw_id).lower()
            titles[norm] = v
    return titles


def _find_watcher_pck(mods_dir: str, workshop_dir: str) -> Optional[str]:
    for root_dir in (mods_dir, workshop_dir):
        if not root_dir or not os.path.isdir(root_dir):
            continue
        for dirpath, _, filenames in os.walk(root_dir):
            if "Watcher.pck" in filenames:
                return os.path.join(dirpath, "Watcher.pck")
    return None


def _find_manifest_for_pck(pck_path: str) -> dict:
    pck_dir = Path(pck_path).parent
    pck_stem = Path(pck_path).stem
    # 先匹配同名 json，再回退到目录内任意带 id/name 的 manifest
    candidates = [pck_dir / f"{pck_stem}.json", pck_dir / "mod_manifest.json"]
    candidates.extend(sorted(pck_dir.glob("*.json")))
    seen = set()
    for c in candidates:
        if not c.is_file() or str(c) in seen:
            continue
        seen.add(str(c))
        try:
            data = json.loads(c.read_text(encoding="utf-8"))
            if isinstance(data, dict) and ("id" in data or "pck_name" in data or "name" in data):
                return data
        except Exception:
            continue
    return {}


def _load_skin_changer_config(sc_path: str) -> dict:
    if not sc_path:
        return {}
    try:
        if os.path.isfile(sc_path):
            return json.loads(Path(sc_path).read_text(encoding="utf-8"))
    except (PermissionError, OSError, ValueError):
        return {}
    return {}


def _resolve_portrait_candidates(
    pck_path: str, idx: dict
) -> List[Tuple[str, Optional[str], str, Optional[str]]]:
    """
    从任意 Mod .pck 提取卡图条目。
    返回列表: [(norm_key, pool_hint, source_import_path, source_ctex_path), ...]
    """
    results: List[Tuple[str, Optional[str], str, Optional[str]]] = []
    # 只处理 .import；若某些包放裸图没有 .import，也做兼容兜底
    seen_base = set()
    all_imports = [
        p
        for p in idx.keys()
        if not p.startswith(".godot/") and p.endswith(".import") and "/beta/" not in p.lower()
    ]

    for imp_path in sorted(all_imports):
        low = imp_path.lower()
        pool_hint: Optional[str] = None
        is_card = False

        if "card_portraits/" in low:
            is_card = True
            after = imp_path.split("card_portraits/", 1)[1]
            parts = after.split("/")
            if len(parts) >= 2 and parts[0].lower() in POOL_LABELS:
                pool_hint = parts[0].lower()
        elif "card_art/" in low:
            is_card = True

        if not is_card:
            continue

        base = os.path.basename(imp_path)[:-7]
        if base.startswith("_placeholder"):
            continue
        ctex = resolve_import_to_ctex(pck_path, idx, imp_path)
        if not ctex:
            continue
        norm = normalize_card_key(imp_path)
        if not norm:
            continue
        dedup_key = (pool_hint or "", norm)
        if dedup_key in seen_base:
            continue
        seen_base.add(dedup_key)
        results.append((norm, pool_hint, imp_path, ctex))

    return results


def scan_all(
    game_dir: Optional[str] = None,
    workshop_dir: Optional[str] = None,
    sc_path: Optional[str] = None,
) -> dict:
    """扫描原版 + Watcher + 全部本地/创意工坊卡图包，返回结构化目录。"""
    game_dir = game_dir or os.environ.get("STS2_GAME_DIR", DEFAULT_GAME_DIR)
    workshop_dir = workshop_dir or os.environ.get("STS2_WORKSHOP_DIR", DEFAULT_WORKSHOP_DIR)
    sc_path = sc_path or os.environ.get("STS2_SKINCHANGER_JSON", DEFAULT_SKIN_CHANGER_JSON)

    main_pck = os.path.join(game_dir, "SlayTheSpire2.pck")
    mods_dir = os.path.join(game_dir, "mods")
    if not os.path.isfile(main_pck):
        raise FileNotFoundError(f"找不到游戏主资源包: {main_pck}")

    pck_registry: Dict[str, str] = {}  # pck_id -> file_path
    cards_by_id: Dict[str, dict] = {}
    cards_by_pool_norm: Dict[Tuple[str, str], str] = {}
    cards_by_norm: Dict[str, List[str]] = {}

    def register_base_cards(
        pck_path: str, pck_id: str, loc_rel_path: str, pool_filter: Optional[str] = None
    ) -> None:
        pck_registry[pck_id] = pck_path
        idx = read_pck_index(pck_path)
        titles = _load_zhs_titles(pck_path, idx, loc_rel_path)
        for k in sorted(idx.keys()):
            if (
                not k.startswith("images/packed/card_portraits/")
                or not k.endswith(".import")
                or "/beta/" in k.lower()
            ):
                continue
            parts = k.split("/")
            pool = parts[3].lower() if len(parts) > 4 else "other"
            if pool_filter and pool != pool_filter:
                continue
            filename = parts[-1]
            if filename.startswith("_placeholder"):
                continue
            snake = _IMG_EXT_RE.sub("", filename[:-7])
            norm = normalize_card_key(filename)
            if not norm:
                continue
            card_id = f"{pool}:{snake}"
            if card_id in cards_by_id:
                continue
            ctex = resolve_import_to_ctex(pck_path, idx, k)
            if not ctex:
                continue
            uid = _extract_uid_from_import(pck_path, idx, k)
            title_zh = titles.get(norm, "")
            card_obj = {
                "card_id": card_id,
                "pool": pool,
                "pool_label": POOL_LABELS.get(pool, pool),
                "snake_name": snake,
                "norm_key": norm,
                "title_zh": title_zh or snake,
                "target_import_path": k,
                "target_uid": uid,
                "options": [
                    {
                        "provider_id": "vanilla",
                        "provider_name": "原版卡图",
                        "pck_id": pck_id,
                        "source_pck": pck_path,
                        "source_import_path": k,
                        "source_ctex_path": ctex,
                    }
                ],
            }
            cards_by_id[card_id] = card_obj
            cards_by_pool_norm[(pool, norm)] = card_id
            cards_by_norm.setdefault(norm, []).append(card_id)

    register_base_cards(main_pck, "vanilla_main", "localization/zhs/cards.json")

    watcher_pck = _find_watcher_pck(mods_dir, workshop_dir)
    if watcher_pck:
        register_base_cards(
            watcher_pck,
            "vanilla_watcher",
            "Watcher/localization/zhs/cards.json",
            pool_filter="watcher",
        )

    # 收集候选 Mod .pck 文件
    mod_pcks: List[Tuple[str, str]] = []  # (source_type, pck_path)
    if os.path.isdir(mods_dir):
        for dirpath, _, filenames in os.walk(mods_dir):
            if "白猫" in dirpath:
                continue
            for fn in filenames:
                if fn.lower().endswith(".pck"):
                    mod_pcks.append(("local", os.path.join(dirpath, fn)))
    if os.path.isdir(workshop_dir):
        for dirpath, _, filenames in os.walk(workshop_dir):
            for fn in filenames:
                if fn.lower().endswith(".pck"):
                    full = os.path.join(dirpath, fn)
                    if watcher_pck and os.path.abspath(full) == os.path.abspath(watcher_pck):
                        continue
                    mod_pcks.append(("workshop", full))

    providers: Dict[str, dict] = {
        "vanilla": {
            "provider_id": "vanilla",
            "name": "原版卡图",
            "source": "vanilla",
            "size_mb": 0.0,
            "matched_count": len(cards_by_id),
            "pck_path": main_pck,
        }
    }
    encrypted_skipped: List[dict] = []

    for source_type, pck_path in sorted(mod_pcks, key=lambda x: x[1].lower()):
        try:
            idx = read_pck_index(pck_path)
        except Exception:
            continue
        candidates = _resolve_portrait_candidates(pck_path, idx)
        if not candidates:
            has_card_entries = any(
                ("card_portraits/" in k.lower() or "card_art/" in k.lower())
                and k.endswith(".import")
                for k in idx.keys()
            )
            if has_card_entries:
                manifest = _find_manifest_for_pck(pck_path)
                encrypted_skipped.append(
                    {
                        "name": str(manifest.get("name") or Path(pck_path).stem),
                        "pck_path": pck_path,
                    }
                )
            continue

        manifest = _find_manifest_for_pck(pck_path)
        pck_stem = Path(pck_path).stem
        provider_id = str(manifest.get("id") or pck_stem)
        provider_name = str(manifest.get("name") or provider_id)
        # 若同 ID 出现多个（极少见），附加路径前缀避免覆盖
        if provider_id in providers:
            provider_id = f"{provider_id}__{pck_stem}"

        pck_id = f"mod_{len(pck_registry)}_{pck_stem}"
        pck_registry[pck_id] = pck_path

        matched = 0
        # 读取包名里是否隐含了职业提示，减少跨职业误匹配
        low_pid = (provider_id + " " + provider_name).lower()
        for norm, pool_hint, src_imp, src_ctex in candidates:
            target_cid: Optional[str] = None
            if pool_hint and (pool_hint, norm) in cards_by_pool_norm:
                target_cid = cards_by_pool_norm[(pool_hint, norm)]
            elif norm in cards_by_norm:
                cids = cards_by_norm[norm]
                if len(cids) == 1:
                    target_cid = cids[0]
                else:
                    # 多个同名时尽量按包名提示选
                    for cid in cids:
                        p_name = cards_by_id[cid]["pool"]
                        if p_name in low_pid:
                            target_cid = cid
                            break
                    if not target_cid:
                        target_cid = cids[0]

            if not target_cid:
                continue

            card_obj = cards_by_id[target_cid]
            # 防止同卡同提供者重复添加
            if any(opt["provider_id"] == provider_id for opt in card_obj["options"]):
                continue
            card_obj["options"].append(
                {
                    "provider_id": provider_id,
                    "provider_name": provider_name,
                    "pck_id": pck_id,
                    "source_pck": pck_path,
                    "source_import_path": src_imp,
                    "source_ctex_path": src_ctex,
                }
            )
            matched += 1

        if matched > 0:
            providers[provider_id] = {
                "provider_id": provider_id,
                "name": provider_name,
                "source": source_type,
                "size_mb": round(os.path.getsize(pck_path) / (1024 * 1024), 2),
                "matched_count": matched,
                "pck_path": pck_path,
            }

    # 参考 SkinChanger 配置推导每张卡的默认选中来源
    sc = _load_skin_changer_config(sc_path)
    sc_selections = sc.get("Selections", {}) if isinstance(sc, dict) else {}
    sc_priorities = sc.get("CardSkinPriorities", {}) if isinstance(sc, dict) else {}

    for card_obj in cards_by_id.values():
        opt_ids = {opt["provider_id"] for opt in card_obj["options"]}
        chosen = "vanilla"

        item_key = f"cards:item:card.{card_obj['snake_name']}"
        pool_key = f"cards:{card_obj['pool']}"
        if item_key in sc_selections:
            val = sc_selections[item_key]
            if val in opt_ids:
                chosen = val
            elif val == "__base__":
                chosen = "vanilla"
        elif pool_key in sc_selections and sc_selections[pool_key] in opt_ids:
            chosen = sc_selections[pool_key]
        else:
            prio_list = sc_priorities.get(card_obj["pool"], [])
            if isinstance(prio_list, list):
                for entry in prio_list:
                    if isinstance(entry, dict) and entry.get("Enabled"):
                        oid = entry.get("OptionId")
                        if oid in opt_ids:
                            chosen = oid
                            break
        card_obj["default_provider_id"] = chosen

    # 整理输出结构
    pool_stats: Dict[str, dict] = {}
    for card_obj in cards_by_id.values():
        p = card_obj["pool"]
        st = pool_stats.setdefault(
            p,
            {
                "pool": p,
                "label": POOL_LABELS.get(p, p),
                "total": 0,
                "with_mods": 0,
            },
        )
        st["total"] += 1
        if len(card_obj["options"]) > 1:
            st["with_mods"] += 1

    ordered_pools = [
        pool_stats[p] for p in POOL_ORDER if p in pool_stats
    ] + [
        st for p, st in sorted(pool_stats.items()) if p not in POOL_ORDER
    ]

    sorted_cards = sorted(
        cards_by_id.values(),
        key=lambda c: (
            POOL_ORDER.index(c["pool"]) if c["pool"] in POOL_ORDER else 999,
            len(c["options"]) <= 1,
            c["title_zh"],
            c["snake_name"],
        ),
    )

    sorted_providers = [providers["vanilla"]] + sorted(
        [v for k, v in providers.items() if k != "vanilla"],
        key=lambda v: (-v["matched_count"], v["name"]),
    )

    return {
        "pools": ordered_pools,
        "providers": sorted_providers,
        "cards": sorted_cards,
        "pck_registry": pck_registry,
        "skin_changer_loaded": bool(sc),
        "encrypted_skipped": encrypted_skipped,
    }
