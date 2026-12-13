"""Facebook Ad Library MCP — a free, self-hosted scraper for the public Ad Library.

Meta's official ads_archive API only returns political & issue ads worldwide (all ad
types only for the EU/UK), so it is useless for researching ordinary commercial
advertisers. This server skips the API entirely: it renders the public Ad Library web
app in headless Chromium (via crawl4ai), scrolls it, and parses the ad cards into
structured records. No token, no account, any country.

Tools:
  - search_ad_library(query, country, ...)   keyword search
  - scrape_ad_library_url(url, ...)           scrape a specific Ad Library URL
  - ad_library_records(url | page_id, ...)    every ad from the page's own data: run dates, days running,
                                              video lengths and file URLs
  - download_ad_media(library_ids, out_dir)   save those ads' videos / images
"""
import asyncio
import base64
import json
import os
import re
import shutil
import subprocess
import time
import urllib.request
from collections import deque
from datetime import date, datetime, timezone
from typing import List, Optional
from urllib.parse import quote, urlparse, parse_qs, unquote

from fastmcp import FastMCP
from crawl4ai import AsyncWebCrawler

mcp = FastMCP(
    name="Facebook Ad Library",
    instructions="""
    Scrapes the public Facebook Ad Library (no API, no token) for competitive ad research.
    Works for commercial ads in any country. Returns structured ad cards: advertiser,
    run date, creative count, landing domain, CTA, headline and body copy.
    """,
)

AD_LIBRARY_BASE = "https://www.facebook.com/ads/library/"


async def _render_ad_library(url: str, wait_seconds: int = 8, scroll_rounds: int = 8) -> dict:
    """Render the Ad Library SPA and return its markdown.

    Facebook flags the headless browser and answers HTTP 403, but still serves the
    rendered ad cards, so callers judge success by parsed content, not status code.

    The Ad Library is an infinite-scroll SPA — the first paint only holds ~20-26 cards.
    ``scroll_rounds`` drives that many extra scroll-to-bottom + wait cycles so lazy-loaded
    cards are in the DOM before it is serialised. 0 = first render only (fast).
    """
    from crawl4ai import CrawlerRunConfig, BrowserConfig, CacheMode

    bc = BrowserConfig(headless=True, browser_type="chromium",
                       viewport_width=1400, viewport_height=1600)
    hydrate_ms = max(3, wait_seconds) * 1000
    rounds = max(0, int(scroll_rounds))
    js = (
        f"await new Promise(r=>setTimeout(r,{hydrate_ms}));"
        + "".join(
            "window.scrollTo(0, document.body.scrollHeight);"
            "await new Promise(r=>setTimeout(r,2500));"
            for _ in range(rounds)
        )
        + "window.scrollTo(0, document.body.scrollHeight);"
    )
    cfg = CrawlerRunConfig(
        cache_mode=CacheMode.BYPASS,
        delay_before_return_html=max(3, wait_seconds),
        page_timeout=max(90000, 20000 + rounds * 3000),
        js_code=[js],
    )
    async with AsyncWebCrawler(config=bc) as crawler:
        r = await crawler.arun(url=url, config=cfg)
        md = r.markdown.raw_markdown if hasattr(r.markdown, "raw_markdown") else str(r.markdown)
        return {"markdown": md or "", "status_code": r.status_code}


def _decode_landing_url(fb_link: str) -> str:
    """Turn an l.facebook.com/l.php?u=... redirect into the real destination URL."""
    try:
        qs = parse_qs(urlparse(fb_link).query)
        if "u" in qs:
            return unquote(qs["u"][0])
    except Exception:
        pass
    return fb_link


# CTA button label sits as plain text immediately before the landing redirect link, e.g.
#   ... Learn more ](https://l.facebook.com/l.php?u=...)
# Match against Facebook's fixed set of button labels so we don't grab trailing caption words.
_CTA_LABELS = (
    "Learn more", "Sign up", "Shop now", "Book now", "Send message",
    "Send WhatsApp message", "Contact us", "Subscribe", "Get offer", "Get quote",
    "Apply now", "Download", "Watch more", "See menu", "Order now", "Donate now",
    "Play game", "Listen now", "Get showtimes", "Save", "Open link", "Message page",
    "Call now", "Get directions", "Follow page", "Use app", "Install now",
    "Buy tickets", "Request time", "Try in camera",
)
_CTA_RE = re.compile(
    r'\s(' + '|'.join(re.escape(c) for c in _CTA_LABELS) +
    r')\s+\]\(https://l\.facebook\.com/l\.php', re.IGNORECASE)


