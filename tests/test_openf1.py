from types import SimpleNamespace

import pandas as pd
import pytest

from f1_analysis import openf1
from f1_analysis.data_loader import SessionRequest
from f1_analysis.metrics import prepare_laps, race_summary

T0 = pd.Timestamp("2024-06-09T18:00:00+00:00")


def at(seconds):
    return (T0 + pd.to_timedelta(float(seconds), unit="s")).isoformat()


REQUEST = SessionRequest(2024, "Canadian Grand Prix", "Race", round=9, date="2024-06-09")


def payloads():
    laps = [
        {"driver_number": n, "lap_number": lap, "date_start": at(offset + (lap - 1) * 90), "lap_duration": 90.0 + extra,
         "duration_sector_1": 30.0, "duration_sector_2": 30.0, "duration_sector_3": 30.0 + extra,
         "is_pit_out_lap": lap == 1 or (n == 1 and lap == 4)}
        for n, offset, extra in [(1, 0, 0.0), (4, 2, 0.5)] for lap in range(1, 7)
    ]
    return dict(
        laps=laps,
        drivers=[{"driver_number": 1, "name_acronym": "VER", "team_name": "Red Bull Racing", "team_colour": "3671C6"},
                 {"driver_number": 4, "name_acronym": "NOR", "team_name": "McLaren", "team_colour": "FF8000"},
                 {"driver_number": 2, "name_acronym": "SAR", "team_name": "Williams", "team_colour": "64C4FF"}],
        stints=[{"driver_number": 1, "stint_number": 1, "lap_start": 1, "lap_end": 3, "compound": "INTERMEDIATE", "tyre_age_at_start": 0},
                {"driver_number": 1, "stint_number": 2, "lap_start": 4, "lap_end": 6, "compound": "MEDIUM", "tyre_age_at_start": 2}],
        pit=[{"driver_number": 1, "lap_number": 3, "stop_duration": 2.4, "pit_duration": 21.0}],
        position=[{"driver_number": 1, "date": at(0), "position": 2}, {"driver_number": 4, "date": at(0), "position": 1},
                  {"driver_number": 1, "date": at(200), "position": 1}, {"driver_number": 4, "date": at(200), "position": 2}],
        session_result=[{"position": 1, "driver_number": 1, "number_of_laps": 6, "duration": 541.0, "dnf": False, "dns": False, "dsq": False},
                        {"position": 2, "driver_number": 4, "number_of_laps": 6, "duration": 545.0, "dnf": False, "dns": False, "dsq": False},
                        {"position": 3, "driver_number": 2, "number_of_laps": 0, "duration": None, "dnf": False, "dns": True, "dsq": False}],
        race_control=[
            {"date": at(100), "category": "SafetyCar", "flag": None, "scope": None, "message": "SAFETY CAR DEPLOYED"},
            {"date": at(170), "category": "Flag", "flag": "CLEAR", "scope": "Track", "message": "TRACK CLEAR"},
            {"date": at(400), "category": "Other", "flag": None, "scope": None,
             "message": "CAR 4 (NOR) TIME 1:30.500 DELETED - TRACK LIMITS AT TURN 9 LAP 5 18:07:40"},
        ],
    )


def frame():
    data = payloads()
    return openf1.normalise(data["laps"], data["drivers"], data["stints"], data["pit"], data["position"],
                            data["session_result"], data["race_control"], REQUEST, REQUEST.event)


def test_query_keeps_operators_and_encodes_timezone_plus():
    query = openf1._query({"session_key": 9531, "date>": "2024-06-09T18:00:00+00:00"})
    assert query == "session_key=9531&date>=2024-06-09T18:00:00%2B00:00"


def test_neutralised_periods_and_red_flag_supersedes_sc():
    messages = [
        {"date": at(10), "category": "SafetyCar", "message": "VIRTUAL SAFETY CAR DEPLOYED"},
        {"date": at(20), "category": "Flag", "flag": "CLEAR", "scope": "Track", "message": "TRACK CLEAR"},
        {"date": at(30), "category": "SafetyCar", "message": "SAFETY CAR DEPLOYED"},
        {"date": at(40), "category": "Flag", "flag": "RED", "scope": "Track", "message": "RED FLAG"},
        {"date": at(50), "category": "Flag", "flag": "YELLOW", "scope": "Sector", "message": "YELLOW IN TRACK SECTOR 3"},
        {"date": at(90), "category": "Flag", "flag": "GREEN", "scope": "Track", "message": "GREEN LIGHT - PIT EXIT OPEN"},
    ]
    periods = [(round((a - T0).total_seconds()), round((b - T0).total_seconds()), code)
               for a, b, code in openf1.neutralised_periods(messages)]
    assert periods == [(10, 20, "6"), (30, 40, "4"), (40, 90, "5")]


def test_deleted_then_reinstated_lap_is_kept():
    messages = [
        {"date": at(1), "message": "CAR 44 (HAM) TIME 1:16.855 DELETED - TRACK LIMITS AT TURN 10 LAP 58 17:01:04"},
        {"date": at(2), "message": "CAR 77 (BOT) TIME 1:17.829 DELETED - TRACK LIMITS AT TURN 10 LAP 19 16:10:02"},
        {"date": at(3), "message": "CAR 44 (HAM) TIME 1:16.855 REINSTATED LAP 58"},
    ]
    assert openf1.deleted_laps(messages) == {(77, 19)}


