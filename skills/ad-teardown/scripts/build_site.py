"""build_site.py ANALYSIS_DIR

Builds a click-through research site for one ad-teardown folder into ANALYSIS_DIR/site/:
  index.html, style.css, app.js  (copied from tools/site_template/)
  data.js                         (window.DATA: every ad, module, format, transcript and write-up)
and ANALYSIS_DIR/site.sh, a launcher: `./site.sh` rebuilds and serves (via tools/site.sh), `./site.sh stop` stops.

Reads what the teardown pipeline already produced: top50.csv, module_table.csv, transcripts/*.srt,
transcripts/module_map.json, module_signatures.json, formats.json, REPORT.md, breakdowns/*.md, site_config.json,
funnel/ (screenshots and capture_funnel.py walk folders). The write-up formats it parses: references/writeups.md.
Markdown is rendered here (a small renderer for the subset these files use: headings, tables, nested lists,
blockquotes, code, bold/italic, links) so the site has no runtime dependencies and works offline.
Serve it with tools/serve.py (Range support, so the video can seek to a transcript line).
"""
import csv, html, json, os, re, shutil, statistics, sys
from collections import Counter

A = os.path.abspath(sys.argv[1])
TOOLS = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(A, "site")
cfg = json.load(open(os.path.join(A, "site_config.json")))


# ---------- markdown ----------
def slug(t):
    t = re.sub(r"[`*_\[\]()]", "", t).lower()
    t = re.sub(r"[^\w\s-]", "", t)
    return re.sub(r"\s+", "-", t.strip())


def make_inline(linkfn):
    def inline(s):
        codes = []
        s = re.sub(r"`([^`]+)`", lambda m: (codes.append(m.group(1)), f"\x00{len(codes) - 1}\x00")[1], s)
        s = html.escape(s, quote=False)

        def link(m):
            text, href = m.group(1), html.unescape(m.group(2))
            h, ext = linkfn(href)
            tgt = ' target="_blank" rel="noopener"' if ext else ""
            return f'<a href="{html.escape(h)}"{tgt}>{text}</a>'

        s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", link, s)
        s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
        s = re.sub(r"(?<![\w*])\*(?!\s)([^*]+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", s)
        return re.sub(r"\x00(\d+)\x00", lambda m: f"<code>{html.escape(codes[int(m.group(1))])}</code>", s)
    return inline


LIST_RE = re.compile(r"^(\s*)([-*]|\d+\.)\s+(.*)$")


def ind(l):
    return len(l) - len(l.lstrip(" "))


def is_block_start(l):
    s = l.lstrip()
    return (s.startswith(("#", "|", ">", "```")) or LIST_RE.match(l) is not None
            or re.match(r"^\s*-{3,}\s*$", l) is not None)


