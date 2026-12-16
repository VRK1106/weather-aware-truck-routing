"""Weather risk rules from the assessment brief.

Everything in this module is pure: no I/O, no Django. It turns weather
readings and a load weight into a risk level, and turns a list of scored
checkpoints into a route summary and a ranking.

Threshold boundaries
--------------------
The brief's table shares edge values between bands (for example rain
"0.10-0.25" and "0.25-0.50"). Every band here is lower-inclusive: a value
exactly on an edge goes to the higher band, because the safer reading is
the stricter one. The only exceptions are the "No Travel" edges that the
brief writes with a strict ">" (rain > 1.00 in/hr, snow > 3.0 in/hr), so
rain of exactly 1.00 in/hr is Severe, not No Travel.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum
from typing import Iterable, Sequence


class Level(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self) -> str:
        return self.name.replace("_", " ").title()


# Lower edges of Moderate, High, Severe. The No Travel edge is separate
# because its comparison (>= or >) differs per factor.
WIND_EDGES_MPH = (25.0, 35.0, 45.0)
WIND_NO_TRAVEL_MPH = 55.0  # >= 55 mph

RAIN_EDGES_IN_HR = (0.10, 0.25, 0.50)
RAIN_NO_TRAVEL_IN_HR = 1.00  # > 1.00 in/hr

SNOW_EDGES_IN_HR = (0.5, 1.0, 2.0)
SNOW_NO_TRAVEL_IN_HR = 3.0  # > 3.0 in/hr

# Load rules use pounds and are strict ">" comparisons, as in the brief.
LOAD_NO_TRAVEL_LB = 30_000  # Severe-band wind (45-54 mph) + > 30,000 lb
LOAD_SEVERE_LB = 40_000  # High-band wind (35-44 mph) + > 40,000 lb

# Upper bound of the continuous index inside a band, so floor(index)
# always equals the band's level.
_BAND_CAP = 0.999


@dataclass(frozen=True)
class FactorScore:
    level: Level
    index: float  # continuous 0..4, floor(index) == level


def _score(value: float, edges: Sequence[float], no_travel: float, strict_no_travel: bool) -> FactorScore:
    """Score one factor against its band edges.

    The continuous index rises linearly inside each band. It drives the
    heatmap colour so that a 44 mph wind looks worse than a 36 mph wind
    even though both are High.
    """
    value = max(0.0, float(value))
    is_no_travel = value > no_travel if strict_no_travel else value >= no_travel
    if is_no_travel:
        return FactorScore(Level.NO_TRAVEL, float(Level.NO_TRAVEL))

    bounds = (0.0, *edges, no_travel)
    level = 0
    for i, edge in enumerate(edges, start=1):
        if value >= edge:
            level = i
    lo, hi = bounds[level], bounds[level + 1]
    fraction = (value - lo) / (hi - lo) if hi > lo else 0.0
    return FactorScore(Level(level), level + min(fraction, _BAND_CAP))


def score_wind(mph: float) -> FactorScore:
    return _score(mph, WIND_EDGES_MPH, WIND_NO_TRAVEL_MPH, strict_no_travel=False)


def score_rain(in_per_hr: float) -> FactorScore:
    return _score(in_per_hr, RAIN_EDGES_IN_HR, RAIN_NO_TRAVEL_IN_HR, strict_no_travel=True)


def score_snow(in_per_hr: float) -> FactorScore:
    return _score(in_per_hr, SNOW_EDGES_IN_HR, SNOW_NO_TRAVEL_IN_HR, strict_no_travel=True)


def apply_load_rules(wind_level: Level, weight_lb: float) -> Level:
    """Raise the wind level for heavy loads, per the brief's load rules.

    - >= 55 mph is already No Travel for any load (handled by score_wind).
    - 45-54 mph (Severe band) with > 30,000 lb becomes No Travel.
    - 35-44 mph (High band) with > 40,000 lb becomes Severe.
    """
    if wind_level == Level.SEVERE and weight_lb > LOAD_NO_TRAVEL_LB:
        return Level.NO_TRAVEL
    if wind_level == Level.HIGH and weight_lb > LOAD_SEVERE_LB:
        return Level.SEVERE
    return wind_level


@dataclass(frozen=True)
class Weather:
    wind_mph: float
    gust_mph: float
    rain_in_hr: float
    snow_in_hr: float


@dataclass(frozen=True)
class CheckpointRisk:
    level: Level
    index: float
    drivers: tuple[str, ...]  # factors that set the final level
    load_override: bool  # True when a load rule raised the level


def score_weather(weather: Weather, weight_lb: float) -> CheckpointRisk:
    """Combine wind, rain and snow into one checkpoint risk.

    The checkpoint takes the worst factor. Sustained wind (not gusts) is
    classified, because the brief's table says "Wind"; gusts are reported
    alongside for context.
    """
    wind = score_wind(weather.wind_mph)
    rain = score_rain(weather.rain_in_hr)
    snow = score_snow(weather.snow_in_hr)

    wind_after_load = apply_load_rules(wind.level, weight_lb)
    load_override = wind_after_load != wind.level
    wind_index = max(wind.index, float(wind_after_load)) if load_override else wind.index

    factors = {
        "wind": (wind_after_load, wind_index),
        "rain": (rain.level, rain.index),
        "snow": (snow.level, snow.index),
    }
    level = max(f[0] for f in factors.values())
    index = max(f[1] for f in factors.values())
    drivers = tuple(name for name, (lvl, _) in factors.items() if lvl == level and level > Level.LOW)
    return CheckpointRisk(
        level=Level(level),
        index=round(index, 3),
        drivers=drivers,
        load_override=load_override and "wind" in drivers,
    )


@dataclass(frozen=True)
class ScoredSegment:
    """One checkpoint's share of a route: its risk and the miles it covers.

    level is None when no forecast exists for the checkpoint's arrival time.
    """

    miles: float
    level: Level | None


@dataclass
class RouteSummary:
    distance_mi: float
    duration_h: float
    miles_by_level: dict[str, float] = field(default_factory=dict)
    unknown_mi: float = 0.0
    avg_risk: float = 0.0
    max_level: Level = Level.LOW

    @property
    def no_travel_mi(self) -> float:
        return self.miles_by_level.get(Level.NO_TRAVEL.name, 0.0)

    @property
    def severe_mi(self) -> float:
        return self.miles_by_level.get(Level.SEVERE.name, 0.0)

    @property
    def high_mi(self) -> float:
        return self.miles_by_level.get(Level.HIGH.name, 0.0)

    @property
    def moderate_mi(self) -> float:
        return self.miles_by_level.get(Level.MODERATE.name, 0.0)

    def to_dict(self) -> dict:
        return {
            "distance_mi": round(self.distance_mi, 1),
            "duration_h": round(self.duration_h, 2),
            "miles_by_level": {k: round(v, 1) for k, v in self.miles_by_level.items()},
            "no_travel_mi": round(self.no_travel_mi, 1),
            "severe_mi": round(self.severe_mi, 1),
            "high_mi": round(self.high_mi, 1),
            "moderate_mi": round(self.moderate_mi, 1),
            "unknown_mi": round(self.unknown_mi, 1),
            "avg_risk": round(self.avg_risk, 3),
            "max_level": self.max_level.name,
        }


def summarize(segments: Iterable[ScoredSegment], distance_mi: float, duration_h: float) -> RouteSummary:
    """Total the miles at each level and the distance-weighted average risk."""
    summary = RouteSummary(distance_mi=distance_mi, duration_h=duration_h)
    summary.miles_by_level = {lvl.name: 0.0 for lvl in Level}
    weighted = 0.0
    known = 0.0
    for seg in segments:
        if seg.level is None:
            summary.unknown_mi += seg.miles
            continue
        summary.miles_by_level[seg.level.name] += seg.miles
        weighted += int(seg.level) * seg.miles
        known += seg.miles
        summary.max_level = max(summary.max_level, seg.level)
    summary.avg_risk = weighted / known if known else 0.0
    return summary


# Ranking compares miles to 0.1 mi and average risk to 0.01, so rounding
# noise never decides a recommendation; true ties fall through to time.
def rank_key(summary: RouteSummary, travel_h: float | None = None) -> tuple:
    """Sort key implementing the brief's preference order.

    1. Fewest No Travel miles (implied: No Travel is worse than Severe).
    2. Fewest Severe miles.
    3. Fewest High miles.
    4. Lowest average risk.
    5. Shortest travel time.
    """
    return (
        round(summary.no_travel_mi, 1),
        round(summary.severe_mi, 1),
        round(summary.high_mi, 1),
        round(summary.avg_risk, 2),
        round(summary.duration_h if travel_h is None else travel_h, 3),
    )


RANK_CRITERIA = ("No Travel miles", "Severe miles", "High miles", "average risk", "travel time")


def deciding_criterion(best: tuple, other: tuple) -> int | None:
    """Index of the first rank-key element where two options differ."""
    for i, (a, b) in enumerate(zip(best, other)):
        if a != b:
            return i
    return None
