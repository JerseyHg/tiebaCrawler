import argparse
import re

VERIFY_MARKERS = ["百度安全验证", "安全验证", "验证码", "seccaptcha", "BIOC_OPTIONS"]

def extract_title(html_text: str) -> str:
    m = re.search(r"<title[^>]*>(.*?)</title>", html_text, flags=re.I | re.S)
    return (m.group(1).strip() if m else "")

def looks_like_verification(html_text: str) -> bool:
    t = html_text.lower()
    return any(m.lower() in t for m in VERIFY_MARKERS)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--infile", required=True)
    args = ap.parse_args()

    html_text = open(args.infile, "r", encoding="utf-8", errors="replace").read()
    title = extract_title(html_text)
    is_verify = looks_like_verification(html_text)

    print(f"[TITLE] {title if title else '(none)'}")
    print(f"[VERIFY?] {is_verify}")
    if is_verify:
        raise SystemExit(2)

if __name__ == "__main__":
    main()
