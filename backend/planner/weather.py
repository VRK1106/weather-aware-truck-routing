"""Hourly forecasts from Open-Meteo, batched and cached.

Open-Meteo is free, needs no key, and accepts many coordinates in one
request. Its free tier counts every location as a call (600 a minute,
10,000 a day), so forecasts are fetched only on the corridor grid that
also feeds the heatmap, and each checkpoint's weather is interpolated from
the four grid cells around it (WeatherField). A plan costs at most a few
hundred locations no matter how many checkpoints it has, and each grid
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

BATCH_SIZE = 100
MAX_FORECAST_HOURS = 16 * 24
REQUEST_TIMEOUT_S = 45
HOURLY_VARS = "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall"
HOUR_S = 3600


class WeatherError(Exception):
    """The weather service failed."""


def point_key(point: LatLon) -> LatLon:
    return (round(point[0], 4), round(point[1], 4))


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


def _rate_limit_message(resp: requests.Response) -> str:
    """Open-Meteo names the limit it hit (minutely, hourly or daily) in "reason"."""
    try:
        reason = str(resp.json().get("reason", ""))
    except ValueError:
        reason = ""
    log.warning("Open-Meteo rate limit: %s", reason)
    if "daily" in reason.lower():
        return "Weather service daily limit reached; try again tomorrow"
    if "hourly" in reason.lower():
        return "Weather service hourly limit reached; try again later"
    return "Weather service rate limit reached; try again in a minute"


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
        raise WeatherError(_rate_limit_message(resp))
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
    """Hourly forecasts for every point, keyed by point_key(point).

    The window starts at the current hour and ends after until_ts.
    """
    hours = hours_needed(until_ts)
    hour_bucket = int(time.time() // HOUR_S)
    keys = sorted({point_key(p) for p in points})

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


def cell_centre(i: int, j: int, cell_deg: float) -> LatLon:
    """Centre of grid cell (i, j); the corridor grid and WeatherField share it."""
    return (round((i + 0.5) * cell_deg, 4), round((j + 0.5) * cell_deg, 4))


class WeatherField:
    """Forecasts on a regular lat/lon grid, readable at any point and time.

    A point's weather is the bilinear blend of the four surrounding cell
    centres (fewer at the corridor edge, re-weighted). At a cell centre it
    is exactly that cell's forecast.
    """

    def __init__(self, cell_deg: float, forecasts: dict[LatLon, HourlySeries]):
        self.cell_deg = cell_deg
        self.forecasts = forecasts

    def at(self, point: LatLon, ts: float) -> Weather | None:
        s = self.cell_deg
        fi = point[0] / s - 0.5
        fj = point[1] / s - 0.5
        i0, j0 = math.floor(fi), math.floor(fj)
        di, dj = fi - i0, fj - j0
        total = wind = gust = rain = snow = 0.0
        for i, wi in ((i0, 1 - di), (i0 + 1, di)):
            for j, wj in ((j0, 1 - dj), (j0 + 1, dj)):
                w = wi * wj
                if w <= 1e-9:
                    continue
                series = self.forecasts.get(cell_centre(i, j, s))
                reading = series.at(ts) if series else None
                if reading is None:
                    continue
                total += w
                wind += w * reading.wind_mph
                gust += w * reading.gust_mph
                rain += w * reading.rain_in_hr
                snow += w * reading.snow_in_hr
        if total <= 0:
            return None
        return Weather(wind_mph=wind / total, gust_mph=gust / total, rain_in_hr=rain / total, snow_in_hr=snow / total)
