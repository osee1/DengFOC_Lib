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
_MEMORY_MAP = re.compile(r"\b(?:memory|register|address)\s+map\b", re.I)
_BIT_VALUE = re.compile(r"^[01]+b\s*[-–:]\s*[A-Za-z]", re.I)
_ECUC = re.compile(r"^\[ECUC_\w+\]\s+Definition of\b")
_ECUC_LABELS = {"Container Name", "Parent Container", "Upstream mapping defined",
                "Description", "Multiplicity", "Pre-Compile only", "Configuration Parameters",
                "No Included Parameters", "Included Containers", "Default Value",
                "Value Configuration Class", "Type", "Range", "Scope / Dependency"}


def _configuration_cells(page, blocks):
    cells = [pymupdf.Rect(rect) for table in page.find_tables().tables for rect in table.cells if rect]
    for block in blocks:
        if _ECUC.match(block["text"]):
            yield {**block, "candidate": True, "reason": "configuration-definition"}
            continue
        groups = []
        for line in block["lines"]:
            box = pymupdf.Rect(line["bbox"])
            center = (box.tl + box.br) / 2
            cell = next((rect for rect in cells if center in rect and box.x1 <= rect.x1 + 1), None)
            if not groups or groups[-1][0] != cell:
                groups.append((cell, []))
            groups[-1][1].append(line)
        if not any(cell is not None for cell, _ in groups):
            if block["text"].strip() in _ECUC_LABELS:
                yield {**block, "candidate": True, "reason": "configuration-cell"}
            else:
                yield block
            continue
        for index, (cell, lines) in enumerate(groups):
            box = pymupdf.Rect(lines[0]["bbox"])
            for line in lines[1:]:
                box |= pymupdf.Rect(line["bbox"])
            content = "\n".join("".join(s["text"] for s in line["spans"]) for line in lines)
            candidate = cell is not None and (content.strip() in _ECUC_LABELS or
                                              len(re.findall(r"\b[A-Za-z][a-z]+\b", content)) >= 2)
            yield {**block, "id": -(block["id"] * 10000 + index + 1), "bbox": list(box),
                   "text": content, "lines": lines, "candidate": candidate,
                   "reason": "configuration-cell" if candidate else "table-data",
                   "cell_right": cell.x1 if cell is not None else None}


def _register_cells(page, blocks):
    """Split PDF text blocks that span multiple ruled register table columns."""
    vertical = []
    for path in page.get_drawings():
        rect = path["rect"]
        if rect.width < .2 and rect.height > 8:
            vertical.append(rect)

    def cell(line):
        x0, _, x1, _ = line["bbox"]
        baseline = line["spans"][0]["origin"][1]
        edges = [r.x0 for r in vertical if r.y0 <= baseline <= r.y1]
        left = max((x for x in edges if x < x0 - .5), default=None)
        right = min((x for x in edges if x > x1 + .5), default=None)
        return (left, right) if left is not None and right is not None else None

    for block in blocks:
        if block["reason"] != "register" or not block["candidate"]:
            yield block
            continue
        lines = block["lines"]
        cells = [cell(line) for line in lines]
        if not any(cells):
            yield block
            continue
        start = 0
        while start < len(lines):
            end = start + 1
            while end < len(lines) and cells[end] == cells[start]:
                end += 1
            part = lines[start:end]
            content = "\n".join("".join(s["text"] for s in line["spans"]) for line in part)
            box = pymupdf.Rect(part[0]["bbox"])
            for line in part[1:]:
                box |= pymupdf.Rect(line["bbox"])
            bounds = cells[start]
            words = re.findall(r"[A-Za-z][a-z]+", content)
            candidate = bool(bounds and bounds[1] - bounds[0] >= 45 and (
                len(words) >= 2 or content.strip() in {"Field", "Function", "Register", "Access", "Offset", "Width"}
                or _BIT_VALUE.match(content.strip())))
            yield {**block, "id": -(block["id"] * 10000 + start + 1), "bbox": list(box),
                   "text": content, "lines": part, "candidate": candidate,
                   "reason": "register-cell" if candidate else "table-data",
                   "cell_right": bounds[1] if bounds else None}
            start = end


def _family(name: str) -> str:
    name = re.sub(r"^[A-Z]{6}\+", "", name)
    return re.sub(r"(?:[-,]?(?:Regular|Bold|Italic|Oblique)|[BI])+$", "", name)


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _section_heading(block: dict, title_map: dict[str, str]) -> tuple[str, str] | None:
    """Use visible text and typography, never a bookmark destination's y value."""
    text = _normalise(block["text"])
    spans = [s for line in block["lines"] for s in line["spans"] if s["text"].strip()]
    if not spans:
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
    if exclusion == "glossary":
        return False, exclusion
    if heading:
        return True, "heading"
    if re.match(r"^Table\s+[\dA-Z]", text, re.I):
        return (True, "caption") if exclusion == "register" else (False, "table")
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
    if exclusion == "register":
        if re.match(r"^(?:Bits|Reset)\s*\n\d", text):
            return False, "register-diagram"
        return True, "register"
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
        in_register_map = False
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
                    in_register_map = bool(_MEMORY_MAP.search(title))
                    if exclusion_prefix and not _in_scope(number, exclusion_prefix):
                        exclusion_prefix = exclusion_reason = None
                    if _EXCLUDED.search(title):
                        exclusion_prefix = number
                        exclusion_reason = "glossary" if "glossary" in title.lower() else "register"
                candidate, reason = _classify_block(block, page.rect.height, body_family,
                                                    exclusion_reason, heading)
                if in_register_map and reason != "header/footer":
                    candidate, reason = False, "memory-map"
                block.update(candidate=candidate, reason=reason)
            if index + 1 in selected:
                if any(_ECUC.match(b["text"]) for b in blocks):
                    blocks = list(_configuration_cells(page, blocks))
                if any(b["reason"] == "register" for b in blocks):
                    blocks = list(_register_cells(page, blocks))
                pages.append({"page": index + 1, "width": page.rect.width,
                              "height": page.rect.height, "blocks": blocks})
        return {"page_count": count, "pages": pages, "source_sha256": digest.hexdigest()}
