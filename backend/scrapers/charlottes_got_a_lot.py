import json
import requests
import mysql.connector

from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
from datetime import datetime
from backend.database import get_db_connection


BASE_URL = "https://www.charlottesgotalot.com"
EVENTS_URL = f"{BASE_URL}/events"

HEADERS = {
    "User-Agent": "myCityStudentProject/1.0"
}

REQUEST_TIMEOUT = 20

CATEGORY_URLS = [
    EVENTS_URL,
    f"{EVENTS_URL}/arts-theatre",
    f"{EVENTS_URL}/concerts",
    f"{EVENTS_URL}/sports",
    f"{EVENTS_URL}/expo",
    f"{EVENTS_URL}/festivals",
    f"{EVENTS_URL}/food-drink",
    f"{EVENTS_URL}/family",
    f"{EVENTS_URL}/community",
    f"{EVENTS_URL}/shopping",
    f"{EVENTS_URL}/nightlife",
    f"{EVENTS_URL}/outdoors",
]


CATEGORY_NAMES = {
    "arts-theatre": "Arts & Theater",
    "concerts": "Concerts",
    "sports": "Sports",
    "expo": "Expo",
    "festivals": "Festivals",
    "food-drink": "Food & Drink",
    "family": "Family",
    "community": "Community",
    "shopping": "Shopping",
    "nightlife": "Nightlife",
    "outdoors": "Outdoors",
    "holiday": "Holiday",
    "performing-arts": "Performing Arts",
}


def get_page(url):
    response = requests.get(
        url,
        headers=HEADERS,
        timeout=REQUEST_TIMEOUT
    )
    response.raise_for_status()
    return response.text


def get_meta_content(soup, *selectors):
    for selector in selectors:
        element = soup.select_one(selector)

        if element:
            value = element.get("content")

            if value:
                return value.strip()

    return None


def normalize_date(value):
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


def normalize_time(value):
    if not isinstance(value, str) or not value.strip():
        return None

    try:
        normalized = value.strip().replace("Z", "+00:00")
        parsed = datetime.fromisoformat(normalized)

        if "T" not in value:
            return None

        return parsed.time().replace(tzinfo=None).strftime("%H:%M:%S")
    except ValueError:
        return None


def get_json_ld_objects(soup):
    objects = []

    for script in soup.find_all(
        "script",
        type="application/ld+json"
    ):
        raw_json = script.string or script.get_text()

        try:
            data = json.loads(raw_json)
        except (json.JSONDecodeError, TypeError):
            continue

        if isinstance(data, list):
            objects.extend(data)

        elif isinstance(data, dict):
            objects.append(data)

            graph = data.get("@graph")

            if isinstance(graph, list):
                objects.extend(
                    item for item in graph
                    if isinstance(item, dict)
                )

    return objects


def find_event_object(objects):
    for item in objects:
        if not isinstance(item, dict):
            continue

        event_type = item.get("@type", [])

        if isinstance(event_type, str):
            event_types = [event_type]
        elif isinstance(event_type, list):
            event_types = event_type
        else:
            event_types = []

        if any(
            str(value).lower() == "event"
            for value in event_types
        ):
            return item

    return {}


def extract_address(location):
    if not isinstance(location, dict):
        return None

    address = location.get("address")

    if isinstance(address, str):
        return address.strip() or None

    if isinstance(address, dict):
        parts = [
            address.get("streetAddress"),
            address.get("addressLocality"),
            address.get("addressRegion"),
            address.get("postalCode")
        ]

        parts = [
            part.strip()
            for part in parts
            if isinstance(part, str) and part.strip()
        ]

        if parts:
            return ", ".join(parts)

    return None


def get_category_from_url(url):
    path_parts = [
        part
        for part in urlparse(url).path.strip("/").split("/")
        if part
    ]

    if len(path_parts) >= 2 and path_parts[0] == "events":
        slug = path_parts[1]

        return CATEGORY_NAMES.get(
            slug,
            slug.replace("-", " ").title()
        )

    return None


