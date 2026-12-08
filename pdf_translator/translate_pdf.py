# 在 PowerShell 中复制以下命令，去掉每行开头的 #。
# Set-Location 'C:\Users\23733\Desktop\work\MotorDemo\DengFOC_Lib'
# $pdfScript = '.\pdf_translator\translate_pdf.py'
# $pdfSource = 'C:\Users\23733\Downloads\YTM32B1HB0x.pdf'
#
# 试跑指定页面。--pages 使用原 PDF 页序，支持 '57,70,1723-1724'。
# --excerpt 只输出指定页。--overwrite 覆盖同名试跑文件。
# python $pdfScript $pdfSource '.\output\pdf\YTM32B1HB0x_试跑.pdf' --pages '1723-1724' --excerpt --model gpt-6-luna --reasoning low --workers 4 --overwrite
#
# 处理整本，并导入之前完成的首批 50 页译文。
# python $pdfScript $pdfSource '.\output\pdf\YTM32B1HB0x_中文正文.pdf' --model gpt-6-luna --reasoning low --workers 4 --reuse '.\tmp\pdfs\ytm_zh_batch01'

"""Batch technical PDF translation using the configured Codex CLI."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from time import monotonic

from gpt_backend import BackendError, CodexBackend, InvalidLineRanges
from pdf_extract import extract_pages
from pdf_layout import render_pdf


def parse_pages(value):
    pages = set()
    try:
        for part in value.split(","):
            start, sep, end = part.partition("-")
            first, last = int(start), int(end if sep else start)
            if not 1 <= first <= last <= 100000:
                raise ValueError
            pages.update(range(first, last + 1))
    except ValueError:
        raise argparse.ArgumentTypeError("Use PDF pages such as 57-61,70") from None
    return sorted(pages)


def batches(items, size):
    batch, chars = [], 0
    for item in items:
        length = len(item["text"])
        if batch and (len(batch) >= size or chars + length > 7000):
            yield batch
            batch, chars = [], 0
        batch.append(item)
        chars += length
    if batch:
        yield batch


def run(args):
    started = monotonic()
    source, output = args.source.resolve(), args.output.resolve()
    if source == output or (output.exists() and source.samefile(output)):
        raise ValueError("输入与输出必须是不同文件")
    if output.exists() and not args.overwrite:
        raise FileExistsError(f"输出文件已存在：{output}")
    cache = (args.cache or source.with_suffix(".translation.sqlite3")).resolve()
    for path in (source, output):
        if cache == path or (cache.exists() and path.exists() and cache.samefile(path)):
            raise ValueError("缓存路径必须与输入及输出不同")
    print("正在扫描 PDF…", flush=True)
    extracted = extract_pages(source, args.pages)
    pending, targets, decisions = {}, defaultdict(list), []
    # Translation rules are unchanged. Keep the original cache namespace
    # across retry-only changes, independent of source-file line endings.
    namespace = (extracted["source_sha256"], args.model, args.reasoning,
                 "e55823cf9984422ad73d15212c82334405de644dfd864fb7efae56f759c61e7e")
    for page in extracted["pages"]:
        for block in page["blocks"]:
            if not block["candidate"]:
                continue
            lines = ["".join(span["text"] for span in line["spans"])
                     for line in block["lines"]]
            item = {"text": block["text"], "lines": lines, "category": block["reason"]}
            key_data = json.dumps([namespace, item], ensure_ascii=False)
            key = hashlib.sha256(key_data.encode()).hexdigest()
            targets[key].append((page["page"], block["id"]))
            if key not in pending:
                pending[key] = {"id": str(len(pending)), **item}

    def add_decisions(key, result):
        for page, block in targets[key]:
            decisions.append({**result, "page": page, "id": block})

    with closing(sqlite3.connect(cache)) as db:
        db.execute("CREATE TABLE IF NOT EXISTS translations (key TEXT PRIMARY KEY, result TEXT NOT NULL)")
        if args.reuse:
            # Prior hand-reviewed files use the same source block coordinates.
            by_location = {loc: key for key, locations in targets.items() for loc in locations}
            for file in args.reuse.glob("*translations*.json"):
                data = json.loads(file.read_text(encoding="utf-8"))
                for row in data["translations"]:
                    key = by_location.get((row["page"], row["id"]))
                    if key:
                        result = {"action": "translate", "zh": row["zh"],
                                  "line_indices": row.get("line_indices"), "reason": ""}
                        db.execute("INSERT OR IGNORE INTO translations VALUES (?, ?)",
                                   (key, json.dumps(result, ensure_ascii=False)))
            db.commit()
        for key in list(pending):
            stored = db.execute("SELECT result FROM translations WHERE key=?", (key,)).fetchone()
            if stored:
                add_decisions(key, json.loads(stored[0]))
                del pending[key]
        keys = {item["id"]: key for key, item in pending.items()}
        work = list(batches(pending.values(), args.batch_size))
        print(f"待翻译或分类 {len(pending)} 个不同文字块，共 {len(work)} 批", flush=True)
        if work:
            total = len(targets)
            completed = total - len(pending)
            interactive = sys.stdout.isatty()

            def show_progress():
                filled = completed * 24 // total
                bar = "#" * filled + "-" * (24 - filled)
                percent = completed * 100 // total
                print(f"翻译 [{bar}] {percent:3d}%  {completed}/{total} 个文字块",
                      end="\r" if interactive else "\n", flush=True)

            with TemporaryDirectory(prefix="pdf-codex-") as directory:
                backend = CodexBackend(model=args.model, reasoning=args.reasoning,
                                       timeout=args.timeout, workdir=Path(directory))
                with ThreadPoolExecutor(max_workers=args.workers) as pool:
                    futures = [pool.submit(backend.translate_batch, batch) for batch in work]
                    failures = []
                    try:
                        show_progress()
                        for future in as_completed(futures):
                            try:
                                results = future.result()
                            except BackendError as exc:
                                results = exc.rows if isinstance(exc, InvalidLineRanges) else getattr(exc, "partial_rows", [])
                                failed_pages = sorted({page for item_id in getattr(exc, "invalid", {})
                                                       for page, _ in targets[keys[item_id]]})
                                location = f"（原 PDF 页码 {failed_pages}）" if failed_pages else ""
                                failures.append(f"{exc}{location}")
                            for result in results:
                                key = keys[result.pop("id")]
                                db.execute("INSERT OR REPLACE INTO translations VALUES (?, ?)",
                                           (key, json.dumps(result, ensure_ascii=False)))
                                add_decisions(key, result)
                            db.commit()
                            completed += len(results)
                            show_progress()
                    finally:
                        if interactive:
                            print(flush=True)
                        for future in futures:
                            future.cancel()
                    if failures:
                        raise RuntimeError("\n".join(failures) + "\n已保存通过校验的译文，可用原命令续跑。")
        elif targets:
            print(f"翻译 [{'#' * 24}] 100%  {len(targets)}/{len(targets)} 个文字块（缓存）",
                  flush=True)
    print("正在排版并检查输出 PDF…", flush=True)
    report = render_pdf(source, output, extracted, decisions, page_numbers=args.pages,
                        extract_only=args.excerpt, overwrite=args.overwrite)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"耗时 {monotonic() - started:.1f} 秒")
    return 2 if report.get("unresolved") or report.get("validation_errors") else 0


def main():
    parser = argparse.ArgumentParser(description="调用现有 Codex GPT 批量翻译 PDF 正文")
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--pages", type=parse_pages, help="PDF 页码，如 57-61,70")
    parser.add_argument("--excerpt", action="store_true", help="仅输出选定页面")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--batch-size", type=int, default=24)
    parser.add_argument("--timeout", type=float, default=180)
    parser.add_argument("--model", default="gpt-6-luna",
                        help="Codex 翻译模型（默认：gpt-6-luna）")
    parser.add_argument("--reasoning", default="low")
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--reuse", type=Path, help="从同一原 PDF 的人工译文目录导入")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    if min(args.workers, args.batch_size, args.timeout) <= 0:
        parser.error("并发数、批大小和超时须大于零")
    if args.excerpt and args.pages is None:
        parser.error("--excerpt 需要 --pages")
    try:
        return run(args)
    except (OSError, RuntimeError, ValueError, sqlite3.Error) as exc:
        parser.exit(1, f"处理失败：{exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
