"""Replace selected PDF prose in place, keeping the original document intact.

Layout is planned before any source text is removed. A translation that does
not fit safely is reported and its English source remains in the output.
Only PyMuPDF and the standard library are required.
"""
from __future__ import annotations

from collections import Counter
import hashlib
import os
from pathlib import Path
import re
import tempfile
from typing import Any

import pymupdf as fitz


_TOKEN = re.compile(
    r"[A-Za-z0-9_]+(?:\[[^\]\n]+\])?(?:[=<>!~]+[0-9A-Za-z_./]+)?"
    r"|[^\x00-\x7f]|[\s\S]"
)
_NO_START = set("，。、；：！？）】》”’％%.,;:!?)]}")
_NO_END = set("（【《“({[")


def wrapped_lines(text: str, font: fitz.Font, size: float,
                  width: float) -> list[tuple[str, float]]:
    """Wrap Chinese by character, but keep technical identifiers indivisible."""
    result = []
    for paragraph in text.split("\n"):
        hanging = min(12.0, size) if paragraph.lstrip().startswith(("•", "- ")) else 0.0
        tokens: list[str] = []
        for token in _TOKEN.findall(paragraph):
            if tokens and (token in _NO_START or tokens[-1] in _NO_END):
                tokens[-1] += token
            else:
                tokens.append(token)
        line, indent = "", 0.0
        for token in tokens:
            proposed = line + token
            if line.strip() and font.text_length(proposed, fontsize=size) > width - indent:
                result.append((line.rstrip(), indent))
                line, indent = token.lstrip(), hanging
            else:
                line = proposed
        if line.strip():
            result.append((line.rstrip(), indent))
        elif not paragraph:
            result.append(("", 0.0))
    return result


def _normalise(text: str) -> str:
    return re.sub(r"\s+", "", text)


def _overlap(a: fitz.Rect, b: fitz.Rect, tolerance: float = .15) -> bool:
    return min(a.x1, b.x1) - max(a.x0, b.x0) > tolerance and \
        min(a.y1, b.y1) - max(a.y0, b.y0) > tolerance


def _union(rects: list[Any]) -> fitz.Rect:
    rect = fitz.Rect(rects[0])
    for other in rects[1:]:
        rect |= fitz.Rect(other)
    return rect


def _font_paths(regular: str | None, bold: str | None) -> dict[bool, str]:
    if regular is None:
        if os.name != "nt":
            raise ValueError("Pass font_regular and font_bold paths to Chinese fonts on this platform")
        regular = str(Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "simsun.ttc")
    if bold is None:
        windows_bold = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "simhei.ttf"
        if os.name == "nt" and windows_bold.is_file():
            bold = str(windows_bold)
        elif os.name != "nt":
            raise ValueError("Pass font_bold explicitly on this platform")
        else:
            bold = regular
    result = {False: str(Path(regular).resolve()), True: str(Path(bold).resolve())}
    for path in result.values():
        if not Path(path).is_file():
            raise FileNotFoundError(f"Chinese font not found: {path}")
    return result


def _link_key(link: dict) -> tuple:
    """Ignore internal object IDs, which can change after redaction/save."""
    link = _explicit_link(link)
    return tuple(sorted((k, str(v)) for k, v in link.items() if k not in {"xref", "id"}))


def _explicit_link(link: dict, doc: fitz.Document | None = None) -> dict:
    if link.get("kind") == fitz.LINK_NAMED and link.get("page", -1) >= 0 and "to" in link:
        direct = {k: v for k, v in link.items() if k != "nameddest"}
        direct["kind"] = fitz.LINK_GOTO
        if doc is not None:
            direct["to"] = fitz.Point(link["to"]) * doc[link["page"]].transformation_matrix
        return direct
    return link


