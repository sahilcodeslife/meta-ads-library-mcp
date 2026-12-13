"""tag_modules.py SIGNATURES_JSON TRANSCRIPTS_DIR [OUT_JSON]

Tags each transcript with the reusable script modules it contains, in order, with start time, end time and
word count, so a stacked ad reads as e.g. "H3 myth-list 0:00 -> B1 testimonials 0:45 -> C1 close 1:40".

SIGNATURES_JSON maps module id -> {"name": ..., "phrases": [...]}: a module starts at the first .srt segment
(or pair of adjacent segments, since whisper splits lines) containing any of its phrases. Phrases are matched
on lowercased words with punctuation stripped, so "Brooke, Brooke" style mis-hearings don't matter for phrases
that avoid proper nouns. A module that is found twice keeps its first hit. Every segment belongs to the last
module that started at or before it; text before the first hit is reported as "?".
"""
import json, os, re, sys


def srt(path):
    segs = []
    for b in open(path).read().strip().split("\n\n"):
        l = b.split("\n")
        if len(l) >= 3 and "-->" in l[1]:
            h, m, s = l[1][:8].split(":")
            segs.append((int(h) * 3600 + int(m) * 60 + int(s), " ".join(l[2:]).strip()))
    return segs


def norm(t):
    return " " + " ".join(re.sub(r"[^a-z0-9' ]", " ", t.lower().replace("’", "'")).split()) + " "


sigs = json.load(open(sys.argv[1]))
d = sys.argv[2]
out_path = sys.argv[3] if len(sys.argv) > 3 else os.path.join(d, "module_map.json")
out = {}
for f in sorted(os.listdir(d)):
    if not f.endswith(".srt"):
        continue
    segs = srt(os.path.join(d, f))
    starts = {}
    for i, (ts, t) in enumerate(segs):
        window = norm(t + " " + (segs[i + 1][1] if i + 1 < len(segs) else ""))
        for mid, s in sigs.items():
            if mid not in starts and any(norm(p) in window for p in s["phrases"]):
                # the phrase may begin in the next segment; attribute to this one only if it is in this one
                own = norm(t)
                starts[mid] = i if any(norm(p) in own for p in s["phrases"]) else i + 1
    # "absorbs": a block that quotes another block's opening line (B4 re-uses B2's first question) swallows
    # that later hit, so the quoted line isn't reported as the other block starting.
    for mid, s in sigs.items():
        for x in s.get("absorbs", []):
            if mid in starts and x in starts and starts[x] >= starts[mid]:
                del starts[x]
    order = sorted(starts.items(), key=lambda kv: kv[1])
    mods = []
    bounds = [(None, 0)] + order if (not order or order[0][1] > 0) else order
    for k, (mid, i0) in enumerate(bounds):
        i1 = bounds[k + 1][1] if k + 1 < len(bounds) else len(segs)
        if i1 <= i0:
            continue
        text = " ".join(t for _, t in segs[i0:i1])
        end = segs[i1][0] if i1 < len(segs) else segs[-1][0] + 3
        mods.append({"id": mid or "?", "name": sigs[mid]["name"] if mid else "unmatched",
                     "start": segs[i0][0], "end": end, "words": len(text.split()),
                     "first": text[:90]})
    out[f[:-4]] = mods
json.dump(out, open(out_path, "w"), indent=1)
for a, mods in out.items():
    seq = " -> ".join(f"{m['id']}@{m['start'] // 60}:{m['start'] % 60:02d}({m['words']}w)" for m in mods)
    print(f"{a}: {seq}")
