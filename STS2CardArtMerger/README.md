# STS2CardArtMerger

卡图选择与打包。可选的小图适配模块位于 native_patch，设置 STS2_GAME_DIR 后用 .NET 9 执行 `dotnet build native_patch -c Release "-p:GameDir=$env:STS2_GAME_DIR"`。

在此目录用 Python 3.11 执行 `python server.py`。默认本机端口 18642。环境变量 STS2_GAME_DIR 指向游戏根目录，STS2_WORKSHOP_DIR 指向 Steam 库下的 steamapps/workshop/content/2868840。

仅在本机运行。构建会更新输出目录，选择安装会写入游戏 mods 目录，操作前退出游戏并备份同名包。请自备有权使用的素材。
