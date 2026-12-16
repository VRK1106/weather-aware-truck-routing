import requests
from django.core.cache import cache

from planner import geocoding


class FakeResponse:
    def __init__(self, status, body):
        self.status_code, self.body, self.text = status, body, str(body)

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} error", response=self)

    def json(self):
        return self.body


def test_falls_back_to_open_meteo_when_photon_refuses(monkeypatch, caplog):
    cache.clear()

    def fake_get(url, **kwargs):
        if "photon" in url:
            return FakeResponse(403, "blocked")
        row = {"name": "Denver", "admin1": "Colorado", "country": "United States",
               "latitude": 39.7, "longitude": -104.9}
        return FakeResponse(200, {"results": [row]})

    monkeypatch.setattr(requests, "get", fake_get)
    assert geocoding.search("Denver") == [
        {"label": "Denver, Colorado, United States", "lat": 39.7, "lon": -104.9}
    ]
    assert "403" in caplog.text
