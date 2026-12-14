# Open Works

按目录独立构建的学习应用、Windows 工具、游戏工具和硬件设计。点击项目名查看使用步骤。独立 Mod 合集另见 [sts2-mods](https://github.com/rc80904/sts2-mods)。

## 英语学习

| 项目 | 用途 |
| --- | --- |
| [Lexora](Lexora) | 本地词库、词族图谱、FSRS 复习和局域网手机访问 |
| [IELTS Reader](ielts-reader) | 阅读个人 PDF、标词、导出 JSON 到 Lexora |
| [Reat 成绩手账](Scorebook) | 在浏览器本地登记成绩、对照换算表、查看趋势并备份 |

## Windows 与音频

| 项目 | 用途 |
| --- | --- |
| [MiniTrayHide](MiniTrayHide) | 按规则隐藏指定托盘图标，示例规则默认关闭 |
| [ExitGuard](ExitGuard) | Windows 关机时请求指定版本的 0dcloud 客户端正常退出 |
| [LocalVoiceWorker](LocalVoiceWorker) | 通过命名管道提供 Kokoro 与 VITS 本地语音合成，模型自备 |
| [Nitrous 中文补丁](Nitrous-CN) | 在指定上游版本应用中文界面与离线运行改动 |

## Slay the Spire 2

| 项目 | 用途 |
| --- | --- |
| [Mod 启动选择器](Sts2ModLauncher) | 搜索、分类、维护预设，从 Steam 启动 |
| [战绩归档](Sts2Archive) | 查看、归档和恢复本地战绩 |
| [Bigger Spire](BiggerSpire) | 2.0.8 版标准模式 3、6、9 幕路线 |
| [卡图合并](STS2CardArtMerger) | 从自备资源选择卡图并打包 |
| [皮肤合并](STS2SkinMerger) | 从自备资源选择首领与先古之民外观 |
| [固定皮肤](FixedSkin) | 从本地原包构建固定外观，依赖同级皮肤合并项目 |

## 硬件

[Fixture-SWD4](Fixture-SWD4) 提供四工位 SWD 选择板的 KiCad 工程、原理图、PCB、符号和封装。Rev A 尚未打样。

## 许可与版本

- [MIT](LICENSE-MIT) 适用于本仓库原创代码、设计文件和文档，下列项目另有许可。
- [Lexora](Lexora/LICENSE) 与 [IELTS Reader](ielts-reader/LICENSE) 使用 AGPL-3.0-only。Cytoscape.js 保留 [MIT 声明](Lexora/resources/Cytoscape-LICENSE.txt)。
- [Bigger Spire](BiggerSpire/LICENSE) 延续上游 GPL v3 许可。Nitrous 补丁保留[上游 MIT 声明](Nitrous-CN/LICENSE)。
- 自备资源和第三方依赖沿用各自许可。仓库不包含用户数据库、游戏本体、美术包或语音模型。

[构建与测试记录](CHANGELOG.md)
