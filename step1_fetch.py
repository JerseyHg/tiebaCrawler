import argparse
import os
import random
import re
import time
from urllib.parse import quote

import requests

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120 Safari/537.36"
)

VERIFY_MARKERS = ["安全验证", "验证码", "请输入验证码", "seccaptcha", "bioc", "verify", "开启JavaScript"]


def build_forum_list_url(bar: str, page_index: int) -> str:
    pn = page_index * 50
    # add ie=utf-8 (harmless, often used by Tieba URLs)
    return f"https://tieba.baidu.com/f?kw={quote(bar)}&pn={pn}&ie=utf-8"


def extract_title(html_text: str) -> str:
    m = re.search(r"<title[^>]*>(.*?)</title>", html_text, flags=re.I | re.S)
    if not m:
        return ""
    return re.sub(r"\s+", " ", m.group(1)).strip()


def looks_like_verification(html_text: str) -> bool:
    t = html_text.lower()
    return any(m.lower() in t for m in VERIFY_MARKERS)


def fetch_once(url: str, timeout: int = 20):
    sess = requests.Session()
    sess.headers.update(
        {
            "User-Agent": UA,
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }
    )

    resp = sess.get(url, timeout=timeout, allow_redirects=True)

    # Always decode body so we can inspect it (even if 403)
    resp.encoding = resp.apparent_encoding or "utf-8"
    text = resp.text

    return resp.status_code, resp.url, resp.encoding, text


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bar", help='Tieba name (kw), e.g. "gay吧"')
    ap.add_argument("--page", type=int, default=0)
    ap.add_argument("--url", help="optional: fetch a raw url directly")
    ap.add_argument("--out", default="data/raw.html")
    ap.add_argument("--timeout", type=int, default=20)
    ap.add_argument("--delay", type=float, default=1.2)
    ap.add_argument("--jitter", type=float, default=1.0)
    args = ap.parse_args()

    if args.url:
        url = args.url
    else:
        if not args.bar:
            raise SystemExit("Provide --bar or --url")
        url = build_forum_list_url(args.bar, args.page)

    time.sleep(args.delay + random.random() * args.jitter)

    code, final_url, encoding, html_text = fetch_once(url, timeout=args.timeout)

    title = extract_title(html_text)
    is_verify = looks_like_verification(html_text)

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(html_text)

    print(f"[HTTP] {code} {final_url}")
    print(f"[ENC] {encoding}")
    print(f"[TITLE] {title if title else '(no title found)'}")
    print(f"[VERIFY?] {is_verify}")
    print(f"[SAVED] {args.out}")
    print("[PREVIEW] first 300 chars:")
    print(html_text[:300].replace("\n", " ") + " ...")

    # Decision output (no bypass attempts)
    if is_verify:
        print("\n[STOP] This looks like a verification/captcha page.")
        print("We will NOT automate around this. Next step: use a browser-saved HTML for parsing practice.")
    elif code != 200:
        print("\n[STOP] Non-200 but not obviously captcha.")
        print("Next step: check if the same URL loads in your normal browser on the same network.")
    else:
        print("\n[OK] We can fetch the page normally. Next step: parse thread list from this saved HTML.")


if __name__ == "__main__":
    main()
