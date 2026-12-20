import logging

import numpy as np
import pandas as pd
import pytest

from f1_analysis import metrics
from f1_analysis.metrics import cumulative_gap, race_summary, stint_summary
from f1_analysis.sample_data import build_demo_laps, load_demo_dataset


def test_race_summary_contains_all_demo_drivers():
    laps = build_demo_laps()
    summary = race_summary(laps)

    assert set(summary["Driver"]) == {"VER", "LEC", "NOR", "HAM"}
    assert summary["BestLapSeconds"].notna().all()
    assert summary["PitStops"].sum() == 8


def test_stint_summary_estimates_degradation():
    laps = build_demo_laps()
    stints = stint_summary(laps)

    assert {"Driver", "Stint", "Compound", "DegradationPerLap"}.issubset(stints.columns)
    assert stints["DegradationPerLap"].notna().all()


def test_cumulative_gap_uses_reference_driver():
    laps = build_demo_laps()
    gaps = cumulative_gap(laps, "VER")

    ver_gaps = gaps[gaps["Driver"] == "VER"]
    assert ver_gaps["GapSeconds"].abs().max() == 0
    assert {"LapNumber", "Driver", "GapSeconds"}.issubset(gaps.columns)


def test_demo_dataset_reflects_selected_event():
    laps, _, metadata = load_demo_dataset(
        season=2026,
        event="Monaco Grand Prix",
        session="Qualifying",
    )

    assert metadata["season"] == 2026
    assert metadata["event"] == "Monaco Grand Prix"
    assert laps["Season"].unique().tolist() == [2026]
    assert laps["EventName"].unique().tolist() == ["Monaco Grand Prix"]


SUMMARY_COLUMNS = [
    "Driver", "Team", "Laps", "BestLapSeconds", "BestLap", "MedianPaceSeconds",
    "MedianPace", "AveragePaceSeconds", "CleanLaps", "PitStops", "OfficialPosition",
    "ResultStatus", "LapsBehind", "GapToLeaderSeconds", "Gap", "RaceTimeSeconds", "RaceTime",
]


def lap_frame(times, numbers=None, driver="AAA"):
    return pd.DataFrame({
        "Driver": driver,
        "LapNumber": list(range(1, len(times) + 1)) if numbers is None else numbers,
        "LapTimeSeconds": times,
        "IsAccurate": True,
        "TrackStatus": "1",
    })


@pytest.mark.parametrize("seconds, expected", [
    (59.9999, "1:00.000"), (119.9999, "2:00.000"), (61.234, "1:01.234"),
    (0, "0:00.000"), (None, "-"), (np.nan, "-"), (np.inf, "-"), (-np.inf, "-"),
])
def test_format_lap_time_carries_milliseconds_and_handles_nonfinite(seconds, expected):
    assert metrics.format_lap_time(seconds) == expected


@pytest.mark.parametrize("missing", ["Driver", "LapNumber", "LapTimeSeconds"])
def test_prepare_laps_reports_missing_required_columns(missing):
    with pytest.raises(metrics.LapDataError, match=missing):
        metrics.prepare_laps(lap_frame([60]).drop(columns=missing))
    assert issubclass(metrics.LapDataError, ValueError)


def test_prepare_laps_coerces_before_sorting_and_does_not_mutate_input():
    laps = lap_frame(["62", "61", "60"], ["10", "2", "1"])
    original = laps.copy(deep=True)
    prepared = metrics.prepare_laps(laps)
    assert prepared.LapNumber.tolist() == [1, 2, 10]
    assert prepared.LapTimeSeconds.tolist() == [60.0, 61.0, 62.0]
    assert prepared.CumulativeRaceTime.tolist() == [60.0, 121.0, 183.0]
    pd.testing.assert_frame_equal(laps, original)


def test_prepare_laps_drops_invalid_lap_numbers_and_missing_drivers():
    laps = lap_frame([60] * 11, [1, "2", None, "bad", 0, -1, 2.5, np.inf, -np.inf, 3, 4])
    laps.loc[9:, "Driver"] = [None, pd.NA]
    prepared = metrics.prepare_laps(laps)
    assert prepared.LapNumber.tolist() == [1, 2]
    assert prepared.CumulativeRaceTime.tolist() == [60.0, 120.0]


