import requests
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from frontend.config import API_BASE_URL


class APIError(Exception):
    def __init__(self, message: str, status_code: int | None = None, detail=None):
        super().__init__(message)
        self.status_code = status_code
        self.detail = detail


class APIClient:
    def __init__(self, timeout: int = 45):
        self.base_url = API_BASE_URL
        self.timeout = timeout

    def _headers(self, token: str | None = None) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    def request(self, method: str, path: str, token: str | None = None, **kwargs):
        try:
            response = requests.request(
                method=method.upper(),
                url=f"{self.base_url}{path}",
                headers=self._headers(token),
                timeout=self.timeout,
                **kwargs,
            )
        except requests.Timeout as error:
            raise APIError("The server took too long to respond. Please try again.", 504) from error
        except requests.ConnectionError as error:
            raise APIError("Cannot connect to the EstateIQ backend.", 0) from error
        except requests.RequestException as error:
            raise APIError("A network error occurred.", 0) from error

        if response.status_code >= 400:
            try:
                payload = response.json()
                detail = payload.get("detail", payload)
            except requests.JSONDecodeError:
                detail = response.text or "Request failed"
            messages = {
                401: "Your session is invalid or has expired. Please log in again.",
                403: "You do not have permission to perform this action.",
                404: "The requested resource was not found.",
                422: "Please check the submitted information.",
                500: "The server encountered an unexpected error.",
            }
            raise APIError(str(detail) if detail else messages.get(response.status_code, "Request failed"),
                            response.status_code, detail)
        if response.status_code == 204:
            return None
        return response.json()

    def get(self, path: str, token: str | None = None, params=None):
        return self.request("GET", path, token, params=params)

    def post(self, path: str, token: str | None = None, json=None):
        return self.request("POST", path, token, json=json)

    def delete(self, path: str, token: str | None = None):
        return self.request("DELETE", path, token)
