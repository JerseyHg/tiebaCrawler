import argparse
import csv
import json
import re
from pathlib import Path
from lxml import html

TIEBA_BASE = "https://tieba.baidu.com"

# forum thread list pagelet (BigPipe comment block)
RE_THREAD_PAGELET = re.compile(
    r'<code[^>]+id="pagelet_html_frs-list/pagelet/thread_list"[^>]*><!--(.*?)--></code>',
    flags=re.S | re.I
)

# thread total pages signals in p1 HTML
RE_TOTAL_PAGE_PAGEDATA = re.compile(
    r'PageData\.pager\s*=\s*\{[^}]*"total_page"\s*:\s*(\d+)',
    flags=re.S | re.I
)
RE_TOTAL_PAGE_REPLY = re.compile(
    r'回复贴，共\s*<span[^>]*class="red"[^>]*>\s*(\d+)\s*</span>\s*页',
    flags=re.S | re.I
)
RE_TOTAL_PAGE_MAXPAGE = re.compile(r'max-page="(\d+)"', flags=re.I)


def is_verify_html(raw_html: str) -> bool:
    # lightweight check; avoids importing bs4
    s = raw_html.lower()
    return ("百度安全验证" in raw_html) or ("安全验证" in raw_html) or ("seccaptcha" in s)


def extract_total_pages_from_p1(raw_html: str) -> int | None:
    # 1) Most stable: PageData.pager JSON-ish block
    m = RE_TOTAL_PAGE_PAGEDATA.search(raw_html)
    if m:
        return int(m.group(1))

    # 2) DOM-based: find the li that contains "回复贴，共" and read span.red
    try:
        doc = lxml_html.fromstring(raw_html)
        # Find any <li> whose text contains that phrase
        lis = doc.xpath("//li[contains(normalize-space(string(.)), '回复贴，共')]")
        for li in lis:
            spans = li.xpath(".//span[contains(concat(' ', normalize-space(@class), ' '), ' red ')]/text()")
            if spans:
                s = (spans[0] or "").strip()
                if s.isdigit():
                    return int(s)
    except Exception:
        pass

    # 3) Regex fallback (covers cases where DOM parsing fails)
    m = re.search(
        r'回复贴，共\s*<span[^>]*class="red"[^>]*>\s*(\d+)\s*</span>\s*页',
        raw_html,
        flags=re.S | re.I
    )
    if m:
        return int(m.group(1))

    return None


def extract_thread_list_block(raw_html: str) -> str:
    m = RE_THREAD_PAGELET.search(raw_html)
    return m.group(1) if m else ""


def parse_threads_from_forum_html(raw_html: str):
    block = extract_thread_list_block(raw_html)
    if not block.strip():
        return []

    doc = html.fromstring(block)
    lis = doc.xpath('//li[contains(@class,"j_thread_list")]')

    threads = []
    for li in lis:
        a = li.xpath('.//a[contains(@class,"j_th_tit")]')
        if not a:
            continue
        title = a[0].text_content().strip()
        href = (a[0].get("href") or "").strip()
        mm = re.search(r"/p/(\d+)", href)
        tid = mm.group(1) if mm else (li.get("data-tid") or "").strip()
        if not tid:
            continue
        url = (TIEBA_BASE + href) if href.startswith("/") else href
        threads.append({"thread_id": tid, "title": title, "url": url})

    # dedup
    seen = set()
    out = []
    for t in threads:
        if t["thread_id"] in seen:
            continue
        seen.add(t["thread_id"])
        out.append(t)
    return out


def load_threads_jsonl(path: Path):
    out = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            tid = str(obj.get("thread_id", "")).strip()
            if tid:
                out.append({
                    "thread_id": tid,
                    "title": obj.get("title", ""),
                    "url": obj.get("url", f"{TIEBA_BASE}/p/{tid}")
                })
    # dedup
    seen = set()
    res = []
    for t in out:
        if t["thread_id"] in seen:
            continue
        seen.add(t["thread_id"])
        res.append(t)
    return res


def build_thread_page_url(tid: str, pn: int) -> str:
    return f"{TIEBA_BASE}/p/{tid}?pn={pn}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--forum_html", default="", help="single forum html (legacy)")
    ap.add_argument("--threads", default="", help="threads.jsonl (recommended)")
    ap.add_argument("--limit_threads", type=int, default=0, help="0 = all")
    ap.add_argument("--outdir", default="data")
    ap.add_argument("--plan_csv", default="data/download_plan.csv")

    # NEW: exact paging based on existing p1 html
    ap.add_argument("--use_p1_total_pages", action="store_true", default=True,
                    help="use data/thread_<tid>_p1.html to detect total pages")
    ap.add_argument("--cap_pages", type=int, default=10,
                    help="hard cap pages per thread (default 10). actual pages = min(total_page, cap)")
    ap.add_argument("--if_missing_p1", choices=["only_p1", "cap"], default="only_p1",
                    help="if p1 html missing/unreadable: plan only p1 OR plan 1..cap")

    args = ap.parse_args()

    if not args.forum_html and not args.threads:
        raise SystemExit("Provide --threads data/threads.jsonl OR --forum_html data/forum_gay_pn0.html")

    if args.threads:
        threads = load_threads_jsonl(Path(args.threads))
    else:
        raw = Path(args.forum_html).read_text(encoding="utf-8", errors="ignore")
        threads = parse_threads_from_forum_html(raw)

    if args.limit_threads and args.limit_threads > 0:
        threads = threads[: args.limit_threads]

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    plan_path = Path(args.plan_csv)
    plan_path.parent.mkdir(parents=True, exist_ok=True)

    rows = []
    used_p1 = 0
    missing_p1 = 0

    for t in threads:
        tid = t["thread_id"]
        title = t.get("title", "")

        total_pages = None
        if args.use_p1_total_pages:
            p1_path = outdir / f"thread_{tid}_p1.html"
            if p1_path.exists():
                p1_html = p1_path.read_text(encoding="utf-8", errors="ignore")
                total_pages = extract_total_pages_from_p1(p1_html)
                if total_pages is not None:
                    used_p1 += 1
            else:
                missing_p1 += 1

        if total_pages is None:
            if args.if_missing_p1 == "only_p1":
                pages_to_plan = 1
            else:
                pages_to_plan = max(1, args.cap_pages)
        else:
            pages_to_plan = min(max(1, total_pages), max(1, args.cap_pages))

        for pn in range(1, pages_to_plan + 1):
            url = build_thread_page_url(tid, pn)
            outfile = str(outdir / f"thread_{tid}_p{pn}.html")
            rows.append({"thread_id": tid, "pn": pn, "url": url, "outfile": outfile, "title": title})

    with plan_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["thread_id", "pn", "url", "outfile", "title"])
        w.writeheader()
        w.writerows(rows)

    print(f"[Thread_IDs_Num] {len(threads)}")
    print(f"[More_Than_1_Page] {used_p1}  [Only_1_Page] {missing_p1}")
    print(f"[Max_Page_Num] cap_pages={args.cap_pages} if_page_number_unknown={args.if_missing_p1}")
    print(f"[All_Threads_Total_Pages_Num] {len(rows)}")
    print(f"[SAVED_Output] {plan_path}")


if __name__ == "__main__":
    main()
