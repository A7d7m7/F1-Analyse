from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from f1_analysis.config import RACE_LIKE_SESSIONS


logger = logging.getLogger(__name__)

SUMMARY_COLUMNS = [
    "Driver", "Team", "Laps", "BestLapSeconds", "BestLap", "MedianPaceSeconds",
    "MedianPace", "AveragePaceSeconds", "CleanLaps", "PitStops", "OfficialPosition",
    "ResultStatus", "LapsBehind", "GapToLeaderSeconds", "Gap", "RaceTimeSeconds", "RaceTime",
]


class LapDataError(ValueError):
    """Lap data is missing columns required for analysis."""


def format_lap_time(seconds: float | int | None) -> str:
    """Format a duration after rounding it to whole milliseconds."""
    if seconds is None or pd.isna(seconds) or not np.isfinite(seconds):
        return "-"
    milliseconds = round(float(seconds) * 1000)
    minutes, remaining = divmod(milliseconds, 60_000)
    whole_seconds, fraction = divmod(remaining, 1000)
    return f"{minutes}:{whole_seconds:02d}.{fraction:03d}"


def _flag(frame: pd.DataFrame, column: str, default: bool = False) -> pd.Series:
    """Strict boolean column: missing values become ``default``.

    Object columns (from JSON or FastF1) may hold None/NaN; ``~`` on an object
    column would be an integer bitwise NOT (``~False == -1``), so convert first.
    """
    if column not in frame:
        return pd.Series(default, index=frame.index, dtype=bool)
    values = frame[column]
    return values.map(lambda value: default if pd.isna(value) else bool(value)).astype(bool)


def prepare_laps(laps: pd.DataFrame) -> pd.DataFrame:
    """Validate lap keys and timings, then derive pace and elapsed-time columns."""
    required = {"LapNumber", "Driver", "LapTimeSeconds"}
    missing = required - set(laps.columns)
    if missing:
        raise LapDataError(f"Missing required lap columns: {sorted(missing)}")

    prepared = laps.copy()
    prepared["LapNumber"] = pd.to_numeric(prepared["LapNumber"], errors="coerce")
    prepared["LapTimeSeconds"] = pd.to_numeric(prepared["LapTimeSeconds"], errors="coerce")
    numbers = prepared["LapNumber"]
    valid_numbers = np.isfinite(numbers) & numbers.ge(1) & numbers.eq(np.floor(numbers))
    prepared = prepared.loc[valid_numbers & prepared["Driver"].notna()].copy()
    duplicates = prepared.duplicated(["Driver", "LapNumber"], keep="first")
    if duplicates.any():
        logger.warning("Ignoring %d duplicate (Driver, LapNumber) rows; keeping the first occurrence.", duplicates.sum())
    prepared = prepared.loc[~duplicates].sort_values(["Driver", "LapNumber"]).reset_index(drop=True)
    prepared["LapNumber"] = prepared["LapNumber"].astype(int)
    prepared["LapTimeSeconds"] = prepared["LapTimeSeconds"].astype(float)
    times = prepared["LapTimeSeconds"]
    prepared["LapTimeSeconds"] = times.where(np.isfinite(times) & times.gt(0))
    prepared["LapTimeFormatted"] = prepared["LapTimeSeconds"].map(format_lap_time)

    prepared["IsPitLap"] = _flag(prepared, "IsPitLap")
    prepared["IsPitInLap"] = _flag(prepared, "IsPitInLap") if "IsPitInLap" in prepared else prepared["IsPitLap"]
    prepared["IsPitOutLap"] = _flag(prepared, "IsPitOutLap")
    status = prepared.get("TrackStatus", pd.Series("", index=prepared.index)).fillna("").astype(str)
    accurate = _flag(prepared, "IsAccurate")
    deleted = _flag(prepared, "Deleted")
    prepared["IsCleanLap"] = (
        ~prepared["IsPitLap"] & accurate & ~deleted
        & status.eq("1") & prepared["LapTimeSeconds"].gt(0)
    )
    unverified = prepared.get("PaceMode", pd.Series("clean", index=prepared.index)).eq("unverified")
    prepared["IsPaceLap"] = prepared["IsCleanLap"] | (unverified & ~prepared["IsPitLap"] & prepared["LapTimeSeconds"].gt(0))
    clean_times = prepared["LapTimeSeconds"].where(prepared["IsPaceLap"])
    prepared["CleanLapTime"] = clean_times
    prepared["BestLapSeconds"] = prepared.groupby("Driver")["LapTimeSeconds"].transform("min")
    prepared["DeltaToDriverBest"] = prepared["LapTimeSeconds"] - prepared["BestLapSeconds"]
    prepared["RollingPace3"] = (
        prepared.sort_values(["Driver", "LapNumber"])
        .groupby("Driver")["CleanLapTime"]
        .transform(lambda values: values.rolling(3, min_periods=1).median())
    )
    counted_times = prepared["LapTimeSeconds"].where(~_flag(prepared, "FastF1Generated"))
    prepared["CumulativeRaceTime"] = counted_times.groupby(prepared["Driver"]).cumsum()
    return prepared