def _excerpt_outline(doc: fitz.Document, numbers: list[int]) -> list:
    mapping = {number: index for index, number in enumerate(numbers)}
    outline = []
    ancestors = []
    for level, title, number, dest in doc.get_toc(simple=False):
        ancestors = ancestors[:level - 1]
        included = number in mapping
        if included:
            direct = _explicit_link(dest, doc)
            target = {"kind": fitz.LINK_GOTO, "page": mapping[number],
                      "to": direct.get("to", fitz.Point(0, 0)), "zoom": direct.get("zoom", 0)}
            outline.append([sum(ancestors) + 1, title, mapping[number] + 1, target])
        ancestors.append(included)
    return outline or [[1, f"原 PDF 第 {number} 页", index + 1]
                       for index, number in enumerate(numbers)]


def _select_excerpt(doc: fitz.Document, numbers: list[int]) -> None:
    outline = _excerpt_outline(doc, numbers)
    selected = set(numbers)
    for number in numbers:
        page = doc[number - 1]
        for link in page.get_links():
            direct = _explicit_link(link, doc)
            if direct["kind"] == fitz.LINK_GOTO and direct["page"] + 1 not in selected:
                page.delete_link(link)
            elif direct is not link:
                page.update_link(direct)
    doc.select([number - 1 for number in numbers])
    doc.set_toc(outline)


def _restore_links(page: fitz.Page, expected: list[dict]) -> None:
    current = Counter(_link_key(link) for link in page.get_links())
    for link in expected:
        key = _link_key(link)
        if current[key]:
            current[key] -= 1
        else:
            page.insert_link({k: v for k, v in _explicit_link(link).items() if k not in {"xref", "id"}})


def _graphics(page: fitz.Page, *, allow_background=False) -> list[fitz.Rect]:
    """Protect images and vector drawing bounds, including table boundaries."""
    rects = [fitz.Rect(item["bbox"]) for item in page.get_image_info()]
    for path in page.get_drawings():
        rect = fitz.Rect(path["rect"])
        # A white background is not a diagram. Stroke-only thin rules must
        # remain protected, although their mathematical bounding box is empty.
        fill, stroke = path.get("fill"), path.get("color")
        if allow_background and stroke is None and fill and min(fill) >= .8 and max(fill) - min(fill) < .01:
            continue
        if stroke is None and fill and min(fill) > .98:
            continue
        if rect.is_infinite:
            continue
        pad = max(.2, float(path.get("width") or 0) / 2)
        if rect.width < .1 or rect.height < .1:
            rect = fitz.Rect(rect.x0 - pad, rect.y0 - pad, rect.x1 + pad, rect.y1 + pad)
        rects.append(rect)
    return rects


