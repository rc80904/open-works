# 杀戮尖塔 2 · Mod 启动器

源码版 1.6.0。使用 Windows 和 .NET 9 SDK，在此目录执行 `dotnet build -c Release`，启动 bin/Release/net9.0-windows/Sts2ModLauncher.exe。仓库仅提供源码。

打开桌面的「杀戮尖塔 2（选 Mod）」快捷方式，或直接打开 `Sts2ModLauncher.exe`。勾选要加载的 Mod 后点「按勾选启动」，启动器会更新游戏自己的 Mod 开关，再交给 Steam 启动。也可以让 Steam 库里的「开始游戏」直接打开选择窗口。

- 支持游戏目录里的本地 Mod 和 Steam 创意工坊已下载的 Mod。同一个 Mod ID 的不同来源合为一项。
- 支持按名称、ID、描述和来源搜索。「勾选可见」和「取消可见」作用于当前搜索结果。发现本次改动可能少勾了依赖时会提示。
- 点击名称、ID、描述或来源的列标题排序，再点一次反转顺序。点选一行可以在右侧阅读完整描述、来源和依赖。顶部筛选可按勾选状态和来源缩小结果。
- 勾选好后，在「预设名称」中输入名称并点「保存为预设」。包括被搜索结果隐藏的勾选。以后从下拉框选名称并点「应用预设」，确认勾选后再启动。已有的同名预设可以在确认后覆盖。
- 「本次不加载 Mod」使用游戏自带的 `--nomods` 启动参数，保留下次启动的勾选。
- 快捷键支持 Ctrl+F 搜索、F5 扫描、空格切换选中行的勾选和 Ctrl+Enter 启动。
- 点「取消」可以放弃当次勾选。点「重新扫描」会重新读取游戏已保存的选择。
- 游戏已经在运行时，请退出后再从启动器打开。新 Steam 账号首次使用需先启动一次游戏生成设置。

启动器通过 Steam 当前登录账号定位 `%APPDATA%\SlayTheSpire2\steam\<SteamID>\settings.save`。发生实际更改时，同目录的 `settings.save.mod-launcher.backup` 会保留改动前的设置。如果要恢复，请退出游戏后把这份备份复制为 `settings.save`。使用启动器无需将文件放进游戏的 `mods` 目录。

预设按 Steam 账号保存在 `%LOCALAPPDATA%\Sts2ModLauncher\presets`。点「按勾选启动」时才把当前勾选写入游戏设置。

常规 Windows x64 版本需要 .NET 9 Desktop Runtime。解压时保留程序旁的 DLL 和 JSON 文件。源码构建命令为 `dotnet publish -c Release -r win-x64 --self-contained false -p:DebugType=None`。

## 从 Steam 自动弹出

在 Steam 库中右键点击游戏，打开「属性 → 通用 → 启动选项」。填入以下内容，并把示例中的路径换成自己的启动器路径。如果已有游戏参数，把它们接在 `%command%` 后面。

```text
"C:\你的目录\Sts2ModLauncher.exe" --from-steam %command%
```

Steam 开始游戏时会先打开选择窗口。点「按勾选启动」继续，点「取消」则结束这次启动。需要恢复原方式时，将启动选项中启动器路径、`--from-steam` 和 `%command%` 移除，保留原有游戏参数。

## 发给朋友的便携版

朋友版已包含 .NET 运行库。完整解压后双击「双击设置 Steam 启动项.exe」，点击「复制启动项」，把整行粘贴到 Steam 的「属性 → 通用 → 启动选项」。已有游戏参数时，可以在窗口中填入。程序移动后，双击重新生成。分卷发布时，把 .001、.002 和 .003 放在同一目录，从 .001 开始解压。

构建便携版使用 `dotnet publish -c Release -r win-x64 --self-contained true -p:PortableSetup=true -p:PublishSingleFile=true -p:IncludeNativeLibrariesForSelfExtract=true -p:EnableCompressionInSingleFile=true -p:DebugType=None`。