def _summary_base(prepared: pd.DataFrame) -> pd.DataFrame:
    """Aggregate pace, completed laps and optional classification fields."""
    if "Team" not in prepared:
        prepared = prepared.assign(Team=None)
    summary = prepared.groupby("Driver").agg(
        Team=("Team", "first"),
        BestLapSeconds=("CleanLapTime", "min"), MedianPaceSeconds=("CleanLapTime", "median"),
        AveragePaceSeconds=("CleanLapTime", "mean"), CleanLaps=("IsCleanLap", "sum"),
        PitStops=("IsPitInLap", "sum"),
    ).reset_index()
    counted = prepared.loc[~_flag(prepared, "FastF1Generated")]
    last_laps = counted.groupby("Driver")["LapNumber"].max()
    summary["Laps"] = summary["Driver"].map(last_laps).fillna(0).astype(int)
    for column in ["OfficialPosition", "ResultStatus", "OfficialLaps", "OfficialPitStops", "OfficialRaceTimeSeconds"]:
        if column in prepared:
            summary = summary.merge(prepared.groupby("Driver")[column].first(), on="Driver", how="left")
    if "OfficialLaps" in summary:
        summary["Laps"] = summary["OfficialLaps"].fillna(summary["Laps"])
    if "OfficialPitStops" in summary:
        summary["PitStops"] = summary["OfficialPitStops"].fillna(summary["PitStops"])
    if "OfficialPosition" not in summary:
        summary["OfficialPosition"] = np.nan
    if "ResultStatus" not in summary:
        summary["ResultStatus"] = "Inconnu"
    return summary


def _format_summary(summary: pd.DataFrame) -> pd.DataFrame:
    """Add display durations and preserve optional official result columns."""
    summary["Gap"] = [
        f"+{int(behind)} tour(s)" if behind > 0 else
        (f"{gap:+.3f} s" if pd.notna(gap) else "Indisponible")
        for behind, gap in zip(summary["LapsBehind"], summary["GapToLeaderSeconds"])
    ]
    for target, source in [("BestLap", "BestLapSeconds"), ("MedianPace", "MedianPaceSeconds"), ("RaceTime", "RaceTimeSeconds")]:
        summary[target] = summary[source].map(format_lap_time)
    extras = [column for column in summary if column not in SUMMARY_COLUMNS]
    return summary[SUMMARY_COLUMNS + extras].reset_index(drop=True)


def race_summary(laps: pd.DataFrame) -> pd.DataFrame:
    """Rank race results, using official durations or complete recorded timing."""
    prepared = prepare_laps(laps)
    if prepared.empty:
        return pd.DataFrame(columns=SUMMARY_COLUMNS)
    summary = _summary_base(prepared)
    counted = prepared.loc[~_flag(prepared, "FastF1Generated")]
    timing = counted.groupby("Driver").agg(
        ObservedLaps=("LapNumber", "size"), LastLap=("LapNumber", "max"),
        TimedLaps=("LapTimeSeconds", "count"), ElapsedSeconds=("LapTimeSeconds", "sum"),
    )
    # Unique positive lap numbers cover 1..N exactly when their count equals N.
    complete = timing["ObservedLaps"].eq(timing["LastLap"]) & timing["TimedLaps"].eq(timing["ObservedLaps"])
    summary["RaceTimeSeconds"] = summary["Driver"].map(timing["ElapsedSeconds"].where(complete))
    if "OfficialRaceTimeSeconds" in summary:
        summary["RaceTimeSeconds"] = summary["OfficialRaceTimeSeconds"].fillna(summary["RaceTimeSeconds"])
    summary = summary.sort_values(["OfficialPosition", "Laps", "RaceTimeSeconds"], ascending=[True, False, True], na_position="last")
    leader = summary.iloc[0]
    summary["LapsBehind"] = leader["Laps"] - summary["Laps"]
    # Never mix penalty-adjusted official times with observed lap totals: use
    # official times only when the leader has one, else complete observed timing.
    if "OfficialRaceTimeSeconds" in summary and pd.notna(leader["OfficialRaceTimeSeconds"]):
        times = summary["OfficialRaceTimeSeconds"]
    else:
        times = summary["Driver"].map(timing["ElapsedSeconds"].where(complete))
    summary["GapToLeaderSeconds"] = (times - times.loc[leader.name]).where(summary["LapsBehind"].eq(0))
    return _format_summary(summary)


def session_summary(laps: pd.DataFrame) -> pd.DataFrame:
    """Rank qualifying or practice by each driver's fastest clean lap."""
    prepared = prepare_laps(laps)
    if prepared.empty:
        return pd.DataFrame(columns=SUMMARY_COLUMNS)
    summary = _summary_base(prepared)
    best = prepared.loc[prepared["IsCleanLap"]].groupby("Driver")["LapTimeSeconds"].min()
    summary["BestLapSeconds"] = summary["Driver"].map(best)
    # The official classification (knock-out rounds, deleted laps, penalties)
    # takes priority over the fastest lap, as for races.
    summary = summary.sort_values(["OfficialPosition", "BestLapSeconds"], na_position="last", kind="stable")
    summary["LapsBehind"] = 0
    summary["GapToLeaderSeconds"] = summary["BestLapSeconds"] - summary["BestLapSeconds"].min()
    summary["RaceTimeSeconds"] = np.nan
    return _format_summary(summary)


