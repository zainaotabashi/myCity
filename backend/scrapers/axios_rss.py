import requests
import xml.etree.ElementTree as ET
import mysql.connector

from datetime import datetime
from email.utils import parsedate_to_datetime

from backend.database import get_db_connection


RSS_URL = "https://api.axios.com/feed/audience/charlotte"
SOURCE_NAME = "Axios Charlotte"


def get_category(title, link, description=""):
    """Classify Axios articles for myCity."""

    text = f"{title} {link} {description}".lower()

    food_keywords = [
        "restaurant", "food", "drink", "coffee", "taco",
        "bar ", "bars", "brewery", "bakery", "cafe",
        "cocktail", "brunch", "dining", "pizza",
        "opening soon", "opens", "new spot"
    ]

    things_keywords = [
        "things to do", "attraction", "park", "museum",
        "hiking", "outdoor", "activity", "pop-up",
        "festival", "concert", "live music", "nightlife",
        "halloween", "market"
    ]

    event_keywords = [
        "event", "tickets", "registration", "race",
        "game", "performance", "exhibition", "show",
        "fair", "celebration"
    ]

    if any(keyword in text for keyword in food_keywords):
        return "Food & Drink"

    if any(keyword in text for keyword in event_keywords):
        return "Events"

    if any(keyword in text for keyword in things_keywords):
        return "Things to Do"

    return "Local News"


def fetch_articles():
    """Retrieve articles from the official Axios Charlotte RSS feed."""

    response = requests.get(
        RSS_URL,
        headers={"User-Agent": "myCity student project"},
        timeout=30
    )
    response.raise_for_status()

    root = ET.fromstring(response.content)
    articles = []

    for item in root.findall("./channel/item"):
        title = item.findtext("title", default="").strip()
        url = item.findtext("link", default="").strip()
        description = item.findtext("description", default="").strip()
        published = item.findtext("pubDate", default="").strip()

        if not title or not url:
            continue

        try:
            published_at = parsedate_to_datetime(published)
            published_date = published_at.date()
        except (ValueError, TypeError):
            published_date = None

        articles.append({
            "name": title[:100],
            "description": description,
            "sourceURL": url,
            "eventDate": published_date,
            "category": get_category(title, url, description),
        })

    return articles


def import_articles():
    articles = fetch_articles()
    connection = get_db_connection()
    cursor = connection.cursor()

    inserted = 0
    skipped = 0

    try:
        for article in articles:
            cursor.execute(
                """
                SELECT eventID
                FROM Events
                WHERE sourceURL = %s
                LIMIT 1
                """,
                (article["sourceURL"],)
            )

            if cursor.fetchone():
                skipped += 1
                continue

            cursor.execute(
                """
                INSERT INTO Events
                (
                    name,
                    description,
                    eventDate,
                    sourceName,
                    sourceURL,
                    category
                )
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    article["name"],
                    article["description"],
                    article["eventDate"],
                    SOURCE_NAME,
                    article["sourceURL"],
                    article["category"],
                )
            )

            inserted += 1

        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        cursor.close()
        connection.close()

    print("Axios Charlotte RSS import complete.")
    print(f"Articles retrieved: {len(articles)}")
    print(f"New articles saved: {inserted}")
    print(f"Duplicates skipped: {skipped}")


if __name__ == "__main__":
    import_articles()