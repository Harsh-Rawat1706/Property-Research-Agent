import os
import psycopg
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

try:
    with psycopg.connect(
        DATABASE_URL,
        connect_timeout=15
    ) as conn:

        with conn.cursor() as cur:
            cur.execute("SELECT version()")
            print("Database connected!")
            print(cur.fetchone()[0])

except Exception as e:
    print("Database connection failed:")
    print(type(e).__name__, e)