def get_event_links():
    events = {}

    for category_url in CATEGORY_URLS:
        try:
            print(f"Checking listing: {category_url}")

            html = get_page(category_url)
            soup = BeautifulSoup(html, "html.parser")

            for link in soup.find_all("a", href=True):
                url = urljoin(BASE_URL, link["href"])
                parsed = urlparse(url)

                if parsed.netloc.lower() != urlparse(BASE_URL).netloc.lower():
                    continue

                path = parsed.path.rstrip("/")

                parts = [
                    part
                    for part in path.strip("/").split("/")
                    if part
                ]

                # Event detail pages use /events/category/event-name.
                if len(parts) != 3 or parts[0] != "events":
                    continue

                title = link.get_text(" ", strip=True)

                if not title:
                    continue

                if title.upper() in {
                    "MORE",
                    "VIEW MORE",
                    "READ MORE"
                }:
                    continue

                clean_url = (
                    f"{parsed.scheme}://{parsed.netloc}{path}"
                )

                events[clean_url] = {
                    "listing_title": title
                }

        except requests.RequestException as error:
            print(f"Could not retrieve {category_url}: {error}")

    return events


def extract_event_details(url, listing):
    html = get_page(url)
    soup = BeautifulSoup(html, "html.parser")

    heading = soup.find("h1")

    name = (
        heading.get_text(" ", strip=True)
        if heading
        else listing.get("listing_title")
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

    if image_url:
        image_url = urljoin(url, image_url)

    event_object = find_event_object(
        get_json_ld_objects(soup)
    )

    start_date = event_object.get("startDate")
    end_date = event_object.get("endDate")

    event_date = normalize_date(start_date)
    start_time = normalize_time(start_date)
    end_time = normalize_time(end_date)

    location = event_object.get("location", {})
    address = extract_address(location)

    if not address:
        address_element = soup.select_one("address")

        if address_element:
            address = address_element.get_text(" ", strip=True)
            address = address or None

    category = get_category_from_url(url)

    if not name:
        name = event_object.get("name")

    if not description:
        description = event_object.get("description")

    if not image_url:
        event_image = event_object.get("image")

        if isinstance(event_image, str):
            image_url = urljoin(url, event_image)

        elif isinstance(event_image, dict):
            image_url = event_image.get("url")

        elif isinstance(event_image, list) and event_image:
            first_image = event_image[0]

            if isinstance(first_image, str):
                image_url = urljoin(url, first_image)

            elif isinstance(first_image, dict):
                image_url = first_image.get("url")

    return {
        "name": name,
        "description": description,
        "event_date": event_date,
        "start_time": start_time,
        "end_time": end_time,
        "category": category,
        "address": address,
        "source_name": "Charlotte's Got a Lot",
        "source_url": url,
        "image_url": image_url
    }


def save_events_to_database(events):
    connection = get_db_connection()
    cursor = None

    inserted = 0
    skipped = 0

    try:
        cursor = connection.cursor(dictionary=True)

        for event in events:
            if not event.get("name"):
                print("Skipping event without a name.")
                skipped += 1
                continue

            # Avoid inserting the same source URL twice.
            cursor.execute(
                """
                SELECT eventID
                FROM Events
                WHERE sourceURL = %s
                LIMIT 1
                """,
                (event["source_url"],)
            )

            existing = cursor.fetchone()

            if existing:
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

        print("\nDatabase import complete.")
        print(f"New events saved: {inserted}")
        print(f"Events skipped: {skipped}")

    except mysql.connector.Error:
        connection.rollback()
        raise

    finally:
        if cursor:
            cursor.close()

        connection.close()


def scrape_events():
    event_links = get_event_links()

    print(f"\nFound {len(event_links)} unique event links.\n")

    results = []

    for url, listing in event_links.items():
        try:
            event = extract_event_details(url, listing)

            results.append(event)

            print(f"Collected: {event['name']}")

        except requests.RequestException as error:
            print(f"Failed to retrieve {url}: {error}")

        except Exception as error:
            print(f"Could not process {url}: {error}")

    return results


if __name__ == "__main__":
    events = scrape_events()

    print(f"\nTotal events collected: {len(events)}")

    save_events_to_database(events)