import os
from datetime import date, time
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from backend.database import get_db_connection
from backend.routes.events import router as events_router
from backend.routes.openings import router as openings_router
from backend.routes.places import router as places_router
from backend.routes.users import router as users_router


app = FastAPI(
    title="myCity API",
    description="API for discovering places, events, favorites, and itineraries in Charlotte.",
    version="1.0.0"
)

# Deployed frontend address(es), comma-separated, set as FRONTEND_URL on the host.
extra_origins = [o.strip().rstrip("/") for o in os.getenv("FRONTEND_URL", "").split(",") if o.strip()]

# Allow the frontend to communicate with the backend.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        *extra_origins,
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5500",
        "http://127.0.0.1:5500",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Request models for existing endpoints

class FavoriteCreate(BaseModel):
    user_id: int
    place_id: int


class ItineraryCreate(BaseModel):
    user_id: int
    name: str = Field(min_length=1, max_length=100)
    description: Optional[str] = None


class ManualEvent(BaseModel):
    name: str
    description: Optional[str] = None
    event_date: Optional[date] = None
    end_date: Optional[date] = None
    start_time: Optional[time] = None
    end_time: Optional[time] = None
    place_id: Optional[int] = None
    category: Optional[str] = None
    address: Optional[str] = None
    source_name: str = "Manual Entry"
    source_url: Optional[str] = None
    image_url: Optional[str] = None


# Home

@app.get("/")
def home():
    return {"message": "Welcome to myCity"}


# Categories

@app.get("/categories")
def get_categories():
    connection = get_db_connection()
    cursor = None

    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute("SELECT * FROM Categories ORDER BY categoryName")
        return cursor.fetchall()

    finally:
        if cursor:
            cursor.close()
        connection.close()


# Create a manual event
# This is registered before the events router so "manual"
# is not interpreted as an event ID.

@app.post("/events/manual", status_code=201)
def create_manual_event(event: ManualEvent):
    connection = get_db_connection()
    cursor = connection.cursor()

    try:
        if event.place_id is not None:
            cursor.execute(
                "SELECT placeID FROM Places WHERE placeID = %s",
                (event.place_id,)
            )

            if cursor.fetchone() is None:
                raise HTTPException(
                    status_code=404,
                    detail="The specified place does not exist."
                )

        query = """
            INSERT INTO Events (
                placeID,
                name,
                description,
                eventDate,
                endDate,
                startTime,
                endTime,
                sourceName,
                sourceURL,
                category,
                address,
                imageURL
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """

        values = (
            event.place_id,
            event.name,
            event.description,
            event.event_date,
            event.end_date,
            event.start_time,
            event.end_time,
            event.source_name,
            event.source_url,
            event.category,
            event.address,
            event.image_url
        )

        cursor.execute(query, values)
        connection.commit()

        return {
            "message": "Event created successfully",
            "event_id": cursor.lastrowid,
            "name": event.name
        }

    except HTTPException:
        raise

    except Exception:
        connection.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not create the event."
        )

    finally:
        cursor.close()
        connection.close()


# Existing endpoint: add a favorite using a request body

@app.post("/favorites")
def add_favorite(favorite: FavoriteCreate):
    connection = get_db_connection()
    cursor = None

    try:
        cursor = connection.cursor(dictionary=True)

        cursor.execute(
            "SELECT userID FROM Users WHERE userID = %s",
            (favorite.user_id,)
        )
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="User not found")

        cursor.execute(
            "SELECT placeID FROM Places WHERE placeID = %s",
            (favorite.place_id,)
        )
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="Place not found")

        cursor.execute(
            """
            SELECT * FROM Favorites
            WHERE userID = %s AND placeID = %s
            """,
            (favorite.user_id, favorite.place_id)
        )
        if cursor.fetchone():
            raise HTTPException(
                status_code=409,
                detail="Place is already in favorites"
            )

        cursor.execute(
            """
            INSERT INTO Favorites (userID, placeID)
            VALUES (%s, %s)
            """,
            (favorite.user_id, favorite.place_id)
        )

        connection.commit()
        return {"message": "Favorite added successfully"}

    finally:
        if cursor:
            cursor.close()
        connection.close()


# Existing endpoint: create an itinerary using a request body

@app.post("/itineraries")
def create_itinerary(itinerary: ItineraryCreate):
    connection = get_db_connection()
    cursor = None

    try:
        cursor = connection.cursor()

        cursor.execute(
            "SELECT userID FROM Users WHERE userID = %s",
            (itinerary.user_id,)
        )
        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="User not found")

        cursor.execute(
            """
            INSERT INTO Itineraries (userID, name, description)
            VALUES (%s, %s, %s)
            """,
            (
                itinerary.user_id,
                itinerary.name,
                itinerary.description
            )
        )

        connection.commit()

        return {
            "message": "Itinerary created successfully",
            "itinerary_id": cursor.lastrowid
        }

    finally:
        if cursor:
            cursor.close()
        connection.close()


# Connect the separate route modules

app.include_router(places_router)
app.include_router(events_router)
app.include_router(users_router)
app.include_router(openings_router)