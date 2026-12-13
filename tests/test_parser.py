"""Offline tests for the Ad Library markdown parser and tool wiring.

Run:  python -m pytest tests/ -q
These do not hit the network — they exercise _parse_ad_library_markdown against a
fixture that mirrors the markdown crawl4ai produces for a rendered Ad Library page.
"""
import facebook_ads_mcp_complete as m

FIXTURE = """
Some header junk

Library ID: 111111111111111
Started running on Jan 5, 2026
**3 ads** use this creative
[Glyver](https://www.facebook.com/glyver/)
**Sponsored**
Automatiza tu operacion con IA. Agenda tu diagnostico gratis: [https://glyver.net](https://l.facebook.com/l.php?u=https%3A%2F%2Fglyver.net%2F&h=AbC)
[![creative](https://scontent.xx.fbcdn.net/v/photo.jpg) GLYVER.NET Agenda tu diagnostico Learn more ](https://l.facebook.com/l.php?u=https%3A%2F%2Fglyver.net%2F&h=AbC)
Facebook Instagram

Library ID: 222222222222222
Started running on Feb 16, 2026
[Otra Marca](https://www.facebook.com/otramarca/)
**Sponsored**
Prueba nuestro producto hoy.
[![creative](https://scontent.xx.fbcdn.net/v/photo2.jpg) OTRA Compra ahora Shop now ](https://l.facebook.com/l.php?u=https%3A%2F%2Fotramarca.com%2Fpromo)

Library ID: 111111111111111
(duplicate card re-rendered by infinite scroll — should be ignored)
[Glyver](https://www.facebook.com/glyver/)
"""


def _parsed():
    return m._parse_ad_library_markdown(FIXTURE)


def test_card_count_and_dedupe():
    ads = _parsed()
    assert len(ads) == 2
    assert [a["library_id"] for a in ads] == ["111111111111111", "222222222222222"]


def test_advertiser_and_dates():
    a = _parsed()[0]
    assert a["advertiser"] == "Glyver"
    assert a["advertiser_handle"] == "glyver"
    assert a["started_running"] == "Jan 5, 2026"
    assert a["ads_using_creative"] == 3


def test_iso_dates_month_first():
    a, b = _parsed()
    assert a["started_running_iso"] == "2026-01-05"
    assert b["started_running_iso"] == "2026-02-16"
    assert a["stopped_running_iso"] is None


# Facebook's current render puts the day first ("23 Oct 2026"); the original regex
# only matched "Oct 23, 2026", so every live ad came back with no start date.
DAY_FIRST = """
Library ID: 333333333333333
Started running on 23 Oct 2026
[Resilia](https://www.facebook.com/resilia101/)
**Sponsored**
Copy.

Library ID: 444444444444444
Started running on 7 Nov 2026
[Resilia](https://www.facebook.com/resilia101/)

Library ID: 555555555555555
Inactive
1 Sept 2026 - 15 Sept 2026
[Old Brand](https://www.facebook.com/oldbrand/)

Library ID: 666666666666666
[No Date](https://www.facebook.com/nodate/)
"""


def test_day_first_dates_and_ranges():
    ads = {a["library_id"]: a for a in m._parse_ad_library_markdown(DAY_FIRST)}
    assert ads["333333333333333"]["started_running"] == "23 Oct 2026"
    assert ads["333333333333333"]["started_running_iso"] == "2026-10-23"
    assert ads["444444444444444"]["started_running_iso"] == "2026-11-07"
    assert ads["555555555555555"]["started_running_iso"] == "2026-09-01"
    assert ads["555555555555555"]["stopped_running_iso"] == "2026-09-15"
    assert ads["666666666666666"]["started_running_iso"] is None


def test_parse_fb_date_variants():
    assert m._parse_fb_date("23 Oct 2026") == "2026-10-23"
    assert m._parse_fb_date("Oct 23, 2026") == "2026-10-23"
    assert m._parse_fb_date("September 3, 2026") == "2026-09-03"
    assert m._parse_fb_date("31 Feb 2026") is None
    assert m._parse_fb_date(None) is None


def test_date_filter_keeps_undated_and_sorts_newest_first():
    ads = m._parse_ad_library_markdown(DAY_FIRST)
    out = m._finish(ads, DAY_FIRST, "2026-10-01", "", 0)
    ids = [a["library_id"] for a in out["ads"]]
    assert ids == ["444444444444444", "333333333333333", "666666666666666"]
    assert out["total_ads_parsed"] == 4 and out["total_ads_returned"] == 3
    assert out["undated_ads"] == 1
    assert out["date_range"] == {"earliest": "2026-10-23", "latest": "2026-11-07"}
    assert "raw_markdown" not in out

    out = m._finish(ads, DAY_FIRST, "", "2026-10-31", -1)
    assert {a["library_id"] for a in out["ads"]} == {"333333333333333", "555555555555555",
                                                    "666666666666666"}
    assert out["raw_markdown"] == DAY_FIRST


def test_date_filter_rejects_bad_format():
    import pytest
    with pytest.raises(ValueError):
        m._finish([], "", "Oct 1 2026", "", 0)


def test_landing_url_decoded():
    a = _parsed()[0]
    assert a["landing_url"] == "https://glyver.net/"
    assert a["landing_domain"] == "glyver.net"


def test_cta_and_link_text():
    a, b = _parsed()
    assert a["cta"] == "Learn more"
    assert a["link_text"] == "Agenda tu diagnostico"   # leading shouted domain dropped
    assert b["cta"] == "Shop now"


def test_body_strips_redirect_links():
    a = _parsed()[0]
    assert "l.facebook.com" not in a["body"]
    assert a["body"].startswith("Automatiza tu operacion con IA")


def test_ad_details_url():
    a = _parsed()[0]
    assert a["ad_details_url"] == "https://www.facebook.com/ads/library/?id=111111111111111"


def test_empty_input():
    assert m._parse_ad_library_markdown("") == []


def test_only_scraping_tools_are_registered():
    # The server is a pure Ad Library scraper — no ads_archive API tools.
    assert hasattr(m, "search_ad_library")
    assert hasattr(m, "scrape_ad_library_url")
    for gone in ("search_facebook_ads", "analyze_ad_performance_metrics",
                 "generate_facebook_intelligence_report", "fb_api"):
        assert not hasattr(m, gone), f"{gone} should have been removed"
