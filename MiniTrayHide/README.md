# MiniTrayHide

零第三方依赖的 Windows 11 极简托盘图标隐藏小工具（纯 Win32 `Shell_NotifyIconW`，无 GUI / 无 WebView2）。

## 规则配置（`rules.txt`）

修改程序同目录的 `rules.txt` 即可自动热加载（约 3 秒内生效）：

- **按进程名**：`wallpaper32.exe`
- **按完整路径**：`D:\Steam\steamapps\common\wallpaper_engine\wallpaper32.exe`
- **按 GUID 精确隐藏**（适合 `explorer.exe` 托管的单个图标）：
  `guid:{7820AE78-23E3-4229-82C1-E41CB67D5B9C}`

## 常用命令

```powershell
# 静默后台运行（无窗口、无托盘图标）
.\MiniTrayHide.exe

# 查看当前运行中且在系统注册表登记过托盘图标的进程与 GUID/UID
.\MiniTrayHide.exe --list

# 单次执行并输出匹配详情（用于测试规则）
.\MiniTrayHide.exe --once

# 恢复已隐藏的图标并退出后台进程
.\MiniTrayHide.exe --restore

# 仅退出后台进程
.\MiniTrayHide.exe --stop

# 开启 / 关闭开机自启
.\MiniTrayHide.exe --autostart on
.\MiniTrayHide.exe --autostart off
```

## 编译

```powershell
powershell -ExecutionPolicy Bypass -File .\build.ps1
```