def test_normalise_follows_lap_contract_and_flags():
    laps = frame()
    ver = laps[laps.Driver.eq("VER")].set_index("LapNumber")
    # Only lap 2 (90-180 s) overlaps the SC period (100-170 s).
    assert ver.TrackStatus.tolist() == ["1", "4", "1", "1", "1", "1"]
    assert ver.loc[3, "IsPitInLap"] and ver.loc[4, "IsPitOutLap"] and ver.loc[3, "PitDurationSeconds"] == 2.4
    assert ver.Compound.tolist() == ["INTERMEDIATE"] * 3 + ["MEDIUM"] * 3
    assert ver.TyreLife.tolist() == [1, 2, 3, 3, 4, 5]  # used set: 2 laps old when fitted
    assert ver.loc[1, "Position"] == 2 and ver.loc[6, "Position"] == 1
    nor = laps[laps.Driver.eq("NOR")].set_index("LapNumber")
    assert bool(nor.loc[5, "Deleted"]) and not nor.drop(5).Deleted.any()

    prepared = prepare_laps(laps).set_index(["Driver", "LapNumber"])
    assert prepared.loc[("VER", 5), "IsCleanLap"]
    assert not prepared.loc[("VER", 2), "IsCleanLap"]  # Safety Car
    assert not prepared.loc[("NOR", 5), "IsCleanLap"]  # deleted


def test_results_keep_non_starter_and_official_gap():
    summary = race_summary(frame()).set_index("Driver")
    assert summary.loc["SAR", "Laps"] == 0 and summary.loc["SAR", "ResultStatus"] == "Non-partant"
    assert summary.loc["NOR", "Gap"] == "+4.000 s"  # official durations 545 - 541
    assert list(summary.index[:2]) == ["VER", "NOR"]


class FakeClient:
    def __init__(self, data):
        self.data, self.urls, self.headers = data, [], {}

    def get(self, url, timeout):
        self.urls.append(url)
        endpoint = url.split("/v1/")[1].split("?")[0]
        if endpoint == "meetings":
            body = [{"meeting_key": 1, "meeting_name": "Pre-Season Testing", "date_start": "2024-02-21", "date_end": "2024-02-23"},
                    {"meeting_key": 1237, "meeting_name": "Canadian Grand Prix", "date_start": "2024-06-07T17:30:00+00:00",
                     "date_end": "2024-06-09T20:00:00+00:00", "is_cancelled": False}]
        elif endpoint == "sessions":
            body = [{"session_key": 9531, "session_name": "Race"}, {"session_key": 9530, "session_name": "Qualifying"}]
        else:
            body = self.data.get(endpoint, [])
        return SimpleNamespace(status_code=200, raise_for_status=lambda: None, json=lambda: body)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_dataset_found_by_date_and_cached(monkeypatch):
    monkeypatch.setattr(openf1.time, "sleep", lambda _: None)
    client = FakeClient(payloads())
    monkeypatch.setattr(openf1, "_session", lambda: client)
    laps, _, metadata = openf1.load_openf1_dataset(REQUEST)
    assert metadata["session_key"] == 9531 and metadata["source"] == "OpenF1"
    assert set(laps.Driver) == {"VER", "NOR", "SAR"}
    calls = len(client.urls)
    openf1.load_openf1_dataset(REQUEST)
    assert len(client.urls) == calls  # disk cache


def test_unknown_session_and_old_season_are_explicit(monkeypatch):
    monkeypatch.setattr(openf1.time, "sleep", lambda _: None)
    monkeypatch.setattr(openf1, "_session", lambda: FakeClient(payloads()))
    with pytest.raises(ValueError, match="Sprint"):
        openf1.load_openf1_dataset(SessionRequest(2024, "Canadian Grand Prix", "Sprint", round=9, date="2024-06-09"))
    with pytest.raises(ValueError, match="2023"):
        openf1.load_openf1_dataset(SessionRequest(2022, "Monaco Grand Prix", "Race", round=7, date="2022-05-29"))


def test_404_means_empty_and_429_is_retried_then_explicit(monkeypatch):
    waits = []
    monkeypatch.setattr(openf1.time, "sleep", waits.append)
    empty = SimpleNamespace(get=lambda url, timeout: SimpleNamespace(status_code=404))
    assert openf1._get(empty, "laps", session_key=1) == []
    limited = SimpleNamespace(get=lambda url, timeout: SimpleNamespace(status_code=429))
    with pytest.raises(openf1.OpenF1Error, match="Limite OpenF1"):
        openf1._get(limited, "laps", session_key=1)
    assert waits == [2.0, 4.0, 6.0]


def test_telemetry_distance_and_binary_brake():
    samples = [{"date": at(t), "speed": 36, "throttle": 100, "brake": 100 if t == 5 else 0,
                "rpm": 10000, "n_gear": 3, "drs": 0} for t in range(11)]  # 36 km/h = 10 m/s for 10 s
    telemetry = openf1._telemetry_frame(samples, "VER", 12)
    assert telemetry.Distance.iloc[-1] == pytest.approx(100.0)
    assert telemetry.ElapsedSeconds.iloc[-1] == pytest.approx(10.0)
    assert set(telemetry.Brake) == {0, 1}


def test_gap_from_timestamps_survives_missing_lap_duration():
    from f1_analysis.metrics import cumulative_gap
    laps = frame()
    laps.loc[laps.LapNumber.eq(1), "LapTimeSeconds"] = float("nan")  # e.g. red flag on lap 1
    gaps = cumulative_gap(laps, "VER")
    nor = gaps[gaps.Driver.eq("NOR")].set_index("LapNumber").GapSeconds
    # Lap N ends when lap N+1 starts: NOR's starts are always 2 s after VER's.
    assert nor.loc[1] == pytest.approx(2.0)
    assert nor.loc[5] == pytest.approx(2.0)
    assert nor.loc[6] == pytest.approx(2.5)  # last lap: start + duration (90.5 vs 90 s)
    assert 1 in nor.index  # not interrupted by the missing duration
