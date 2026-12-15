import pytest

from planner.risk import (
    Level,
    ScoredSegment,
    Weather,
    apply_load_rules,
    deciding_criterion,
    rank_key,
    score_rain,
    score_snow,
    score_weather,
    score_wind,
    summarize,
)


@pytest.mark.parametrize(
    "mph, level",
    [
        (0, Level.LOW),
        (24.9, Level.LOW),
        (25, Level.MODERATE),
        (34.9, Level.MODERATE),
        (35, Level.HIGH),
        (44.9, Level.HIGH),
        (45, Level.SEVERE),
        (54.9, Level.SEVERE),
        (55, Level.NO_TRAVEL),
        (80, Level.NO_TRAVEL),
    ],
)
def test_wind_bands(mph, level):
    assert score_wind(mph).level == level


@pytest.mark.parametrize(
    "rate, level",
    [
        (0.0, Level.LOW),
        (0.099, Level.LOW),
        (0.10, Level.MODERATE),
        (0.25, Level.HIGH),  # shared edge goes to the higher band
        (0.50, Level.SEVERE),
        (1.00, Level.SEVERE),  # brief says "> 1.00" for No Travel
        (1.01, Level.NO_TRAVEL),
    ],
)
def test_rain_bands(rate, level):
    assert score_rain(rate).level == level


@pytest.mark.parametrize(
    "rate, level",
    [
        (0.0, Level.LOW),
        (0.49, Level.LOW),
        (0.5, Level.MODERATE),
        (1.0, Level.HIGH),
        (2.0, Level.SEVERE),
        (3.0, Level.SEVERE),
        (3.01, Level.NO_TRAVEL),
    ],
)
def test_snow_bands(rate, level):
    assert score_snow(rate).level == level


def test_index_floor_matches_level():
    for mph in [0, 10, 24.99, 25, 30, 44.99, 45, 54.99, 55, 70]:
        s = score_wind(mph)
        assert int(s.index) == s.level
    assert score_wind(30).index == pytest.approx(1.5)


def test_negative_readings_clamp_to_low():
    assert score_rain(-0.01).level == Level.LOW


@pytest.mark.parametrize(
    "wind_level, weight, expected",
    [
        (Level.SEVERE, 30_000, Level.SEVERE),  # rule is strictly > 30,000 lb
        (Level.SEVERE, 30_001, Level.NO_TRAVEL),
        (Level.HIGH, 40_000, Level.HIGH),  # rule is strictly > 40,000 lb
        (Level.HIGH, 40_001, Level.SEVERE),
        (Level.HIGH, 30_001, Level.HIGH),
        (Level.MODERATE, 80_000, Level.MODERATE),
        (Level.NO_TRAVEL, 1_000, Level.NO_TRAVEL),
    ],
)
def test_load_rules(wind_level, weight, expected):
    assert apply_load_rules(wind_level, weight) == expected


def test_no_travel_wind_any_load():
    assert score_weather(Weather(55, 60, 0, 0), weight_lb=1).level == Level.NO_TRAVEL


def test_worst_factor_wins_and_drivers_listed():
    risk = score_weather(Weather(wind_mph=10, gust_mph=15, rain_in_hr=0.3, snow_in_hr=0.0), 20_000)
    assert risk.level == Level.HIGH
    assert risk.drivers == ("rain",)
    assert not risk.load_override


def test_load_override_flagged():
    risk = score_weather(Weather(wind_mph=40, gust_mph=50, rain_in_hr=0, snow_in_hr=0), 45_000)
    assert risk.level == Level.SEVERE
    assert risk.drivers == ("wind",)
    assert risk.load_override
    assert risk.index >= 3


def test_gusts_do_not_change_level():
    calm = score_weather(Weather(10, 10, 0, 0), 20_000)
    gusty = score_weather(Weather(10, 70, 0, 0), 20_000)
    assert calm.level == gusty.level == Level.LOW


def test_low_has_no_drivers():
    assert score_weather(Weather(5, 5, 0, 0), 10_000).drivers == ()


def test_summarize_weights_by_miles_and_tracks_unknown():
    s = summarize(
        [
            ScoredSegment(10, Level.LOW),
            ScoredSegment(10, Level.SEVERE),
            ScoredSegment(20, Level.HIGH),
            ScoredSegment(5, None),
        ],
        distance_mi=45,
        duration_h=1,
    )
    assert s.severe_mi == 10
    assert s.high_mi == 20
    assert s.unknown_mi == 5
    assert s.avg_risk == pytest.approx((0 * 10 + 3 * 10 + 2 * 20) / 40)
    assert s.max_level == Level.SEVERE


def _summary(nt=0, severe=0, high=0, low=100, hours=10.0):
    segs = [ScoredSegment(nt, Level.NO_TRAVEL), ScoredSegment(severe, Level.SEVERE),
            ScoredSegment(high, Level.HIGH), ScoredSegment(low, Level.LOW)]
    return summarize(segs, nt + severe + high + low, hours)


def test_rank_order_follows_brief():
    fewer_severe_but_slow = _summary(severe=5, high=50, hours=20)
    more_severe_but_fast = _summary(severe=10, high=0, hours=5)
    assert rank_key(fewer_severe_but_slow) < rank_key(more_severe_but_fast)

    no_travel = _summary(nt=1, hours=1)
    assert rank_key(more_severe_but_fast) < rank_key(no_travel)

    same_risk_slow = _summary(high=10, hours=12)
    same_risk_fast = _summary(high=10, hours=11)
    assert rank_key(same_risk_fast) < rank_key(same_risk_slow)


def test_deciding_criterion():
    a = rank_key(_summary(severe=0, high=10))
    b = rank_key(_summary(severe=0, high=20))
    assert deciding_criterion(a, b) == 2
    assert deciding_criterion(a, a) is None
