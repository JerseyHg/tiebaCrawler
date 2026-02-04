from __future__ import annotations

import argparse
import csv
import os
import random
import time
from pathlib import Path

from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError


UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120 Safari/537.36"
)


def looks_like_verify(title: str, html_text: str) -> bool:
    t = (title or "") + "\n" + (html_text or "")
    t = t.lower()
    markers = [
        "百度安全验证",
        "安全验证",
        "验证码",
        "seccaptcha",
        "bioc_options",
    ]
    return any(m.lower() in t for m in markers)


def ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def read_plan(plan_csv: Path):
    with plan_csv.open("r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    # Expect columns: url, outfile (and thread_id/pn/title are fine too)
    out = []
    for r in rows:
        url = (r.get("url") or "").strip()
        outfile = (r.get("outfile") or "").strip()
        if url and outfile:
            out.append((url, Path(outfile)))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", default="data/download_plan.csv")
    ap.add_argument("--profile_dir", default="data/pw_profile", help="persistent browser profile dir")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--sleep", type=float, default=4.8, help="base delay between pages")
    ap.add_argument("--jitter", type=float, default=2.2, help="random extra delay")
    ap.add_argument("--timeout_ms", type=int, default=30000)
    args = ap.parse_args()

    plan_path = Path(args.plan)
    tasks = read_plan(plan_path)
    print(f"[PLAN] {plan_path} tasks={len(tasks)}")

    profile_dir = Path(args.profile_dir)
    profile_dir.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        # Persistent context keeps cookies/session, so you usually solve verification once.
        ctx = p.chromium.launch_persistent_context(
            user_data_dir=str(profile_dir),
            headless=False,
            viewport={"width": 1280, "height": 900},
            user_agent=UA,
            locale="zh-CN",
        )
        page = ctx.new_page()

        for i, (url, outfile) in enumerate(tasks, start=1):
            if outfile.exists() and not args.overwrite:
                print(f"[SKIP] {i}/{len(tasks)} exists: {outfile}")
                continue

            ensure_parent(outfile)
            print(f"[OPEN] {i}/{len(tasks)} {url}")
            print(f"       -> {outfile}")

            # Retry loop for verification/manual solve
            while True:
                try:
                    resp = page.goto(url, wait_until="domcontentloaded", timeout=args.timeout_ms)
                    # Small wait for scripts to settle
                    page.wait_for_timeout(1200)

                    title = page.title()

                    html_text = ""
                    if resp is not None:
                        try:
                            html_text = resp.text()
                        except Exception:
                            html_text = ""
                    if not html_text:
                        # Fallback to DOM HTML if response body isn't available
                        html_text = page.content()

                    if looks_like_verify(title, html_text):
                        print(f"[VERIFY] Detected verification page: title={title}")
                        print("Solve it manually in the opened browser window.")
                        input("After you finish verification and see the normal page, press Enter here to retry...")
                        # retry by reloading
                        continue

                    # Save
                    outfile.write_text(html_text, encoding="utf-8", errors="ignore")
                    print(f"[SAVED] {outfile} bytes={outfile.stat().st_size}")
                    break

                except PlaywrightTimeoutError:
                    print("[WARN] Timeout loading page. Retrying in 2s...")
                    time.sleep(2)

            # Polite pacing
            time.sleep(args.sleep + random.random() * args.jitter)

        ctx.close()
        print("[DONE] All tasks processed.")


if __name__ == "__main__":
    main()
