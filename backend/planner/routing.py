"""Truck routes from a Valhalla routing service.

The default is the free public Valhalla server, which supports truck
costing (load weight) and alternative routes. Set STADIA_API_KEY to use
Stadia Maps' hosted Valhalla instead; the request format is the same.

Valhalla often returns fewer than two alternatives, especially on short
trips. To always offer three options, missing ones are built by routing
through a detour point offset to each side of the main route, and
near-copies of an existing route are dropped.
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import requests
from django.conf import settings

from .geo import LatLon, Maneuver, TimedLine, bearing_deg, decode_polyline, haversine_mi, offset_point, overlap_ratio

log = logging.getLogger(__name__)

LB_PER_METRIC_TON = 2204.62
TARGET_ROUTES = 3
DUPLICATE_OVERLAP = 0.9  # routes sharing >= 90% of their path count as one
REQUEST_TIMEOUT_S = 60


class RoutingError(Exception):
    """The routing service failed or found no route."""


@dataclass
class Route:
    line: TimedLine
    source: str  # "primary", "alternate", or "detour"

    @property
    def length_mi(self) -> float:
        return self.line.length_mi

    @property
    def duration_s(self) -> float:
        return self.line.duration_s


def _endpoint() -> str:
    if settings.STADIA_API_KEY:
        return f"https://api.stadiamaps.com/route/v1?api_key={settings.STADIA_API_KEY}"
    return settings.VALHALLA_URL


def _request(locations: list[dict], weight_lb: float, alternates: int) -> dict:
    body = {
        "locations": locations,
        "costing": "truck",
        "costing_options": {"truck": {"weight": round(weight_lb / LB_PER_METRIC_TON, 2)}},
        "alternates": alternates,
        "units": "miles",
        "directions_options": {"units": "miles", "narrative": False},
    }
    try:
        resp = requests.post(
            _endpoint(),
            json=body,
            timeout=REQUEST_TIMEOUT_S,
            headers={"User-Agent": settings.HTTP_USER_AGENT},
        )
    except requests.RequestException as exc:
        raise RoutingError(f"Routing service unreachable: {exc.__class__.__name__}") from exc
    if resp.status_code == 400:
        try:
            message = resp.json().get("error", "no route found")
        except ValueError:
            message = "no route found"
        raise RoutingError(f"No truck route found: {message}")
    if resp.status_code >= 400:
        raise RoutingError(f"Routing service error (HTTP {resp.status_code})")
    return resp.json()


def _trip_to_line(trip: dict) -> TimedLine:
    """Join a Valhalla trip's legs into one timed line."""
    points: list[LatLon] = []
    maneuvers: list[Maneuver] = []
    for leg in trip["legs"]:
        offset = max(0, len(points) - 1) if points else 0
        leg_points = decode_polyline(leg["shape"], precision=6)
        if points:
            leg_points = leg_points[1:]  # first vertex repeats the previous leg's last
        points.extend(leg_points)
        for m in leg.get("maneuvers", []):
            maneuvers.append(
                Maneuver(
                    begin_index=offset + m["begin_shape_index"],
                    end_index=offset + m["end_shape_index"],
                    time_s=float(m.get("time", 0.0)),
                )
            )
    if len(points) < 2:
        raise RoutingError("Routing service returned an empty route")
    return TimedLine.build(points, maneuvers, float(trip["summary"]["time"]))


def _loc(p: LatLon, kind: str = "break") -> dict:
    return {"lat": p[0], "lon": p[1], "type": kind}


def _is_new(line: TimedLine, existing: list[Route]) -> bool:
    return all(
        overlap_ratio(line.points, r.line.points) < DUPLICATE_OVERLAP
        and overlap_ratio(r.line.points, line.points) < DUPLICATE_OVERLAP
        for r in existing
    )


def _detour_points(main: TimedLine) -> list[LatLon]:
    """Detour points left and right of the main route's midpoint.

    The offset grows with trip length (12% of the straight-line distance,
    at least 15 miles) so detours on long trips pick real parallel
    corridors instead of a block-level wiggle.
    """
    origin, dest = main.points[0], main.points[-1]
    straight = haversine_mi(origin, dest)
    mid, _ = main.at_mile(main.length_mi / 2)
    heading = bearing_deg(origin, dest)
    out = []
    for scale in (0.12, 0.22):
        dist = max(15.0, straight * scale)
        out.append(offset_point(mid, (heading + 90) % 360, dist))
        out.append(offset_point(mid, (heading - 90) % 360, dist))
    return out


def get_routes(origin: LatLon, destination: LatLon, weight_lb: float) -> list[Route]:
    """Up to three distinct truck routes, fastest-first as the router returns them."""
    data = _request([_loc(origin), _loc(destination)], weight_lb, alternates=TARGET_ROUTES - 1)
    routes = [Route(_trip_to_line(data["trip"]), "primary")]
    for alt in data.get("alternates", []):
        line = _trip_to_line(alt["trip"])
        if _is_new(line, routes):
            routes.append(Route(line, "alternate"))

    if len(routes) < TARGET_ROUTES:
        detours = _detour_points(routes[0].line)

        def fetch(via: LatLon) -> TimedLine | None:
            try:
                d = _request([_loc(origin), _loc(via, "through"), _loc(destination)], weight_lb, alternates=0)
                return _trip_to_line(d["trip"])
            except RoutingError as exc:
                log.info("Detour via %s failed: %s", via, exc)
                return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            candidates = list(pool.map(fetch, detours))
        # A detour that takes far longer than the main route is not a
        # realistic option for a dispatcher, so skip those.
        limit = routes[0].duration_s * 1.6
        for line in candidates:
            if len(routes) >= TARGET_ROUTES:
                break
            if line and line.duration_s <= limit and _is_new(line, routes):
                routes.append(Route(line, "detour"))
    return routes