# Facebook renders dates in the viewer's locale: "23 Oct 2026" (day first) or
# "Oct 23, 2026" (month first). Both are accepted, with short or full month names.
_MONTHS = {m: i for i, m in enumerate(
    ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
_MONTH = r'[A-Za-z]{3,9}\.?'
_DATE = rf'(?:\d{{1,2}} {_MONTH},? \d{{4}}|{_MONTH} \d{{1,2}},? \d{{4}})'
_STARTED_RE = re.compile(rf'Started running on ({_DATE})')
# inactive ads show a run window instead: "23 Oct 2026 - 5 Nov 2026"
_RANGE_RE = re.compile(rf'({_DATE})\s*[-–—]\s*({_DATE})')


def _parse_fb_date(s: Optional[str]) -> Optional[str]:
    """'23 Oct 2026' / 'Oct 23, 2026' / 'September 3, 2026' -> '2026-10-23' (None if unparseable)."""
    if not s:
        return None
    toks = re.findall(r'[A-Za-z]+|\d+', s)
    if len(toks) != 3:
        return None
    if toks[0].isdigit():
        day, mon, year = toks
    else:
        mon, day, year = toks
    month = _MONTHS.get(mon[:3].lower())
    if not month or not day.isdigit() or not year.isdigit():
        return None
    try:
        return date(int(year), month, int(day)).isoformat()
    except ValueError:
        return None


def _filter_by_date(ads: List[dict], started_after: str = "", started_before: str = "") -> tuple:
    """Keep ads whose start date is within [started_after, started_before] (ISO, inclusive).

    Ads with no parseable start date are kept, so nothing disappears silently; the
    returned count of them lets the caller see how many weren't checked.
    """
    kept, undated = [], 0
    for a in ads:
        d = a.get("started_running_iso")
        if not d:
            undated += 1
            kept.append(a)
            continue
        if started_after and d < started_after:
            continue
        if started_before and d > started_before:
            continue
        kept.append(a)
    return kept, undated


def _finish(ads: List[dict], md: str, started_after: str, started_before: str,
            raw_markdown_chars: int) -> dict:
    """Shared tail of both tools: filter, sort newest first, histogram, date range, raw text."""
    for name, val in (("started_after", started_after), ("started_before", started_before)):
        if val and not re.fullmatch(r'\d{4}-\d{2}-\d{2}', val):
            raise ValueError(f"{name} must be YYYY-MM-DD, got {val!r}")
    kept, undated = _filter_by_date(ads, started_after, started_before)
    kept.sort(key=lambda a: a.get("started_running_iso") or "", reverse=True)

    advertisers = {}
    for a in kept:
        name = a.get("advertiser", "unknown")
        advertisers[name] = advertisers.get(name, 0) + 1
    dates = sorted(a["started_running_iso"] for a in kept if a.get("started_running_iso"))

    out = {
        "total_ads_parsed": len(ads),
        "total_ads_returned": len(kept),
        "undated_ads": undated,
        "date_range": {"earliest": dates[0], "latest": dates[-1]} if dates else None,
        "total_advertisers": len(advertisers),
        "advertisers": dict(sorted(advertisers.items(), key=lambda x: -x[1])),
        "ads": kept,
    }
    if started_after or started_before:
        out["date_filter"] = {"started_after": started_after or None,
                              "started_before": started_before or None}
    if raw_markdown_chars:
        out["raw_markdown"] = md if raw_markdown_chars < 0 else md[:raw_markdown_chars]
    return out


def _parse_ad_library_markdown(md: str) -> List[dict]:
    """Best-effort structured extraction of ad cards from rendered Ad Library markdown."""
    ads = []
    seen = set()
    # Each card starts at a "Library ID: <digits>" line
    chunks = re.split(r'\nLibrary ID:\s*', md)
    for chunk in chunks[1:]:
        lib_id = re.match(r'(\d+)', chunk)
        if not lib_id:
            continue
        lid = lib_id.group(1)
        if lid in seen:  # infinite scroll can re-render the same card
            continue
        seen.add(lid)
        ad = {
            "library_id": lid,
            "ad_details_url": f"https://www.facebook.com/ads/library/?id={lid}",
        }

        m = _STARTED_RE.search(chunk)
        r = None if m else _RANGE_RE.search(chunk)
        ad["started_running"] = m.group(1) if m else (r.group(1) if r else None)
        ad["started_running_iso"] = _parse_fb_date(ad["started_running"])
        ad["stopped_running_iso"] = _parse_fb_date(r.group(2)) if r else None

        m = re.search(r'\*\*(\d+)\s+ads?\*\*\s+use this creative', chunk)
        ad["ads_using_creative"] = int(m.group(1)) if m else 1

        # advertiser: first [Name](facebook.com/<handle>/) link in the block
        m = re.search(r'\[([^\]]+)\]\(https://www\.facebook\.com/([^/)]+)/?\)', chunk)
        if m:
            ad["advertiser"] = m.group(1)
            ad["advertiser_handle"] = m.group(2)

        # landing domain from the first l.facebook.com redirect
        m = re.search(r'\(https://l\.facebook\.com/l\.php\?u=([^)&]+)', chunk)
        if m:
            real = _decode_landing_url("https://l.facebook.com/l.php?u=" + m.group(1))
            ad["landing_url"] = real
            ad["landing_domain"] = urlparse(real).netloc

        # call-to-action button label (Learn more / Sign up / Send message / Shop now ...)
        m = _CTA_RE.search(chunk)
        ad["cta"] = m.group(1).strip() if m else None

        # creative thumbnail + the headline/caption strip shown under it
        m = re.search(r'\((https://scontent[^)]+?\.(?:jpe?g|png|webp)[^)]*)\)', chunk)
        ad["creative_image"] = m.group(1) if m else None
        if ad["cta"]:
            # the creative card is [![<alt>](<img>) <headline/caption> <CTA> ](<l.facebook link>)
            m = re.search(
                r'\[!\[[^\]]*\]\(https?://scontent[^)]+\)\s+(.+?)\s+' + re.escape(ad["cta"]) +
                r'\s+\]\(https://l\.facebook\.com', chunk, re.DOTALL)
            if m:
                link_text = re.sub(r'\s+', ' ', m.group(1)).strip()
                # drop a leading shouted domain token ("FB.ME", "GLYVER.NET")
                link_text = re.sub(r'^[A-Z0-9][A-Z0-9.\-]{2,}\s+', '', link_text)
                ad["link_text"] = link_text[:400]

        # body copy: text between "Sponsored" and the next structural marker
        body = re.search(r'\*\*Sponsored\*\*\s*\n(.+?)(?:\n\[!\[|\nActive\n|\nInactive\n|$)',
                         chunk, re.DOTALL)
        if body:
            txt = re.sub(r'\s+\n', '\n', body.group(1)).strip()
            # collapse "[visible text](l.facebook redirect)" links down to the visible text
            txt = re.sub(r'\[([^\]]+)\]\(https?://l\.facebook\.com[^)]*\)', r'\1', txt)
            # drop a trailing half-captured markdown link ("... offer: [https://x](https://l.fac")
            txt = re.sub(r'\s*\[[^\]]*\]\([^)]*$', '', txt).strip()
            ad["body"] = txt[:2000]

        ad["platforms"] = [p for p in ("Facebook", "Instagram", "Audience Network", "Messenger")
                           if p in chunk]
        ads.append(ad)
    return ads


@mcp.tool(description="Search the public Facebook Ad Library for a keyword in a given country "
                      "(works for commercial ads, any country — no token). Renders the SPA "
                      "with a headless browser, scrolls past the first page, and returns "
                      "structured ad cards: advertiser, run date, creative count, landing "
                      "domain, CTA button, headline and body copy. Pass advertiser_page_id "
                      "to pull every ad from one Page.")
def search_ad_library(
    query: str = "",
    country: str = "MX",
    active_status: str = "active",
    media_type: str = "all",
    ad_type: str = "all",
    advertiser_page_id: str = "",
    wait_seconds: int = 8,
    scroll_rounds: int = 8,
    started_after: str = "",
    started_before: str = "",
    raw_markdown_chars: int = 16000,
) -> dict:
    """
    Args:
        query: keyword(s) to search (advertiser name, product, angle...). Optional if
               advertiser_page_id is given.
        country: ISO country code the ads were delivered in (MX, US, ES, ...)
        active_status: active | inactive | all
        ad_type: all | political_and_issue_ads | employment_ads | housing_ads | financial_products_and_services_ads
        media_type: all | image | meme | video | none
        advertiser_page_id: if set, target that Page's "all ads" view instead of a keyword
               search. This view is heavier client-rendered and does not always hydrate
               headless — a keyword search of the advertiser's name is the more reliable path.
        wait_seconds: how long to let the SPA hydrate before scraping (raise if results are empty)
        scroll_rounds: infinite-scroll cycles to load more ads past the first ~24
               (0 = first render only, fast; 8 default; 15+ for a deep sweep)
        started_after: only return ads that started running on/after this date (YYYY-MM-DD)
        started_before: only return ads that started running on/before this date (YYYY-MM-DD)
               Ads whose date couldn't be parsed are kept and counted in undated_ads.
        raw_markdown_chars: how much of the rendered page text to include as raw_markdown
               (default 16000; 0 = omit; -1 = whole page, ~120k chars for 70 cards).
               Every parsed ad already carries started_running_iso, so this is only a
               fallback for fields the parser misses.
    """
    if not query and not advertiser_page_id:
        return {"success": False, "error": "Pass either query or advertiser_page_id."}

    params = {
        "active_status": active_status,
        "ad_type": ad_type,
        "country": country,
        "media_type": media_type,
    }
    if advertiser_page_id:
        params["view_all_page_id"] = advertiser_page_id
        params["search_type"] = "page"
        if query:
            params["q"] = query
    else:
        params["search_type"] = "keyword_unordered"
        params["q"] = query
    url = AD_LIBRARY_BASE + "?" + "&".join(f"{k}={quote(str(v))}" for k, v in params.items())

    try:
        rendered = asyncio.run(_render_ad_library(url, wait_seconds, scroll_rounds))
    except Exception as e:
        return {"success": False, "error": str(e), "url": url}

    md = rendered["markdown"]
    ads = _parse_ad_library_markdown(md)
    if not ads:
        return {
            "success": False,
            "url": url,
            "note": "No ad cards parsed. The page may be rate-limiting the headless browser "
                    "or there are genuinely no results. Retry with a higher wait_seconds, or "
                    "fall back to a real browser as documented in docs/examples.md.",
            "status_code": rendered["status_code"],
            "markdown_preview": md[:1500],
        }

    try:
        tail = _finish(ads, md, started_after, started_before, raw_markdown_chars)
    except ValueError as e:
        return {"success": False, "error": str(e), "url": url}
    return {
        "success": True,
        "query": query or f"page_id:{advertiser_page_id}",
        "country": country,
        "url": url,
        "scroll_rounds": max(0, int(scroll_rounds)),
        **tail,
    }


@mcp.tool(description="Scrape any Facebook Ad Library URL you already have (a prefilled search, "
                      "an advertiser's 'view all ads' page, a shared filter link) and return "
                      "structured ad cards plus the raw rendered text.")
def scrape_ad_library_url(url: str, wait_seconds: int = 8, scroll_rounds: int = 8,
                          started_after: str = "", started_before: str = "",
                          raw_markdown_chars: int = 16000) -> dict:
    """
    Args:
        url: a facebook.com/ads/library/... URL
        wait_seconds: SPA hydration wait before scraping
        scroll_rounds: infinite-scroll cycles to load more cards (0 = first render only)
        started_after: only return ads that started running on/after this date (YYYY-MM-DD)
        started_before: only return ads that started running on/before this date (YYYY-MM-DD)
        raw_markdown_chars: raw page text to include (default 16000; 0 = omit; -1 = all)
    """
    if "facebook.com/ads/library" not in url:
        return {"success": False, "error": "URL must be a facebook.com/ads/library/... link"}
    try:
        rendered = asyncio.run(_render_ad_library(url, wait_seconds, scroll_rounds))
    except Exception as e:
        return {"success": False, "error": str(e), "url": url}
    md = rendered["markdown"]
    ads = _parse_ad_library_markdown(md)
    try:
        tail = _finish(ads, md, started_after, started_before, raw_markdown_chars)
    except ValueError as e:
        return {"success": False, "error": str(e), "url": url}
    return {
        "success": bool(ads),
        "url": url,
        "scroll_rounds": max(0, int(scroll_rounds)),
        **tail,
        "status_code": rendered["status_code"],
    }


# ---------------------------------------------------------------------------
# Ad records from the page's own data: run dates, run length, video files
# ---------------------------------------------------------------------------
# The rendered cards above carry no video files, no end dates and no video lengths. The Ad Library page
# loads every ad it shows as a JSON record (in <script type="application/json"> blobs of the first HTML, and
# in the GraphQL answers that infinite scroll fetches, one JSON object per line behind "for (;;);"). Each
# record has ad_archive_id, start_date / end_date (unix seconds), is_active, collation_count and a snapshot
# holding the creative: body, title, CTA, link, and its videos with signed fbcdn URLs. Those URLs expire
# (the "oe" query parameter is the expiry as hex unix seconds), so download soon after reading them.

_UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
       "Chrome/124.0 Safari/537.36")
_RESULTS_RE = re.compile(r'(~?[\d,]+)\s+results?')


def _walk_records(obj, out: dict) -> None:
    """Collect every ad record (a dict with ad_archive_id and snapshot) in page order, first copy wins."""
    queue = deque([obj])
    while queue:
        o = queue.popleft()
        if isinstance(o, dict):
            if o.get("ad_archive_id") and isinstance(o.get("snapshot"), dict):
                out.setdefault(str(o["ad_archive_id"]), o)
                continue
            queue.extend(o.values())
        elif isinstance(o, list):
            queue.extend(o)


def _records_from_text(text: str, out: dict) -> None:
    """Pull ad records out of one page response: HTML with JSON script blobs, or GraphQL JSON lines."""
    if not text or "ad_archive_id" not in text:
        return
    chunks = re.findall(r'<script type="application/json"[^>]*>(.*?)</script>', text, re.S)
    chunks += text.split("\n")
    for c in chunks:
        c = c.strip()
        if c.startswith("for (;;);"):
            c = c[len("for (;;);"):]
        if not c.startswith(("{", "[")) or "ad_archive_id" not in c:
            continue
        try:
            _walk_records(json.loads(c), out)
        except ValueError:
            pass


def _decode_efg(url: str) -> dict:
    """The base64 JSON in an fbcdn video URL's efg parameter: duration_s, vencode_tag, xpv_asset_id, ..."""
    try:
        e = parse_qs(urlparse(url).query).get("efg", [""])[0]
        if not e:
            return {}
        pad = "=" * (-len(e) % 4)
        try:
            raw = base64.b64decode(e + pad)
        except ValueError:
            raw = base64.urlsafe_b64decode(e + pad)
        d = json.loads(raw)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _url_expires(url: str) -> Optional[int]:
    """Unix time an fbcdn signed URL stops working (its "oe" parameter), or None."""
    try:
        return int(parse_qs(urlparse(url).query)["oe"][0], 16)
    except Exception:
        return None


def _video_of(v: dict) -> Optional[dict]:
    hd, sd = v.get("video_hd_url") or "", v.get("video_sd_url") or ""
    if not hd and not sd:
        return None
    efg = _decode_efg(hd or sd)
    # One creative reused across ads keeps its asset id; fall back to the file name in the URL path.
    key = efg.get("xpv_asset_id") or efg.get("video_id")
    if not key:
        key = urlparse(hd or sd).path.rsplit("/", 1)[-1].split(".")[0]
    return {"hd_url": hd or None, "sd_url": sd or None, "preview_image": v.get("video_preview_image_url"),
            "duration_s": efg.get("duration_s"), "asset_key": str(key), "encode": efg.get("vencode_tag")}


def _iso(ts) -> Optional[str]:
    try:
        return datetime.fromtimestamp(int(ts), tz=timezone.utc).date().isoformat()
    except (TypeError, ValueError, OSError):
        return None


def _parse_record(rec: dict, now: Optional[float] = None) -> dict:
    """One Ad Library record -> a flat dict. now (unix seconds) is injectable for tests."""
    now = time.time() if now is None else now
    s = rec.get("snapshot") or {}
    start, end = rec.get("start_date"), rec.get("end_date")
    active = bool(rec.get("is_active"))
    days = None
    if start:
        stop = now if active or not end else end
        days = max(0, round((stop - int(start)) / 86400))
    videos, images = [], []
    for v in s.get("videos") or []:
        x = _video_of(v)
        if x:
            videos.append(x)
    for i in s.get("images") or []:
        u = i.get("original_image_url") or i.get("resized_image_url")
        if u:
            images.append(u)
    cards = s.get("cards") or []
    for c in cards:  # carousels and dynamic ads keep their creatives in cards
        x = _video_of(c)
        if x:
            videos.append(x)
        elif c.get("original_image_url") or c.get("resized_image_url"):
            images.append(c.get("original_image_url") or c.get("resized_image_url"))
    body = s.get("body")
    body = body.get("text") if isinstance(body, dict) else body
    link = s.get("link_url") or ""
    lang = parse_qs(urlparse(link).query).get("lng", [None])[0] if link else None
    return {
        "library_id": str(rec.get("ad_archive_id")),
        "ad_details_url": f"https://www.facebook.com/ads/library/?id={rec.get('ad_archive_id')}",
        "page_name": rec.get("page_name") or s.get("page_name"),
        "page_id": str(rec.get("page_id") or s.get("page_id") or "") or None,
        "is_active": active,
        "start": _iso(start),
        "end": None if active else _iso(end),
        "days_running": days,
        "collation_count": rec.get("collation_count") or 1,
        "collation_id": str(rec.get("collation_id")) if rec.get("collation_id") else None,
        "display_format": s.get("display_format"),
        "platforms": rec.get("publisher_platform") or [],
        "title": s.get("title"),
        "body": (body or "").strip(),
        "cta_text": s.get("cta_text"),
        "cta_type": s.get("cta_type"),
        "link_url": link or None,
        "link_description": s.get("link_description"),
        "language": lang,
        "ai_media_label": bool(rec.get("contains_digital_created_media")),
        "videos": videos,
        "images": images,
        "cards": len(cards),
    }


def _summarize(ads: List[dict]) -> dict:
    """Counts by format and status, a run-length histogram, and ads grouped by their copy (oldest first)."""
    formats, status = {}, {"active": 0, "inactive": 0}
    buckets = {"0-7": 0, "8-30": 0, "31-60": 0, "61-120": 0, "121-240": 0, "241+": 0}
    groups = {}
    for a in ads:
        formats[a["display_format"] or "?"] = formats.get(a["display_format"] or "?", 0) + 1
        status["active" if a["is_active"] else "inactive"] += 1
        d = a["days_running"] or 0
        b = ("0-7" if d <= 7 else "8-30" if d <= 30 else "31-60" if d <= 60 else "61-120" if d <= 120
             else "121-240" if d <= 240 else "241+")
        buckets[b] += 1
        g = groups.setdefault(a["body"][:120], {"copy": a["body"][:200], "title": a["title"], "ads": 0,
                                                "creatives": 0, "oldest_days": 0, "newest_days": None,
                                                "video_lengths_s": [], "library_ids": []})
        g["ads"] += 1
        g["creatives"] += a["collation_count"]
        g["oldest_days"] = max(g["oldest_days"], d)
        g["newest_days"] = d if g["newest_days"] is None else min(g["newest_days"], d)
        g["library_ids"].append(a["library_id"])
        for v in a["videos"]:
            if v["duration_s"] and v["duration_s"] not in g["video_lengths_s"]:
                g["video_lengths_s"].append(v["duration_s"])
    return {"by_format": formats, "by_status": status, "days_running": buckets,
            "copy_groups": sorted(groups.values(), key=lambda g: -g["oldest_days"])}


async def _collect_records(url: str, max_ads: int = 300, scroll_rounds: int = 40,
                           wait_seconds: int = 9) -> dict:
    """Render an Ad Library URL headless, scroll, and return its ad records (page order) + its result count."""
    from playwright.async_api import async_playwright

    out, tasks = {}, []

    async def grab(resp):
        try:
            ct = resp.headers.get("content-type", "")
            if re.search(r"json|javascript|html|text", ct):
                _records_from_text(await resp.text(), out)
        except Exception:
            pass

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        try:
            ctx = await browser.new_context(locale="en-US", user_agent=_UA,
                                            viewport={"width": 1280, "height": 1000})
            page = await ctx.new_page()
            page.on("response", lambda r: tasks.append(asyncio.ensure_future(grab(r))))
            await page.goto(url, wait_until="domcontentloaded", timeout=60000)
            await page.wait_for_timeout(max(3, wait_seconds) * 1000)
            _records_from_text(await page.content(), out)
            head = await page.evaluate("document.body.innerText.slice(0, 4000)")
            m = _RESULTS_RE.search(head or "")
            stale = 0
            for _ in range(max(0, int(scroll_rounds))):
                if len(out) >= max_ads or stale >= 6:
                    break
                n = len(out)
                await page.mouse.wheel(0, 6000)
                await page.wait_for_timeout(2200)
                await asyncio.gather(*tasks, return_exceptions=True)
                stale = stale + 1 if len(out) == n else 0
            await asyncio.gather(*tasks, return_exceptions=True)
        finally:
            await browser.close()
    return {"records": list(out.values())[:max_ads], "results_on_page": m.group(1) if m else None}


def _page_url(page_id: str, country: str = "US", active_status: str = "active",
              sort: str = "total_impressions") -> str:
    params = {"active_status": active_status, "ad_type": "all", "country": country,
              "is_targeted_country": "false", "media_type": "all", "search_type": "page",
              "sort_data[direction]": "desc", "sort_data[mode]": sort, "view_all_page_id": page_id}
    return AD_LIBRARY_BASE + "?" + "&".join(f"{k}={quote(str(v), safe='')}" for k, v in params.items())


def _compact(a: dict) -> dict:
    v = a["videos"][0] if a["videos"] else {}
    return {k: a[k] for k in ("library_id", "is_active", "start", "end", "days_running", "collation_count",
                              "display_format", "title", "cta_text", "language")} | {
        "video_s": v.get("duration_s"), "asset_key": v.get("asset_key"), "body": a["body"][:200]}


@mcp.tool(description="Read every ad on a Facebook Ad Library page from the page's own data, not its "
                      "rendered cards: start and end dates (inactive ads too), days running, how many "
                      "creatives share the ad, format, copy, CTA, link, and each video's length, HD/SD "
                      "file URLs and asset key (to spot one creative reused across ads). Pass an Ad "
                      "Library URL as you have it (an advertiser's page view works) or a page_id. Use "
                      "save_to to write the full records (with media URLs) to a JSON file and get a "
                      "compact list back.")
def ad_library_records(url: str = "", page_id: str = "", country: str = "US", active_status: str = "active",
                       max_ads: int = 300, scroll_rounds: int = 40, wait_seconds: int = 9,
                       save_to: str = "") -> dict:
    """
    Args:
        url: a facebook.com/ads/library/... URL (keyword search, page view, shared filter link)
        page_id: instead of url: that Page's "all ads" view, sorted by total impressions
        country, active_status: used with page_id (active | inactive | all)
        max_ads: stop after this many records
        scroll_rounds: infinite-scroll cycles (stops early after 6 that load nothing new)
        wait_seconds: hydration wait before reading
        save_to: write {url, read_at, results_on_page, summary, ads} with full records here; the reply
                 then lists each ad compactly (no media URLs)
    """
    if not url and not page_id:
        return {"success": False, "error": "Pass url or page_id."}
    if url and "facebook.com/ads/library" not in url:
        return {"success": False, "error": "url must be a facebook.com/ads/library/... link"}
    url = url or _page_url(page_id, country, active_status)
    try:
        got = asyncio.run(_collect_records(url, max_ads, scroll_rounds, wait_seconds))
    except Exception as e:
        return {"success": False, "error": str(e), "url": url}
    now = time.time()
    ads = [_parse_record(r, now) for r in got["records"]]
    result = {"success": bool(ads), "url": url, "read_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "results_on_page": got["results_on_page"], "total_parsed": len(ads), "summary": _summarize(ads)}
    if save_to:
        p = os.path.abspath(os.path.expanduser(save_to))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            json.dump({**result, "ads": ads}, f, ensure_ascii=False, indent=1)
        return {**result, "saved_to": p, "ads": [_compact(a) for a in ads]}
    return {**result, "ads": ads}


def _probe(path: str) -> dict:
    if not shutil.which("ffprobe"):
        return {}
    try:
        p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=width,height:format=duration", "-of", "json", path],
                           capture_output=True, text=True, timeout=60)
        d = json.loads(p.stdout or "{}")
        st = (d.get("streams") or [{}])[0]
        return {"width": st.get("width"), "height": st.get("height"),
                "duration_s": round(float(d.get("format", {}).get("duration", 0)), 2) or None}
    except Exception:
        return {}


def _fetch(url: str, path: str) -> int:
    """Download url to path through a .part file. Returns the size in bytes."""
    req = urllib.request.Request(url, headers={"User-Agent": _UA, "Referer": "https://www.facebook.com/"})
    tmp = path + ".part"
    with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)
    os.replace(tmp, path)
    return os.path.getsize(path)


