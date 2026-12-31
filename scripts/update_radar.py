#!/usr/bin/env python3
"""Daily automated updater for Civic Tech Funding Radar.
- Rolls recurring deadlines forward automatically
- Checks live HTTP reachability of all program URLs
- Fetches fresh civic-tech / open-source funding RSS feeds
- Writes meta.json and updates data.json
"""
import calendar
import datetime as dt
import json
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = ROOT / "data.json"
META_PATH = ROOT / "meta.json"

KST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime.now(KST)
TODAY = NOW.date()

FEEDS = [
    ("NLnet Foundation", "https://nlnet.nl/feed.xml"),
    ("GitHub Open Source Blog", "https://github.blog/open-source/feed/"),
    ("Mozilla Foundation", "https://foundation.mozilla.org/en/blog/rss/"),
    ("Open Collective Blog", "https://blog.opencollective.com/rss/"),
]

KEYWORDS = (
    "grant", "fund", "fellowship", "call", "open", "sponsor",
    "civic", "commons", "public", "apply", "deadline", "cohort", "micro"
)


def next_bimonthly_even_1st(ref: dt.date) -> str:
    y, m = ref.year, ref.month
    while True:
        if m % 2 == 0:
            cand = dt.date(y, m, 1)
            if cand >= ref:
                return cand.isoformat()
        m += 1
        if m > 12:
            m = 1
            y += 1


def next_month_end(ref: dt.date) -> str:
    y, m = ref.year, ref.month
    last_day = calendar.monthrange(y, m)[1]
    cand = dt.date(y, m, last_day)
    if cand < ref:
        m += 1
        if m > 12:
            m = 1
            y += 1
        last_day = calendar.monthrange(y, m)[1]
        cand = dt.date(y, m, last_day)
    return cand.isoformat()


def check_url(url: str) -> str:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "CivicFundingRadarBot/1.0 (+https://github.com/geunhee-mit/civic-funding-radar)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return "ok" if 200 <= resp.status < 400 else f"http_{resp.status}"
    except Exception:
        return "check"


def fetch_rss_items():
    results = []
    for source_name, url in FEEDS:
        req = urllib.request.Request(url, headers={"User-Agent": "CivicFundingRadarBot/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=12) as resp:
                xml_bytes = resp.read()
            root = ET.fromstring(xml_bytes)
            # Support RSS <item> and Atom <entry>
            entries = root.findall(".//item") or root.findall(".//{http://www.w3.org/2005/Atom}entry")
            for el in entries[:15]:
                title_el = el.find("title")
                if title_el is None:
                    title_el = el.find("{http://www.w3.org/2005/Atom}title")
                link_el = el.find("link")
                if link_el is None:
                    link_el = el.find("{http://www.w3.org/2005/Atom}link")
                date_el = el.find("pubDate")
                if date_el is None:
                    date_el = el.find("{http://www.w3.org/2005/Atom}updated")

                title = (title_el.text or "").strip() if title_el is not None else ""
                link = ""
                if link_el is not None:
                    link = (link_el.text or "").strip() or link_el.attrib.get("href", "")
                pub = (date_el.text or "").strip() if date_el is not None else ""

                if title and link and any(k in title.lower() for k in KEYWORDS):
                    results.append({
                        "source": source_name,
                        "title": title,
                        "url": link,
                        "published": pub[:25],
                    })
        except Exception:
            continue
    return results[:12]


def main():
    items = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    for item in items:
        rec = item.get("recurrence")
        if rec == "bimonthly_even_1st":
            item["deadline"] = next_bimonthly_even_1st(TODAY)
        elif rec == "monthly_end":
            item["deadline"] = next_month_end(TODAY)
        item["link_status"] = check_url(item["url"])

    DATA_PATH.write_text(json.dumps(items, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    live_feed = fetch_rss_items()
    meta = {
        "last_updated_kst": NOW.strftime("%Y-%m-%d %H:%M KST"),
        "total_items": len(items),
        "live_feed": live_feed,
    }
    META_PATH.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Updated {len(items)} items, {len(live_feed)} live feed entries at {meta['last_updated_kst']}")


if __name__ == "__main__":
    main()
