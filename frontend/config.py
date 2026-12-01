import os

from dotenv import load_dotenv


load_dotenv()
load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000").rstrip("/")
