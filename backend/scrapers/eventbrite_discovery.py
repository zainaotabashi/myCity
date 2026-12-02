
import json
import os
import re
import requests

from pathlib import Path
from datetime import datetime
from urllib.parse import urlparse, urlsplit, urlunsplit
from dotenv import load_dotenv


# Project configuration
PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / "backend" / ".env")

API_KEY = os.getenv("SERPER_API_KEY")
SEARCH_URL = "https://google.serper.dev/search"

OUTPUT_FILE = (
    PROJECT_ROOT / "backend" / "scrapers"
    / "eventbrite_search_results.json"
)

HEADERS = {
    "X-API-KEY": API_KEY or "",
    "Content-Type": "application/json"
}

# Current date
TODAY = datetime.now().date()

SEARCHES = {
    "Markets & Pop-Ups":
        'site:eventbrite.com/e/ "Charlotte" '
        '(market OR "pop up" OR vendor OR artisan)',

    "Festivals":
        'site:eventbrite.com/e/ "Charlotte NC" '
        '(festival OR celebration OR fair)',

    "Food & Drink":
        'site:eventbrite.com/e/ "Charlotte NC" '
        '(food OR brunch OR tasting OR culinary)',

    "Concerts & Music":
        'site:eventbrite.com/e/ "Charlotte NC" '
        '(concert OR music OR DJ)',

    "Arts & Culture":
        'site:eventbrite.com/e/ "Charlotte NC" '
        '(art OR culture OR exhibition OR workshop)',

    "Community & Family":
        'site:eventbrite.com/e/ "Charlotte NC" '
        '(community OR family OR networking)',

    "Nightlife":
        'site:eventbrite.com/e/ "Charlotte NC" '
        '(nightlife OR party OR social)',

    "Holiday":
        'site:eventbrite.com/e/ "Charlotte NC" '
        '(holiday OR Christmas OR Thanksgiving OR Halloween)'
}

MONTHS = {
    name.lower(): number
    for number, name in enumerate(
        [
            "", "January", "February", "March", "April",
            "May", "June", "July", "August", "September",
            "October", "November", "December"
        ]
    )
    if name
}


def clean_url(url):
    parts = urlsplit(url)

    return urlunsplit((
        parts.scheme,
        parts.netloc.lower(),
        parts.path.rstrip("/"),
        "",
        ""
    ))


def extract_date(snippet):
    """Extract a possible date from a search snippet."""

    if not snippet:
        return None

    # Example: November 27, 2026
    match = re.search(
        r'\b(January|February|March|April|May|June|July|'
        r'August|September|October|November|December)'
        r'\s+(\d{1,2})(?:st|nd|rd|th)?'
        r'(?:,?\s+(\d{4}))?\b',
        snippet,
        re.IGNORECASE
    )

    # Example: 11/27/2026
    if not match:
        numeric = re.search(
            r'\b(\d{1,2})/(\d{1,2})/(\d{4})\b',
            snippet
        )

        if numeric:
            try:
                return datetime(
                    int(numeric.group(3)),
                    int(numeric.group(1)),
                    int(numeric.group(2))
                ).date()
            except ValueError:
                return None

        return None

    month = MONTHS[match.group(1).lower()]
    day = int(match.group(2))
    year = int(match.group(3)) if match.group(3) else TODAY.year

    try:
        parsed = datetime(year, month, day).date()

        # If no year was supplied and the date has passed,
        # the next occurrence may be in the following year.
        if not match.group(3) and parsed < TODAY:
            parsed = datetime(
                year + 1, month, day
            ).date()

        return parsed

    except ValueError:
        return None


def search_eventbrite(query, category):
    response = requests.post(
        SEARCH_URL,
        headers=HEADERS,
        json={
            "q": query,
            "gl": "us",
            "hl": "en",
            "num": 10
        },
        timeout=30
    )

    response.raise_for_status()

    results = []

    for item in response.json().get("organic", []):
        url = item.get("link", "")
        parsed = urlparse(url)

        if parsed.netloc.lower() not in {
            "eventbrite.com",
            "www.eventbrite.com"
        }:
            continue

        if not parsed.path.startswith("/e/"):
            continue

        title = item.get("title", "").strip()
        snippet = item.get("snippet", "").strip()

        if not title:
            continue

        combined_text = f"{title} {snippet}".lower()

        possible_date = extract_date(snippet)

        # Location is not considered verified just because
        # the word Charlotte appears in a recommendation.
        mentions_charlotte = "charlotte" in combined_text

        is_upcoming = (
            possible_date is not None
            and possible_date >= TODAY
        )

        results.append({
            "name": title,
            "description": snippet,
            "category": category,
            "source_name": "Eventbrite",
            "source_url": clean_url(url),

            "event_date": (
                possible_date.isoformat()
                if possible_date else None
            ),

            "start_time": None,
            "end_time": None,
            "address": None,
            "image_url": None,

            "mentions_charlotte": mentions_charlotte,
            "date_needs_verification": True,
            "location_needs_verification": True,

            "status": (
                "upcoming_candidate"
                if is_upcoming and mentions_charlotte
                else "needs_review"
            )
        })

    return results


def discover_events():
    if not API_KEY:
        raise RuntimeError(
            "SERPER_API_KEY not found. Check backend/.env."
        )

    all_events = {}
    failed_searches = []

    for category, query in SEARCHES.items():
        print(f"\nSearching: {category}")

        try:
            results = search_eventbrite(query, category)

            print(f"Found {len(results)} listings.")

            for event in results:
                url = event["source_url"]

                if url not in all_events:
                    all_events[url] = event

        except requests.RequestException as error:
            print(f"Search failed: {error}")

            failed_searches.append({
                "category": category,
                "error": str(error)
            })

    events = list(all_events.values())

    upcoming = [
        event for event in events
        if event["status"] == "upcoming_candidate"
    ]

    review = [
        event for event in events
        if event["status"] == "needs_review"
    ]

    output = {
        "source": "Eventbrite search discovery",
        "searched_at": datetime.now().isoformat(),
        "total_unique_results": len(events),
        "upcoming_candidates": len(upcoming),
        "needs_review": len(review),
        "failed_searches": failed_searches,
        "events": events
    }

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with open(OUTPUT_FILE, "w", encoding="utf-8") as file:
        json.dump(
            output,
            file,
            indent=4,
            ensure_ascii=False
        )

    print("\nDiscovery complete!")
    print(f"Total unique results: {len(events)}")
    print(f"Upcoming candidates: {len(upcoming)}")
    print(f"Needs review: {len(review)}")
    print(f"Saved to: {OUTPUT_FILE}")


if __name__ == "__main__":
    discover_events()
