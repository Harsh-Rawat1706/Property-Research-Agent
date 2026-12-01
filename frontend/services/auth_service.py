from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from frontend.services.api_client import APIClient


class AuthService:
    def __init__(self):
        self.client = APIClient()

    def register(self, full_name: str, email: str, password: str):
        return self.client.post("/api/v1/auth/register", json={
            "full_name": full_name,
            "email": email,
            "password": password,
        })

    def login(self, email: str, password: str):
        return self.client.post("/api/v1/auth/login", json={
            "email": email,
            "password": password,
        })

    def me(self, token: str):
        return self.client.get("/api/v1/auth/me", token)

    def logout(self, token: str):
        return self.client.post("/api/v1/auth/logout", token)
