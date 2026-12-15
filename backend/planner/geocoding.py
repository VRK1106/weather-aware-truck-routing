"""Place search for the origin and destination boxes, via Photon (OSM)."""

from __future__ import annotations

import requests
from django.conf import settings
from django.core.cache import cache

REQUEST_TIMEOUT_S = 10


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


def search(query: str, limit: int = 6) -> list[dict]:
    query = query.strip()
    key = f"geo:{query.lower()}:{limit}"
    hit = cache.get(key)
    if hit is not None:
        return hit
    try:
        resp = requests.get(
            settings.PHOTON_URL,
            params={"q": query, "limit": limit, "lang": "en"},
            timeout=REQUEST_TIMEOUT_S,
            headers={"User-Agent": settings.HTTP_USER_AGENT},
        )
        resp.raise_for_status()
        features = resp.json().get("features", [])
    except (requests.RequestException, ValueError) as exc:
        raise GeocodingError("Place search is unavailable right now") from exc
    results = []
    for f in features:
        coords = (f.get("geometry") or {}).get("coordinates")
        if not coords or len(coords) < 2:
            continue
        label = _label(f.get("properties", {}))
        if label:
            results.append({"label": label, "lat": coords[1], "lon": coords[0]})
    cache.set(key, results, 24 * 3600)
    return results
