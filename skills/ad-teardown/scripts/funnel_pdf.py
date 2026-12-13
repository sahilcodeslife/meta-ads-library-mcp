"""funnel_pdf.py ANALYSIS_DIR [WALK_SUBDIR] [OUT.pdf]

One shareable PDF of a walked quiz funnel (e.g. to hand another AI or a designer as design reference):
  page 1     cover: brand, funnel URL and version, capture date, device, where the walk stopped, and the flow
             as a table (screen, type, headline);
  pages 2-3  every screen as a thumbnail grid, for the visual system at a glance;
  then       one page per screen: the screenshot as large as fits, with its full text beside it (the captures are
             phone-viewport shots, so long screens continue below the fold; the text has all of it).

Reads funnel/<WALK_SUBDIR>/ (default: the first walk folder not starting with "_") as written by
capture_funnel.py --walk: quiz.txt, quiz-NN.png, landing.png/.txt. Screen-type labels come from the REPORT.md
"## The funnel" table (first column = screen number or range like 3–5); screens without a row get none.
Default output: funnel/<brand-slug>-quiz-screens.pdf. Needs Playwright: run with $REPO/venv/bin/python -I.
"""
import datetime, html, os, re, sys, tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

A = Path(sys.argv[1]).resolve()
fdir = A / "funnel"
sub = sys.argv[2] if len(sys.argv) > 2 else next(
    d for d in sorted(os.listdir(fdir)) if not d.startswith("_") and (fdir / d / "quiz.txt").is_file())
W = fdir / sub
cfg_title = re.search(r'"title"\s*:\s*"([^"]+)"', (A / "site_config.json").read_text())
brand = cfg_title.group(1) if cfg_title else A.name
out = Path(sys.argv[3]).resolve() if len(sys.argv) > 3 else fdir / (
    re.sub(r"[^a-z0-9]+", "-", brand.lower()).strip("-") + "-quiz-screens.pdf")

# no emoji font on the Jetson: drop pictographs instead of printing tofu boxes
EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️‍]")


def clean(t):
    lines = [EMOJI.sub("", l).rstrip() for l in t.strip("\n").split("\n")]
    t = "\n".join(l for l in lines if l.strip() or not l)
    return re.sub(r"\n{3,}", "\n\n", t).strip()


raw = (W / "quiz.txt").read_text()
screens, stop = [], ""
for block in re.split(r"^===== STEP ", raw, flags=re.M)[1:]:
    head, _, body = block.partition("\n")
    n, _, url = head.partition(" ")
    stops = [l[3:] for l in body.split("\n") if l.startswith("== ")]
    if stops:
        stop = stops[-1]
    body = "\n".join(l for l in body.split("\n") if not l.startswith("== "))
    img = W / f"quiz-{int(n):02d}.png"
    screens.append({"n": int(n) + 1, "url": url.strip(), "text": clean(body), "img": img if img.is_file() else None})
for l in raw.split("\n"):
    if l.startswith("== STOP"):
        stop = l[3:]
stop = re.sub(r"^STOP:\s*", "", stop).split(" (")[0]

landing = None
if (W / "landing.png").is_file():
    lt = (W / "landing.txt").read_text() if (W / "landing.txt").is_file() else ""
    lurl = lt.split("\n", 1)[0] if lt.startswith("http") else ""
    landing = {"n": 0, "url": lurl, "text": clean(lt[len(lurl):]), "img": W / "landing.png", "label": "Landing page"}

# screen-type labels from REPORT.md's funnel table
labels = {}
rep = (A / "REPORT.md").read_text() if (A / "REPORT.md").is_file() else ""
sec = re.search(r"^## The funnel.*?(?=^## |\Z)", rep, flags=re.M | re.S)
for row in re.findall(r"^\|\s*(\d+)(?:\s*[–-]\s*(\d+))?\s*\|\s*([^|]+)\|", sec.group(0) if sec else "", flags=re.M):
    a, b, lab = int(row[0]), int(row[1] or row[0]), re.sub(r"[*`]", "", row[2]).strip()
    for i in range(a, b + 1):
        labels.setdefault(i, lab)
for s in screens:
    s["label"] = labels.get(s["n"], "")

pages = ([landing] if landing else []) + screens
total = len(screens)
first = screens[0]["url"] if screens else ""
version = re.sub(r"^https?://", "", first).rsplit("/", 1)[0] if first else sub
captured = datetime.date.fromtimestamp((W / "quiz.txt").stat().st_mtime).isoformat()
with_img = [p for p in pages if p["img"]]
w, h = 430, 932
try:
    from PIL import Image
    w, h = Image.open(with_img[0]["img"]).size
except Exception:
    pass
e = html.escape


def headline(t):
    return next((l for l in t.split("\n") if l.strip()), "")


def tag(p):
    return "Landing" if p["n"] == 0 else f"Screen {p['n']}"


flow = "".join(
    f"<tr><td class=num>{'L' if p['n'] == 0 else p['n']}</td><td>{e(p.get('label', ''))}</td>"
    f"<td>{e(headline(p['text'])[:110])}</td></tr>" for p in pages)
