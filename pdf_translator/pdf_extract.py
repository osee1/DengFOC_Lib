"""Conservative PDF text selection for a model-assisted technical translation.

Candidates are deliberately a superset: the translating model must make a final
translate/skip decision, especially for tables and mixed diagram/text blocks.
No source-page numbers or document-specific training labels are hard coded.
"""
from __future__ import annotations

import hashlib
import re
from collections import Counter
from pathlib import Path

import pymupdf


_NUMBER = re.compile(r"^(\d+(?:\.\d+)*)\s+(.+)$", re.S)
_EXCLUDED = re.compile(r"\b(register\s+definitions?|glossary)\b", re.I)


def _family(name: str) -> str:
    name = re.sub(r"^[A-Z]{6}\+", "", name)
    return re.sub(r"(?:[-,]?(?:Regular|Bold|Italic|Oblique)|[BI])+$", "", name)


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _section_heading(block: dict, title_map: dict[str, str]) -> tuple[str, str] | None:
    """Use visible text and typography, never a bookmark destination's y value."""
    text = _normalise(block["text"])
    spans = [s for line in block["lines"] for s in line["spans"] if s["text"].strip()]
    if not spans or max(s["size"] for s in spans) < 13:
        return None
    chapter = re.fullmatch(r"Chapter\s+(\d+)", text, re.I)
    if chapter:
        number = chapter.group(1)
        return number, title_map.get(number, "Chapter")
    match = _NUMBER.match(text)
    if match:
        number, visible_title = match.groups()
        # Numbered prose lists use body size; section headings use larger type.
        if number in title_map or max(s["size"] for s in spans) >= 15:
            return number, title_map.get(number, visible_title)
    return None


def _in_scope(number: str, excluded_prefix: str) -> bool:
    return number == excluded_prefix or number.startswith(excluded_prefix + ".")


def _classify_block(block: dict, height: float, body_family: str,
                    exclusion: str | None, heading: tuple | None) -> tuple[bool, str]:
    text = block["text"].strip()
    lines = block["lines"]
    spans = [s for line in lines for s in line["spans"] if s["text"].strip()]
    max_size = max((s["size"] for s in spans), default=0)
    if not text:
        return False, "empty"
    if (block["bbox"][1] < 45 or block["bbox"][1] > height - 42) and max_size < 13:
        return False, "header/footer"
    if exclusion:
        return False, exclusion
    if heading:
        return True, "heading"
    if re.match(r"^Table\s+[\dA-Z]", text, re.I):
        return False, "table"
    if re.match(r"^Figure\s+[\dA-Z]", text, re.I):
        return True, "caption"
    # Equations can be split across multiple text blocks. Preserve their objects.
    math_chars = sum(len(s["text"]) for s in spans if re.match(r"CM(?:MI|SY|EX|R)\d", s["font"]))
    count = sum(len(s["text"]) for s in spans)
    if count and math_chars / count > .55:
        return False, "formula"
    if not re.search(r"[A-Za-z]{3}", text):
        return False, "symbol/numeric"
    prose_chars = sum(len(s["text"]) for s in spans if _family(s["font"]) == body_family)
    # A caption or heading was already retained. Different-font diagram labels
    # are safe to exclude, while mixed normal-font prose stays for model review.
    if count and prose_chars == 0 and max_size <= 16:
        return False, "figure-font"
    line_texts = [_normalise("".join(s["text"] for s in line["spans"])) for line in lines]
    short = sum(len(t) < 24 for t in line_texts)
    numeric = sum(bool(re.fullmatch(r"[\d\s,.xXa-fA-FhH/-]+", t)) for t in line_texts)
    if len(lines) > 10 and short / len(lines) > .85 and numeric / len(lines) > .4:
        return False, "table"
    # Sparse columns and small isolated strings may be diagrams OR prose titles;
    # keep these ambiguous cases so the model can decide without silent omission.
    return True, "body-or-review"


def extract_pages(source: Path, page_numbers: list[int] | None = None) -> dict:
    """Extract 1-based pages, retaining block IDs and original span geometry.

    All preceding pages are visited to track exclusion sections accurately.
    This is a linear text scan; expensive table detection and rasterisation are
    intentionally absent. The source PDF is only read.
    """
    source = Path(source)
    digest = hashlib.sha256()
    with source.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    with pymupdf.open(source) as doc:
        count = len(doc)
        selected = set(range(1, count + 1)) if page_numbers is None else set(page_numbers)
        if any(not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= count for n in selected):
            raise ValueError(f"Page numbers must be integers between 1 and {count}")
        title_map = {}
        for _, title, _ in doc.get_toc():
            match = _NUMBER.match(_normalise(title))
            if match:
                title_map[match.group(1)] = match.group(2)
        # The dominant long-text font is a useful hint, never a table detector.
        fonts = Counter()
        for page in list(range(min(count, 12))) + list(range(56, min(count, 80))):
            for b in doc[page].get_text("dict")["blocks"]:
                if b["type"] == 0:
                    for line in b["lines"]:
                        for span in line["spans"]:
                            if 9 <= span["size"] <= 13:
                                fonts[_family(span["font"])] += len(span["text"])
        body_family = fonts.most_common(1)[0][0] if fonts else ""
        exclusion_prefix = None
        exclusion_reason = None
        pages = []
        for index in range(max(selected, default=0)):
            page = doc[index]
            blocks = []
            for bid, raw in enumerate(page.get_text("dict")["blocks"]):
                if raw["type"] != 0:
                    continue
                lines = [{"bbox": list(line["bbox"]), "spans": [
                    {"text": s["text"], "font": s["font"], "size": s["size"],
                     "bbox": list(s["bbox"]), "origin": list(s["origin"])}
                    for s in line["spans"]]} for line in raw["lines"]]
                blocks.append({"id": bid, "bbox": list(raw["bbox"]),
                               "text": "\n".join("".join(s["text"] for s in line["spans"]) for line in lines),
                               "lines": lines})
            # Geometric order matters when source objects have unusual ordering.
            for block in sorted(blocks, key=lambda b: (b["bbox"][1], b["id"])):
                heading = None if block["bbox"][1] < 45 else _section_heading(block, title_map)
                if heading:
                    number, title = heading
                    if exclusion_prefix and not _in_scope(number, exclusion_prefix):
                        exclusion_prefix = exclusion_reason = None
                    if _EXCLUDED.search(title):
                        exclusion_prefix = number
                        exclusion_reason = "glossary" if "glossary" in title.lower() else "register"
                candidate, reason = _classify_block(block, page.rect.height, body_family,
                                                    exclusion_reason, heading)
                block.update(candidate=candidate, reason=reason)
            if index + 1 in selected:
                pages.append({"page": index + 1, "width": page.rect.width,
                              "height": page.rect.height, "blocks": blocks})
        return {"page_count": count, "pages": pages, "source_sha256": digest.hexdigest()}
