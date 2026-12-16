"""Trip planning: routes + timed checkpoints + weather + risk + ranking.

One call to build_plan() does all network work up front (one routing pass,
one batched weather pass) and then computes everything the UI needs from
that data in memory:

- each route's checkpoints with ETA, weather and risk,
- the recommended route and the reason it won,
- the departure grid (Storm Dodger): every route x every departure hour
  in the next 24 hours, ranked with the same rules,
- load sensitivity: the recommendation under each load-rule weight bracket,
- heatmap frames: risk on a corridor grid for every hour 0-48 after departure.

Because the UI receives all of this at once, the forecast slider, the
departure grid and the load brackets never trigger another request.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .geo import Checkpoint, LatLon, TimedLine, checkpoints
from .risk import (
    LOAD_NO_TRAVEL_LB,
    LOAD_SEVERE_LB,
    RANK_CRITERIA,
    CheckpointRisk,
    Level,
    RouteSummary,
    ScoredSegment,
    deciding_criterion,
    rank_key,
    score_weather,
    summarize,
)
from .routing import Route, get_routes
from .weather import HOUR_S, WeatherField, cell_centre, get_forecasts

ROUTE_NAMES = ("Route A", "Route B", "Route C")
HEATMAP_HOURS = 48
DODGER_HOURS = 24
MAX_DRAW_POINTS = 700
MAX_CORRIDOR_CELLS = 200

LOAD_BRACKETS = (
    {"label": "up to 30,000 lb", "weight_lb": LOAD_NO_TRAVEL_LB},
    {"label": "30,001 - 40,000 lb", "weight_lb": LOAD_SEVERE_LB},
    {"label": "over 40,000 lb", "weight_lb": LOAD_SEVERE_LB + 1},
)


@dataclass(frozen=True)
class TripRequest:
    origin: LatLon
    destination: LatLon
    origin_label: str
    destination_label: str
    departure_ts: float
    weight_lb: float
    interval_mi: float


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------


def _risk_at(field: WeatherField, point: LatLon, ts: float, weight_lb: float):
    weather = field.at(point, ts)
    if weather is None:
        return None, None
    return weather, score_weather(weather, weight_lb)


def _score_route(
    route: Route, cps: list[Checkpoint], field: WeatherField, depart_ts: float, weight_lb: float
) -> tuple[RouteSummary, list[tuple[Checkpoint, object, CheckpointRisk | None]]]:
    scored = []
    segments = []
    for cp in cps:
        weather, risk = _risk_at(field, cp.point, depart_ts + cp.drive_s, weight_lb)
        scored.append((cp, weather, risk))
        segments.append(ScoredSegment(cp.covers_mi, risk.level if risk else None))
    summary = summarize(segments, route.length_mi, route.duration_s / HOUR_S)
    return summary, scored


def _levels_only(cps: list[Checkpoint], field: WeatherField, depart_ts: float, weight_lb: float, route: Route) -> RouteSummary:
    return _score_route(route, cps, field, depart_ts, weight_lb)[0]


# ---------------------------------------------------------------------------
# Explanations
# ---------------------------------------------------------------------------


def _fmt_criterion(i: int, a: tuple, b: tuple) -> str:
    if i == 4:
        diff_min = round((b[4] - a[4]) * 60)
        if diff_min <= 0:
            return "the same travel time"
        return f"{diff_min} min faster" if diff_min < 60 else f"{diff_min // 60} h {diff_min % 60:02d} min faster"
    if i == 3:
        return f"lower average risk ({a[3]:.2f} vs {b[3]:.2f} on a 0-4 scale)"
    return f"fewer {RANK_CRITERIA[i]} ({a[i]:g} vs {b[i]:g})"


def explain_choice(best_name: str, best_key: tuple, others: list[tuple[str, tuple]]) -> str:
    """One sentence per rival: the first rule in the ranking that separated them."""
    parts = []
    for name, key in others:
        i = deciding_criterion(best_key, key)
        if i is None:
            parts.append(f"ties with {name} on every rule")
        elif i == 4:
            parts.append(f"matches {name} on weather risk and is {_fmt_criterion(i, best_key, key)}")
        else:
            parts.append(f"has {_fmt_criterion(i, best_key, key)} than {name}")
    if not parts:
        return f"{best_name} is the only route found."
    return f"{best_name} " + "; ".join(parts) + "."


# ---------------------------------------------------------------------------
# Corridor grid for the heatmap
# ---------------------------------------------------------------------------


def corridor_cells(lines: list[TimedLine]) -> tuple[list[LatLon], float]:
    """Grid cell centres covering a band around every route.

    The cell size starts at 0.25 degrees (about 17 miles, the scale of the
    global forecast models) and grows for long trips so the grid stays
    under MAX_CORRIDOR_CELLS, which bounds the weather request. Each route
    cell also takes its 8 neighbours: the corridor is about three cells
    wide, and every point on a route has all four cell centres around it
    for interpolation.
    """
    size = 0.25
    while True:
        cells: set[tuple[int, int]] = set()
        step_mi = size * 69 / 3
        for line in lines:
            mile = 0.0
            while mile <= line.length_mi:
                (lat, lon), _ = line.at_mile(mile)
                ci, cj = math.floor(lat / size), math.floor(lon / size)
                for di in (-1, 0, 1):
                    for dj in (-1, 0, 1):
                        cells.add((ci + di, cj + dj))
                mile += step_mi
        if len(cells) <= MAX_CORRIDOR_CELLS:
            centres = [cell_centre(i, j, size) for i, j in sorted(cells)]
            return centres, size
        size *= 1.25


# ---------------------------------------------------------------------------
# Plan
# ---------------------------------------------------------------------------


def _route_payload(name: str, route: Route, summary: RouteSummary, scored, depart_ts: float) -> dict:
    drawn = route.line.simplified(MAX_DRAW_POINTS)
    cps = []
    for cp, weather, risk in scored:
        cps.append(
            {
                "mile": round(cp.mile, 2),
                "lat": round(cp.point[0], 5),
                "lon": round(cp.point[1], 5),
                "eta_ts": int(depart_ts + cp.drive_s),
                "drive_h": round(cp.drive_s / HOUR_S, 3),
                "covers_mi": round(cp.covers_mi, 2),
                "level": risk.level.name if risk else None,
                "index": risk.index if risk else None,
                "drivers": list(risk.drivers) if risk else [],
                "load_override": risk.load_override if risk else False,
                "wind_mph": round(weather.wind_mph, 1) if weather else None,
                "gust_mph": round(weather.gust_mph, 1) if weather else None,
                "rain_in_hr": round(weather.rain_in_hr, 3) if weather else None,
                "snow_in_hr": round(weather.snow_in_hr, 3) if weather else None,
            }
        )
    return {
        "name": name,
        "source": route.source,
        "summary": summary.to_dict(),
        "peaks": _peaks(scored),
        "path": [[round(lon, 5), round(lat, 5)] for lat, lon in drawn.points],
        "path_drive_h": [round(s / HOUR_S, 4) for s in drawn.seconds],
        "checkpoints": cps,
    }


def _peaks(scored) -> dict:
    """Worst reading of each weather factor along a route, with its mile.

    Calm routes show 0 Severe and 0 High miles; the peaks show how close
    they came to the thresholds (e.g. "peak wind 31 mph at mile 240").
    """
    out = {}
    for field, unit in (("wind_mph", "mph"), ("gust_mph", "mph"), ("rain_in_hr", "in/hr"), ("snow_in_hr", "in/hr")):
        best = None
        for cp, weather, _ in scored:
            if weather is None:
                continue
            value = getattr(weather, field)
            if best is None or value > best[0]:
                best = (value, cp.mile)
        out[field] = None if best is None else {"value": round(best[0], 3 if unit == "in/hr" else 1), "mile": round(best[1])}
    return out


def build_plan(req: TripRequest) -> dict:
    routes = get_routes(req.origin, req.destination, req.weight_lb)
    names = ROUTE_NAMES[: len(routes)]
    cps_by_route = [checkpoints(r.line, req.interval_mi) for r in routes]
    cells, cell_deg = corridor_cells([r.line for r in routes])

    longest_s = max(r.duration_s for r in routes)
    until = req.departure_ts + max((DODGER_HOURS - 1) * HOUR_S + longest_s, HEATMAP_HOURS * HOUR_S) + HOUR_S
    field = WeatherField(cell_deg, get_forecasts(cells, until))

    # Routes at the requested departure.
    payloads, keys = [], []
    for name, route, cps in zip(names, routes, cps_by_route):
        summary, scored = _score_route(route, cps, field, req.departure_ts, req.weight_lb)
        payloads.append(_route_payload(name, route, summary, scored, req.departure_ts))
        keys.append(rank_key(summary))
    order = sorted(range(len(routes)), key=lambda i: keys[i])
    best = order[0]
    recommendation = {
        "route": best,
        "ranking": order,
        "reason": explain_choice(names[best], keys[best], [(names[i], keys[i]) for i in order[1:]]),
    }

    # Storm Dodger: every route x every departure hour, same ranking rules.
    # Travel time here is hours until arrival measured from the requested
    # departure, so waiting is charged as time, just like a slower route.
    grid = []
    for ri, (route, cps) in enumerate(zip(routes, cps_by_route)):
        row = []
        for h in range(DODGER_HOURS):
            s, scored = _score_route(route, cps, field, req.departure_ts + h * HOUR_S, req.weight_lb)
            arrival_h = h + s.duration_h
            row.append(
                {
                    "offset_h": h,
                    "arrival_h": round(arrival_h, 2),
                    "no_travel_mi": round(s.no_travel_mi, 1),
                    "severe_mi": round(s.severe_mi, 1),
                    "high_mi": round(s.high_mi, 1),
                    "unknown_mi": round(s.unknown_mi, 1),
                    "avg_risk": round(s.avg_risk, 3),
                    "max_level": s.max_level.name,
                    # Level per checkpoint (0 Low .. 4 No Travel, -1 no forecast)
                    # so the UI can recolour the route for this departure.
                    "levels": [int(risk.level) if risk else -1 for _, _, risk in scored],
                    "_key": rank_key(s, travel_h=arrival_h),
                }
            )
        grid.append(row)
    flat = [(cell["_key"], ri, cell["offset_h"]) for ri, row in enumerate(grid) for cell in row]
    best_key, best_r, best_h = min(flat)
    now_key = grid[best][0]["_key"]
    dodger = {
        "hours": DODGER_HOURS,
        "best": {"route": best_r, "offset_h": best_h},
        "reason": _dodger_reason(names, best_r, best_h, best_key, best, now_key),
        "grid": [[{k: v for k, v in cell.items() if k != "_key"} for cell in row] for row in grid],
    }

    # Load sensitivity: the load rules only change at 30,000 and 40,000 lb,
    # so three brackets cover every possible weight exactly.
    sensitivity = []
    for bracket in LOAD_BRACKETS:
        summaries = [
            _levels_only(cps, field, req.departure_ts, bracket["weight_lb"], route)
            for route, cps in zip(routes, cps_by_route)
        ]
        b_keys = [rank_key(s) for s in summaries]
        sensitivity.append(
            {
                "label": bracket["label"],
                "current": _bracket_of(req.weight_lb) == bracket["weight_lb"],
                "recommended": min(range(len(routes)), key=lambda i: b_keys[i]),
                "routes": [
                    {
                        "no_travel_mi": round(s.no_travel_mi, 1),
                        "severe_mi": round(s.severe_mi, 1),
                        "high_mi": round(s.high_mi, 1),
                        "max_level": s.max_level.name,
                    }
                    for s in summaries
                ],
            }
        )

    # Heatmap: corridor risk for each hour after departure, at this load.
    frames = []
    for h in range(HEATMAP_HOURS + 1):
        ts = req.departure_ts + h * HOUR_S
        frame = []
        for cell in cells:
            _, risk = _risk_at(field, cell, ts, req.weight_lb)
            frame.append(risk.index if risk else -1)
        frames.append(frame)

    warnings = []
    if all(p["summary"]["no_travel_mi"] > 0 for p in payloads):
        warnings.append("Every route crosses No Travel conditions at this departure. Check the departure grid.")
    if any(p["summary"]["unknown_mi"] > 0 for p in payloads):
        warnings.append("Part of the trip is beyond the forecast window, so its risk is unknown.")
    if len(routes) < len(ROUTE_NAMES):
        warnings.append(f"Only {len(routes)} distinct truck route(s) exist between these points.")

    return {
        "request": {
            "origin": {"lat": req.origin[0], "lon": req.origin[1], "label": req.origin_label},
            "destination": {"lat": req.destination[0], "lon": req.destination[1], "label": req.destination_label},
            "departure_ts": int(req.departure_ts),
            "weight_lb": req.weight_lb,
            "interval_mi": req.interval_mi,
        },
        "routes": payloads,
        "recommendation": recommendation,
        "dodger": dodger,
        "load_sensitivity": sensitivity,
        "heatmap": {
            "cell_deg": cell_deg,
            "cells": [[lon, lat] for lat, lon in cells],
            "hours": HEATMAP_HOURS,
            "frames": frames,
        },
        "warnings": warnings,
    }


def _bracket_of(weight_lb: float) -> int:
    if weight_lb <= LOAD_NO_TRAVEL_LB:
        return LOAD_NO_TRAVEL_LB
    if weight_lb <= LOAD_SEVERE_LB:
        return LOAD_SEVERE_LB
    return LOAD_SEVERE_LB + 1


def _dodger_reason(names, best_r: int, best_h: int, best_key: tuple, now_route: int, now_key: tuple) -> str:
    if best_h == 0 and best_r == now_route:
        return f"Leaving now on {names[best_r]} is already the best option in the next {DODGER_HOURS} hours."
    when = "now" if best_h == 0 else f"in {best_h} h"
    i = deciding_criterion(best_key, now_key)
    if i is None or i == 4:
        detail = "for the same weather risk"
    else:
        detail = f"for {_fmt_criterion(i, best_key, now_key)} than leaving now on {names[now_route]}"
    return f"Leave {when} on {names[best_r]} {detail}."