def _plan(page: fitz.Page, record: dict, decision: dict,
          fonts: dict[bool, fitz.Font], minimum: float,
          protected: list[fitz.Rect], reserved: list[fitz.Rect]) -> tuple[dict | None, str]:
    block = next((b for b in record["blocks"] if b["id"] == decision["id"]), None)
    if block is None:
        return None, "unknown block ID"
    lines = block.get("lines", [])
    if not lines:
        return None, "block has no source line geometry"
    indices = decision.get("line_indices")
    if indices is None:
        indices = list(range(len(lines)))
    if not isinstance(indices, list) or not indices or any(
        not isinstance(i, int) or isinstance(i, bool) or i < 0 or i >= len(lines) for i in indices
    ) or indices != list(range(indices[0], indices[-1] + 1)):
        return None, "line_indices must select nonempty consecutive source lines"
    chosen = [lines[i] for i in indices]
    text = decision.get("zh", "")
    if not isinstance(text, str) or not text.strip():
        return None, "translation is empty"
    text = text.replace("∗", "*")
    text = re.sub(r"(?m)^([ \t]*[•*−-])[ \t]*\n[ \t]*(?=\S)", r"\1 ", text)
    first = "".join(s["text"] for s in chosen[0]["spans"]).strip()
    heading = bool(re.fullmatch(r"\d+(?:\.\d+)+", first)) and len(chosen) > 1
    if heading:
        # Retain the source number object, preserving its exact position.
        chosen = chosen[1:]
        indices = indices[1:]
        text = re.sub(r"^" + re.escape(first) + r"\s*", "", text).strip()
    if not text:
        return None, "translation has no text after the heading number"
    spans = [s for line in chosen for s in line["spans"] if s["text"]]
    if not spans:
        return None, "source contains no text spans"
    counts = Counter()
    for span in spans:
        counts[round(float(span["size"]), 4)] += len(span["text"])
    original_size = counts.most_common(1)[0][0]
    caption = first.startswith(("Figure ", "Table "))
    bold = heading or caption or first.startswith("Chapter ") or original_size > 20
    face = fonts[bold]
    # AUTOSAR uses these delimiters for requirement prose. Use supported
    # brackets if the selected font cannot render the original delimiters.
    for delimiter, fallback in (("⌈", "［"), ("⌋", "］")):
        if not face.has_glyph(ord(delimiter)):
            text = text.replace(delimiter, fallback)
    unsupported = sorted({c for c in text if not c.isspace() and not face.has_glyph(ord(c))})
    if unsupported:
        return None, "font lacks characters: " + "".join(unsupported)
    table_cell = block.get("cell_right") is not None
    source_boxes = [fitz.Rect(line["bbox"]) for line in chosen]
    box = _union(source_boxes)
    # Adjacent table lines can share the outer edge of their font boxes.
    # Redact through the glyph interior and keep the full layout height.
    redacts = [rect + (0, 1, 0, -1) for rect in source_boxes] if table_cell else source_boxes
    # Other source lines, including a preserved heading number, form hard
    # boundaries. Even a failed neighbouring translation remains safe.
    others = [fitz.Rect(line["bbox"]) for b in record["blocks"]
              for i, line in enumerate(b.get("lines", []))
              if not (b["id"] == block["id"] and i in indices)]
    if any(_overlap(r, other, .02) for r in redacts for other in others):
        return None, "source redaction would intersect unselected text"
    if table_cell:
        others = [rect + (0, 1, 0, -1) if rect.height > 2 else rect for rect in others]
    if any(_overlap(box, rect) for rect in protected):
        return None, "source text intersects a protected image or graphic"
    if any(_overlap(box, rect) for rect in reserved):
        return None, "translation overlaps another planned block"
    content_right = max((b["bbox"][2] for b in record["blocks"]
                         if 40 < b["bbox"][1] < page.rect.height - 40), default=box.x1)
    right = min(page.rect.width - max(10.0, box.x0 if box.x0 < 65 else 20.0), content_right)
    if block.get("cell_right") is not None:
        right = min(right, block["cell_right"] - 1.0)
    for obstacle in others + protected + reserved:
        if min(box.y1, obstacle.y1) - max(box.y0, obstacle.y0) > .15 and obstacle.x0 >= box.x1 - .15:
            right = min(right, obstacle.x0 - .5)
    candidates = [box]
    if not caption and right > box.x1 + .5:
        candidates.append(fitz.Rect(box.x0, box.y0, right, box.y1))
    floor = min(original_size, minimum)
    size = original_size
    while size >= floor - .001:
        for candidate in candidates:
            wrapped = wrapped_lines(text, face, size, candidate.width)
            if not wrapped:
                continue
            height = (len(wrapped) - 1) * size * 1.2 + size * (face.ascender - face.descender)
            if height > candidate.height + .1:
                continue
            if any(face.text_length(line, fontsize=size) + indent > candidate.width + .01
                   for line, indent in wrapped):
                continue
            if any(_overlap(candidate, other) for other in others + protected + reserved):
                continue
            baseline = candidate.y0 + size * face.ascender
            if heading or caption:
                baseline += max(0, candidate.height - height) / 2
            rendered = []
            for line, indent in wrapped:
                x = candidate.x0 + indent
                if caption:
                    x = candidate.x0 + (candidate.width - face.text_length(line, fontsize=size)) / 2
                rendered.append({"text": line, "x": x, "baseline": baseline})
                baseline += size * 1.2
            return {"page": decision["page"], "id": decision["id"], "text": text,
                    "rect": candidate, "redacts": redacts, "size": size,
                    "original_size": original_size, "bold": bold, "lines": rendered}, ""
        if size == floor:
            break
        size = max(floor, round(size - .2, 4))
    return None, "translation does not fit safely at the minimum font size"


