# 第三方许可与数据来源

| 组件或数据 | 版本及来源 | 使用方式与许可证 |
| --- | --- | --- |
| ECDICT | [skywind3000/ECDICT](https://github.com/skywind3000/ECDICT/tree/39cfb9672c0906b63569e0453c2e6abfb9ab182a) | 仓库 MIT 声明，可选数据请自行从上游取得并保留原许可。CSV 自带中英释义、部分通用音标、词形数据、语料排名和部分考试标签。SHA-256 `D1ECBDF9EE2B920AFB6F430CA6B6BB9F559588CF0DFF86E04BD255F9390843CC`。 |
| Py-FSRS | [Open Spaced Repetition](https://github.com/open-spaced-repetition/py-fsrs/tree/v6.3.4) | MIT。4 种评价使用标准 FSRS-6 引擎，参数不经模型生成。 |
| FastAPI / Uvicorn / openpyxl | [FastAPI](https://github.com/fastapi/fastapi)、[Uvicorn](https://github.com/Kludex/uvicorn)、[openpyxl](https://foss.heptapod.net/openpyxl/openpyxl) | 分别 MIT、BSD-3-Clause、MIT。Python 包及传递依赖版本见 `requirements.lock`，安装包自身保留元数据许可。 |
| PyMuPDF / MuPDF | [PyMuPDF](https://github.com/pymupdf/PyMuPDF) | 使用公开的 GNU AGPL v3 版。公开源码保留版本要求。 |
| Tesseract 英语模型 | [tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast/tree/87416418657359cb625c412a48b6e1d6d41c29bd) | Apache-2.0，模型及许可证从上游另取。SHA-256 `7D4322BD2A7749724879683FC3912CB542F19906C83BCC1A52132556427170B2`。OCR 在本机运行。 |
| Cytoscape.js | [Cytoscape.js 3.33.1](https://github.com/cytoscape/cytoscape.js/tree/v3.33.1) | MIT，随附原始许可证。 |
| 公开词典接口 | [Free Dictionary API](https://dictionaryapi.dev/) | 仅在主动启用时发送词汇。词条内保存 API 提供的来源与内容授权标签。抽样 `predict` 返回 Wiktionary 归属与 CC BY-SA 3.0。音频使用原始来源，版权见各文件页面。 |
| Wiktionary 词源 | [英文 Wiktionary](https://en.wiktionary.org/wiki/Wiktionary:Copyrights) | 可选。适用的条目保留来源与 CC BY-SA 4.0 标记。词根模板按显式关系保存。不要求网络访问。 |
| 随项目提供的词族依据 | [Online Etymology Dictionary](https://www.etymonline.com/) | 用自己的文字说明经查证的词源事实并保留对应条目链接。 |
| Ollama / 系统语音 | [Ollama API](https://docs.ollama.com/api/introduction) | 本机可选项。模型授权由所安装模型决定。AI 输出标明模型来源。Windows 语音随操作系统提供，本项目不分发语音模型。 |