grid = "".join(
    f"<figure><img src='{p['img'].as_uri()}'><figcaption><b>{'L' if p['n'] == 0 else p['n']}</b> "
    f"{e(p.get('label', '')[:38])}</figcaption></figure>" for p in with_img)
detail = "".join(
    f"<section class=screen><header><span class=pill>{tag(p)}{'' if p['n'] == 0 else f' / {total}'}</span>"
    f"<span class=lab>{e(p.get('label', ''))}</span><span class=url>{e(p['url'])}</span></header>"
    f"<div class=row>{'<img src=' + chr(39) + p['img'].as_uri() + chr(39) + '>' if p['img'] else '<div class=noimg>no screenshot</div>'}"
    f"<pre>{e(p['text'])}</pre></div></section>" for p in pages)

doc = f"""<!doctype html><html><head><meta charset=utf-8><style>
@page {{ size: A4; margin: 12mm 12mm 12mm 12mm; }}
* {{ box-sizing: border-box; }}
body {{ font: 9.5pt/1.4 "DejaVu Sans", sans-serif; color: #1d1d1f; margin: 0; }}
h1 {{ font-size: 20pt; margin: 0 0 2mm; }} h2 {{ font-size: 13pt; margin: 0 0 3mm; }}
.sub {{ color: #555; margin: 0 0 5mm; }}
dl {{ display: grid; grid-template-columns: 34mm 1fr; gap: 1.2mm 4mm; margin: 0 0 6mm; }}
dt {{ color: #666; }} dd {{ margin: 0; }}
.note {{ background: #f4f4f2; border-left: 3px solid #999; padding: 2.5mm 4mm; margin: 0 0 6mm; font-size: 8.5pt; }}
table {{ border-collapse: collapse; width: 100%; font-size: 8pt; }}
td, th {{ border-bottom: 1px solid #e3e3e3; padding: 1.2mm 2mm; vertical-align: top; text-align: left; }}
th {{ color: #666; font-weight: 600; }} td.num {{ width: 8mm; color: #666; }}
td:nth-child(2) {{ width: 62mm; }}
.overview {{ break-before: page; }}
.grid {{ display: grid; grid-template-columns: repeat(7, 1fr); gap: 3mm 3mm; }}
figure {{ margin: 0; break-inside: avoid; }}
figure img {{ width: 100%; border: 1px solid #d0d0d0; border-radius: 1.5mm; display: block; }}
figcaption {{ font-size: 6pt; line-height: 1.25; color: #444; margin-top: 0.8mm; height: 6mm; overflow: hidden; }}
.screen {{ break-before: page; }}
.screen header {{ display: flex; align-items: baseline; gap: 3mm; flex-wrap: wrap; margin-bottom: 4mm; }}
.pill {{ font-weight: 700; font-size: 12pt; }}
.lab {{ font-size: 10.5pt; color: #333; }}
.url {{ font-size: 7.5pt; color: #888; width: 100%; }}
.row {{ display: flex; gap: 7mm; align-items: flex-start; }}
.row img {{ height: 245mm; width: auto; max-width: 115mm; border: 1px solid #d0d0d0; border-radius: 2.5mm; flex: none; }}
.noimg {{ width: 100mm; height: 60mm; border: 1px dashed #bbb; color: #999; display: grid; place-items: center; flex: none; }}
pre {{ font: 8.5pt/1.45 "DejaVu Sans", sans-serif; white-space: pre-wrap; margin: 0; flex: 1; min-width: 0; }}
</style></head><body>
<section>
<h1>{e(brand)}: quiz funnel, all {total} screens</h1>
<p class=sub>Every screen of the quiz the brand's Meta ads send people to, in order, captured as a phone user would see it.</p>
<dl>
<dt>Landing page</dt><dd>{e(landing['url'] if landing else '')}</dd>
<dt>Quiz version walked</dt><dd>{e(version)}</dd>
<dt>Captured</dt><dd>{captured}, iPhone browser, {w}×{h} px viewport</dd>
<dt>Screens</dt><dd>{total} quiz screens{' plus the landing page' if landing else ''}</dd>
<dt>Walk ended at</dt><dd>{e(stop or 'the last screen shown')} (screen {total}); nothing after it was captured</dd>
</dl>
<div class=note>
Screenshots are the phone viewport: on long screens the copy continues below the fold, and the full text of each
screen is printed beside its screenshot. Answers were picked by an automated walker, and the height, weight and
BMI values are dummy inputs, so the numbers on the result and prediction screens are not meaningful. Emoji in the
answer options are left out of the text (they are visible in the screenshots).
</div>
<h2>The flow</h2>
<table><tr><th>#</th><th>Screen type</th><th>Headline</th></tr>{flow}</table>
</section>
<section class=overview><h2>All screens at a glance</h2><div class=grid>{grid}</div></section>
{detail}
</body></html>"""

with tempfile.TemporaryDirectory() as td:
    page_file = Path(td) / "funnel.html"
    page_file.write_text(doc)
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.goto(page_file.as_uri())
        pg.wait_for_load_state("load")
        pg.pdf(path=str(out), format="A4", print_background=True, prefer_css_page_size=True)
        b.close()
print(f"wrote {out}: {total} screens{' + landing' if landing else ''}, {out.stat().st_size // 1024} KB")
