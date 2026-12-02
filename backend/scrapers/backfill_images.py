"""
Fills in missing photos.
  Events: the og:image from the event's own page (sourceURL), then the linked
          place's photo, then a Google photo of the venue address.
  Places / Openings: a Google Places photo found by name + address.

Run from the project root (safe to re-run):
    python -m backend.scrapers.backfill_images
"""
import json
import time
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from backend.database import get_db_connection
from backend.services.google_places import API_KEY, URL as SEARCH_URL

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; myCityStudentProject/1.0)"}


def page_image(url):
    """Best image a web page advertises (og:image, twitter:image, JSON-LD)."""
    try:
        response = requests.get(url, headers=HEADERS, timeout=20)
        response.raise_for_status()
    except requests.RequestException:
        return None

    soup = BeautifulSoup(response.text, "html.parser")

    for selector in (
        'meta[property="og:image"]',
        'meta[property="og:image:url"]',
        'meta[name="twitter:image"]',
    ):
        element = soup.select_one(selector)
        if element and element.get("content", "").strip():
            return urljoin(url, element["content"].strip())[:500]

    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "")
        except (ValueError, TypeError):
            continue
        for item in (data if isinstance(data, list) else [data]):
            image = item.get("image") if isinstance(item, dict) else None
            if isinstance(image, list) and image:
                image = image[0]
            if isinstance(image, dict):
                image = image.get("url")
            if isinstance(image, str) and image.strip():
                return urljoin(url, image.strip())[:500]

    return None


def google_photo(text):
    """Photo name (places/<id>/photos/<ref>) of the best match, or None."""
    if not API_KEY:
        return None
    try:
        response = requests.post(
            SEARCH_URL,
            headers={
                "Content-Type": "application/json",
                "X-Goog-Api-Key": API_KEY,
                "X-Goog-FieldMask": "places.photos",
            },
            json={"textQuery": text},
            timeout=15,
        )
        response.raise_for_status()
    except requests.RequestException:
        return None

    for place in response.json().get("places", []):
        photos = place.get("photos") or []
        if photos:
            return photos[0]["name"]
    return None


def main():
    if not API_KEY:
        print("Note: GOOGLE_MAPS_API_KEY not set, so Google photos are skipped.")

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    counts = {"event page": 0, "event google": 0, "event none": 0,
              "place google": 0, "place none": 0}

    try:
        cursor.execute("""
            SELECT eventID, name, sourceURL, address, placeID
            FROM Events WHERE imageURL IS NULL OR imageURL = ''
        """)
        for event in cursor.fetchall():
            image, how = None, "event page"
            if event["sourceURL"]:
                image = page_image(event["sourceURL"])

            if not image:
                how = "event google"
                if event["placeID"]:
                    cursor.execute(
                        "SELECT photoName FROM Places WHERE placeID = %s",
                        (event["placeID"],))
                    row = cursor.fetchone()
                    image = row["photoName"] if row else None
                if not image and (event["address"] or event["name"]):
                    image = google_photo(
                        f'{event["address"] or event["name"]} Charlotte NC')
                    time.sleep(0.2)

            if image:
                cursor.execute(
                    "UPDATE Events SET imageURL = %s WHERE eventID = %s",
                    (image[:500], event["eventID"]))
                counts[how] += 1
                print(f"[{how}] {event['name'][:60]}")
            else:
                counts["event none"] += 1
                print(f"[no photo found] {event['name'][:60]}")

        cursor.execute("""
            SELECT placeID, name, address
            FROM Places WHERE photoName IS NULL OR photoName = ''
        """)
        for place in cursor.fetchall():
            photo = google_photo(f'{place["name"]} {place["address"] or "Charlotte NC"}')
            time.sleep(0.2)
            if photo:
                cursor.execute(
                    "UPDATE Places SET photoName = %s WHERE placeID = %s",
                    (photo, place["placeID"]))
                counts["place google"] += 1
                print(f"[place google] {place['name'][:60]}")
            else:
                counts["place none"] += 1

        cursor.execute("""
            SELECT openingID, name, address
            FROM Openings
            WHERE (photoName IS NULL OR photoName = '')
              AND (imageURL IS NULL OR imageURL = '')
        """)
        counts["opening google"] = counts["opening none"] = 0
        for opening in cursor.fetchall():
            photo = (google_photo(f'{opening["name"]} {opening["address"] or ""} Charlotte NC')
                     or google_photo(f'{opening["name"]} Charlotte NC'))
            time.sleep(0.2)
            if photo:
                cursor.execute(
                    "UPDATE Openings SET photoName = %s WHERE openingID = %s",
                    (photo, opening["openingID"]))
                counts["opening google"] += 1
                print(f"[opening google] {opening['name']}")
            else:
                counts["opening none"] += 1
                print(f"[no photo found] {opening['name']}")

        connection.commit()
        print("\nDone:", counts)
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


if __name__ == "__main__":
    main()