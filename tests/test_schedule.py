from datetime import date

import pytest

from f1_analysis import jolpica, schedule
from f1_analysis.schedule import available_seasons, event_options_for_season, format_event_option, load_calendar


def test_seasons_follow_source_coverage():
    today = date(2026, 12, 20)
    jolpica_seasons = available_seasons("Jolpica", today)
    assert jolpica_seasons[0] == 2026 and jolpica_seasons[-1] == 1996
    assert jolpica_seasons == sorted(jolpica_seasons, reverse=True)
    assert available_seasons("FastF1", today)[-1] == 2018
    assert available_seasons("Jolpica", date(2027, 1, 2))[0] == 2027  # no code change needed each year


def test_bundled_calendar_depends_on_season():
    season_2020 = event_options_for_season(2020)
    season_2024 = event_options_for_season(2024)
    assert any(event["name"] == "70th Anniversary Grand Prix" for event in season_2020)
    assert not any(event["name"] == "70th Anniversary Grand Prix" for event in season_2024)
    assert any(event["name"] == "Monaco Grand Prix" for event in season_2024)
    assert event_options_for_season(1950) == []


def test_bundled_2026_calendar_matches_published_rounds():
    events = {event["round"]: event for event in event_options_for_season(2026)}
    assert len(events) == 23
    assert events[7]["name"] == "Barcelona Grand Prix"
    assert events[14]["name"] == "Spanish Grand Prix" and events[14]["location"] == "Madrid"


def test_event_option_label_is_human_readable():
    label = format_event_option(event_options_for_season(2024)[0])
    assert label.startswith("R01 - ")
    assert "(" in label and ")" in label


def test_calendar_falls_back_offline():
    calendar = load_calendar(2024)  # network is disabled by conftest
    assert not calendar.online
    assert len(calendar.events) == 24


def test_calendar_prefers_live_jolpica(monkeypatch):
    live = [{"round": 1, "name": "Live GP", "location": "X", "country": "Y", "date": "2027-03-01"}]
    monkeypatch.setattr(jolpica, "fetch_schedule", lambda season: live)
    assert load_calendar(2027) == schedule.Calendar(live, online=True)


@pytest.mark.parametrize("name, location, expected_round", [
    ("Sao Paulo Grand Prix", "", 21),            # accent-insensitive: 'São Paulo Grand Prix'
    ("SÃO PAULO GRAND PRIX", "", 21),
    ("Unknown Grand Prix", "Sao Paulo", 21),     # falls back on the locality
    ("Unknown Grand Prix", "Nowhere", None),
])
def test_resolve_event_is_accent_insensitive(name, location, expected_round):
    events = event_options_for_season(2024)
    match = jolpica.resolve_event(events, name, location)
    assert (match["round"] if match else None) == expected_round


def test_resolve_event_refuses_ambiguous_locality():
    events = [
        {"round": 1, "name": "Austrian Grand Prix", "location": "Spielberg", "country": "Austria", "date": ""},
        {"round": 2, "name": "Styrian Grand Prix", "location": "Spielberg", "country": "Austria", "date": ""},
    ]
    assert jolpica.resolve_event(events, "Unknown", "Spielberg") is None
