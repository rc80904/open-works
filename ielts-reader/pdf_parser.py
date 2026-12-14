import json
import re
import sys
from pathlib import Path
from typing import Any

import pymupdf

from proper_nouns import annotate_sentences_proper_nouns

SUMMARY_HEADINGS = (
    "全文核心逻辑",
    "雅思阅读重点词汇汇总",
    "阅读理解中的三个注意点",
)

PART_RE = re.compile(r"^第[一二三四五六七八九十]+部分｜")
PARA_RE = re.compile(r"^第[一二三四五六七八九十0-9]+段[：:]")
SENT_LABEL_RE = re.compile(
    r"^(第\d+[a-z]?句｜英文原文|副标题｜英文原文|导语｜英文原文|标题｜英文原文|脚注｜英文原文|补充句｜英文原文|原书图表｜补充说明)"
)
FIELD_TAG_RE = re.compile(r"^(中文翻译|重点词汇|语法与理解)(?:[：:]\s*(.*))?$")
PAGE_NUM_RE = re.compile(r"^\d{1,3}$")


def _join_english_lines(lines: list[str]) -> str:
    """Join wrapped English lines while preserving intentional compound hyphens."""
    out = ""
    for raw in lines:
        part = raw.strip()
        if not part:
            continue
        if not out:
            out = part
        elif out.endswith("-") and len(out) >= 2 and out[-2].isalpha() and part[0].islower():
            # Soft wrap hyphenation across PDF lines
            out = out[:-1] + part
        else:
            out += " " + part
    return re.sub(r"\s+", " ", out).strip()


def _extract_raw_lines(doc: pymupdf.Document) -> list[str]:
    lines: list[str] = []
    for page in doc:
        text = page.get_text("text")
        for raw_line in text.splitlines():
            line = raw_line.replace("\u00a0", " ").strip()
            if not line:
                continue
            if PAGE_NUM_RE.match(line):
                continue
            lines.append(line)
    return lines


def _parse_ielts_study_lines(lines: list[str], filename: str) -> tuple[str, str, list[dict[str, Any]]]:
    title = Path(filename).stem
    subtitle = ""
    sentences: list[dict[str, Any]] = []

    i = 0
    n = len(lines)

    # Read optional document header before first part/para/sentence
    header_lines: list[str] = []
    while i < n:
        ln = lines[i]
        if (
            PART_RE.match(ln)
            or PARA_RE.match(ln)
            or SENT_LABEL_RE.match(ln)
            or ln.startswith(SUMMARY_HEADINGS)
        ):
            break
        header_lines.append(ln)
        i += 1

    if header_lines:
        for h in header_lines:
            if h.startswith("IELTS") or "Reading" in h:
                title = h
                break
        else:
            title = header_lines[0]
        for h in header_lines[1:]:
            if "逐句" in h or ("第" in h and "页" in h):
                subtitle = h
                break

    current_part = ""
    current_para = ""
    sent_counter = 0

    while i < n:
        ln = lines[i]

        if any(ln.startswith(sh) for sh in SUMMARY_HEADINGS):
            break

        if PART_RE.match(ln):
            current_part = ln
            i += 1
            continue

        if PARA_RE.match(ln):
            current_para = ln
            i += 1
            continue

        if SENT_LABEL_RE.match(ln):
            label = ln
            i += 1
            en_lines: list[str] = []
            fields: dict[str, list[str]] = {"zh": [], "vocab": [], "grammar": []}
            active_field: str | None = None

            while i < n:
                nxt = lines[i]
                if (
                    SENT_LABEL_RE.match(nxt)
                    or PART_RE.match(nxt)
                    or PARA_RE.match(nxt)
                    or any(nxt.startswith(sh) for sh in SUMMARY_HEADINGS)
                ):
                    break

                tag_match = FIELD_TAG_RE.match(nxt)
                if tag_match:
                    tag_name = tag_match.group(1)
                    inline_val = (tag_match.group(2) or "").strip()
                    if tag_name == "中文翻译":
                        active_field = "zh"
                    elif tag_name == "重点词汇":
                        active_field = "vocab"
                    else:
                        active_field = "grammar"
                    if inline_val:
                        fields[active_field].append(inline_val)
                    i += 1
                    continue

                if active_field is None:
                    en_lines.append(nxt)
                else:
                    fields[active_field].append(nxt)
                i += 1

            en_text = _join_english_lines(en_lines)
            # Keep genuine English sentence cards (exclude Chinese-only figure descriptions)
            if en_text and re.search(r"[A-Za-z]{2,}", en_text):
                sent_counter += 1
                sentences.append(
                    {
                        "id": sent_counter,
                        "part": current_part,
                        "paragraph": current_para,
                        "label": label,
                        "en": en_text,
                        "zh": " ".join(fields["zh"]).strip(),
                        "vocab": " ".join(fields["vocab"]).strip(),
                        "grammar": " ".join(fields["grammar"]).strip(),
                    }
                )
            continue

        i += 1

    return title, subtitle, sentences


def _parse_generic_english(lines: list[str]) -> list[dict[str, Any]]:
    """Fallback parser for arbitrary English PDFs."""
    english_lines: list[str] = []
    for ln in lines:
        ascii_letters = len(re.findall(r"[A-Za-z]", ln))
        cjk_chars = len(re.findall(r"[\u4e00-\u9fff]", ln))
        if ascii_letters >= 15 and ascii_letters > cjk_chars * 2:
            english_lines.append(ln)

    joined = _join_english_lines(english_lines)
    raw_sents = re.split(r"(?<=[.!?])\s+(?=[A-Z\"'(\[])", joined)

    sentences: list[dict[str, Any]] = []
    for idx, s in enumerate(raw_sents, 1):
        s_clean = s.strip()
        if len(re.findall(r"[A-Za-z]+", s_clean)) < 3:
            continue
        sentences.append(
            {
                "id": idx,
                "part": "",
                "paragraph": "",
                "label": f"第{idx}句｜识别原文",
                "en": s_clean,
                "zh": "",
                "vocab": "",
                "grammar": "",
            }
        )
    return sentences


def parse_pdf_bytes(pdf_bytes: bytes, filename: str = "uploaded.pdf") -> dict[str, Any]:
    """Parse a PDF buffer into structured English reading sentences."""
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        page_count = len(doc)
        lines = _extract_raw_lines(doc)

    title, subtitle, sentences = _parse_ielts_study_lines(lines, filename)
    mode = "ielts_study"
    if not sentences:
        sentences = _parse_generic_english(lines)
        mode = "generic"

    annotate_sentences_proper_nouns(sentences)

    return {
        "filename": filename,
        "title": title,
        "subtitle": subtitle,
        "mode": mode,
        "pageCount": page_count,
        "sentenceCount": len(sentences),
        "sentences": sentences,
    }


def parse_pdf_file(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    return parse_pdf_bytes(p.read_bytes(), p.name)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python pdf_parser.py <path-to-pdf>", file=sys.stderr)
        sys.exit(1)
    result = parse_pdf_file(sys.argv[1])
    print(json.dumps(result, ensure_ascii=False, indent=2))
