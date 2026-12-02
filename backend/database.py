import os

import mysql.connector
from dotenv import load_dotenv

# Local development reads backend/.env. On a host, the real environment
# variables are used instead (load_dotenv does not override them).
load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))
load_dotenv()


def get_db_connection():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        database=os.getenv("DB_NAME", "myCity"),
    )