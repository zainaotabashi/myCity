import json
import re
import requests
import mysql.connector

from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
from datetime import datetime

from backend.database import get_db_connection


# --------------------------------------------------
# Configuration
# --------------------------------------------------

BASE_URL = "https://www.axios.com"
EVENTS_URL = "https://www.axios.com/local/charlotte/events"

HEADERS = {
    "User-Agent": "myCityStudentProject/1.0"
}

REQUEST_TIMEOUT = 20


# --------------------------------------------------
# Retrieve webpages
# --------------------------------------------------

def get_page(url):
    response = requests.get(
        url,
        headers=HEADERS,
        timeout=REQUEST_TIMEOUT
    )

    response.raise_for_status()

    return response.text


# --------------------------------------------------
# Find event listings
# --------------------------------------------------

def get_event_links():
    """
    Find event detail links on the Axios Charlotte
    events board.
    """

    html = get_page(EVENTS_URL)

    soup = BeautifulSoup(html, "html.parser")

    events = {}

    for link in soup.find_all("a", href=True):
        href = link["href"].strip()

        url = urljoin(BASE_URL, href)

        parsed = urlparse(url)

        # Only accept links hosted on axios.com.
        if parsed.netloc.lower() not in {
            "www.axios.com",
            "axios.com"
        }:
            continue

        path = parsed.path.rstrip("/")

        # Only collect Charlotte-local Axios articles
        # and event detail links.
        if not path.startswith("/local/charlotte/"):
            continue

        if path == "/local/charlotte/events":
            continue

        title = link.get_text(" ", strip=True)

        if not title:
            continue

        # Remove query parameters and fragments.
        clean_url = (
            f"{parsed.scheme}://{parsed.netloc}{path}"
        )

        events[clean_url] = {
            "listing_title": title,
            "url": clean_url
        }

    return events


# --------------------------------------------------
# Extract page metadata
# --------------------------------------------------

def get_meta_content(soup, *selectors):
    for selector in selectors:
        element = soup.select_one(selector)

        if element:
            value = element.get("content")

            if value:
                return value.strip()

    return None


def normalize_date(value):
    """
    Convert an ISO date or datetime to YYYY-MM-DD.
    """

    if not isinstance(value, str) or not value.strip():
        return None

    try:
        normalized = value.strip().replace("Z", "+00:00")

        parsed = datetime.fromisoformat(normalized)

        return parsed.date().isoformat()

    except ValueError:
        try:
            return datetime.strptime(
                value[:10],
                "%Y-%m-%d"
            ).date().isoformat()

        except ValueError:
            return None


# --------------------------------------------------
# Extract event details
# --------------------------------------------------