def test_duplicate_laps_keep_first_occurrence_and_warn(caplog):
    laps = lap_frame([61, 60, 999, 62], [2, "1", 1, 3])
    with caplog.at_level(logging.WARNING, logger="f1_analysis.metrics"):
        prepared = metrics.prepare_laps(laps)
    assert prepared.LapTimeSeconds.tolist() == [60.0, 61.0, 62.0]
    assert prepared.CumulativeRaceTime.tolist() == [60.0, 121.0, 183.0]
    assert any(record.name == "f1_analysis.metrics" and record.levelno == logging.WARNING
               for record in caplog.records)
    assert race_summary(prepared).iloc[0].RaceTimeSeconds == 183.0


@pytest.mark.parametrize("invalid", [None, "bad", 0, -1, np.inf, -np.inf])
def test_invalid_lap_times_are_missing_and_never_complete_totals(invalid):
    prepared = metrics.prepare_laps(lap_frame([60, invalid, 62]))
    assert pd.isna(prepared.loc[1, "LapTimeSeconds"])
    assert not prepared.loc[1, "IsCleanLap"]
    assert not prepared.loc[1, "IsPaceLap"]
    summary = race_summary(prepared).iloc[0]
    assert pd.isna(summary.RaceTimeSeconds)
    assert summary.RaceTime == "-"
    assert pd.isna(summary.GapToLeaderSeconds)


@pytest.mark.parametrize("numbers", [[1, 2, 3], [1, 3], [2, 3]])
def test_incomplete_timing_does_not_export_partial_race_time(numbers):
    times = [60, np.nan, 62] if numbers == [1, 2, 3] else [60, 62]
    laps = lap_frame(times, numbers)
    laps["Team"] = "Test"
    result = race_summary(laps).iloc[0]
    assert pd.isna(result.RaceTimeSeconds)
    assert result.RaceTime == "-"
    assert result.Gap == "Indisponible"


def test_team_is_optional_for_summaries():
    result = race_summary(lap_frame([60, 61])).iloc[0]
    assert result.Team is None
    assert result.RaceTimeSeconds == 121
    assert result.RaceTime == "2:01.000"


@pytest.mark.parametrize("cleaned_empty", [False, True])
def test_empty_laps_have_prepared_and_summary_columns(cleaned_empty):
    laps = lap_frame([60], [0]) if cleaned_empty else lap_frame([])
    prepared = metrics.prepare_laps(laps)
    assert prepared.empty
    assert {"Driver", "LapNumber", "LapTimeSeconds", "LapTimeFormatted", "IsCleanLap",
            "IsPaceLap", "CleanLapTime", "CumulativeRaceTime", "RollingPace3"} <= set(prepared)
    result = race_summary(prepared)
    assert result.empty
    assert result.columns.tolist() == SUMMARY_COLUMNS


def test_fallback_race_order_uses_laps_then_complete_times():
    laps = pd.concat([
        lap_frame([60, np.nan, 62], driver="AAA"),
        lap_frame([70, 70, 70], driver="BBB"),
        lap_frame([50, 50], driver="CCC"),
    ], ignore_index=True)
    result = race_summary(laps)
    assert result.Driver.tolist() == ["BBB", "AAA", "CCC"]
    assert result.set_index("Driver").loc["CCC", "Gap"] == "+1 tour(s)"


def test_official_time_overrides_incomplete_and_penalty_adjusted_totals():
    laps = pd.concat([
        lap_frame([60, np.nan], driver="AAA").assign(OfficialPosition=1, OfficialRaceTimeSeconds=124),
        lap_frame([59, 59], driver="BBB").assign(OfficialPosition=2, OfficialRaceTimeSeconds=128),
        lap_frame([65, 65], driver="CCC").assign(OfficialPosition=3),
    ], ignore_index=True)
    result = race_summary(laps).set_index("Driver")
    assert result.RaceTimeSeconds.tolist() == [124.0, 128.0, 130.0]
    assert result.RaceTime.tolist() == ["2:04.000", "2:08.000", "2:10.000"]
    assert result.GapToLeaderSeconds.iloc[:2].tolist() == [0.0, 4.0]
    assert pd.isna(result.loc["CCC", "GapToLeaderSeconds"])
    assert result.Gap.tolist() == ["+0.000 s", "+4.000 s", "Indisponible"]


def test_official_laps_do_not_require_official_pit_stops():
    laps = lap_frame([60, 62]).assign(OfficialLaps=2, IsPitInLap=[True, False])
    result = race_summary(laps).iloc[0]
    assert result.Laps == 2
    assert result.PitStops == 1


def test_official_pit_stops_override_independently_of_official_laps():
    result = race_summary(lap_frame([60, 62]).assign(OfficialPitStops=3)).iloc[0]
    assert result.PitStops == 3


