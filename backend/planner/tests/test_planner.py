"""Planner tests with routing and weather replaced by synthetic data."""

import json
import time

import pytest
from django.test import Client

from planner import planner as planner_mod
from planner.geo import Maneuver, TimedLine
from planner.routing import Route, RoutingError
from planner.weather import HOUR_S, HourlySeries, point_key

NOW = int(time.time() // HOUR_S * HOUR_S)
HOURS = 120


def _route(lon: float, hours: float, source="primary") -> Route:
    pts = [(30.0 + i * 0.05, lon) for i in range(61)]  # ~207 mi north
    line = TimedLine.build(pts, [Maneuver(0, 60, hours * HOUR_S)], hours * HOUR_S)
    return Route(line, source)


def _series(wind=5.0, storm=None) -> HourlySeries:
    """Calm weather, optionally with a wind storm in an hour range [a, b)."""
    winds = [wind] * HOURS
    if storm:
        a, b, mph = storm
        for h in range(a, b):
            winds[h] = mph
    zeros = (0.0,) * HOURS
    return HourlySeries(start_ts=NOW, wind=tuple(winds), gust=tuple(winds), rain=zeros, snow=zeros)


@pytest.fixture
def fake_world(monkeypatch):
    """Route A (lon -100) is fast but hits a 50 mph storm in hours 0-5.
    Routes B and C are calm; B is faster than C."""
    routes = [_route(-100.0, 4.0), _route(-101.0, 4.5, "alternate"), _route(-102.0, 5.0, "alternate")]
    monkeypatch.setattr(planner_mod, "get_routes", lambda o, d, w: routes)

    def forecasts(points, until):
        out = {}
        for p in points:
            k = point_key(p)
            out[k] = _series(storm=(0, 6, 50.0)) if abs(p[1] + 100.0) < 0.2 else _series()
        return out

    monkeypatch.setattr(planner_mod, "get_forecasts", forecasts)
    return routes


def _req(weight=35_000, interval=10):
    return planner_mod.TripRequest(
        origin=(30.0, -100.0), destination=(33.0, -100.0), origin_label="A", destination_label="B",
        departure_ts=NOW, weight_lb=weight, interval_mi=interval,
    )


def test_recommends_calm_route_over_faster_stormy_one(fake_world):
    plan = planner_mod.build_plan(_req())
    route_a = plan["routes"][0]["summary"]
    # 50 mph is Severe; with > 30,000 lb it becomes No Travel.
    assert route_a["no_travel_mi"] > 0
    assert plan["recommendation"]["route"] == 1
    assert plan["recommendation"]["ranking"] == [1, 2, 0]
    assert "Route B" in plan["recommendation"]["reason"]
    assert "Every route" not in " ".join(plan["warnings"])


def test_checkpoint_spacing_and_eta(fake_world):
    plan = planner_mod.build_plan(_req(interval=25))
    cps = plan["routes"][1]["checkpoints"]
    assert cps[0]["eta_ts"] == NOW
    assert cps[-1]["drive_h"] == pytest.approx(4.5, rel=1e-3)
    assert all(b["mile"] - a["mile"] <= 25.0001 for a, b in zip(cps, cps[1:]))


def test_load_sensitivity_brackets(fake_world):
    plan = planner_mod.build_plan(_req(weight=20_000))
    light, mid, heavy = plan["load_sensitivity"]
    assert light["current"] and not mid["current"] and not heavy["current"]
    # Light load: the storm stays Severe on Route A; heavier loads make it No Travel.
    assert light["routes"][0]["max_level"] == "SEVERE"
    assert mid["routes"][0]["max_level"] == "NO_TRAVEL"


def test_dodger_finds_a_later_departure_on_fast_route(fake_world):
    plan = planner_mod.build_plan(_req())
    grid = plan["dodger"]["grid"]
    assert len(grid) == 3 and len(grid[0]) == 24
    # Leaving 6 h later on Route A misses the storm, but arrives later than
    # leaving now on calm Route B, so B-now stays the best.
    assert grid[0][6]["no_travel_mi"] == 0
    assert plan["dodger"]["best"] == {"route": 1, "offset_h": 0}


def test_dodger_prefers_waiting_when_every_route_is_stormy(monkeypatch):
    routes = [_route(-100.0, 4.0), _route(-101.0, 4.5, "alternate")]
    monkeypatch.setattr(planner_mod, "get_routes", lambda o, d, w: routes)
    monkeypatch.setattr(
        planner_mod, "get_forecasts",
        lambda points, until: {point_key(p): _series(storm=(0, 3, 60.0)) for p in points},
    )
    plan = planner_mod.build_plan(_req())
    assert plan["dodger"]["best"]["offset_h"] >= 3
    assert plan["dodger"]["best"]["route"] == 0
    assert any("Every route" in w for w in plan["warnings"])
    assert "Leave in" in plan["dodger"]["reason"]


def test_heatmap_frames_shape(fake_world):
    plan = planner_mod.build_plan(_req())
    hm = plan["heatmap"]
    assert len(hm["frames"]) == hm["hours"] + 1 == 49
    assert all(len(f) == len(hm["cells"]) for f in hm["frames"])
    # Storm cells are hot in hour 0 and calm by hour 10.
    assert max(hm["frames"][0]) >= 4
    assert max(hm["frames"][10]) < 1


# --- API ---------------------------------------------------------------------


def _body(**over):
    body = {
        "origin": {"lat": 30.0, "lon": -100.0, "label": "A"},
        "destination": {"lat": 33.0, "lon": -100.0, "label": "B"},
        "departure": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 60)),
        "weight_lb": 35000,
        "interval_mi": 10,
    }
    body.update(over)
    return body


