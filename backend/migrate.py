"""
Brings the myCity database in line with what the backend code expects.
Safe to run more than once: it only adds tables/columns/indexes that are missing.

Run from the project root:   python -m backend.migrate
"""
import mysql.connector
from backend.database import get_db_connection

DB = "myCity"

TABLES = {
    "Openings": """
        CREATE TABLE Openings (
            openingID INT PRIMARY KEY AUTO_INCREMENT,
            name VARCHAR(100) NOT NULL,
            status VARCHAR(20) NOT NULL DEFAULT 'new',
            openDate DATE NULL,
            openNote VARCHAR(50) NULL,
            category VARCHAR(50) NULL,
            address VARCHAR(255) NULL,
            description TEXT NULL,
            googlePlaceID VARCHAR(255) NULL,
            photoName VARCHAR(500) NULL,
            imageURL VARCHAR(500) NULL,
            sourceURL VARCHAR(500) NULL,
            createdAt TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""",
    "Categories": """
        CREATE TABLE Categories (
            categoryID INT PRIMARY KEY AUTO_INCREMENT,
            categoryName VARCHAR(50) NOT NULL UNIQUE
        )""",
}

COLUMNS = {
    "Events": [
        ("endDate",     "DATE NULL AFTER eventDate"),
        ("sourceName",  "VARCHAR(100) NULL"),
        ("sourceURL",   "VARCHAR(500) NULL"),
        ("category",    "VARCHAR(50) NULL"),
        ("address",     "VARCHAR(255) NULL"),
        ("imageURL",    "VARCHAR(500) NULL"),
        ("isHoliday",   "BOOLEAN NOT NULL DEFAULT FALSE"),
        ("holidayName", "VARCHAR(100) NULL"),
    ],
    "Places": [
        ("photoName", "VARCHAR(500) NULL"),
    ],
    "Itineraries": [
        ("description", "TEXT NULL"),
    ],
}

INDEXES = {  # table: [(index name, column)]
    "Events": [("idx_events_sourceURL", "sourceURL"), ("idx_events_date", "eventDate")],
}

SEED_CATEGORIES = ["Coffee", "Restaurants", "Brunch", "Shopping", "Entertainment", "Outdoors", "Nightlife"]


def remove_examples(cur):
    """Delete the sample 'Example ...' places and anything pointing at them."""
    cur.execute("SELECT placeID FROM Places WHERE name LIKE 'Example %'")
    ids = [r[0] for r in cur.fetchall()]
    if not ids:
        return
    marks = ",".join(["%s"] * len(ids))
    for table in ("Favorites", "CheckIns", "Promotions", "ItineraryStops"):
        try:
            cur.execute(f"DELETE FROM {table} WHERE placeID IN ({marks})", ids)
        except mysql.connector.Error:
            pass  # table not present in this database
    cur.execute(f"UPDATE Events SET placeID = NULL WHERE placeID IN ({marks})", ids)
    cur.execute(f"DELETE FROM Places WHERE placeID IN ({marks})", ids)
    print(f"removed {len(ids)} example place(s)")


def main():
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        def exists(sql, *args):
            cur.execute(sql, args)
            return cur.fetchone()[0] > 0

        for table, ddl in TABLES.items():
            if not exists("SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s", DB, table):
                cur.execute(ddl); print(f"created table {table}")

        for table, cols in COLUMNS.items():
            for name, definition in cols:
                if not exists("SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s AND COLUMN_NAME=%s", DB, table, name):
                    cur.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}"); print(f"added {table}.{name}")

        for table, idxs in INDEXES.items():
            for idx, col in idxs:
                if not exists("SELECT COUNT(*) FROM information_schema.STATISTICS WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s AND INDEX_NAME=%s", DB, table, idx):
                    cur.execute(f"CREATE INDEX {idx} ON {table} ({col})"); print(f"added index {idx}")

        cur.execute("SELECT COUNT(*) FROM Categories")
        if cur.fetchone()[0] == 0:
            cur.executemany("INSERT INTO Categories (categoryName) VALUES (%s)", [(c,) for c in SEED_CATEGORIES])
            print(f"seeded {len(SEED_CATEGORIES)} categories")

        remove_examples(cur)
        conn.commit()
        print("Migration complete.")
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close(); conn.close()


if __name__ == "__main__":
    main()