from datetime import date
from typing import Optional

from fastapi import APIRouter, HTTPException
from mysql.connector import Error
from pydantic import BaseModel

from backend.database import get_db_connection
from backend.services.google_places import search_places

router = APIRouter(prefix="/openings", tags=["Openings"])

CATEGORY_BY_TYPE = [
    ("coffee_shop", "Coffee"), ("cafe", "Coffee"), ("tea_house", "Coffee"),
    ("bakery", "Coffee"), ("brunch_restaurant", "Brunch"),
    ("dessert_shop", "Dessert"), ("ice_cream_shop", "Dessert"),
    ("candy_store", "Dessert"),
    ("restaurant", "Restaurants"), ("bar", "Nightlife"),
    ("night_club", "Nightlife"), ("shopping_mall", "Shopping"),
    ("store", "Shopping"), ("park", "Outdoors"),
    ("museum", "Entertainment"), ("tourist_attraction", "Entertainment"),
]


class OpeningCreate(BaseModel):
    name: str
    status: str = "new"                  # "new" or "coming_soon"
    open_date: Optional[date] = None     # real opening date, or the expected one
    open_note: Optional[str] = None      # e.g. "Early 2027" when there is no exact date
    category: Optional[str] = None
    address: Optional[str] = None
    description: Optional[str] = None
    source_url: Optional[str] = None
    image_url: Optional[str] = None      # your own photo, e.g. /openings/la-la-land.jpg
    search_text: Optional[str] = None    # what to look up on Google (default: the name)
    lookup: bool = True                  # fill address / photo / Google ID from Google Places
    photo_only: bool = False             # use Google only for a photo (e.g. another branch of the same brand)


# GET openings (optionally only "new" or "coming_soon")
@router.get("/")
def get_openings(status: Optional[str] = None):
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        query = "SELECT * FROM Openings"
        params = []
        if status:
            query += " WHERE status = %s"
            params.append(status)

        # newest openings first; coming soon = soonest first; undated last
        query += """
            ORDER BY status,
                     (openDate IS NULL),
                     CASE WHEN status = 'new'
                          THEN -TO_DAYS(openDate)
                          ELSE TO_DAYS(openDate) END,
                     openingID DESC
        """
        cursor.execute(query, params)
        return cursor.fetchall()

    except Error as e:
        raise HTTPException(status_code=500, detail=str(e))

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


# POST add an opening
@router.post("/", status_code=201)
def create_opening(opening: OpeningCreate):
    if opening.status not in ("new", "coming_soon"):
        raise HTTPException(
            status_code=400,
            detail='status must be "new" or "coming_soon"'
        )

    hit = None
    if opening.lookup:
        try:
            text = opening.search_text or (
                f"{opening.name} {opening.address or 'Charlotte NC'}"
            )
            found = search_places(text).get("places", [])
            hit = found[0] if found else None
        except Exception:
            hit = None  # still save it, just without Google details

    hit = hit or {}
    photos = hit.get("photos") or []
    types = hit.get("types") or []
    category = opening.category or next(
        (c for t, c in CATEGORY_BY_TYPE if t in types), None
    )
    address = opening.address or (None if opening.photo_only else hit.get("formattedAddress"))

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        values = (
            opening.status, opening.open_date, opening.open_note, category,
            address, opening.description,
            None if opening.photo_only else hit.get("id"),
            photos[0]["name"] if photos else None, opening.source_url,
            opening.image_url,
        )

        cursor.execute(
            "SELECT openingID FROM Openings "
            "WHERE LOWER(name) = LOWER(%s)",
            (opening.name,)
        )
        existing = cursor.fetchone()
        if existing:
            # Same name already added: update it with the new details.
            cursor.execute(
                """
                UPDATE Openings
                SET status = %s, openDate = %s, openNote = %s, category = %s,
                    address = %s, description = %s, googlePlaceID = %s,
                    photoName = %s, sourceURL = %s, imageURL = %s
                WHERE openingID = %s
                """,
                values + (existing[0],)
            )
            connection.commit()
            return {
                "message": "Updated",
                "openingID": existing[0],
                "matchedOnGoogle": (hit.get("displayName") or {}).get("text"),
                "matchedAddress": hit.get("formattedAddress"),
                "hasPhoto": bool(photos or opening.image_url),
            }

        cursor.execute(
            """
            INSERT INTO Openings (
                name, status, openDate, openNote, category, address,
                description, googlePlaceID, photoName, sourceURL, imageURL
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (opening.name,) + values
        )
        connection.commit()

        return {
            "message": "Opening added",
            "openingID": cursor.lastrowid,
            "matchedOnGoogle": (hit.get("displayName") or {}).get("text"),
            "matchedAddress": hit.get("formattedAddress"),
            "hasPhoto": bool(photos or opening.image_url),
        }

    except Error as e:
        if connection:
            connection.rollback()
        raise HTTPException(status_code=500, detail=str(e))

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


# DELETE an opening (for example one that matched the wrong place)
@router.delete("/{opening_id}")
def delete_opening(opening_id: int):
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        cursor.execute(
            "DELETE FROM Openings WHERE openingID = %s", (opening_id,)
        )
        connection.commit()

        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Opening not found")

        return {"message": "Opening removed"}

    except HTTPException:
        raise

    except Error as e:
        if connection:
            connection.rollback()
        raise HTTPException(status_code=500, detail=str(e))

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()