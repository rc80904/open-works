# 固定外观构建脚本

保留与 STS2SkinMerger 的同级目录关系。把自备原版包按 build.py 的 PROFILES 放入 original/18ironcladHpWear107111 与 original/18defect107111。每个目录都应有对应 ID 的 PCK 和 mod_manifest.json。

在此目录用 Python 3.11 运行 `python build.py`。脚本将结果写到 output/v1.0.0 并回读校验。原包和生成资源均不在仓库内。
