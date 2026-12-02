
"""Discover recently opened and coming-soon Charlotte businesses using Serper.

Run from project root:
    python -m backend.scrapers.discover_openings

Saves candidates to:
    backend/scrapers/opening_candidates.json

This script does not insert unverified results into MySQL.
"""

import json
import os
import re
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv


# Configuration
PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / "backend" / ".env")

SERPER_API_KEY = os.getenv("SERPER_API_KEY")
SERPER_URL = "https://google.serper.dev/search"

OUTPUT_FILE = (
    PROJECT_ROOT
    / "backend"
    / "scrapers"
    / "opening_candidates.json"
)

SERPER_HEADERS = {
    "X-API-KEY": SERPER_API_KEY or "",
    "Content-Type": "application/json",
}


# Broad searches across different business categories and local sources.
SEARCHES = {
    "recently_opened_restaurants":
        'Charlotte NC new restaurants opened 2026 "now open" OR "just opened"',

    "coming_soon_restaurants":
        'Charlotte NC restaurants opening soon 2026 2027 "coming soon"',

    "new_coffee_shops":
        'Charlotte NC new coffee shops cafes bakeries opened 2026',

    "coming_coffee_shops":
        'Charlotte NC coffee shops cafes bakeries coming soon 2026 2027',

    "new_retail":
        'Charlotte NC new boutiques clothing stores shops opened 2026',

    "coming_retail":
        'Charlotte NC boutiques retail stores shops coming soon 2026 2027',

    "new_entertainment":
        'Charlotte NC new entertainment venues attractions bowling arcades opened 2026',

    "coming_entertainment":
        'Charlotte NC entertainment venues attractions arcades coming soon 2026 2027',

    "new_fitness":
        'Charlotte NC new gyms fitness studios yoga pilates opened 2026',

    "coming_fitness":
        'Charlotte NC gyms fitness studios yoga pilates coming soon 2026 2027',

    "axios_openings":
        'site:axios.com/local/charlotte new restaurants businesses opened Charlotte 2026',

    "charlottes_got_a_lot":
        'site:charlottesgotalot.com/blog Charlotte new restaurants openings 2026',

    "whatnow_openings":
        'site:whatnow.com/charlotte restaurant cafe retail opening Charlotte 2026 2027',

    "clt_today_openings":
        'Charlotte CLTtoday new restaurant retail coffee shop opening 2026 2027',

    "coming_soon_project":
        'Charlotte NC recently opened coming soon restaurants retail coffee entertainment'
}

COMING_TERMS = (
    "coming soon",
    "opening soon",
    "will open",
    "plans to open",
    "set to open",
    "expected to open",
    "opening in",
    "slated to open",
    "planned for",
)

OPEN_TERMS = (
    "now open",
    "just opened",
    "recently opened",
    "grand opening",
    "opened",
    "debuted",
    "began serving",
)
EXCLUDED_TERMS = [
    "bank",
    "banking",
    "corporate office",
    "office headquarters",
    "business conference",
    "conference",
    "trade show",
    "networking event",
    "business connections",
    "registration is open",
    "job fair",
    "employment",
    "real estate listings",
    "homes for sale",
    "apartments",
    "commercial construction",
    "stock market",
    "business forum",
    "chamber of commerce",
    "corporate expansion",
]

BUSINESS_TERMS = [
    "restaurant",
    "cafe",
    "coffee",
    "bakery",
    "bar",
    "boutique",
    "shop",
    "store",
    "retail",
    "salon",
    "spa",
    "gym",
    "fitness",
    "yoga",
    "pilates",
    "entertainment",
    "arcade",
    "attraction",
    "bowling",
    "market",
    "food hall",
    "ice cream",
    "dessert",
    "brewery",
    "winery",
    "museum",
    "gallery",
    "theater",
    "theatre",
    "escape room",
    "activity",
    "venue",
]

def is_relevant_business(title, snippet):
    text = f"{title} {snippet}".lower()

    if any(term in text for term in EXCLUDED_TERMS):
        return False

    return any(term in text for term in BUSINESS_TERMS)

def normalize_url(url):
    parts = urlsplit(url or "")
    return urlunsplit((
        parts.scheme.lower(),
        parts.netloc.lower(),
        parts.path.rstrip("/"),
        "",
        "",
    ))


def classify_status(text):
    text = text.lower()

    coming = any(term in text for term in COMING_TERMS)
    opened = any(term in text for term in OPEN_TERMS)

    if coming and not opened:
        return "coming_soon_candidate"

    if opened and not coming:
        return "recently_opened_candidate"

    return "needs_review"


def extract_date_hint(text):
    patterns = [
        r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2}(?:,\s*20\d{2})?\b",
        r"\b(?:early|mid|late)\s+20\d{2}\b",
        r"\b(?:spring|summer|fall|autumn|winter)\s+20\d{2}\b",
        r"\b20\d{2}\b",
    ]

    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(0)

    return None


def search_serper(query):
    response = requests.post(
        SERPER_URL,
        headers=SERPER_HEADERS,
        json={
            "q": query,
            "gl": "us",
            "hl": "en",
            "num": 10,
        },
        timeout=35,
    )

    if not response.ok:
        print("Serper error:", response.status_code, response.text)
        response.raise_for_status()

    return response.json().get("organic", [])


