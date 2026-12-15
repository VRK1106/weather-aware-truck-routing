"""Hourly forecasts from Open-Meteo, batched and cached.

Open-Meteo is free, needs no key, and accepts many coordinates in one
request. Points are rounded to a 0.05 degree grid (about 3.5 miles) so
nearby checkpoints on overlapping routes share one forecast, and each
point's forecast is cached for the current hour.

Units: wind in mph, precipitation and snowfall in inches. Open-Meteo
reports precipitation as the total over the preceding hour, which is the
in/hr rate the risk table expects. "Rain" here is rain + showers, since
Open-Meteo splits convective showers out of "rain".
"""

from __future__ import annotations

import logging
import math
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Iterable

import requests
from django.conf import settings
from django.core.cache import cache

from .geo import LatLon
from .risk import Weather

log = logging.getLogger(__name__)

GRID_DEG = 0.05
BATCH_SIZE = 100
MAX_FORECAST_HOURS = 16 * 24
REQUEST_TIMEOUT_S = 45
HOURLY_VARS = "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall"
HOUR_S = 3600


class WeatherError(Exception):
    """The weather service failed."""


def grid_key(point: LatLon, step: float = GRID_DEG) -> LatLon:
    return (round(round(point[0] / step) * step, 4), round(round(point[1] / step) * step, 4))


@dataclass(frozen=True)
class HourlySeries:
    start_ts: int  # unix time of the first hour
    wind: tuple[float, ...]
    gust: tuple[float, ...]
    rain: tuple[float, ...]
    snow: tuple[float, ...]

    def _value(self, values: tuple[float, ...], idx: int) -> float | None:
        if 0 <= idx < len(values):
            return values[idx]
        return None

    def at(self, ts: float) -> Weather | None:
        """Weather at a moment, or None outside the forecast window.

        Wind is an instantaneous reading, so the nearest hour is used.
        Rain and snow are totals for the hour ending at each timestamp,
        so the hour that contains the moment is the one ending after it.
        """
        rel = (ts - self.start_ts) / HOUR_S
        near = round(rel)
        ending = math.ceil(rel) if rel > 0 else 0
        wind = self._value(self.wind, near)
        gust = self._value(self.gust, near)
        rain = self._value(self.rain, ending)
        snow = self._value(self.snow, ending)
        if wind is None or rain is None or snow is None:
            return None
        return Weather(wind_mph=wind, gust_mph=gust or wind, rain_in_hr=rain, snow_in_hr=snow)


def _parse(item: dict) -> HourlySeries:
    h = item["hourly"]

    def clean(values: Iterable) -> tuple[float, ...]:
        return tuple(float(v) if v is not None else 0.0 for v in values)

    rain = tuple(r + s for r, s in zip(clean(h["rain"]), clean(h["showers"])))
    return HourlySeries(
        start_ts=int(h["time"][0]),
        wind=clean(h["wind_speed_10m"]),
        gust=clean(h["wind_gusts_10m"]),
        rain=rain,
        snow=clean(h["snowfall"]),
    )


def _fetch_batch(points: list[LatLon], hours: int) -> list[HourlySeries]:
    params = {
        "latitude": ",".join(f"{p[0]:.4f}" for p in points),
        "longitude": ",".join(f"{p[1]:.4f}" for p in points),
        "hourly": HOURLY_VARS,
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timeformat": "unixtime",
        "timezone": "GMT",
        "forecast_hours": hours,
    }
    try:
        resp = requests.get(
            settings.OPEN_METEO_URL,
            params=params,
            timeout=REQUEST_TIMEOUT_S,
            headers={"User-Agent": settings.HTTP_USER_AGENT},
        )
    except requests.RequestException as exc:
        raise WeatherError(f"Weather service unreachable: {exc.__class__.__name__}") from exc
    if resp.status_code == 429:
        raise WeatherError("Weather service rate limit reached; try again in a minute")
    if resp.status_code >= 400:
        raise WeatherError(f"Weather service error (HTTP {resp.status_code})")
    data = resp.json()
    items = data if isinstance(data, list) else [data]
    if len(items) != len(points):
        raise WeatherError("Weather service returned an unexpected number of locations")
    return [_parse(item) for item in items]


def hours_needed(until_ts: float, now_ts: float | None = None) -> int:
    """Forecast hours from the current hour through until_ts, in whole days."""
    now_ts = time.time() if now_ts is None else now_ts
    hours = math.ceil((until_ts - now_ts) / HOUR_S) + 2
    days = max(1, math.ceil(hours / 24))
    return min(days * 24, MAX_FORECAST_HOURS)


def get_forecasts(points: Iterable[LatLon], until_ts: float) -> dict[LatLon, HourlySeries]:
    """Hourly forecasts for every point, keyed by grid_key(point).

    The window starts at the current hour and ends after until_ts.
    """
    hours = hours_needed(until_ts)
    hour_bucket = int(time.time() // HOUR_S)
    keys = sorted({grid_key(p) for p in points})

    result: dict[LatLon, HourlySeries] = {}
    missing: list[LatLon] = []
    cached = cache.get_many([f"wx:{hour_bucket}:{hours}:{k[0]}:{k[1]}" for k in keys])
    for k in keys:
        series = cached.get(f"wx:{hour_bucket}:{hours}:{k[0]}:{k[1]}")
        if series is None:
            missing.append(k)
        else:
            result[k] = series

    batches = [missing[i : i + BATCH_SIZE] for i in range(0, len(missing), BATCH_SIZE)]
    if batches:
        with ThreadPoolExecutor(max_workers=3) as pool:
            fetched = list(pool.map(lambda b: _fetch_batch(b, hours), batches))
        to_cache = {}
        for batch, series_list in zip(batches, fetched):
            for k, series in zip(batch, series_list):
                result[k] = series
                to_cache[f"wx:{hour_bucket}:{hours}:{k[0]}:{k[1]}"] = series
        cache.set_many(to_cache)
    log.info("Weather: %d points, %d fetched in %d batches", len(keys), len(missing), len(batches))
    return result
