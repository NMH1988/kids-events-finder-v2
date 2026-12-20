"""Test helpers for the Streamlit app's tests; the safety fixtures live in the root conftest.py."""

import requests


class FakeResponse:
    """A minimal requests.Response stand-in with a JSON body."""

    def __init__(self, payload: dict, status: int = 200) -> None:
        """Keep the body and status code."""
        self.payload = payload
        self.status_code = status

    def json(self) -> dict:
        """Return the JSON body."""
        return self.payload

    def raise_for_status(self) -> None:
        """Raise like requests does for an error status."""
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")
