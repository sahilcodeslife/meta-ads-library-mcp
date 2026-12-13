"""module_table.py TOP_CSV MODULE_MAP_JSON MEDIA_HASHES FORMATS_JSON OUT_CSV

Joins the ranked ad list (top_by_days.py) with the per-transcript module sequences (tag_modules.py), so every
ad gets a module sequence even when its video was not transcribed separately:
  1. its own transcript ad-<id>,
  2. else the ad whose video it reuses (video_same_as from download_ad_media),
  3. else an ad whose AUDIO is byte-identical (media_hashes.txt: "<file md5> <audio md5> <file>"), i.e. the same
     voice track under a different visual cut.
FORMATS_JSON is an ordered list of {"id", "name", "requires": [module ids]}; the first entry whose required
modules are all present is the ad's format. Prints a per-format signal summary.
"""
import csv, json, statistics, sys

top_csv, map_json, hashes, formats_json, out_csv = sys.argv[1:6]
mods = json.load(open(map_json))
formats = json.load(open(formats_json))
audio = {}
for line in open(hashes):
    p = line.split()
    if len(p) == 3:
        audio.setdefault(p[1], []).append(p[2].rsplit(".", 1)[0])

rows = list(csv.DictReader(open(top_csv)))
out = []
for r in rows:
    lid = r["library_id"]
    src, how = None, ""
    if f"ad-{lid}" in mods:
        src, how = f"ad-{lid}", "own"
    elif r.get("video_same_as") and f"ad-{r['video_same_as']}" in mods:
        src, how = f"ad-{r['video_same_as']}", "same video"
    else:
        for names in audio.values():
            if f"ad-{lid}" in names:
                partner = next((n for n in names if n != f"ad-{lid}" and n in mods), None)
                if partner:
                    src, how = partner, "identical audio"
    seq = [m for m in mods.get(src, []) if m["id"] != "?"]
    ids = [m["id"] for m in seq]
    fmt = next((f for f in formats if all(x in ids for x in f["requires"])), None) if src else None
    out.append({"rank": r["rank"], "library_id": lid, "days": r["days"], "impr_rank": r["impr_rank"],
                "collation": r["collation"], "video_s": r["video_s"], "transcript": src or "", "via": how,
                "format": fmt["id"] if fmt else "", "sequence": " > ".join(ids),
                "timing": " > ".join(f"{m['id']}@{m['start'] // 60}:{m['start'] % 60:02d}" for m in seq)})

with open(out_csv, "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(out[0].keys()))
    w.writeheader()
    w.writerows(out)

print(f"{'fmt':4} {'cards':>5} {'ads':>4} {'assets':>6} {'oldest':>6} {'best_impr':>9} {'med_impr':>8}  name")
for f in formats:
    g = [o for o in out if o["format"] == f["id"]]
    if not g:
        continue
    impr = [int(o["impr_rank"]) for o in g]
    print(f"{f['id']:4} {len(g):5d} {sum(int(o['collation']) for o in g):4d} {len({o['transcript'] for o in g}):6d} "
          f"{max(int(o['days']) for o in g):6d} {min(impr):9d} {statistics.median(impr):8.0f}  {f['name']}")
missing = [o["library_id"] for o in out if not o["transcript"]]
print("unmapped:", missing or "none")
