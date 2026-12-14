# IELTS Reader · 1.6.1

使用 Python 3.11，在当前目录执行 `python -m pip install PyMuPDF==1.27.2.2`，然后执行 `python server.py --open`。默认地址为 http://127.0.0.1:8765/ 。使用 Ctrl+C 停止。

将自己的 PDF 放入 library，或用 --library 指定目录。结构化解析依赖“第1句｜英文原文”“中文翻译”等字段，详见 pdf_parser.py。词库保存在 data，可导出 JSON 到 Lexora。未附教材及从教材提取的词表，可提供每行一词的小写 data/common_words.txt 辅助专名识别。

程序按 AGPL-3.0-only 发布。
