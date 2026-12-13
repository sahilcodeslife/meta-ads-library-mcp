"""novel_lines.py TRANSCRIPTS_DIR QUEUE_FILE

Read stacked-ad transcripts without rereading shared blocks. Ads print in QUEUE_FILE order (longest running
first). Each .srt line shows its timestamp and [n] = how many OTHER ads share a word 5-gram with it, so module
boundaries show up as jumps in n. Lines whose every 5-gram already appeared in an earlier-printed ad collapse
into one "== seen" marker naming the ad they were first printed under.
"""
import os, re, sys
from collections import defaultdict

d, queue = sys.argv[1], sys.argv[2]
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
    return {" ".join(w[i:i + N]) for i in range(len(w) - N + 1)} or ({" ".join(w)} if w else set())


order = [os.path.basename(p.strip())[:-4] for p in open(queue) if p.strip()]
ads = {a: srt(os.path.join(d, a + ".srt")) for a in order if os.path.exists(os.path.join(d, a + ".srt"))}
owners = defaultdict(set)
for a, segs in ads.items():
    for g in grams(words(" ".join(t for _, t in segs))):
        owners[g].add(a)

first_seen = {}  # gram -> ad it was first printed under
for a, segs in ads.items():
    print(f"\n=== {a} ({segs[-1][0] if segs else 0}s)")
    run = None  # [count, first_ad, first_text]
    for ts, t in segs:
        # grams of this line in the context of the whole transcript are approximated by the line's own grams
        g = grams(words(t))
        shared = max((len(owners[x] - {a}) for x in g), default=0)
        seen = [first_seen[x] for x in g if x in first_seen]
        if g and len(seen) == len(g):
            if run:
                run[0] += 1
            else:
                run = [1, seen[0], t[:60]]
            continue
        if run:
            print(f"        == {run[0]} line(s) seen under {run[1]}: \"{run[2]}…\"")
            run = None
        print(f"  {ts // 60:02d}:{ts % 60:02d} [{shared:2d}] {t}")
        for x in g:
            first_seen.setdefault(x, a)
    if run:
        print(f"        == {run[0]} line(s) seen under {run[1]}: \"{run[2]}…\"")
