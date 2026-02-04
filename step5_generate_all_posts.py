from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path
from typing import Iterable

from step3_parse_posts import parse_posts  # your working parser


RE_OUTFILE_TID = re.compile(r"thread_(\d+)_p(\d+)\.html$", re.I)


def load_tasks_from_plan(plan_csv: Path) -> list[dict]:
    """
    Load rows from download_plan.csv.
    Expected columns: url, outfile, thread_id, pn (title optional)
    """
    with plan_csv.open("r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    tasks = []
    for r in rows:
        outfile = (r.get("outfile") or "").strip()
        if not outfile:
            continue

        # thread_id may exist as a column, else infer from outfile name
        tid = (r.get("thread_id") or "").strip()
        pn = (r.get("pn") or "").strip()

        if not tid:
            m = RE_OUTFILE_TID.search(Path(outfile).name)
            if m:
                tid = m.group(1)
                pn = pn or m.group(2)

        tasks.append(
            {
                "thread_id": tid,
                "pn": int(pn) if str(pn).isdigit() else None,
                "outfile": outfile,
            }
        )
    return tasks


def iter_html_files_from_plan(tasks: list[dict], plan_dir: Path):
    """
    Yield (thread_id, html_path) in plan order.

    Resolution strategy:
    1) absolute path -> use it
    2) try CWD/outfile (handles 'data\\runs\\...' style)
    3) try plan_dir/outfile
    4) try plan_dir.parent/outfile (sometimes relative to run root)
    """
    cwd = Path.cwd()

    for t in tasks:
        tid = (t.get("thread_id") or "").strip()
        outfile = (t.get("outfile") or "").strip()
        if not tid or not outfile:
            continue

        p = Path(outfile)
        if p.is_absolute():
            yield tid, p
            continue

        cand1 = cwd / p
        if cand1.exists():
            yield tid, cand1
            continue

        cand2 = plan_dir / p
        if cand2.exists():
            yield tid, cand2
            continue

        cand3 = plan_dir.parent / p
        if cand3.exists():
            yield tid, cand3
            continue

        # fallback (keeps behavior deterministic)
        yield tid, cand1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/all_posts.jsonl", help="output JSONL path")
    ap.add_argument("--ids", nargs="*", default=[], help="thread ids (optional if --plan is used)")
    ap.add_argument("--indir", default="data", help="folder with thread_<tid>_pN.html (used if no --plan)")
    ap.add_argument("--plan", default="", help="download_plan.csv path (recommended)")
    ap.add_argument("--stop_on_verify", action="store_true", help="stop if any page is captcha HTML")
    args = ap.parse_args()

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    seen: set[str] = set()
    total_written = 0

    # ---- Mode A: plan-driven (recommended) ----
    if args.plan:
        plan_path = Path(args.plan)
        tasks = load_tasks_from_plan(plan_path)
        plan_dir = plan_path.parent

        print(f"[PLAN] {plan_path} tasks={len(tasks)}")

        with out_path.open("w", encoding="utf-8") as out:
            for tid, html_file in iter_html_files_from_plan(tasks, plan_dir):
                if not html_file.exists():
                    print(f"[MISS] {html_file}")
                    continue

                html_text = html_file.read_text(encoding="utf-8", errors="ignore")
                res = parse_posts(html_text, thread_id=tid, limit=None)

                if res.get("verify"):
                    msg = f"[VERIFY] {html_file} looks like captcha/verification HTML"
                    if args.stop_on_verify:
                        print("[STOP] " + msg)
                        print(f"[DONE] output={out_path} lines={total_written}")
                        return
                    else:
                        print("[SKIP] " + msg)
                        continue

                posts = res.get("posts", [])
                if not posts:
                    print(f"[SKIP] {html_file} parsed 0 posts")
                    continue

                new_cnt = 0
                for p in posts:
                    pid = str(p.get("post_id", "")).strip()
                    key = f"pid:{pid}" if pid else (
                        f"fb:{tid}|{p.get('floor')}|{p.get('time')}|{p.get('author')}|{str(p.get('content_text',''))[:50]}"
                    )
                    if key in seen:
                        continue
                    seen.add(key)
                    out.write(json.dumps(p, ensure_ascii=False) + "\n")
                    new_cnt += 1

                total_written += new_cnt
                print(f"[FILE] tid={tid} file={html_file.name} parsed={len(posts)} new={new_cnt} total={total_written}")

        print(f"[DONE] output={out_path} lines={total_written}")
        return

    # ---- Mode B: ids + folder scan (fallback) ----
    indir = Path(args.indir)
    if not args.ids:
        raise SystemExit("Provide --plan data/download_plan.csv OR --ids <tid...>")

    def find_thread_pages(tid: str) -> list[Path]:
        files = list(indir.glob(f"thread_{tid}_p*.html"))
        def key(p: Path):
            m = re.search(r"_p(\d+)\.html$", p.name, flags=re.I)
            return int(m.group(1)) if m else 999999
        return sorted(files, key=key)

    with out_path.open("w", encoding="utf-8") as out:
        for tid in args.ids:
            pages = find_thread_pages(tid)
            if not pages:
                print(f"[MISS] tid={tid} no files found in {indir}")
                continue

            tid_written = 0
            for html_file in pages:
                html_text = html_file.read_text(encoding="utf-8", errors="ignore")
                res = parse_posts(html_text, thread_id=tid, limit=None)

                if res.get("verify"):
                    msg = f"[VERIFY] {html_file} looks like captcha/verification HTML"
                    if args.stop_on_verify:
                        print("[STOP] " + msg)
                        print(f"[DONE] output={out_path} lines={total_written}")
                        return
                    else:
                        print("[SKIP] " + msg)
                        continue

                posts = res.get("posts", [])
                if not posts:
                    continue

                new_cnt = 0
                for p in posts:
                    pid = str(p.get("post_id", "")).strip()
                    key = f"pid:{pid}" if pid else (
                        f"fb:{tid}|{p.get('floor')}|{p.get('time')}|{p.get('author')}|{str(p.get('content_text',''))[:50]}"
                    )
                    if key in seen:
                        continue
                    seen.add(key)
                    out.write(json.dumps(p, ensure_ascii=False) + "\n")
                    new_cnt += 1

                tid_written += new_cnt
                total_written += new_cnt

            print(f"[TID DONE] tid={tid} pages={len(pages)} written={tid_written}")

    print(f"[DONE] output={out_path} lines={total_written}")


if __name__ == "__main__":
    main()
