import argparse
import re
from lxml import html

PAGELET_ID = "pagelet_html_frs-list/pagelet/thread_list"

# Extract HTML inside: <code ... id="...thread_list"...><!--  ...  --></code>
RE_PAGELET = re.compile(
    r'<code[^>]+id=[\'"]' + re.escape(PAGELET_ID) + r'[\'"][^>]*><!--(.*?)--></code>',
    flags=re.S | re.I
)

# Fallback: any code whose id contains "thread_list"
RE_FALLBACK = re.compile(
    r'<code[^>]+id=[\'"][^\'"]*thread_list[^\'"]*[\'"][^>]*><!--(.*?)--></code>',
    flags=re.S | re.I
)


def extract_thread_list_block(raw_html: str) -> str:
    m = RE_PAGELET.search(raw_html)
    if m:
        return m.group(1)

    # fallback scan: pick the block that actually contains <ul id="thread_list"
    for m2 in RE_FALLBACK.finditer(raw_html):
        block = m2.group(1)
        if 'id="thread_list"' in block or "id='thread_list'" in block:
            return block

    return ""


def parse_threads_from_block(block_html: str):
    if not block_html.strip():
        return []

    doc = html.fromstring(block_html)

    # li nodes with class containing j_thread_list
    lis = doc.xpath('//li[contains(@class,"j_thread_list")]')

    threads = []
    for li in lis:
        # title link
        a = li.xpath('.//a[contains(@class,"j_th_tit")]')
        if not a:
            continue

        title = a[0].text_content().strip()
        href = (a[0].get("href") or "").strip()
        tid = (li.get("data-tid") or "").strip()

        # fallback: parse tid from /p/<tid>
        if not tid:
            mm = re.search(r"/p/(\d+)", href)
            tid = mm.group(1) if mm else ""

        if tid:
            threads.append((tid, title, href))

    # de-dup by tid
    seen = set()
    out = []
    for tid, title, href in threads:
        if tid in seen:
            continue
        seen.add(tid)
        out.append((tid, title, href))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--infile", required=True)
    ap.add_argument("--limit", type=int, default=20)
    args = ap.parse_args()

    raw = open(args.infile, "r", encoding="utf-8", errors="ignore").read()

    # quick guard: if it’s a captcha page, stop
    if "百度安全验证" in raw:
        print("[THREADS] 0 total (captcha/verification HTML)")
        return

    block = extract_thread_list_block(raw)
    print(f"[DEBUG] extracted_block_len={len(block)}")  # should be large (>10k)

    threads = parse_threads_from_block(block)
    print(f"[THREADS] {len(threads)} total")

    for tid, title, href in threads[: args.limit]:
        url = "https://tieba.baidu.com" + href if href.startswith("/") else href
        print(f"{tid}\t{title}\t{url}")


if __name__ == "__main__":
    main()
