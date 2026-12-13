"""frames.py ANALYSIS_DIR [TOP_CSV]

Grabs three frames from every downloaded video, at 0.5 s (the visual pre-hook), 2.5 s (the spoken hook) and 5 s
(usually the first cut), 240 px wide, into ANALYSIS_DIR/frames/<name>-<t>.jpg. Writes frames/order.txt (longest-
running first) and contact sheets frames/sheet-N.jpg, 8 videos per sheet, for reading the hooks with the Read tool.
Burned-in captions on these frames are also how transcripts get spot-checked. Skips frames that already exist.
"""
import csv, os, re, subprocess, sys

A = sys.argv[1]
top = sys.argv[2] if len(sys.argv) > 2 else os.path.join(A, "top50.csv")
media, out = os.path.join(A, "media"), os.path.join(A, "frames")
os.makedirs(out, exist_ok=True)
rank = {r["library_id"]: int(r["rank"]) for r in csv.DictReader(open(top))}


def order(f):
    m = re.match(r"ad-(\d+)(?:-(\d+))?\.mp4$", f)
    # an extra cut (ad-<id>-2.mp4) sits next to its own card, so a contact-sheet row reads in rank order
    return (rank.get(m.group(1), 10 ** 6) if m else 10 ** 9, 1 if m and m.group(2) else 0, f)


names = [f[:-4] for f in sorted((f for f in os.listdir(media) if f.endswith(".mp4")), key=order)]
made = 0
for n in names:
    for t in ("0.5", "2.5", "5"):
        dst = os.path.join(out, f"{n}-{t}.jpg")
        if os.path.exists(dst):
            continue
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-ss", t, "-i", os.path.join(media, n + ".mp4"),
                        "-frames:v", "1", "-vf", "scale=240:-2", "-q:v", "3", dst])
        made += os.path.exists(dst)
open(os.path.join(out, "order.txt"), "w").write("\n".join(names) + "\n")
subprocess.run([sys.executable, "-I", os.path.join(os.path.dirname(os.path.abspath(__file__)), "contact_sheet.py"),
                out, os.path.join(out, "sheet"), os.path.join(out, "order.txt")], check=True)
print(f"{len(names)} videos, {made} new frames -> {out}")
