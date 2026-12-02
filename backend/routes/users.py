
from fastapi import APIRouter, HTTPException
from mysql.connector import Error

from backend.database import get_db_connection
from backend.models.user import UserCreate, UserResponse

router = APIRouter(prefix="/users", tags=["Users"])


# GET all users
@router.get("/")
def get_users():
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT userID, name, email
            FROM Users
            ORDER BY name
        """)

        return cursor.fetchall()

    except Error as e:
        raise HTTPException(status_code=500, detail=str(e))

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


# GET one user
@router.get("/{user_id}")
def get_user(user_id: int):
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT userID, name, email
            FROM Users
            WHERE userID = %s
        """, (user_id,))

        user = cursor.fetchone()

        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        return user

    except Error as e:
        raise HTTPException(status_code=500, detail=str(e))

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


# REGISTER a user
@router.post("/register", status_code=201)
def register_user(user: UserCreate):
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute(
            "SELECT userID FROM Users WHERE email = %s",
            (user.email,)
        )

        if cursor.fetchone():
            raise HTTPException(
                status_code=409,
                detail="Email is already registered"
            )

        # Hash the password before storing it
        from pwdlib import PasswordHash
        password_hash = PasswordHash.recommended().hash(user.password)

        cursor.execute("""
            INSERT INTO Users (name, email, password)
            VALUES (%s, %s, %s)
        """, (user.name, user.email, password_hash))

        connection.commit()

        return {
            "message": "User registered successfully",
            "userID": cursor.lastrowid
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


# GET a user's favorite places
@router.get("/{user_id}/favorites")
def get_user_favorites(user_id: int):
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT p.*
            FROM Favorites f
            JOIN Places p ON f.placeID = p.placeID
            WHERE f.userID = %s
            ORDER BY p.name
        """, (user_id,))

        return cursor.fetchall()

    except Error as e:
        raise HTTPException(status_code=500, detail=str(e))

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


# ADD a favorite place
@router.post("/{user_id}/favorites/{place_id}", status_code=201)
def add_favorite(user_id: int, place_id: int):
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute(
            "SELECT userID FROM Users WHERE userID = %s",
            (user_id,)
        )

        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="User not found")

        cursor.execute(
            "SELECT placeID FROM Places WHERE placeID = %s",
            (place_id,)
        )

        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="Place not found")

        cursor.execute("""
            SELECT userID FROM Favorites
            WHERE userID = %s AND placeID = %s
        """, (user_id, place_id))

        if cursor.fetchone():
            raise HTTPException(
                status_code=409,
                detail="Place is already in favorites"
            )

        cursor.execute("""
            INSERT INTO Favorites (userID, placeID)
            VALUES (%s, %s)
        """, (user_id, place_id))

        connection.commit()

        return {"message": "Favorite added successfully"}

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


# REMOVE a favorite place
@router.delete("/{user_id}/favorites/{place_id}")
def remove_favorite(user_id: int, place_id: int):
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute("""
            DELETE FROM Favorites
            WHERE userID = %s AND placeID = %s
        """, (user_id, place_id))

        connection.commit()

        if cursor.rowcount == 0:
            raise HTTPException(
                status_code=404,
                detail="Favorite not found"
            )

        return {"message": "Favorite removed successfully"}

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


# GET a user's itineraries
@router.get("/{user_id}/itineraries")
def get_user_itineraries(user_id: int):
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT *
            FROM Itineraries
            WHERE userID = %s
            ORDER BY itineraryID DESC
        """, (user_id,))

        return cursor.fetchall()

    except Error as e:
        raise HTTPException(status_code=500, detail=str(e))

    finally:
        if cursor:
            cursor.close()
        if connection and connection.is_connected():
            connection.close()


# CREATE an itinerary
@router.post("/{user_id}/itineraries", status_code=201)
def create_itinerary(user_id: int, name: str, description: str = None):
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute(
            "SELECT userID FROM Users WHERE userID = %s",
            (user_id,)
        )

        if not cursor.fetchone():
            raise HTTPException(status_code=404, detail="User not found")

        cursor.execute("""
            INSERT INTO Itineraries (userID, name, description)
            VALUES (%s, %s, %s)
        """, (user_id, name, description))

        connection.commit()

        return {
            "message": "Itinerary created successfully",
            "itineraryID": cursor.lastrowid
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
