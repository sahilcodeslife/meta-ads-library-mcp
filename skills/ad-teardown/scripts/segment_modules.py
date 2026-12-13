"""segment_modules.py TRANSCRIPTS_DIR [MIN_SHARED]

Stacked ads reuse whole blocks of script (a shared testimonial run, a shared close) behind swapped hooks.
This splits each .srt into runs of segments that are UNIQUE to that ad vs SHARED with at least MIN_SHARED
other ads (default 1), by word 5-gram overlap. Shared runs are labelled with their first words so the same
block gets the same label everywhere. Prints one block per ad and writes TRANSCRIPTS_DIR/modules.json.
"""
import json, os, re, sys
from collections import defaultdict

d = sys.argv[1]
min_shared = int(sys.argv[2]) if len(sys.argv) > 2 else 1
N = 5


def srt(path):
    segs = []
    for b in open(path).read().strip().split("\n\n"):
        l = b.split("\n")
        if len(l) >= 3 and "-->" in l[1]:
            h, m, s = l[1][:8].split(":")
            segs.append((int(h) * 3600 + int(m) * 60 + int(s), " ".join(l[2:]).strip()))
    return segs


def words(t):
    return re.sub(r"[^a-z0-9' ]", " ", t.lower().replace("’", "'")).split()


def grams(w):
    return {" ".join(w[i:i + N]) for i in range(len(w) - N + 1)}


ads = {f[:-4]: srt(os.path.join(d, f)) for f in sorted(os.listdir(d)) if f.endswith(".srt")}
owners = defaultdict(set)  # gram -> ads containing it
for a, segs in ads.items():
    for g in grams(words(" ".join(t for _, t in segs))):
        owners[g].add(a)

out = {}
for a, segs in ads.items():
    seq = [(ts, w, raw) for ts, t in segs for w, raw in zip(words(t), words(t))]
    ws = [w for _, w, _ in seq]
    cov = [False] * len(ws)
    for i in range(len(ws) - N + 1):
        if len(owners[" ".join(ws[i:i + N])] - {a}) >= min_shared:
            for j in range(i, i + N):
                cov[j] = True
    # smooth: unique islands under 8 words that sit inside shared text are glue words ("I am 57", "are you in")
    i = 0
    while i < len(cov):
        if not cov[i]:
            j = i
            while j < len(cov) and not cov[j]:
                j += 1
            if j - i < 8 and i > 0 and j < len(cov):
                for k in range(i, j):
                    cov[k] = True
            i = j
        else:
            i += 1
    runs = []
    for (ts, w, _), c in zip(seq, cov):
        kind = "shared" if c else "unique"
        if runs and runs[-1]["kind"] == kind:
            runs[-1]["words"].append(w)
        else:
            runs.append({"kind": kind, "start": ts, "words": [w]})
    for r in runs:
        r["text"] = " ".join(r.pop("words"))
        if r["kind"] == "shared":
            r["label"] = " ".join(r["text"].split()[:6])
    out[a] = {"duration": segs[-1][0] if segs else 0, "runs": runs}

json.dump(out, open(os.path.join(d, "modules.json"), "w"), indent=1)
for a, v in out.items():
    print(f"\n=== {a} ({v['duration']}s)")
    for r in v["runs"]:
        mm = f"{r['start'] // 60:02d}:{r['start'] % 60:02d}"
        if r["kind"] == "unique":
            print(f"  {mm} UNIQUE  {r['text']}")
        else:
            print(f"  {mm} SHARED  [{r['label']}…] ({len(r['text'].split())} words)")