def render_pdf(source: Path, output: Path, extracted: dict,
               decisions: list[dict], page_numbers: list[int] | None = None,
               min_fontsize: float = 9.0, font_regular: str | None = None,
               font_bold: str | None = None, *, extract_only: bool = False,
               overwrite: bool = False, preview: str | Path | None = None) -> dict:
    """Render translations and return a structured audit report.

    ``page_numbers`` limits translation work, not the output's page count.
    Only ``extract_only=True`` creates a selected-pages excerpt. A nonempty
    ``unresolved`` list means some requested translations remain in English.
    Validation failures prevent publication of the output entirely.
    ``preview`` explicitly requests PNGs in the given directory (up to 3 pages).
    """
    source, output = Path(source).resolve(), Path(output).resolve()
    if source == output or (output.exists() and os.path.samefile(source, output)):
        raise ValueError("Source and output must be different files")
    if output.exists() and not overwrite:
        raise FileExistsError(f"Output exists; pass overwrite=True to replace it: {output}")
    if not isinstance(min_fontsize, (float, int)) or min_fontsize <= 0:
        raise ValueError("min_fontsize must be positive")
    if isinstance(extracted, list):
        records = {p["page"]: p for p in extracted}
        expected_hash = None
    else:
        records = {p["page"]: p for p in extracted["pages"]}
        expected_hash = extracted.get("source_sha256")
    if expected_hash:
        digest = hashlib.sha256()
        with source.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        if digest.hexdigest() != expected_hash:
            raise ValueError("Source PDF changed after extraction; extract it again")
    paths = _font_paths(font_regular, font_bold)
    fonts = {key: fitz.Font(fontfile=value) for key, value in paths.items()}
    report = {"translated_blocks": 0, "unresolved": [], "font_reductions": [],
              "validation_errors": [], "pages": 0, "source_pages": 0,
              "saved": False, "output": str(output), "complete": False}
    with fitz.open(source) as doc:
        if doc.needs_pass:
            raise ValueError("Encrypted PDF requires authentication before translation")
        count = len(doc)
        selected = set(records) if page_numbers is None else set(page_numbers)
        if any(not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= count for n in selected):
            raise ValueError(f"Page numbers must be between 1 and {count}")
        if extract_only and not selected:
            raise ValueError("Cannot create an empty excerpt")
        report["source_pages"] = count
        report["pages"] = len(selected) if extract_only else count
        grouped: dict[int, list[dict]] = {}
        seen = set()
        for decision in decisions:
            key = (decision.get("page"), decision.get("id"))
            if key in seen:
                raise ValueError(f"Duplicate decision: {key}")
            seen.add(key)
            if decision.get("action") not in {"translate", "keep"}:
                raise ValueError(f"Invalid action for {key}")
            if decision["page"] not in selected or decision["action"] == "keep":
                continue
            grouped.setdefault(decision["page"], []).append(decision)
        plans: list[dict] = []
        for number, jobs in sorted(grouped.items()):
            record = records.get(number)
            if record is None:
                for decision in jobs:
                    report["unresolved"].append({"page": number, "id": decision["id"], "reason": "page was not extracted"})
                continue
            page = doc[number - 1]
            if page.rotation:
                for decision in jobs:
                    report["unresolved"].append({"page": number, "id": decision["id"], "reason": "rotated page requires a dedicated layout"})
                continue
            protected, reserved = _graphics(page), []
            configuration_graphics = None
            for region in record.get("protected_regions", []):
                protected.append(fitz.Rect(region.get("bbox", region) if isinstance(region, dict) else region))
            for decision in jobs:
                source_block = next((b for b in record["blocks"] if b["id"] == decision["id"]), {})
                obstacles = protected
                if source_block.get("reason") == "configuration-cell":
                    if configuration_graphics is None:
                        configuration_graphics = _graphics(page, allow_background=True)
                    obstacles = configuration_graphics
                plan, reason = _plan(page, record, decision, fonts, float(min_fontsize), obstacles, reserved)
                if plan is None:
                    report["unresolved"].append({"page": number, "id": decision["id"], "reason": reason})
                else:
                    plans.append(plan)
                    source_block = next(b for b in record["blocks"] if b["id"] == decision["id"])
                    rect = plan["rect"]
                    if source_block.get("cell_right") is not None:
                        # Table font boxes may overlap by less than a point at
                        # adjacent baselines. Reserve their glyph interiors.
                        rect = rect + (0, 1, 0, -1)
                    reserved.append(rect)
                    if plan["size"] < plan["original_size"] - .01:
                        report["font_reductions"].append({"page": number, "id": decision["id"],
                                                          "from": plan["original_size"], "to": plan["size"]})
        if not plans:
            report["validation_errors"].append("No translated text could be placed in the PDF")
            return report
        # No redactions occur until every requested block has been planned.
        if extract_only:
            output_pages = sorted(selected)
            _select_excerpt(doc, output_pages)
            mapping = {number: i for i, number in enumerate(output_pages)}
        else:
            mapping = {number: number - 1 for number in selected}
        original_toc = doc.get_toc()
        expected_links: dict[int, list[dict]] = {}
        for number in sorted({p["page"] for p in plans}):
            page = doc[mapping[number]]
            expected_links[number] = page.get_links()
            jobs = [p for p in plans if p["page"] == number]
            for plan in jobs:
                for rect in plan["redacts"]:
                    page.add_redact_annot(rect, fill=None, cross_out=False)
            page.apply_redactions(images=0, graphics=0, text=0)
            for plan in jobs:
                for line in plan["lines"]:
                    if not line["text"]:
                        continue
                    page.insert_text((line["x"], line["baseline"]), line["text"],
                                     fontfile=paths[plan["bold"]],
                                     fontname="YTMZhBold" if plan["bold"] else "YTMZhRegular",
                                     fontsize=plan["size"], color=(0, 0, 0), overlay=True)
            _restore_links(page, expected_links[number])
        output.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix="." + output.stem + ".", suffix=".pdf", dir=output.parent)
        os.close(fd)
        temp_path = Path(temporary)
        try:
            # Keep original font objects: no FontTools dependency, no CFF
            # glyph-renumbering risk, and no changes to unmodified pages.
            doc.save(temp_path, garbage=3, deflate=True)
            with fitz.open(temp_path) as saved:
                if len(saved) != report["pages"]:
                    report["validation_errors"].append("Output page count changed unexpectedly")
                if saved.get_toc() != original_toc:
                    report["validation_errors"].append("Bookmarks changed unexpectedly")
                for number in sorted({p["page"] for p in plans}):
                    page = saved[mapping[number]]
                    text = _normalise(page.get_text())
                    for plan in [p for p in plans if p["page"] == number]:
                        if _normalise(plan["text"]) not in text:
                            report["validation_errors"].append({"page": number, "id": plan["id"],
                                                                 "reason": "translated text failed extraction check"})
                    if Counter(_link_key(x) for x in page.get_links()) != Counter(_link_key(x) for x in expected_links[number]):
                        report["validation_errors"].append({"page": number, "reason": "links changed unexpectedly"})
                sample = sorted({p["page"] for p in plans})
                sample = [sample[i] for i in sorted({0, len(sample) // 2, len(sample) - 1})] if sample else []
                for number in sample:
                    pix = saved[mapping[number]].get_pixmap(matrix=fitz.Matrix(1, 1), alpha=False)
                    if not pix.width or not pix.height:
                        report["validation_errors"].append({"page": number, "reason": "render failed"})
                    if preview is not None:
                        preview_path = Path(preview).resolve()
                        preview_path.mkdir(parents=True, exist_ok=True)
                        pix.save(preview_path / f"page_{number:04d}.png")
            if report["validation_errors"]:
                return report
            if output.exists() and not overwrite:
                raise FileExistsError(f"Output appeared during rendering: {output}")
            # Windows requires write access to flush the file to disk.
            with temp_path.open("r+b") as stream:
                os.fsync(stream.fileno())
            os.replace(temp_path, output)
            report["saved"] = True
            report["translated_blocks"] = len(plans)
            report["complete"] = not report["unresolved"]
        finally:
            temp_path.unlink(missing_ok=True)
    return report
