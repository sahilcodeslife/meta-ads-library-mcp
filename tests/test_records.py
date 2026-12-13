"""Offline tests for ad_library_records / download_ad_media: reading ad records out of the page's own JSON.

Run:  python -m pytest tests/ -q
The fixture mirrors what the Ad Library page sends: an HTML <script type="application/json"> blob for the first
cards and a GraphQL answer ("for (;;);" + one JSON object per line) for the next page of infinite scroll.
"""
import base64
import json

import facebook_ads_mcp_complete as m

NOW = 1_795_000_000          # 2026-11-17 (UTC), fixed so days_running is stable
DAY = 86400


def _video_url(asset, seconds, oe=NOW + 3600, name="clip"):
    efg = base64.b64encode(json.dumps({"vencode_tag": "dash_h264_720p", "xpv_asset_id": asset,
                                       "duration_s": seconds}).encode()).decode()
    return f"https://video.xx.fbcdn.net/v/t42/{name}_n.mp4?_nc_cat=1&efg={efg}&oe={oe:X}"


def _rec(i, start, end=None, active=True, body="Copy", videos=(), images=(), link="https://go.example.com/",
         collation=None, fmt="VIDEO", cards=()):
    return {"ad_archive_id": str(i), "is_active": active, "start_date": start, "end_date": end or start,
            "collation_count": collation, "collation_id": f"c{i}", "page_name": "Example App", "page_id": "42",
            "publisher_platform": ["FACEBOOK", "INSTAGRAM"], "contains_digital_created_media": False,
            "snapshot": {"display_format": fmt, "title": f"Title {i}", "body": {"text": body}, "cta_text": "Learn more",
                         "cta_type": "LEARN_MORE", "link_url": link,
                         "videos": [{"video_hd_url": v, "video_sd_url": v.replace("720p", "360p"),
                                     "video_preview_image_url": f"https://scontent/p{i}.jpg"} for v in videos],
                         "images": [{"original_image_url": u} for u in images], "cards": list(cards)}}


A = _rec(1, NOW - 130 * DAY, videos=[_video_url(900, 116)], body="Small talk opener copy", collation=2)
B = _rec(2, NOW - 250 * DAY, end=NOW - 50 * DAY, active=False, fmt="IMAGE", images=["https://scontent/i2.jpg"],
         body="50% of users see results")
C = _rec(3, NOW - 5 * DAY, videos=[_video_url(900, 116)], body="Small talk opener copy",
         link="https://go.example.com/?lng=ro")
D = _rec(4, NOW - 1 * DAY, videos=[_video_url(901, 11, name="quiz")], body="How rare is your voice type?")
HTML = ('<html><script type="application/json" data-sjs>' +
        json.dumps({"require": [["X", {"__bbox": {"result": {"data": {"ad_library_main": {
            "search_results_connection": {"edges": [{"node": {"collated_results": [A, B]}}]}}}}}}]]}) +
        '</script></html>')
GRAPHQL = "for (;;);" + json.dumps({"data": {"edges": [{"node": {"collated_results": [C, D, A]}}]}}) + "\n" + \
          json.dumps({"extensions": {"is_final": True}})


def _records():
    out = {}
    m._records_from_text(HTML, out)
    m._records_from_text(GRAPHQL, out)
    return [m._parse_record(r, NOW) for r in out.values()]


def test_records_in_page_order_and_deduped():
    assert [a["library_id"] for a in _records()] == ["1", "2", "3", "4"]


def test_text_without_records_is_ignored():
    out = {}
    m._records_from_text("<html>nothing here</html>", out)
    m._records_from_text("", out)
    assert out == {}


def test_days_running_active_and_inactive():
    a, b, c, d = _records()
    assert a["is_active"] and a["days_running"] == 130 and a["end"] is None
    assert not b["is_active"] and b["days_running"] == 200 and b["end"] == m._iso(NOW - 50 * DAY)
    assert d["days_running"] == 1


def test_video_fields_from_efg():
    a = _records()[0]
    v = a["videos"][0]
    assert v["duration_s"] == 116 and v["asset_key"] == "900" and v["encode"] == "dash_h264_720p"
    assert v["hd_url"].startswith("https://video") and "360p" not in v["hd_url"]
    assert v["preview_image"] == "https://scontent/p1.jpg"


