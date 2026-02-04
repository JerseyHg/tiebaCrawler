import argparse
import csv
from pathlib import Path
from urllib.parse import quote

TIEBA_BASE = "https://tieba.baidu.com/f"

def build_forum_url(kw: str, pn: int) -> str:
    # Tieba forum list uses pn as offset: 0, 50, 100...
    # ie=utf-8 is fine.
    kw_enc = quote(kw, safe="")
    return f"{TIEBA_BASE}?kw={kw_enc}&ie=utf-8&pn={pn}"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kw", required=True, help='forum keyword, e.g. "gay" or "gay吧"')
    ap.add_argument("--pages", type=int, default=3, help="how many pages to generate (pn step is 50)")
    ap.add_argument("--start_pn", type=int, default=0, help="start pn offset, usually 0")
    ap.add_argument("--out", default="data/forum_plan.csv")
    ap.add_argument("--outdir", default="data")
    args = ap.parse_args()

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    rows = []
    for i in range(args.pages):
        pn = args.start_pn + i * 50
        url = build_forum_url(args.kw, pn)
        outfile = str(outdir / f"forum_{args.kw}_pn{pn}.html")
        rows.append({"url": url, "outfile": outfile})

    with out_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["url", "outfile"])
        w.writeheader()
        w.writerows(rows)

    print(f"[SAVED] {out_path} tasks={len(rows)}")
    for r in rows:
        print(f"- {r['url']} -> {r['outfile']}")

if __name__ == "__main__":
    main()