def scrape_article_metadata(url):
    """Retrieve public article metadata when the source allows access."""

    try:
        response = requests.get(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (compatible; myCity/1.0)"
            },
            timeout=12,
        )
        response.raise_for_status()

    except requests.RequestException:
        return {}

    soup = BeautifulSoup(response.text, "html.parser")

    metadata = {}

    selectors = {
        'meta[property="og:title"]': "page_title",
        'meta[property="og:description"]': "page_description",
        'meta[name="description"]': "meta_description",
        'meta[property="article:published_time"]': "published_at",
        'meta[name="date"]': "published_at",
    }

    for selector, key in selectors.items():
        tag = soup.select_one(selector)

        if tag and tag.get("content"):
            metadata[key] = tag["content"].strip()[:1000]

    # Extract useful structured information when available.
    for script in soup.find_all(
        "script",
        type="application/ld+json"
    )[:8]:

        try:
            data = json.loads(
                script.string or script.get_text() or ""
            )
        except (ValueError, TypeError):
            continue

        objects = data if isinstance(data, list) else [data]

        for item in objects:
            if not isinstance(item, dict):
                continue

            if item.get("headline"):
                metadata["page_title"] = str(
                    item["headline"]
                )[:300]

            if item.get("datePublished"):
                metadata["published_at"] = str(
                    item["datePublished"]
                )[:100]

            if item.get("articleBody"):
                metadata["article_excerpt"] = re.sub(
                    r"\s+",
                    " ",
                    str(item["articleBody"])
                )[:1500]

            if item.get("name") and item.get("@type") in (
                "LocalBusiness",
                "Restaurant",
                "Store",
                "CafeOrCoffeeShop",
            ):
                metadata["business_name_hint"] = item["name"]

                address = item.get("address")

                if isinstance(address, dict):
                    metadata["address_hint"] = ", ".join(
                        str(address.get(key, ""))
                        for key in (
                            "streetAddress",
                            "addressLocality",
                            "addressRegion",
                            "postalCode",
                        )
                        if address.get(key)
                    )

    return metadata


def main():

    if not SERPER_API_KEY:
        raise SystemExit(
            "SERPER_API_KEY is missing from backend/.env"
        )

    discovered = {}
    failures = []

    for search_name, query in SEARCHES.items():

        print(f"\nSearching: {search_name}")

        try:
            results = search_serper(query)

        except requests.RequestException as error:
            print(f"Search failed: {error}")

            failures.append({
                "search": search_name,
                "error": str(error),
            })

            continue

        for result in results:

            title = (result.get("title") or "").strip()
            snippet = (result.get("snippet") or "").strip()
            link = normalize_url(result.get("link") or "")

            if not title or not snippet or not link:
                continue
            if not is_relevant_business(title, snippet):
                continue
            combined = f"{title}. {snippet}"

            # Keep Charlotte-area results.
            area_terms = (
                "charlotte",
                "concord",
                "huntersville",
                "pineville",
                "matthews",
                "mint hill",
                "cornelius",
                "davidson",
                "fort mill",
            )

            if not any(
                area in combined.lower()
                for area in area_terms
            ):
                continue

            # Avoid scraping the same URL repeatedly.
            if link in discovered:
                if search_name not in discovered[link]["discovered_by"]:
                    discovered[link]["discovered_by"].append(
                        search_name
                    )
                continue

            print(f"  Found: {title}")

            metadata = scrape_article_metadata(link)

            full_text = " ".join(
                str(value)
                for value in metadata.values()
            )

            combined_text = f"{combined} {full_text}"

            status = classify_status(combined_text)

            description = (
                metadata.get("page_description")
                or metadata.get("meta_description")
                or snippet
            )

            discovered[link] = {
                "name": (
                    metadata.get("business_name_hint")
                    or title.split(" | ")[0].split(" - ")[0][:100]
                ),
                "status_candidate": status,
                "date_hint": (
                    extract_date_hint(combined_text)
                    or extract_date_hint(combined)
                ),
                "description": description,
                "source_url": link,
                "source_domain": urlsplit(link).netloc,
                "location": (
                    metadata.get("address_hint")
                    or "Charlotte area - verify address"
                ),
                "category": None,
                "page_metadata": metadata,
                "discovered_by": [search_name],
                "verified": False,
                "review_notes": (
                    "Verify business name, location, opening status, "
                    "and date before importing."
                ),
            }

        time.sleep(0.3)

    candidates = list(discovered.values())

    recently_opened = [
        item for item in candidates
        if item["status_candidate"] == "recently_opened_candidate"
    ]

    coming_soon = [
        item for item in candidates
        if item["status_candidate"] == "coming_soon_candidate"
    ]

    needs_review = [
        item for item in candidates
        if item["status_candidate"] == "needs_review"
    ]

    output = {
        "generated_at": datetime.now().astimezone().isoformat(),
        "search_area": "Charlotte, North Carolina metro area",
        "search_count": len(SEARCHES),
        "candidate_count": len(candidates),
        "recently_opened_candidates": len(recently_opened),
        "coming_soon_candidates": len(coming_soon),
        "needs_review": len(needs_review),
        "failed_searches": failures,
        "candidates": candidates,
    }

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    OUTPUT_FILE.write_text(
        json.dumps(output, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print("\nDiscovery complete!")
    print(f"Total candidates: {len(candidates)}")
    print(f"Recently opened: {len(recently_opened)}")
    print(f"Coming soon: {len(coming_soon)}")
    print(f"Needs review: {len(needs_review)}")
    print(f"Failed searches: {len(failures)}")
    print(f"Saved to: {OUTPUT_FILE}")
    print("\nNo database records were inserted.")


if __name__ == "__main__":
    main()