def extract_event_details(url, listing):
    """
    Extract available details from an Axios page.

    Only structured event information is used for dates.
    Ordinary article publication dates are not treated
    as event dates.
    """

    html = get_page(url)

    soup = BeautifulSoup(html, "html.parser")

    title_element = soup.find("h1")

    name = (
        title_element.get_text(" ", strip=True)
        if title_element
        else listing["listing_title"]
    )

    description = get_meta_content(
        soup,
        'meta[property="og:description"]',
        'meta[name="description"]'
    )

    image_url = get_meta_content(
        soup,
        'meta[property="og:image"]',
        'meta[name="twitter:image"]'
    )

    # Inspect structured event data.
    event_date = None
    start_time = None
    end_time = None
    address = None
    category = "Community"

    for script in soup.find_all(
        "script",
        type="application/ld+json"
    ):
        raw_json = script.string or script.get_text()

        try:
            data = json.loads(raw_json)

        except (json.JSONDecodeError, TypeError):
            continue

        objects = data if isinstance(data, list) else [data]

        for item in objects:
            if not isinstance(item, dict):
                continue

            graph = item.get("@graph")

            if isinstance(graph, list):
                objects.extend(
                    obj for obj in graph
                    if isinstance(obj, dict)
                )

            event_type = item.get("@type", [])

            if isinstance(event_type, str):
                event_types = [event_type]
            elif isinstance(event_type, list):
                event_types = event_type
            else:
                event_types = []

            is_event = any(
                str(value).lower() == "event"
                for value in event_types
            )

            if not is_event:
                continue

            event_date = normalize_date(
                item.get("startDate")
            )

            start_value = item.get("startDate")
            end_value = item.get("endDate")

            if isinstance(start_value, str) and "T" in start_value:
                try:
                    start_time = datetime.fromisoformat(
                        start_value.replace("Z", "+00:00")
                    ).time().replace(tzinfo=None).strftime("%H:%M:%S")
                except ValueError:
                    start_time = None

            if isinstance(end_value, str) and "T" in end_value:
                try:
                    end_time = datetime.fromisoformat(
                        end_value.replace("Z", "+00:00")
                    ).time().replace(tzinfo=None).strftime("%H:%M:%S")
                except ValueError:
                    end_time = None

            location = item.get("location", {})

            if isinstance(location, dict):
                location_address = location.get("address")

                if isinstance(location_address, str):
                    address = location_address

                elif isinstance(location_address, dict):
                    parts = [
                        location_address.get("streetAddress"),
                        location_address.get("addressLocality"),
                        location_address.get("addressRegion"),
                        location_address.get("postalCode")
                    ]

                    address = ", ".join(
                        part.strip()
                        for part in parts
                        if isinstance(part, str) and part.strip()
                    ) or None

            break

    return {
        "name": name,
        "description": description,
        "event_date": event_date,
        "start_time": start_time,
        "end_time": end_time,
        "category": category,
        "address": address,
        "source_name": "Axios Charlotte",
        "source_url": url,
        "image_url": image_url
    }


# --------------------------------------------------
# Save events to MySQL
# --------------------------------------------------

def save_events_to_database(events):
    connection = get_db_connection()

    cursor = None

    inserted = 0
    skipped = 0

    try:
        cursor = connection.cursor(dictionary=True)

        for event in events:

            if not event.get("name"):
                skipped += 1
                continue

            # Prevent importing the same URL more than once.
            cursor.execute(
                """
                SELECT eventID
                FROM Events
                WHERE sourceURL = %s
                LIMIT 1
                """,
                (event["source_url"],)
            )

            if cursor.fetchone():
                print(f"Already exists: {event['name']}")
                skipped += 1
                continue

            cursor.execute(
                """
                INSERT INTO Events (
                    placeID,
                    name,
                    description,
                    eventDate,
                    startTime,
                    endTime,
                    sourceName,
                    sourceURL,
                    category,
                    address,
                    imageURL
                )
                VALUES (
                    %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s
                )
                """,
                (
                    None,
                    event["name"][:100],
                    event["description"],
                    event["event_date"],
                    event["start_time"],
                    event["end_time"],
                    event["source_name"],
                    event["source_url"][:500],
                    event["category"],
                    event["address"],
                    event["image_url"][:500]
                    if event["image_url"]
                    else None
                )
            )

            inserted += 1

            print(f"Saved: {event['name']}")

        connection.commit()

        print("\nAxios Charlotte import complete.")
        print(f"New events saved: {inserted}")
        print(f"Events skipped: {skipped}")

    except mysql.connector.Error:
        connection.rollback()
        raise

    finally:
        if cursor:
            cursor.close()

        connection.close()


# --------------------------------------------------
# Run scraper
# --------------------------------------------------

def scrape_events():
    links = get_event_links()

    print(f"Found {len(links)} Axios Charlotte links.")

    events = []

    for url, listing in links.items():
        try:
            event = extract_event_details(url, listing)

            events.append(event)

            print(f"Collected: {event['name']}")

        except requests.RequestException as error:
            print(f"Request failed for {url}: {error}")

        except Exception as error:
            print(f"Could not process {url}: {error}")

    return events


if __name__ == "__main__":
    events = scrape_events()

    print(f"\nTotal pages collected: {len(events)}")

    save_events_to_database(events)