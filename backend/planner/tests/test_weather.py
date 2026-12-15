from planner.weather import HOUR_S, HourlySeries, WeatherField, cell_centre, hours_needed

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


def _flat(wind: float, snow: float = 0.0) -> HourlySeries:
    return HourlySeries(start_ts=T0, wind=(wind,) * 3, gust=(wind,) * 3, rain=(0.0,) * 3, snow=(snow,) * 3)


def test_field_exact_at_cell_centre_and_blends_between():
    s = 0.25
    a, b = cell_centre(160, -400, s), cell_centre(160, -399, s)  # same row, adjacent columns
    field = WeatherField(s, {a: _flat(10), b: _flat(30, snow=1.0)})
    assert field.at(a, T0).wind_mph == 10
    assert field.at(b, T0).wind_mph == 30
    mid = (a[0], (a[1] + b[1]) / 2)
    w = field.at(mid, T0)
    assert w.wind_mph == 20 and w.snow_in_hr == 0.5


def test_field_reweights_missing_cells_and_returns_none_outside():
    s = 0.25
    a = cell_centre(160, -400, s)
    field = WeatherField(s, {a: _flat(12)})
    # Off-centre point whose other three neighbours are missing: uses a alone.
    assert field.at((a[0] + 0.05, a[1] + 0.05), T0).wind_mph == 12
    assert field.at((10.0, 10.0), T0) is None


def test_hours_needed_whole_days_and_capped():
    assert hours_needed(T0 + 10 * HOUR_S, now_ts=T0) == 24
    assert hours_needed(T0 + 30 * HOUR_S, now_ts=T0) == 48
    assert hours_needed(T0 + 900 * HOUR_S, now_ts=T0) == 384
