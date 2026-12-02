from datetime import date
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from mysql.connector import Error

from backend.database import get_db_connection
from backend.models.event import EventCreate

router = APIRouter(prefix="/events", tags=["Events"])


# GET all events with optional filters
@router.get("/")
def get_events(
    search: Optional[str] = None,
    category: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    upcoming: bool = True,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0)
):
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        query = """
            SELECT *
            FROM Events
            WHERE 1=1
        """
        params = []

        if upcoming:
            query += """
                AND (
                    (endDate IS NOT NULL AND endDate >= CURDATE())
                    OR
                    (endDate IS NULL AND eventDate >= CURDATE())
                )
            """

        if search:
            query += """
                AND (
                    name LIKE %s
                    OR description LIKE %s
                    OR address LIKE %s
                )
            """
            search_term = f"%{search}%"
            params.extend([search_term, search_term, search_term])

        if category:
            query += " AND category = %s"
            params.append(category)

        if start_date:
            query += " AND COALESCE(endDate, eventDate) >= %s"
            params.append(start_date)

        if end_date:
            query += " AND eventDate <= %s"
            params.append(end_date)

        query += """
            ORDER BY eventDate ASC, startTime ASC
            LIMIT %s OFFSET %s
        """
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


# GET available event categories
@router.get("/categories/list")
def get_event_categories():
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT DISTINCT category
            FROM Events
            WHERE category IS NOT NULL
            ORDER BY category
        """)

        return cursor.fetchall()

    except Error as e:
        raise HTTPException(status_code=500, detail=str(e))

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


# GET one event by ID
@router.get("/{event_id}")
def get_event(event_id: int):
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute(
            "SELECT * FROM Events WHERE eventID = %s",
            (event_id,)
        )

        event = cursor.fetchone()

        if not event:
            raise HTTPException(
                status_code=404,
                detail="Event not found"
            )

        return event

    except Error as e:
        raise HTTPException(status_code=500, detail=str(e))

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


# POST create a new event
@router.post("/", status_code=201)
def create_event(event: EventCreate):
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        event_data = event.model_dump(
            by_alias=True,
            exclude_unset=True
        )

        if not event_data:
            raise HTTPException(
                status_code=400,
                detail="No event data provided"
            )

        columns = list(event_data.keys())
        values = list(event_data.values())

        column_names = ", ".join(
            f"`{column}`" for column in columns
        )
        placeholders = ", ".join(["%s"] * len(values))

        query = f"""
            INSERT INTO Events ({column_names})
            VALUES ({placeholders})
        """

        cursor.execute(query, values)
        connection.commit()

        return {
            "message": "Event created successfully",
            "eventID": cursor.lastrowid
        }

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