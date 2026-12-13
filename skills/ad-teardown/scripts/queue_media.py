"""queue_media.py ANALYSIS_DIR [TOP_CSV]

Run after download_ad_media. Fingerprints every video in ANALYSIS_DIR/media and writes:
  media_hashes.txt      "<file md5[:10]> <audio-stream md5[:10]> <file>", one line per mp4
  transcribe_queue.txt  "media/<file>" for each UNIQUE audio track, longest-running ad first; extra cuts of a
                        dynamic-creative card (ad-<id>-2.mp4, ...) come after all the primary files

Byte-identical audio under different files = the same voice track under a different visual cut (a visual test):
transcribe it once, analyse both ads. (Videos reused across cards never reach media/: download_ad_media's dedupe
reports those as same_as.) Prints the identical-audio groups so they can be named in the write-up.
"""
import csv, hashlib, os, re, subprocess, sys
from collections import defaultdict

A = sys.argv[1]
top = sys.argv[2] if len(sys.argv) > 2 else os.path.join(A, "top50.csv")
media = os.path.join(A, "media")
rank = {r["library_id"]: int(r["rank"]) for r in csv.DictReader(open(top))}


def order(f):
    m = re.match(r"ad-(\d+)(?:-(\d+))?\.mp4$", f)
    if not m:
        return (2, 10 ** 9, f)
    return (1 if m.group(2) else 0, rank.get(m.group(1), 10 ** 6), f)


def md5_file(p):
    h = hashlib.md5()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def md5_audio(p):
    r = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", p, "-map", "0:a", "-c", "copy", "-f", "md5", "-"],
                       capture_output=True, text=True)
    m = re.search(r"MD5=([0-9a-f]+)", r.stdout)
    return m.group(1) if m else None


files = sorted((f for f in os.listdir(media) if f.endswith(".mp4")), key=order)
lines, queue, seen, groups, silent = [], [], {}, defaultdict(list), []
for f in files:
    p = os.path.join(media, f)
    fm, am = md5_file(p), md5_audio(p)
    lines.append(f"{fm[:10]} {(am or 'noaudio')[:10]} {f}")
    if not am:
        silent.append(f)
        continue
    groups[am].append(f)
    if am not in seen:
        seen[am] = f
        queue.append(f"media/{f}")
open(os.path.join(A, "media_hashes.txt"), "w").write("\n".join(lines) + "\n")
open(os.path.join(A, "transcribe_queue.txt"), "w").write("\n".join(queue) + "\n")

total = 0.0
for q in queue:
    d = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", os.path.join(A, q)],
                       capture_output=True, text=True).stdout.strip()
    total += float(d or 0)
print(f"{len(files)} videos -> {len(queue)} unique audio tracks, {total / 60:.0f} min of audio "
      f"(CPU whisper turbo needs ~{2.2 * total / 3600:.1f} h on the Jetson)")
for g in groups.values():
    if len(g) > 1:
        print("identical audio:", " = ".join(g))
if silent:
    print("no audio stream (not queued):", ", ".join(silent))