def _fresh(a: dict, margin: int = 300) -> bool:
    """Every media URL of a parsed ad still has margin seconds before it expires."""
    urls = [v.get("hd_url") or v.get("sd_url") for v in a.get("videos", [])] + list(a.get("images", []))
    exp = [_url_expires(u) for u in urls if u]
    return bool(urls) and all(e is None or e > time.time() + margin for e in exp)


def _download_ads(library_ids: List[str], out_dir: str, name_prefix: str = "ad", known: Optional[dict] = None,
                  source_url: str = "", dedupe: bool = True, overwrite: bool = False) -> dict:
    """Core of download_ad_media. known = parsed ads by library id (e.g. from a saved records file)."""
    out_dir = os.path.abspath(os.path.expanduser(out_dir))
    os.makedirs(out_dir, exist_ok=True)
    ids = [str(i) for i in library_ids]
    ads = {k: v for k, v in (known or {}).items() if k in ids and _fresh(v)}
    if source_url and any(i not in ads for i in ids):
        got = asyncio.run(_collect_records(source_url, max_ads=1000, scroll_rounds=60))
        for r in got["records"]:
            a = _parse_record(r)
            if a["library_id"] in ids and a["library_id"] not in ads:
                ads[a["library_id"]] = a
    for i in ids:  # anything still missing: its own ?id= page, which can list the whole advertiser
        if i not in ads:
            try:
                got = asyncio.run(_collect_records(f"{AD_LIBRARY_BASE}?id={i}", max_ads=200, scroll_rounds=2))
            except Exception:
                continue
            for r in got["records"]:
                if str(r.get("ad_archive_id")) == i:
                    ads[i] = _parse_record(r)
    results, saved_keys = [], {}
    for i in ids:
        a = ads.get(i)
        if not a:
            results.append({"library_id": i, "error": "record not found on the page"})
            continue
        row = {"library_id": i, "display_format": a["display_format"], "files": []}
        media = [("v", v) for v in a["videos"]] + [("i", u) for u in a["images"]]
        if not media:
            row["error"] = "no video or image in this ad's record"
        for n, (kind, m) in enumerate(media):
            suffix = "" if len(media) == 1 else f"-{n + 1}"
            if kind == "v":
                if dedupe and m["asset_key"] in saved_keys:
                    row["files"].append({"same_as": saved_keys[m["asset_key"]], "asset_key": m["asset_key"]})
                    continue
                path = os.path.join(out_dir, f"{name_prefix}-{i}{suffix}.mp4")
                src = m["hd_url"] or m["sd_url"]
                quality = "hd" if m["hd_url"] else "sd"
            else:
                path = os.path.join(out_dir, f"{name_prefix}-{i}{suffix}.jpg")
                src, quality = m, "image"
            try:
                size = os.path.getsize(path) if os.path.exists(path) and not overwrite else _fetch(src, path)
                f = {"path": path, "bytes": size, "quality": quality}
                if kind == "v":
                    f |= {"asset_key": m["asset_key"], "expected_s": m["duration_s"], **_probe(path)}
                    saved_keys[m["asset_key"]] = i
                row["files"].append(f)
            except Exception as e:
                row["files"].append({"path": path, "error": str(e)})
        results.append(row)
    saved = sum(1 for r in results for f in r.get("files", []) if f.get("bytes"))
    shared = sum(1 for r in results for f in r.get("files", []) if f.get("same_as"))
    failed = [r["library_id"] for r in results if r.get("error") or any(f.get("error") for f in r["files"])]
    return {"success": not failed, "out_dir": out_dir, "files_saved": saved, "shared_with_another_ad": shared,
            "failed": failed, "results": results}


