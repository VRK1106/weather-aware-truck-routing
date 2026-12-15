from planner.weather import HOUR_S, HourlySeries, grid_key, hours_needed

T0 = 1_800_000_000 // HOUR_S * HOUR_S


def _series():
    return HourlySeries(
        start_ts=T0,
        wind=(10.0, 20.0, 30.0),
        gust=(15.0, 25.0, 35.0),
        rain=(0.0, 0.2, 0.4),  # total for the hour ending at each timestamp
        snow=(0.0, 0.0, 1.0),
    )


def test_wind_uses_nearest_hour():
    s = _series()
    assert s.at(T0 + 0.4 * HOUR_S).wind_mph == 10.0
    assert s.at(T0 + 0.6 * HOUR_S).wind_mph == 20.0


def test_precip_uses_hour_ending_after_moment():
    s = _series()
    # 1.2 h after start lies in the hour ending at index 2.
    w = s.at(T0 + 1.2 * HOUR_S)
    assert w.rain_in_hr == 0.4 and w.snow_in_hr == 1.0
    assert s.at(T0).rain_in_hr == 0.0


def test_outside_window_is_none():
    s = _series()
    assert s.at(T0 + 5 * HOUR_S) is None
    assert s.at(T0 - 2 * HOUR_S) is None


def test_grid_key_rounds_nearby_points_together():
    assert grid_key((39.7392, -104.9903)) == grid_key((39.7401, -104.9899))


def test_hours_needed_whole_days_and_capped():
    assert hours_needed(T0 + 10 * HOUR_S, now_ts=T0) == 24
    assert hours_needed(T0 + 30 * HOUR_S, now_ts=T0) == 48
    assert hours_needed(T0 + 900 * HOUR_S, now_ts=T0) == 384