def test_decode_efg_handles_missing_and_garbage():
    assert m._decode_efg("https://x/y.mp4") == {}
    assert m._decode_efg("https://x/y.mp4?efg=@@notbase64@@") == {}


def test_asset_key_falls_back_to_file_name():
    v = m._video_of({"video_hd_url": "https://video.xx.fbcdn.net/v/t42/12345_n.mp4?oe=1"})
    assert v["asset_key"] == "12345_n" and v["duration_s"] is None


def test_language_collation_body_and_format():
    a, b, c, _ = _records()
    assert a["collation_count"] == 2 and c["collation_count"] == 1     # None means one creative
    assert c["language"] == "ro" and a["language"] is None
    assert b["display_format"] == "IMAGE" and b["images"] == ["https://scontent/i2.jpg"] and b["videos"] == []
    assert a["body"] == "Small talk opener copy"


def test_cards_carry_dynamic_creatives():
    r = _rec(5, NOW - DAY, fmt="DCO", cards=[{"video_hd_url": _video_url(950, 12)},
                                             {"original_image_url": "https://scontent/card.jpg"}])
    a = m._parse_record(r, NOW)
    assert a["cards"] == 2 and a["videos"][0]["asset_key"] == "950" and a["images"] == ["https://scontent/card.jpg"]


def test_summary_groups_copy_oldest_first():
    s = m._summarize(_records())
    assert s["by_format"] == {"VIDEO": 3, "IMAGE": 1}
    assert s["by_status"] == {"active": 3, "inactive": 1}
    assert s["days_running"]["121-240"] == 2 and s["days_running"]["0-7"] == 2
    first = s["copy_groups"][0]
    assert first["oldest_days"] == 200
    talk = next(g for g in s["copy_groups"] if g["copy"].startswith("Small talk"))
    assert talk["ads"] == 2 and talk["creatives"] == 3 and talk["newest_days"] == 5 and talk["video_lengths_s"] == [116]


def test_url_expiry_and_freshness():
    a = _records()[0]
    assert m._url_expires(a["videos"][0]["hd_url"]) == NOW + 3600
    stale = m._parse_record(_rec(9, NOW, videos=[_video_url(1, 5, oe=1000)]), NOW)
    assert not m._fresh(stale)
    assert not m._fresh({"videos": [], "images": []})


def test_page_url_is_the_page_view_sorted_by_impressions():
    u = m._page_url("104520517562737", "US", "all")
    assert "view_all_page_id=104520517562737" in u and "active_status=all" in u
    assert "sort_data[mode]=total_impressions" in u and "search_type=page" in u


def test_download_dedupes_shared_assets_and_reports_missing(tmp_path, monkeypatch):
    fetched = []

    def fake_fetch(url, path):
        fetched.append(url)
        open(path, "wb").write(b"x" * 10)
        return 10

    monkeypatch.setattr(m, "_fetch", fake_fetch)
    monkeypatch.setattr(m, "_probe", lambda p: {})
    monkeypatch.setattr(m, "_collect_records", None)     # nothing may render: every ad comes from `known`
    known = {a["library_id"]: a for a in _records()}
    for a in known.values():                             # signed URLs good for an hour from now
        for v in a["videos"]:
            v["hd_url"] = _video_url(int(v["asset_key"]), v["duration_s"], oe=int(__import__("time").time()) + 3600)
    known["2"]["images"] = []                            # an ad with nothing to save
    r = m._download_ads(["1", "3", "4", "2"], str(tmp_path), "vi", known=known)
    by = {x["library_id"]: x for x in r["results"]}
    assert by["1"]["files"][0]["path"].endswith("vi-1.mp4")
    assert by["3"]["files"][0] == {"same_as": "1", "asset_key": "900"}
    assert by["4"]["files"][0]["path"].endswith("vi-4.mp4")
    assert by["2"]["error"] and r["failed"] == ["2"]
    assert r["files_saved"] == 2 and r["shared_with_another_ad"] == 1 and len(fetched) == 2


def test_new_tools_are_registered():
    for name in ("ad_library_records", "download_ad_media"):
        assert hasattr(m, name)