@mcp.tool(description="Download the videos and images of Ad Library ads by library ID. Fresh signed media "
                      "URLs come from records_file (a save_to file from ad_library_records, if its URLs have "
                      "not expired), else from rendering source_url once, else from each ad's own ?id= page. "
                      "Saves <name_prefix>-<id>.mp4 (HD, SD if no HD) or .jpg; with dedupe, an ad whose video "
                      "asset was already saved is listed as same_as instead of downloaded again. Returns each "
                      "file's size and, if ffprobe is installed, its width, height and duration.")
def download_ad_media(library_ids: List[str], out_dir: str, name_prefix: str = "ad", records_file: str = "",
                      source_url: str = "", dedupe: bool = True, overwrite: bool = False) -> dict:
    """
    Args:
        library_ids: the ads to download (Library IDs)
        out_dir: folder to save into (created if missing)
        name_prefix: file names are <name_prefix>-<library_id>.mp4 / .jpg
        records_file: JSON written by ad_library_records(save_to=...) to take URLs from
        source_url: an Ad Library URL that lists these ads, rendered once for fresh URLs
        dedupe: skip a video whose asset key was already saved in this call (reported as same_as)
        overwrite: download again even if the file exists
    """
    known = {}
    if records_file:
        try:
            with open(os.path.expanduser(records_file)) as f:
                known = {a["library_id"]: a for a in json.load(f).get("ads", [])}
        except Exception as e:
            return {"success": False, "error": f"records_file: {e}"}
    try:
        return _download_ads(library_ids, out_dir, name_prefix, known, source_url, dedupe, overwrite)
    except Exception as e:
        return {"success": False, "error": str(e)}


if __name__ == "__main__":
    print("Facebook Ad Library MCP — tools: search_ad_library, scrape_ad_library_url, "
          "ad_library_records, download_ad_media")
    mcp.run(transport="stdio")