@pytest.mark.parametrize("generated_time", [np.nan, 99.0])
def test_generated_retirement_lap_does_not_count_or_invalidate_timing(generated_time):
    laps = lap_frame([60, 62, generated_time]).assign(FastF1Generated=[None, False, True])
    prepared = metrics.prepare_laps(laps)
    assert len(prepared) == 3
    assert prepared.CumulativeRaceTime.iloc[:2].tolist() == [60, 122]
    assert pd.isna(prepared.CumulativeRaceTime.iloc[2])
    result = race_summary(laps).iloc[0]
    assert result.Laps == 2
    assert result.RaceTimeSeconds == 122
    assert result.GapToLeaderSeconds == 0
    assert cumulative_gap(laps, "AAA").LapNumber.tolist() == [1, 2]


def test_driver_with_only_generated_lap_has_no_completed_time():
    result = race_summary(lap_frame([60]).assign(FastF1Generated=True)).iloc[0]
    assert result.Laps == 0
    assert pd.isna(result.RaceTimeSeconds)
    assert result.RaceTime == "-"


def test_stint_lap_count_excludes_generated_retirement_lap():
    laps = lap_frame([60, 62, np.nan]).assign(FastF1Generated=[False, False, True])
    result = stint_summary(laps).iloc[0]
    assert result.Laps == 2
    assert result.StartLap == 1
    assert result.EndLap == 2


def test_clean_and_unverified_pace_semantics_are_preserved():
    laps = lap_frame([60] * 7).assign(
        IsPitLap=[False, True, False, False, False, False, False],
        IsAccurate=[True, True, False, True, True, False, False],
        Deleted=[None, False, False, True, False, True, False],
        TrackStatus=["1", "1", "1", "1", "4", None, None],
        PaceMode=["clean"] * 5 + ["unverified", "clean"],
    )
    prepared = metrics.prepare_laps(laps)
    assert prepared.IsCleanLap.tolist() == [True, False, False, False, False, False, False]
    assert prepared.IsPaceLap.tolist() == [True, False, False, False, False, True, False]


def session_laps():
    return pd.concat([
        lap_frame([82, 81, 80], driver="AAA").assign(OfficialPosition=1),
        lap_frame([78], driver="BBB").assign(OfficialPosition=3),
        lap_frame([50, 60, 70, 75], driver="CCC").assign(IsAccurate=False, PaceMode="unverified"),
        lap_frame([79, 10], driver="DDD").assign(Deleted=[False, True]),
    ], ignore_index=True)


def test_session_summary_orders_clean_best_laps_and_never_counts_laps_behind():
    result = metrics.session_summary(session_laps())
    assert result.columns.tolist() == SUMMARY_COLUMNS
    # Official classification first (AAA P1, BBB P3), then best clean lap; the gap is
    # always measured to the session's fastest clean lap (BBB, 78 s).
    assert result.Driver.tolist() == ["AAA", "BBB", "DDD", "CCC"]
    assert result.BestLapSeconds.iloc[:3].tolist() == [80, 78, 79]
    assert pd.isna(result.BestLapSeconds.iloc[3])
    assert result.Laps.tolist() == [3, 1, 2, 4]
    assert result.LapsBehind.tolist() == [0, 0, 0, 0]
    assert result.Gap.tolist() == ["+2.000 s", "+0.000 s", "+1.000 s", "Indisponible"]
    assert result.RaceTime.tolist() == ["-"] * 4
    assert result.RaceTimeSeconds.isna().all()
    assert result.Team.tolist() == [None] * 4


def test_session_summary_without_clean_laps_has_no_winner_gap():
    result = metrics.session_summary(lap_frame([60, 61]).assign(IsAccurate=False))
    assert result.BestLap.tolist() == ["-"]
    assert result.Gap.tolist() == ["Indisponible"]
    assert result.LapsBehind.tolist() == [0]


def test_session_summary_empty_input_preserves_schema():
    result = metrics.session_summary(lap_frame([]))
    assert result.empty
    assert result.columns.tolist() == SUMMARY_COLUMNS


@pytest.mark.parametrize("label", ["Race", "Sprint", "Qualifying", "Practice 1", "Sprint Qualifying"])
def test_summarise_dispatches_race_and_non_race_sessions(label):
    result = metrics.summarise(session_laps(), label)
    if label in {"Race", "Sprint"}:
        assert result.iloc[0].Driver == "AAA"
        assert result.iloc[0].RaceTimeSeconds == 243
    else:
        assert result.iloc[0].Driver == "AAA"  # official P1 leads, even with a slower best lap
        assert result.RaceTime.eq("-").all()
        assert result.LapsBehind.eq(0).all()
