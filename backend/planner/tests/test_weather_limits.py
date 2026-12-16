import pytest
import requests

from planner import weather


class Limited:
    status_code = 429

    def __init__(self, reason):
        self.reason_text = reason

    def json(self):
        return {"error": True, "reason": self.reason_text}


@pytest.mark.parametrize(
    "reason, expected",
    [
        ("Daily API request limit exceeded. Please try again tomorrow.", "daily limit"),
        ("Minutely API request limit exceeded. Please try again in one minute.", "in a minute"),
    ],
)
def test_rate_limit_message_matches_the_limit_hit(monkeypatch, caplog, reason, expected):
    monkeypatch.setattr(requests, "get", lambda *a, **k: Limited(reason))
    with pytest.raises(weather.WeatherError, match=expected):
        weather._fetch_batch([(39.1, -94.6)], 24)
    assert reason in caplog.text