def md(text, linkfn):
    inline = make_inline(linkfn)

    def blocks(lines):
        out, i, n = [], 0, len(lines)
        while i < n:
            l = lines[i]
            s = l.strip()
            if not s:
                i += 1
                continue
            if s.startswith("```"):
                j = i + 1
                while j < n and not lines[j].strip().startswith("```"):
                    j += 1
                out.append("<pre><code>" + html.escape("\n".join(lines[i + 1:j])) + "</code></pre>")
                i = j + 1
                continue
            m = re.match(r"^(#{1,6})\s+(.*)$", s)
            if m:
                lv = len(m.group(1))
                out.append(f'<h{lv} id="{slug(m.group(2))}">{inline(m.group(2))}</h{lv}>')
                i += 1
                continue
            if re.match(r"^-{3,}$", s):
                out.append("<hr>")
                i += 1
                continue
            if s.startswith("|") and i + 1 < n and re.match(r"^\s*\|?\s*:?-{3,}", lines[i + 1]):
                rows = []
                while i < n and lines[i].strip().startswith("|"):
                    rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                    i += 1
                head, body = rows[0], rows[2:]
                t = ["<div class=\"table-wrap\"><table><thead><tr>"]
                t += [f"<th>{inline(c)}</th>" for c in head]
                t.append("</tr></thead><tbody>")
                for r in body:
                    t.append("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>")
                t.append("</tbody></table></div>")
                out.append("".join(t))
                continue
            if s.startswith(">"):
                q = []
                while i < n and lines[i].strip().startswith(">"):
                    q.append(re.sub(r"^\s*>\s?", "", lines[i]))
                    i += 1
                out.append("<blockquote>" + blocks(q) + "</blockquote>")
                continue
            m = LIST_RE.match(l)
            if m:
                base, ordered = len(m.group(1)), m.group(2)[0].isdigit()
                start = int(m.group(2)[:-1]) if ordered else 1
                items = []
                while i < n:
                    line = lines[i]
                    mm = LIST_RE.match(line)
                    if mm and len(mm.group(1)) == base and mm.group(2)[0].isdigit() == ordered:
                        items.append({"col": base + len(mm.group(2)) + 1, "lines": [mm.group(3)], "loose": False})
                        i += 1
                    elif not line.strip():
                        j = i
                        while j < n and not lines[j].strip():
                            j += 1
                        if j < n and items and ind(lines[j]) > base:
                            items[-1]["lines"].append("")
                            items[-1]["loose"] = True
                            i = j
                        else:
                            break
                    elif items and ind(line) > base:
                        items[-1]["lines"].append(line[min(items[-1]["col"], ind(line)):])
                        i += 1
                    else:
                        break
                tag = "ol" if ordered else "ul"
                st = f' start="{start}"' if ordered and start != 1 else ""
                lis = []
                for it in items:
                    body = blocks(it["lines"])
                    if not it["loose"] and body.startswith("<p>"):
                        k = body.find("</p>")
                        body = body[3:k] + body[k + 4:]
                    lis.append(f"<li>{body}</li>")
                out.append(f"<{tag}{st}>" + "".join(lis) + f"</{tag}>")
                continue
            para = [s]
            i += 1
            while i < n and lines[i].strip() and not is_block_start(lines[i]):
                para.append(lines[i].strip())
                i += 1
            out.append("<p>" + inline(" ".join(para)) + "</p>")
        return "".join(out)

    return blocks(text.split("\n"))


# REPORT.md "## " headings -> site page keys, matched on a fragment of the heading's slug so that e.g.
# "Port notes: <any offer>" still lands on the port page. references/writeups.md lists the headings to use.
SECTION_KEYS = [("short-version", "short", "#/"), ("winning-formats", "ranked", "#/formats"),
                ("one-screen-cards", "cards", "#/formats"), ("account-level", "mechanism", "#/mechanism"),
                ("patterns", "patterns", "#/patterns"), ("funnel", "funnel", "#/funnel"),
                ("template", "template", "#/template"), ("port-notes", "port", "#/port"),
                ("method", "method", "#/method"), ("knowledge-base", "sources", "#/method")]


def canon(sl):
    for frag, key, route in SECTION_KEYS:
        if frag in sl:
            return key, route
    return None, "#/report"


def linker(base):
    def fn(href):
        if re.match(r"^https?://", href):
            return href, True
        path, _, frag = href.partition("#")
        if not path:
            return canon(frag)[1], False
        p = os.path.normpath(os.path.join(base, path)).replace(os.sep, "/")
        if p == "breakdowns/modules.md":
            return "#/modules", False
        if p == "breakdowns/hooks.md":
            return "#/hooks", False
        m = re.match(r"breakdowns/([A-F])-.*\.md$", p)
        if m:
            return f"#/format/{m.group(1)}", False
        if p == "REPORT.md":
            return canon(frag)[1], False
        if p == "breakdowns":
            return "#/formats", False
        return "../" + p + ("/" if path.endswith("/") else ""), False
    return fn


def sections(text):
    """Split a markdown doc on '## ' headings -> {slug: markdown}, plus '_intro'."""
    out, cur, buf = {}, "_intro", []
    for line in text.split("\n"):
        m = re.match(r"^## (.*)$", line)
        if m:
            out[cur] = "\n".join(buf).strip().strip("-").strip()
            cur, buf = slug(m.group(1)), [line]
        else:
            buf.append(line)
    out[cur] = "\n".join(buf).strip().rstrip("-").strip()
    return out


