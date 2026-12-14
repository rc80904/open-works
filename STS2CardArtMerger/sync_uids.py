"""游戏更新后一键对齐合并卡图包 (.pck) 与原版卡图 UID。"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

import pck_utils
import scanner

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_PCK = str(BASE_DIR / "output" / "PrivateCARDS" / "PrivateCARDS.pck")
DEFAULT_INSTALL_PCK = os.path.join(
    scanner.DEFAULT_GAME_DIR, "mods", "PrivateCARDS", "PrivateCARDS.pck"
)


def main() -> None:
    parser = argparse.ArgumentParser(description="将合并卡图包的 UID 与 STS2 原版逐一对齐")
    parser.add_argument("--pck", default=DEFAULT_PCK, help="要检查并修复的本地输出 .pck 路径")
    parser.add_argument(
        "--install",
        default=DEFAULT_INSTALL_PCK,
        help="同步覆盖到游戏 mods 目录下的 .pck 路径（传空字符串跳过）",
    )
    parser.add_argument(
        "--game-dir",
        default=os.environ.get("STS2_GAME_DIR", scanner.DEFAULT_GAME_DIR),
        help="STS2 游戏根目录",
    )
    parser.add_argument(
        "--workshop-dir",
        default=os.environ.get("STS2_WORKSHOP_DIR", scanner.DEFAULT_WORKSHOP_DIR),
        help="STS2 创意工坊目录（用于读取 Watcher.pck）",
    )
    args = parser.parse_args()

    target_pck = args.pck
    if not os.path.isfile(target_pck) and args.install and os.path.isfile(args.install):
        target_pck = args.install

    install_dst = args.install.strip() if args.install else None
    print(f"正在核对并对齐 UID：{target_pck}")
    res = pck_utils.sync_pck_uids_with_vanilla(
        pck_path=target_pck,
        game_dir=args.game_dir,
        workshop_dir=args.workshop_dir,
        install_pck_path=install_dst,
    )

    print("=== 对齐完成 ===")
    print(f"卡图总数       : {res['total_imports']} 张")
    print(f"原本已一致     : {res['already_ok']} 张")
    print(f"补齐缺失 UID   : {res['fixed_missing_uid']} 张")
    print(f"修正变动 UID   : {res['updated_uid']} 张")
    print(f"小卡面索引更新 : {'是' if res.get('index_updated') else '已是最新'}")
    print(f"PCK 文件大小   : {res['pck_size_mb']} MB")
    if res["installed_synced"]:
        print(f"已同步游戏目录 : {res['install_pck_path']}")
    if res["missing_in_vanilla"]:
        print(f"警告：以下 {len(res['missing_in_vanilla'])} 张卡在新版原版中未找到（已保留原条目）：")
        for m in res["missing_in_vanilla"][:20]:
            print(f"  - {m}")
    else:
        print("所有卡图均已在原版中找到对应项，100% 匹配！")


if __name__ == "__main__":
    main()
