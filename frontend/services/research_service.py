from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from frontend.services.api_client import APIClient


class ResearchService:
    def __init__(self):
        self.client = APIClient(timeout=180)

    def create_session(self, token: str, title: str | None = None):
        return self.client.post(
            "/api/v1/research/sessions",
            token,
            json={"title": title},
        )

    def generate(self, token: str, thread_id: str, query: str):
        return self.client.post(
            f"/api/v1/research/sessions/{thread_id}/generate",
            token,
            json={"query": query},
        )

    def resume(self, token: str, thread_id: str, answer: str):
        return self.client.post(
            f"/api/v1/research/sessions/{thread_id}/resume",
            token,
            json={"answer": answer},
        )

    def list_sessions(self, token: str, limit: int = 100, offset: int = 0):
        return self.client.get(
            "/api/v1/research/sessions",
            token,
            params={"limit": limit, "offset": offset},
        )

    def get_session(self, token: str, thread_id: str):
        return self.client.get(
            f"/api/v1/research/sessions/{thread_id}",
            token,
        )

    def get_preferences(self, token: str):
        return self.client.get("/api/v1/preferences/me", token)

    def delete_session(self, token: str, thread_id: str):
        return self.client.delete(
            f"/api/v1/research/sessions/{thread_id}",
            token,
        )
