# step3_parse_posts.py
import argparse
import json
import re
from pathlib import Path
from bs4 import BeautifulSoup

RE_FLOOR = re.compile(r"^\d+楼$")
RE_TIME = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$")

TIEBA_BASE = "https://tieba.baidu.com"

def normalize_tieba_url(href: str) -> str:
    href = (href or "").strip()
    if not href:
        return ""
    if href.startswith("http://") or href.startswith("https://"):
        return href
    if href.startswith("/"):
        return TIEBA_BASE + href
    # rare case: no leading slash
    return TIEBA_BASE + "/" + href

def is_verify_page(soup: BeautifulSoup) -> bool:
    title = (soup.title.get_text(strip=True) if soup.title else "")
    return ("安全验证" in title) or ("百度安全验证" in title)


def parse_posts(html: str, thread_id: str, limit: int | None = None):
    """
    Parse posts from a Tieba thread HTML.

    Returns:
      {
        "verify": bool,
        "found_blocks": int,
        "posts": [ {thread_id, post_id, author, floor, time, content_text, images}, ... ]
      }
    """
    soup = BeautifulSoup(html, "lxml")

    if is_verify_page(soup):
        return {"verify": True, "posts": [], "found_blocks": 0}

    post_divs = soup.select("div.l_post.j_l_post")
    posts = []

    for div in post_divs:
        pid = div.get("data-pid", "").strip()

        author_el = div.select_one("a.p_author_name")
        author = author_el.get_text(strip=True) if author_el else ""

        author_href = author_el.get("href", "") if author_el else ""
        author_url = normalize_tieba_url(author_href)

        # floor + time live in span.tail-info
        floor = ""
        ts = ""
        for sp in div.select("span.tail-info"):
            t = sp.get_text(" ", strip=True)
            if not floor and RE_FLOOR.match(t):
                floor = t
            elif not ts and RE_TIME.match(t):
                ts = t

        content_el = div.select_one("div.d_post_content.j_d_post_content")
        content_text = content_el.get_text("\n", strip=True) if content_el else ""

        posts.append({
            "thread_id": thread_id,
            "post_id": pid,
            "author": author,
            "author_url": author_url,
            "floor": floor,
            "time": ts,
            "content_text": content_text,
        })

        if limit and len(posts) >= limit:
            break

    return {"verify": False, "posts": posts, "found_blocks": len(post_divs)}


def save_jsonl(posts: list[dict], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        for p in posts:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--infile", required=True)
    ap.add_argument("--thread_id", required=True)
    ap.add_argument("--limit", type=int, default=15, help="how many posts to print (preview)")
    ap.add_argument("--out", default="", help="optional: output JSONL file path")
    args = ap.parse_args()

    html = Path(args.infile).read_text(encoding="utf-8", errors="ignore")

    # Parse ALL posts for saving (no limit)
    res_all = parse_posts(html, thread_id=args.thread_id, limit=None)
    if res_all.get("verify"):
        print("[VERIFY?] True (security verification page)")
        return

    # Parse limited posts just for preview printing
    res_preview = parse_posts(html, thread_id=args.thread_id, limit=args.limit)

    print(f"[DEBUG] found_post_blocks={res_all.get('found_blocks', 0)}")
    print(f"[POSTS] {len(res_all['posts'])} total (showing up to {args.limit})")

    for p in res_preview["posts"]:
        txt = p["content_text"].replace("\n", " ").strip()
        if len(txt) > 60:
            txt = txt[:57] + "..."
        print(f"{p['post_id']}\t{p['floor']}\t{p['time']}\t{p['author']}\t{p['author_url']}\t{txt}")

    if args.out:
        out_path = Path(args.out)
        save_jsonl(res_all["posts"], out_path)
        print(f"[SAVED] {out_path} lines={len(res_all['posts'])}")


if __name__ == "__main__":
    main()
