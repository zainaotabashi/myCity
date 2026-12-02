from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Response
from mysql.connector import Error

from backend.database import get_db_connection
from backend.models.place import PlaceCreate
from backend.services.google_places import search_places, get_photo

router = APIRouter(prefix="/places", tags=["Places"])


# GET all places with optional filters
@router.get("/")
def get_places(
    category: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0)
):
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        query = "SELECT * FROM Places WHERE 1=1"
        params = []

        if category:
            query += " AND category = %s"
            params.append(category)

        if search:
            # Every word must appear somewhere in name, description,
            # address or category ("south end", "matcha cafe", ...).
            for term in search.split():
                query += """
                    AND (name LIKE %s OR description LIKE %s
                         OR address LIKE %s OR category LIKE %s)
                """
                like = f"%{term}%"
                params.extend([like, like, like, like])

        query += " ORDER BY name LIMIT %s OFFSET %s"
        params.extend([limit, offset])

        cursor.execute(query, params)
        return cursor.fetchall()

    except Error as e:
        raise HTTPException(status_code=500, detail=str(e))

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


# SEARCH Google Places
@router.get("/search")
def google_places_search(
    query: str = Query(..., min_length=1)
):
    try:
        return search_places(query)

    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


# GET a place photo (proxied so the Google key stays on the server)
@router.get("/photo")
def place_photo(
    name: str = Query(..., min_length=10),
    w: int = Query(default=500, ge=100, le=1200)
):
    if (not name.startswith("places/") or "/photos/" not in name
            or ".." in name):
        raise HTTPException(status_code=400, detail="Invalid photo name")

    try:
        content, content_type = get_photo(name, w)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))

    return Response(
        content=content,
        media_type=content_type,
        headers={"Cache-Control": "public, max-age=86400"}
    )


# GET one place by ID
@router.get("/{place_id}")
def get_place(place_id: int):
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute(
            "SELECT * FROM Places WHERE placeID = %s",
            (place_id,)
        )

        place = cursor.fetchone()

        if not place:
            raise HTTPException(
                status_code=404,
                detail="Place not found"
            )

        return place

    except Error as e:
        raise HTTPException(status_code=500, detail=str(e))

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


# POST create a place
@router.post("/", status_code=201)
def create_place(place: PlaceCreate):
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        # Saving the same Google place twice returns the existing row.
        if place.google_place_id:
            cursor.execute(
                "SELECT placeID FROM Places WHERE googlePlaceID = %s",
                (place.google_place_id,)
            )
            existing = cursor.fetchone()
            if existing:
                return {
                    "message": "Place already saved",
                    "placeID": existing[0]
                }

        place_data = place.model_dump(
            by_alias=True,
            exclude_unset=True
        )

        columns = list(place_data.keys())
        values = list(place_data.values())

        column_names = ", ".join(
            f"`{column}`" for column in columns
        )
        placeholders = ", ".join(["%s"] * len(values))

        query = f"""
            INSERT INTO Places ({column_names})
            VALUES ({placeholders})
        """

        cursor.execute(query, values)
        connection.commit()

        return {
            "message": "Place created successfully",
            "placeID": cursor.lastrowid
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