# ---------- data ----------
def srt(path):
    segs = []
    for b in open(path).read().strip().split("\n\n"):
        l = b.split("\n")
        if len(l) >= 3 and "-->" in l[1]:
            def t(x):
                h, m, s = x.strip().replace(",", ".").split(":")
                return round(int(h) * 3600 + int(m) * 60 + float(s), 2)
            a, b2 = l[1].split("-->")
            segs.append([t(a), t(b2), " ".join(l[2:]).strip()])
    return segs


sig = json.load(open(os.path.join(A, "module_signatures.json")))
formats_cfg = json.load(open(os.path.join(A, "formats.json")))
mm = json.load(open(os.path.join(A, "transcripts", "module_map.json")))
top = {r["library_id"]: r for r in csv.DictReader(open(os.path.join(A, "top50.csv")))}
table = list(csv.DictReader(open(os.path.join(A, "module_table.csv"))))
media = set(os.listdir(os.path.join(A, "media"))) if os.path.isdir(os.path.join(A, "media")) else set()
frames = set(os.listdir(os.path.join(A, "frames")))
mtype = lambda mid: {"H": "hook", "B": "body", "C": "close"}[mid[0]]

# transcripts: segments tagged with the module they fall in; module ends snapped to the next module / last segment
transcripts, seqs = {}, {}
for name, mods in mm.items():
    segs = srt(os.path.join(A, "transcripts", name + ".srt"))
    mods = [m for m in mods if m["id"] != "?"]
    seq = []
    for k, m in enumerate(mods):
        end = mods[k + 1]["start"] if k + 1 < len(mods) else (segs[-1][1] if segs else m["end"])
        seq.append({"id": m["id"], "start": m["start"], "end": round(end, 1), "words": m["words"]})
    for s in segs:
        cur = None
        for m in seq:
            if m["start"] <= s[0] + 0.01:
                cur = m["id"]
        s.append(cur)
    transcripts[name] = segs
    seqs[name] = seq


def media_name(lid, via, src):
    """(video files, frame base name) for an ad: its own file if downloaded, else the reused one."""
    own = [f"ad-{lid}.mp4", f"ad-{lid}-2.mp4"]
    vids = [f for f in own if f in media]
    if via == "same video" and f"ad-{lid}.mp4" not in media:
        vids = [src + ".mp4"] + vids
    fbase = vids[0][:-4] if vids else src
    return ["../media/" + v for v in vids], fbase


ads = []
for r in table:
    lid, t = r["library_id"], top[r["library_id"]]
    vids, fbase = media_name(lid, r["via"], r["transcript"])
    ads.append({
        "rank": int(r["rank"]), "id": lid, "start": t["start"], "days": int(r["days"]), "impr": int(r["impr_rank"]),
        "collation": int(r["collation"]), "len": int(r["video_s"]), "format": r["format"], "via": r["via"],
        "transcript": r["transcript"], "seq": seqs.get(r["transcript"], []), "videos": vids,
        "frames": [f"../frames/{fbase}-{x}.jpg" for x in ("0.5", "2.5", "5") if f"{fbase}-{x}.jpg" in frames],
        "url": t["url"], "landing": t["landing"], "title": t["title"], "cta": t["cta"],
    })


def stats(group):
    im = [a["impr"] for a in group]
    return {"cards": len(group), "ads": sum(a["collation"] for a in group), "oldest": max(a["days"] for a in group),
            "impr_best": min(im), "impr_median": int(statistics.median(im)),
            "videos": len({a["transcript"] for a in group})}


