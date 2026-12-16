"""Place search for the origin and destination boxes.

Photon (OSM) first, since it finds street addresses. Open-Meteo, which only
knows towns and cities, covers for it when Photon fails.
"""

from __future__ import annotations

import logging

import requests
from django.conf import settings
from django.core.cache import cache

REQUEST_TIMEOUT_S = 10

log = logging.getLogger(__name__)


class GeocodingError(Exception):
    pass


def _label(props: dict) -> str:
    parts = [props.get("name"), props.get("city"), props.get("state"), props.get("country")]
    seen, out = set(), []
    for p in parts:
        if p and p not in seen:
            seen.add(p)
            out.append(p)
    return ", ".join(out)


def _get(url: str, params: dict) -> dict:
    resp = requests.get(
        url,
        params=params,
        timeout=REQUEST_TIMEOUT_S,
        headers={"User-Agent": settings.HTTP_USER_AGENT},
    )
    resp.raise_for_status()
    return resp.json()


def _photon(query: str, limit: int) -> list[dict]:
    body = _get(settings.PHOTON_URL, {"q": query, "limit": limit, "lang": "en"})
    results = []
    for f in body.get("features", []):
        coords = (f.get("geometry") or {}).get("coordinates")
        if not coords or len(coords) < 2:
            continue
        label = _label(f.get("properties", {}))
        if label:
            results.append({"label": label, "lat": coords[1], "lon": coords[0]})
    return results


def _open_meteo(query: str, limit: int) -> list[dict]:
    params = {"name": query, "count": limit, "language": "en"}
    body = _get(settings.OPEN_METEO_GEOCODING_URL, params)
    return [
        {
            "label": _label({**r, "state": r.get("admin1")}),
            "lat": r["latitude"],
            "lon": r["longitude"],
        }
        for r in body.get("results", [])
    ]


def search(query: str, limit: int = 6) -> list[dict]:
    query = query.strip()
    key = f"geo:{query.lower()}:{limit}"
    hit = cache.get(key)
    if hit is not None:
        return hit
    try:
        results = _photon(query, limit)
    except (requests.RequestException, ValueError) as exc:
        body = getattr(getattr(exc, "response", None), "text", "")
        log.warning("Photon search failed: %s %s", exc, body[:200])
        try:
            results = _open_meteo(query, limit)
        except (requests.RequestException, ValueError) as fallback_exc:
            log.warning("Open-Meteo search failed: %s", fallback_exc)
            raise GeocodingError("Place search is unavailable right now") from fallback_exc
    cache.set(key, results, 24 * 3600)
    return results
