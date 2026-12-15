"""Geometry helpers: polyline decoding, distances, and timed route lines.

Coordinates are (lat, lon) tuples in degrees throughout this module.
"""

from __future__ import annotations

import bisect
import math
from dataclasses import dataclass
from typing import Sequence

EARTH_RADIUS_MI = 3958.8

LatLon = tuple[float, float]


def decode_polyline(encoded: str, precision: int = 6) -> list[LatLon]:
    """Decode a Google-style encoded polyline. Valhalla uses precision 6."""
    factor = 10**precision
    coords: list[LatLon] = []
    index = lat = lon = 0
    length = len(encoded)
    while index < length:
        deltas = []
        for _ in range(2):
            result = shift = 0
            while True:
                byte = ord(encoded[index]) - 63
                index += 1
                result |= (byte & 0x1F) << shift
                shift += 5
                if byte < 0x20:
                    break
            deltas.append(~(result >> 1) if result & 1 else result >> 1)
        lat += deltas[0]
        lon += deltas[1]
        coords.append((lat / factor, lon / factor))
    return coords


def haversine_mi(a: LatLon, b: LatLon) -> float:
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_MI * math.asin(min(1.0, math.sqrt(h)))


def cumulative_miles(points: Sequence[LatLon]) -> list[float]:
    out = [0.0]
    for a, b in zip(points, points[1:]):
        out.append(out[-1] + haversine_mi(a, b))
    return out


@dataclass(frozen=True)
class Maneuver:
    """A stretch of the route with a known drive time, from the router."""

    begin_index: int
    end_index: int
    time_s: float


@dataclass
class TimedLine:
    """A route line where every vertex has a distance and a drive time.

    Times come from the router's per-maneuver durations, spread across each
    maneuver's vertices by distance. This keeps ETAs faithful to the router
    (slow city streets stay slow, interstates stay fast) instead of assuming
    one average speed for the whole trip.
    """

    points: list[LatLon]
    miles: list[float]
    seconds: list[float]

    @property
    def length_mi(self) -> float:
        return self.miles[-1]

    @property
    def duration_s(self) -> float:
        return self.seconds[-1]

    @classmethod
    def build(cls, points: Sequence[LatLon], maneuvers: Sequence[Maneuver], total_time_s: float) -> "TimedLine":
        points = list(points)
        miles = cumulative_miles(points)
        seconds = [0.0] * len(points)
        assigned = False
        for m in maneuvers:
            begin = max(0, min(m.begin_index, len(points) - 1))
            end = max(begin, min(m.end_index, len(points) - 1))
            span = miles[end] - miles[begin]
            start_t = seconds[begin]
            for i in range(begin + 1, end + 1):
                share = (miles[i] - miles[begin]) / span if span > 0 else 1.0
                seconds[i] = start_t + m.time_s * share
            assigned = True
        if not assigned and miles[-1] > 0:
            # No maneuvers: fall back to a constant speed over the trip.
            seconds = [total_time_s * d / miles[-1] for d in miles]
        # Make time non-decreasing even if the router sends odd indices.
        for i in range(1, len(seconds)):
            seconds[i] = max(seconds[i], seconds[i - 1])
        return cls(points=points, miles=miles, seconds=seconds)

    def at_mile(self, mile: float) -> tuple[LatLon, float]:
        """Position and elapsed drive time at a distance along the line."""
        mile = max(0.0, min(mile, self.length_mi))
        i = bisect.bisect_left(self.miles, mile)
        if i <= 0:
            return self.points[0], self.seconds[0]
        if i >= len(self.miles):
            return self.points[-1], self.seconds[-1]
        d0, d1 = self.miles[i - 1], self.miles[i]
        f = (mile - d0) / (d1 - d0) if d1 > d0 else 0.0
        (la0, lo0), (la1, lo1) = self.points[i - 1], self.points[i]
        point = (la0 + (la1 - la0) * f, lo0 + (lo1 - lo0) * f)
        t = self.seconds[i - 1] + (self.seconds[i] - self.seconds[i - 1]) * f
        return point, t

    def simplified(self, max_points: int) -> "TimedLine":
        """Thin the line for drawing, keeping first and last vertices."""
        n = len(self.points)
        if n <= max_points:
            return self
        step = (n - 1) / (max_points - 1)
        idx = sorted({round(i * step) for i in range(max_points)})
        return TimedLine(
            points=[self.points[i] for i in idx],
            miles=[self.miles[i] for i in idx],
            seconds=[self.seconds[i] for i in idx],
        )


@dataclass(frozen=True)
class Checkpoint:
    mile: float
    point: LatLon
    drive_s: float  # elapsed drive time from departure
    covers_mi: float  # route miles this checkpoint represents


def checkpoints(line: TimedLine, interval_mi: float) -> list[Checkpoint]:
    """Checkpoints at 0, interval, 2*interval, ... and the destination.

    Each checkpoint represents the route from halfway back to the previous
    checkpoint to halfway on to the next one, so the covered miles of all
    checkpoints add up to the route length exactly.
    """
    if interval_mi <= 0:
        raise ValueError("interval_mi must be positive")
    length = line.length_mi
    marks = []
    d = 0.0
    while d < length - 1e-6:
        marks.append(d)
        d += interval_mi
    marks.append(length)

    out = []
    for k, mile in enumerate(marks):
        lo = (marks[k - 1] + mile) / 2 if k > 0 else 0.0
        hi = (mile + marks[k + 1]) / 2 if k + 1 < len(marks) else length
        point, t = line.at_mile(mile)
        out.append(Checkpoint(mile=mile, point=point, drive_s=t, covers_mi=hi - lo))
    return out


def overlap_ratio(a: Sequence[LatLon], b: Sequence[LatLon], tolerance_mi: float = 1.0, samples: int = 60) -> float:
    """Share of sampled points of line a that lie within tolerance of line b.

    Used to drop alternative routes that are near-copies of another.
    """
    if not a or not b:
        return 0.0
    step = max(1, len(a) // samples)
    probe = a[::step]
    b_thin = b[:: max(1, len(b) // 2000)]
    hits = 0
    for p in probe:
        # Cheap pre-filter on degrees before the haversine check.
        near = any(
            abs(p[0] - q[0]) < 0.05 and abs(p[1] - q[1]) < 0.05 and haversine_mi(p, q) <= tolerance_mi
            for q in b_thin
        )
        hits += near
    return hits / len(probe)


def offset_point(origin: LatLon, bearing_deg: float, distance_mi: float) -> LatLon:
    """Point at a distance and bearing from origin (great-circle)."""
    lat1, lon1 = map(math.radians, origin)
    brg = math.radians(bearing_deg)
    dr = distance_mi / EARTH_RADIUS_MI
    lat2 = math.asin(math.sin(lat1) * math.cos(dr) + math.cos(lat1) * math.sin(dr) * math.cos(brg))
    lon2 = lon1 + math.atan2(
        math.sin(brg) * math.sin(dr) * math.cos(lat1), math.cos(dr) - math.sin(lat1) * math.sin(lat2)
    )
    return math.degrees(lat2), (math.degrees(lon2) + 540) % 360 - 180


def bearing_deg(a: LatLon, b: LatLon) -> float:
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    dlon = lon2 - lon1
    x = math.sin(dlon) * math.cos(lat2)
    y = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dlon)
    return (math.degrees(math.atan2(x, y)) + 360) % 360
