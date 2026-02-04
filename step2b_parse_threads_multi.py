import argparse
import json
import re
from pathlib import Path
from lxml import html

TIEBA_BASE = "https://tieba.baidu.com"

# Primary: the thread list pagelet is inside an HTML comment block
RE_THREAD_PAGELET = re.compile(
    r'<code[^>]+id="pagelet_html_frs-list/pagelet/thread_list"[^>]*><!--(.*?)--></code>',
    flags=re.S | re.I
)

# Fallback: any pagelet containing "thread_list"
RE_THREAD_FALLBACK = re.compile(
    r'<code[^>]+id=[\'"][^\'"]*thread_list[^\'"]*[\'"][^>]*><!--(.*?)--></code>',
    flags=re.S | re.I
)


def extract_thread_list_block(raw_html: str) -> str:
    m = RE_THREAD_PAGELET.search(raw_html)
    if m:
        return m.group(1)

    # fallback: pick the block that actually contains the thread_list ul
    best = ""
    for m2 in RE_THREAD_FALLBACK.finditer(raw_html):
        block = m2.group(1)
        if 'id="thread_list"' in block or "id='thread_list'" in block:
            return block
        # keep something with j_thread_list as a weaker fallback
        if "j_thread_list" in block and len(block) > len(best):
            best = block
    return best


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

        # thread id usually in /p/<tid>
        mm = re.search(r"/p/(\d+)", href)
        tid = mm.group(1) if mm else (li.get("data-tid") or "").strip()
        if not tid:
            continue

        url = (TIEBA_BASE + href) if href.startswith("/") else href
        threads.append({"thread_id": tid, "title": title, "url": url})

    # de-dup by thread_id
    seen = set()
    out = []
    for t in threads:
        tid = t["thread_id"]
        if tid in seen:
            continue
        seen.add(tid)
        out.append(t)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--glob", default="data/forum*.html", help='e.g. "data/forum*.html"')
    ap.add_argument("--out", default="data/threads.jsonl")
    args = ap.parse_args()

    files = sorted(Path().glob(args.glob))
    if not files:
        print(f"[STOP] no files matched: {args.glob}")
        return

    all_threads = {}
    per_file = []

    for fp in files:
        raw = fp.read_text(encoding="utf-8", errors="ignore")
        ts = parse_threads_from_forum_html(raw)
        per_file.append((fp.name, len(ts)))

        for t in ts:
            all_threads.setdefault(t["thread_id"], t)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with out_path.open("w", encoding="utf-8") as f:
        for tid in sorted(all_threads.keys(), key=lambda x: int(x)):
            f.write(json.dumps(all_threads[tid], ensure_ascii=False) + "\n")

    print(f"[FILES] {len(files)}")
    for name, cnt in per_file:
        print(f"[FILE] {name}\tthreads={cnt}")
    print(f"[THREADS] unique={len(all_threads)}")
    print(f"[SAVED] {out_path}")


if __name__ == "__main__":
    main()