def summarise(laps: pd.DataFrame, session_label: str) -> pd.DataFrame:
    """Choose race classification or best-lap ranking for the session type."""
    return race_summary(laps) if session_label in RACE_LIKE_SESSIONS else session_summary(laps)


def stint_summary(laps: pd.DataFrame) -> pd.DataFrame:
    prepared = prepare_laps(laps)
    prepared = prepared.loc[~_flag(prepared, "FastF1Generated")].copy()
    if "Stint" not in prepared:
        prepared["Stint"] = 1
    if "Compound" not in prepared:
        prepared["Compound"] = "UNKNOWN"
    if "TyreLife" not in prepared:
        prepared["TyreLife"] = prepared.groupby(["Driver", "Stint"]).cumcount() + 1

    rows: list[dict[str, object]] = []
    for (driver, stint), group in prepared.groupby(["Driver", "Stint"]):
        ordered = group.sort_values("LapNumber")
        clean = ordered[ordered["IsCleanLap"]]
        degradation = calculate_degradation(clean)
        rows.append(
            {
                "Driver": driver,
                "Stint": int(stint),
                "Compound": ordered["Compound"].dropna().iloc[0] if ordered["Compound"].notna().any() else "UNKNOWN",
                "StartLap": int(ordered["LapNumber"].min()),
                "EndLap": int(ordered["LapNumber"].max()),
                "Laps": int(ordered["LapNumber"].count()),
                "AveragePaceSeconds": float(clean["LapTimeSeconds"].mean()) if not clean.empty else np.nan,
                "DegradationPerLap": degradation,
            }
        )

    result = pd.DataFrame(rows)
    if result.empty:
        return result
    result["AveragePace"] = result["AveragePaceSeconds"].map(format_lap_time)
    return result.sort_values(["Driver", "Stint"])


def calculate_degradation(stint_laps: pd.DataFrame) -> float:
    if len(stint_laps) < 4:
        return np.nan
    x = stint_laps["LapNumber"].astype(float).to_numpy()
    y = stint_laps["LapTimeSeconds"].astype(float).to_numpy()
    if np.isclose(x.max(), x.min()):
        return np.nan
    slope = np.polyfit(x, y, 1)[0]
    return round(float(slope), 4)


def _lap_end_seconds(prepared: pd.DataFrame) -> pd.Series:
    """Seconds from the race start to each lap's end, from lap start timestamps.

    A lap ends when the next one starts (or start + duration for the last
    lap), so a missing duration does not corrupt the following laps.
    """
    starts = pd.to_datetime(prepared["LapStartTime"], utc=True, errors="coerce", format="ISO8601")
    following = starts.groupby(prepared["Driver"]).shift(-1)
    next_is_consecutive = prepared.groupby("Driver")["LapNumber"].shift(-1).eq(prepared["LapNumber"] + 1)
    ends = following.where(next_is_consecutive)
    ends = ends.fillna(starts + pd.to_timedelta(prepared["LapTimeSeconds"], unit="s"))
    return (ends - starts.min()).dt.total_seconds()


def cumulative_gap(laps: pd.DataFrame, reference_driver: str) -> pd.DataFrame:
    """Gap to the reference at the end of each lap number (not a live interval).

    With lap start timestamps (OpenF1) the gap is measured at the line; otherwise
    lap durations are summed and a missing lap interrupts the series.
    """
    prepared = prepare_laps(laps)
    prepared = prepared.loc[~_flag(prepared, "FastF1Generated")].copy()
    timestamped = "LapStartTime" in prepared and prepared["LapStartTime"].notna().any()
    if timestamped:
        prepared["ElapsedAtLapEnd"] = _lap_end_seconds(prepared)
    pivot = prepared.pivot_table(
        index="LapNumber",
        columns="Driver",
        values="ElapsedAtLapEnd" if timestamped else "CumulativeRaceTime",
        aggfunc="min",
    ).sort_index()
    if reference_driver not in pivot:
        raise ValueError(f"Écart cumulé indisponible : aucun temps au tour pour {reference_driver}.")

    if not timestamped:
        for driver in pivot:
            group = prepared[prepared["Driver"].eq(driver)]
            invalid = group["LapTimeSeconds"].isna() | group["LapNumber"].diff().fillna(group["LapNumber"]).ne(1)
            if invalid.any():
                pivot.loc[pivot.index >= group.loc[invalid, "LapNumber"].min(), driver] = np.nan
    gaps = pivot.subtract(pivot[reference_driver], axis=0)
    gaps = gaps.reset_index().melt(id_vars="LapNumber", var_name="Driver", value_name="GapSeconds")
    return gaps.dropna()


def driver_options(laps: pd.DataFrame) -> list[str]:
    if "Driver" not in laps:
        return []
    return sorted(str(driver) for driver in laps["Driver"].dropna().unique())
