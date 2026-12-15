import pytest

from planner.geo import Maneuver, TimedLine, checkpoints, decode_polyline, haversine_mi, overlap_ratio


def test_decode_polyline_precision6():
    # Two points encoded with precision 6: (38.5, -120.2) and (40.7, -120.95).
    encoded = "_izlhA~rlgdF_{geC~ywl@"
    pts = decode_polyline(encoded, precision=6)
    assert pts[0] == pytest.approx((38.5, -120.2))
    assert pts[1] == pytest.approx((40.7, -120.95))


def test_haversine_known_distance():
    # Dallas to Denver is roughly 663 miles in a straight line.
    assert haversine_mi((32.7767, -96.797), (39.7392, -104.9903)) == pytest.approx(663, rel=0.01)


def _line():
    # Straight line north along a meridian, ~69 mi per degree.
    pts = [(30.0 + i * 0.1, -100.0) for i in range(11)]  # ~69 mi
    # First half slow (city), second half fast (highway).
    mans = [Maneuver(0, 5, 3600.0), Maneuver(5, 10, 1800.0)]
    return TimedLine.build(pts, mans, 5400.0)


def test_timed_line_uses_maneuver_times():
    line = _line()
    assert line.duration_s == pytest.approx(5400)
    half = line.length_mi / 2
    _, t = line.at_mile(half)
    assert t == pytest.approx(3600, rel=1e-3)  # slow half takes an hour
    _, t_q = line.at_mile(half * 1.5)
    assert t_q == pytest.approx(3600 + 900, rel=1e-3)


def test_timed_line_falls_back_to_constant_speed():
    pts = [(30.0, -100.0), (31.0, -100.0)]
    line = TimedLine.build(pts, [], 3600)
    assert line.at_mile(line.length_mi / 2)[1] == pytest.approx(1800)


@pytest.mark.parametrize("interval", [10, 25, 50])
def test_checkpoints_cover_route_exactly(interval):
    line = _line()
    cps = checkpoints(line, interval)
    assert cps[0].mile == 0
    assert cps[-1].mile == pytest.approx(line.length_mi)
    assert sum(c.covers_mi for c in cps) == pytest.approx(line.length_mi)
    gaps = [b.mile - a.mile for a, b in zip(cps, cps[1:])]
    assert all(g <= interval + 1e-9 for g in gaps)
    assert all(a.drive_s <= b.drive_s for a, b in zip(cps, cps[1:]))


def test_checkpoints_reject_bad_interval():
    with pytest.raises(ValueError):
        checkpoints(_line(), 0)


def test_simplified_keeps_ends():
    line = _line()
    thin = line.simplified(4)
    assert thin.points[0] == line.points[0]
    assert thin.points[-1] == line.points[-1]
    assert len(thin.points) <= 4


def test_overlap_ratio():
    a = [(30.0 + i * 0.01, -100.0) for i in range(100)]
    far = [(30.0 + i * 0.01, -99.0) for i in range(100)]
    assert overlap_ratio(a, a) == 1.0
    assert overlap_ratio(a, far) == 0.0