# modules: verbatim text from modules.md, grades/type/visual from hooks.md
modtxt = {}
for blk in re.split(r"\n(?=## )", open(os.path.join(A, "breakdowns", "modules.md")).read()):
    m = re.match(r"## (\w+): (.*)\n(.*)\n", blk)
    if not m:
        continue
    q = re.search(r"^> (.*)$", blk, re.M)
    note = re.search(r"^Note: (.*)$", blk, re.M)
    src = re.search(r"\[(\d+)\]\([^)]*\) ([\d:]+)–([\d:]+)", m.group(3))
    modtxt[m.group(1)] = {"text": q.group(1) if q else "", "note": note.group(1) if note else "",
                          "source": src.group(1) if src else "", "range": f"{src.group(2)}–{src.group(3)}" if src else ""}
hookrows = {}
inl = make_inline(linker("breakdowns"))
for line in open(os.path.join(A, "breakdowns", "hooks.md")):
    if re.match(r"^\| \d+ \|", line):
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        hid = re.search(r"H\d+", c[1]).group(0)
        hookrows[hid] = {"hook_rank": int(c[0]), "opening": c[5].strip('"'), "visual": inl(c[6]),
                         "grade": [int(x) for x in c[7].split("/")], "hook_type": inl(c[8])}
modules = {}
for mid, s in sig.items():
    using = [a for a in ads if any(x["id"] == mid for x in a["seq"])]
    d = {"id": mid, "type": mtype(mid), "name": s["name"], **modtxt.get(mid, {}), **hookrows.get(mid, {})}
    if using:
        d.update(stats(using))
        d["ad_ids"] = [a["id"] for a in using]
    if mid in cfg.get("hook_frames", {}):  # hand-picked frame that shows the hook best
        fid, ft = cfg["hook_frames"][mid]
        fb = next((a["frames"][0].rsplit("-", 1)[0] for a in ads if a["id"] == fid and a["frames"]), f"../frames/ad-{fid}")
        d["thumb"] = f"{fb}-{ft}.jpg"
    elif d["type"] == "hook" and using:  # else the 2.5 s frame of the best-ranked ad that opens with it
        lead = next((a for a in using if a["seq"] and a["seq"][0]["id"] == mid and a["frames"]), using[0])
        if lead["frames"]:
            d["thumb"] = lead["frames"][min(1, len(lead["frames"]) - 1)]
    modules[mid] = d

# report + formats
report = open(os.path.join(A, "REPORT.md")).read()
rsec = sections(report)
rlink = linker("")
pages, titles, rmd = {}, {}, {}
for k, v in rsec.items():
    key = canon(k)[0]
    if key and key not in pages:
        pages[key], rmd[key] = md(v, rlink), v
        titles[key] = v.split("\n", 1)[0][3:].strip()
pages["report"] = md(report, rlink)
pages["hooks"] = md(open(os.path.join(A, "breakdowns", "hooks.md")).read(), linker("breakdowns"))
fmt_rank = {}
for line in rmd.get("ranked", "").split("\n"):
    m = re.match(r"^\| (\d+) \| \**\[\**([A-F]): (.*?)\**\]\(.*?\)\** \| (.*?) \|.*\| (.*) \|$", line)
    if m:
        fmt_rank[m.group(2)] = {"rank": int(m.group(1)), "title": m.group(3).strip("*"), "structure": m.group(4),
                                "verdict": inl(m.group(5))}
formats = []
for f in formats_cfg:
    g = [a for a in ads if a["format"] == f["id"]]
    if not g:
        continue
    fn = next((x for x in os.listdir(os.path.join(A, "breakdowns")) if x.startswith(f["id"] + "-")), None)
    body = open(os.path.join(A, "breakdowns", fn)).read() if fn else ""
    lens = [a["len"] for a in g]
    formats.append({"id": f["id"], "name": f["name"], **fmt_rank.get(f["id"], {"rank": 99, "title": f["name"]}),
                    **stats(g), "len_min": min(lens), "len_max": max(lens), "len_median": int(statistics.median(lens)),
                    "ad_ids": [a["id"] for a in g], "html": md(body, linker("breakdowns"))})
formats.sort(key=lambda f: f["rank"])

