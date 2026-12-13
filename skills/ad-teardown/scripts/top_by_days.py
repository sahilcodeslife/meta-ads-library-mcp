"""Rank ad_library_records output by days running and write topN.csv / topN.md.

usage: python3 top_by_days.py records.json OUT_DIR [N]
Ties keep the page's own order (total_impressions sort), so the higher-impression ad wins a tie.
"""
import csv, json, sys, os

src, out, n = sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 50
ads = json.load(open(src))["ads"]
for i, a in enumerate(ads):
    a["impr_rank"] = i + 1
ranked = sorted(ads, key=lambda a: -(a["days_running"] or 0))[:n]

assets = {}  # asset_key -> first (longest-running) library_id using it
rows = []
for r, a in enumerate(ranked, 1):
    v = a["videos"][0] if a["videos"] else {}
    key = v.get("asset_key")
    first = assets.setdefault(key, a["library_id"]) if key else None
    rows.append({
        "rank": r, "library_id": a["library_id"], "start": a["start"], "days": a["days_running"],
        "impr_rank": a["impr_rank"], "collation": a["collation_count"], "format": a["display_format"],
        "video_s": v.get("duration_s"), "asset_key": key or "",
        "video_same_as": first if first and first != a["library_id"] else "",
        "n_videos": len(a["videos"]), "n_images": len(a["images"]),
        "title": a["title"] or "", "cta": a["cta_text"] or "",
        "landing": (a["link_url"] or "").split("?")[0],
        "body_start": (a["body"] or "").replace("\n", " ")[:90],
        "url": a["ad_details_url"],
    })

os.makedirs(out, exist_ok=True)
with open(os.path.join(out, f"top{n}.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader(); w.writerows(rows)

uniq = [r for r in rows if r["asset_key"] and not r["video_same_as"]]
with open(os.path.join(out, f"top{n}.md"), "w") as f:
    f.write(f"# Top {n} longest-running active ads\n\nSource: `{os.path.basename(src)}`. Ties are broken by "
            "the Ad Library's impression order (impr_rank). collation = ads that share this creative and text.\n\n"
            f"{len(uniq)} unique video assets; total {sum(r['video_s'] or 0 for r in uniq)/60:.0f} min of video.\n\n")
    f.write("| # | Library ID | Start | Days | Impr rank | Coll. | Format | Video s | Same video as | Landing | Caption starts |\n")
    f.write("|---|---|---|---|---|---|---|---|---|---|---|\n")
    for r in rows:
        f.write(f"| {r['rank']} | [{r['library_id']}]({r['url']}) | {r['start']} | {r['days']} | {r['impr_rank']} | "
                f"{r['collation']} | {r['format']} | {r['video_s'] or ''} | {r['video_same_as']} | "
                f"{r['landing'].replace('https://', '')} | {r['body_start'].replace('|', '/')} |\n")
print(f"wrote top{n}: {len(rows)} ads, {len(uniq)} unique videos, "
      f"{sum(r['video_s'] or 0 for r in uniq)/60:.1f} min")