def _post(body):
    return Client(HTTP_HOST="localhost").post("/api/plan", json.dumps(body), content_type="application/json")


def test_api_plan_ok(fake_world):
    r = _post(_body())
    assert r.status_code == 200
    assert len(r.json()["routes"]) == 3


@pytest.mark.parametrize(
    "over",
    [
        {"interval_mi": 15},
        {"weight_lb": -5},
        {"departure": "2000-01-01T00:00:00Z"},
        {"destination": {"lat": 30.0, "lon": -100.0}},
        {"origin": {"lat": 200, "lon": 0}},
    ],
)
def test_api_rejects_bad_input(over, fake_world):
    assert _post(_body(**over)).status_code == 400


def test_api_routing_error_is_422(monkeypatch):
    def fail(*a):
        raise RoutingError("No truck route found: test")

    monkeypatch.setattr(planner_mod, "get_routes", fail)
    r = _post(_body())
    assert r.status_code == 422
    assert "No truck route" in r.json()["detail"]


def test_dodger_cells_carry_checkpoint_levels(fake_world):
    plan = planner_mod.build_plan(_req())
    route_a = plan["routes"][0]
    now_cell, later_cell = plan["dodger"]["grid"][0][0], plan["dodger"]["grid"][0][8]
    assert len(now_cell["levels"]) == len(route_a["checkpoints"])
    # Leaving now on Route A meets the storm (No Travel = 4); 8 h later it is calm.
    assert 4 in now_cell["levels"]
    assert max(later_cell["levels"]) == 0
    assert now_cell["levels"][0] == 4 and route_a["checkpoints"][0]["level"] == "NO_TRAVEL"


def test_api_plan_is_rate_limited(fake_world, monkeypatch):
    from django.core.cache import cache

    from planner.views import PlanThrottle

    cache.clear()
    monkeypatch.setattr(PlanThrottle, "THROTTLE_RATES", {"plan": "2/min"})
    assert _post(_body()).status_code == 200
    assert _post(_body()).status_code == 200
    assert _post(_body()).status_code == 429
    cache.clear()


def test_route_peaks_and_moderate_miles(fake_world):
    plan = planner_mod.build_plan(_req())
    route_a, route_b = plan["routes"][0], plan["routes"][1]
    # Route A's storm (50 mph) is its peak wind, at the start of the trip.
    assert route_a["peaks"]["wind_mph"]["value"] == pytest.approx(50.0)
    assert route_a["peaks"]["wind_mph"]["mile"] == 0
    assert route_b["peaks"]["wind_mph"]["value"] == pytest.approx(5.0)
    assert route_b["peaks"]["rain_in_hr"]["value"] == 0
    assert "moderate_mi" in route_a["summary"]
