import os
from pathlib import Path

import requests
from dotenv import load_dotenv


# Load environment variables from backend/.env
BACKEND_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_DIR / ".env")

API_KEY = os.getenv("GOOGLE_MAPS_API_KEY")

URL = "https://places.googleapis.com/v1/places:searchText"


def search_places(query: str):
    if not API_KEY:
        raise RuntimeError("GOOGLE_MAPS_API_KEY is missing from backend/.env")

    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": API_KEY,
        "X-Goog-FieldMask": (
            "places.id,"
            "places.displayName,"
            "places.formattedAddress,"
            "places.location,"
            "places.types,"
            "places.photos,"
            "places.priceLevel"
        )
    }

    data = {
        "textQuery": query
    }

    response = requests.post(
        URL,
        headers=headers,
        json=data,
        timeout=15
    )

    response.raise_for_status()

    return response.json()


def get_photo(name: str, max_width: int = 500):
    """Fetch one place photo. `name` looks like places/<id>/photos/<ref>."""
    if not API_KEY:
        raise RuntimeError("GOOGLE_MAPS_API_KEY is missing from backend/.env")

    response = requests.get(
        f"https://places.googleapis.com/v1/{name}/media",
        params={"maxWidthPx": max_width, "key": API_KEY},
        timeout=15
    )
    response.raise_for_status()

    return response.content, response.headers.get("Content-Type", "image/jpeg")