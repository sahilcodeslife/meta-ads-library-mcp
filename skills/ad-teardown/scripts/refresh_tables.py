"""refresh_tables.py ANALYSIS_DIR

Fills or refreshes the per-format ad table in every breakdowns/<LETTER>-*.md from module_table.csv:
  - a "<!-- ADS_TABLE -->" placeholder line is replaced by the table;
  - an existing table whose header starts "| # | Ad | Days |" is replaced in place.
Columns: rank, ad (Ad Library link), days, impression rank, ads in card, length, module sequence with start
times, transcript source (own / same video / identical audio). Re-run after any change to the module map.
"""
import csv, os, re, sys

A = sys.argv[1]
rows = list(csv.DictReader(open(os.path.join(A, "module_table.csv"))))
HEAD = "| # | Ad | Days | Impr rank | Ads in card | Length | Module sequence (start) | Transcript |\n|---|---|---|---|---|---|---|---|"


def table(f):
    out = [HEAD]
    for r in rows:
        if r["format"] != f:
            continue
        via = "" if r["via"] == "own" else f" ({r['via']} as {r['transcript'][3:]})"
        out.append(f"| {r['rank']} | [{r['library_id']}](https://www.facebook.com/ads/library/?id={r['library_id']}) | "
                   f"{r['days']} | {r['impr_rank']} | {r['collation']} | {r['video_s']}s | "
                   f"{r['timing'].replace(' > ', ' → ')} | {r['transcript']}{via} |")
    return "\n".join(out)


d = os.path.join(A, "breakdowns")
for fn in sorted(os.listdir(d)):
    m = re.match(r"([A-Z])-.*\.md$", fn)
    if not m:
        continue
    p = os.path.join(d, fn)
    s = open(p).read()
    t = table(m.group(1))
    if "<!-- ADS_TABLE -->" in s:
        new = s.replace("<!-- ADS_TABLE -->", t)
    else:
        new = re.sub(r"\| # \| Ad \| Days \|.*?\n(?:\|.*\n?)+", t + "\n", s, count=1)
    if new != s:
        open(p, "w").write(new)
    print(f"{fn}: {t.count(chr(10)) - 1} ads{' (updated)' if new != s else ''}")