recs = json.load(open(os.path.join(A, "records.json")))
by_id = {a["library_id"]: a for a in recs["ads"]}
caps = Counter((by_id.get(a["id"]) or {}).get("body") or "" for a in ads)
caption = caps.most_common(1)[0][0] if caps else ""

# funnel: screenshots in funnel/, plus every capture_funnel.py --walk folder (funnel/<dir>/quiz.txt + quiz-NN.png)
fdir = os.path.join(A, "funnel")
funnel = {"images": cfg.get("funnel_images") or ([[f"funnel/{f}", f] for f in sorted(os.listdir(fdir)) if f.endswith(".png")]
                                                 if os.path.isdir(fdir) else []), "walks": []}
for sub in sorted(os.listdir(fdir)) if os.path.isdir(fdir) else []:
    q = os.path.join(fdir, sub, "quiz.txt")
    if sub.startswith("_") or not os.path.isfile(q):  # "_name" = kept on disk, not shown (partial / duplicate walks)
        continue
    lt = os.path.join(fdir, sub, "landing.txt")
    walk = {"dir": f"funnel/{sub}", "landing": open(lt).read().split("\n", 1)[0] if os.path.isfile(lt) else "",
            "steps": [], "stops": []}
    parts = re.split(r"^(===== STEP \d+ \S+|== .*)$", open(q).read(), flags=re.M)
    for head, body in zip(parts[1::2], parts[2::2]):
        if head.startswith("====="):
            n, url = head.split()[2:4]
            img = f"funnel/{sub}/quiz-{len(walk['steps']):02d}.png"
            walk["steps"].append({"n": int(n), "url": url, "text": body.strip(),
                                  "img": img if os.path.isfile(os.path.join(A, img)) else ""})
        elif head.startswith("== STOP"):
            walk["stops"].append(head[3:])
    email = [f for f in os.listdir(os.path.join(fdir, sub)) if f.endswith("-email.png")]
    walk["email_img"] = f"funnel/{sub}/{email[0]}" if email else ""
    funnel["walks"].append(walk)
DATA = {
    "config": cfg, "ads": ads, "modules": modules, "formats": formats, "transcripts": transcripts, "pages": pages,
    "titles": titles, "caption": caption, "funnel": funnel,
    "meta": {"active_cards": len(recs["ads"]), "active_ads": sum(a.get("collation_count") or 1 for a in recs["ads"]),
             "top_cards": len(ads), "top_ads": sum(a["collation"] for a in ads), "transcripts": len(transcripts),
             "max_len": max(a["len"] for a in ads), "oldest": max(a["days"] for a in ads),
             "youngest": min(a["days"] for a in ads), "modules": len(modules),
             "has_media": bool(media)},
}

os.makedirs(OUT, exist_ok=True)
for f in os.listdir(os.path.join(TOOLS, "site_template")):
    shutil.copy(os.path.join(TOOLS, "site_template", f), os.path.join(OUT, f))
with open(os.path.join(OUT, "data.js"), "w") as fh:
    fh.write("window.DATA = " + json.dumps(DATA, ensure_ascii=False, separators=(",", ":")) + ";\n")
launcher = os.path.join(A, "site.sh")  # ./site.sh starts the site, ./site.sh stop stops it
with open(launcher, "w") as fh:
    fh.write('#!/usr/bin/env bash\n'
             '# Launch this teardown\'s research site (stops any site server on the port first).\n'
             '#   ./site.sh            start (rebuilds, then serves on http://127.0.0.1:8765/site/)\n'
             '#   ./site.sh stop | status | start --port 8766 | start --host 0.0.0.0\n'
             f'exec {os.path.join(TOOLS, "site.sh")!r} "${{1:-start}}" "$(cd "$(dirname "$0")" && pwd)" "${{@:2}}"\n')
os.chmod(launcher, 0o755)
print(f"built {OUT}: {len(ads)} ads, {len(modules)} modules, {len(formats)} formats, "
      f"{len(transcripts)} transcripts, data.js {os.path.getsize(os.path.join(OUT, 'data.js')) // 1024} KB")
