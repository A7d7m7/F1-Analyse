"""Load lap data from FastF1, Jolpica or the synthetic demo."""
from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import Any

import pandas as pd

from f1_analysis import cache, config
from f1_analysis.config import RACE_LIKE_SESSIONS, SESSION_LABELS
from f1_analysis.sample_data import build_demo_telemetry, load_demo_dataset

logger = logging.getLogger(__name__)

LAP_COLUMNS = frozenset({"Driver", "LapNumber", "LapTimeSeconds"})
TELEMETRY_COLUMNS = ["Driver", "LapNumber", "Distance", "ElapsedSeconds", "Speed", "Throttle", "Brake", "RPM", "nGear", "DRS"]


@dataclass(frozen=True)
class SessionRequest:
    season: int
    event: str
    session_label: str
    round: int | None = None  # Stable identifier; names change between sources and years.
    date: str | None = None  # Race day (YYYY-MM-DD): finds the weekend in OpenF1.

    @property
    def fastf1_session_code(self) -> str:
        return SESSION_LABELS.get(self.session_label, self.session_label)

    @property
    def event_key(self) -> int | str:
        return self.round if self.round is not None else self.event


def empty_telemetry() -> pd.DataFrame:
    return pd.DataFrame(columns=TELEMETRY_COLUMNS)


def _cache_key(request: SessionRequest, kind: str) -> tuple[object, ...]:
    return ("fastf1", request.season, request.event_key, request.fastf1_session_code, kind)


def load_dataset(
    source: str,
    request: SessionRequest | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    if source == "Jolpica":
        if request is None:
            raise ValueError("Une session est nécessaire pour Jolpica.")
        from f1_analysis.jolpica import load_jolpica_dataset
        return load_jolpica_dataset(request)
    if source == "OpenF1":
        if request is None:
            raise ValueError("Une session est nécessaire pour OpenF1.")
        from f1_analysis.openf1 import load_openf1_dataset
        return load_openf1_dataset(request)
    if source == "Demo locale":
        if request is None:
            return load_demo_dataset()
        return load_demo_dataset(
            season=request.season,
            event=request.event,
            session=request.session_label,
        )
    if request is None:
        raise ValueError("A SessionRequest is required for FastF1 data")
    return load_fastf1_dataset(request)


def load_fastf1_dataset(request: SessionRequest) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    key = _cache_key(request, "laps")
    cached = cache.read_frame(key, cache.ttl_for_season(request.season), LAP_COLUMNS)
    if cached is not None:
        return cached[0], empty_telemetry(), cached[1]
    session = _load_session(request, telemetry=False)

    laps = _normalise_laps(session.laps, request, session.event.get("EventName", request.event))
    laps = _attach_results(laps, session.results, request)
    metadata = {
        "source": "FastF1",
        "season": request.season,
        "round": request.round,
        "event": session.event.get("EventName", request.event),
        "session": request.session_label,
        "drivers": sorted(laps["Driver"].dropna().unique().tolist()),
    }
    cache.write_frame(key, laps, metadata)
    return laps, empty_telemetry(), metadata


def _official_race_times(results: pd.DataFrame) -> pd.Series:
    """Total race time in seconds per result row.

    Depending on the backend, FastF1 gives the winner's total time and either
    the other drivers' total times or their gap to the winner. A total is never
    shorter than the winner's time and a gap always is, so both are handled.
    """
    seconds = _timedelta_seconds(results.get("Time")).reindex(results.index)
    position = pd.to_numeric(results.get("Position"), errors="coerce")
    winner = seconds[position.eq(1)]
    if winner.empty or pd.isna(winner.iloc[0]):
        return pd.Series(float("nan"), index=results.index)
    winner_time = float(winner.iloc[0])
    return seconds.where(seconds >= winner_time, seconds + winner_time).where(seconds.notna())


def _attach_results(laps: pd.DataFrame, results: pd.DataFrame, request: SessionRequest) -> pd.DataFrame:
    """Merge the official classification; keep classified drivers without laps."""
    if results is None or results.empty or "Abbreviation" not in results:
        return laps
    table = pd.DataFrame({"Driver": results["Abbreviation"]}, index=results.index)
    table["OfficialPosition"] = pd.to_numeric(results.get("Position"), errors="coerce")
    if "Status" in results:
        table["ResultStatus"] = results["Status"]
    if "TeamColor" in results:
        table["TeamColor"] = results["TeamColor"]
    if request.session_label in RACE_LIKE_SESSIONS:
        if "Laps" in results and results["Laps"].notna().any():
            table["OfficialLaps"] = pd.to_numeric(results["Laps"], errors="coerce")
        table["OfficialRaceTimeSeconds"] = _official_race_times(results)
    table = table.dropna(subset=["Driver"]).drop_duplicates("Driver")

    missing = table.loc[~table["Driver"].isin(laps["Driver"]), "Driver"]
    if not missing.empty:
        # A placeholder keeps DNS / no-lap entries in the classification. It is
        # flagged as generated so it never counts as a completed lap.
        team = results.set_index("Abbreviation")["TeamName"] if "TeamName" in results else pd.Series(dtype=object)
        placeholders = pd.DataFrame({
            "Season": request.season,
            "EventName": laps["EventName"].iloc[0] if "EventName" in laps and len(laps) else request.event,
            "SessionName": request.session_label,
            "LapNumber": 1,
            "Driver": missing.to_numpy(),
            "Team": missing.map(team).to_numpy() if len(team) else None,
            "LapTimeSeconds": float("nan"),
            "IsPitLap": False,
            "FastF1Generated": True,
        })
        laps = pd.concat([laps, placeholders], ignore_index=True)
    return laps.drop(columns=[c for c in table.columns if c != "Driver" and c in laps]).merge(table, on="Driver", how="left")


def _normalise_laps(laps: pd.DataFrame, request: SessionRequest, event_name: str) -> pd.DataFrame:
    frame = laps.copy()
    frame["Season"] = request.season
    frame["EventName"] = event_name
    frame["SessionName"] = request.session_label
    frame["LapTimeSeconds"] = _timedelta_seconds(frame.get("LapTime"))
    frame["Sector1Seconds"] = _timedelta_seconds(frame.get("Sector1Time"))
    frame["Sector2Seconds"] = _timedelta_seconds(frame.get("Sector2Time"))
    frame["Sector3Seconds"] = _timedelta_seconds(frame.get("Sector3Time"))

    if "PitInTime" in frame or "PitOutTime" in frame:
        pit_in = frame.get("PitInTime", pd.Series(index=frame.index, dtype="object"))
        pit_out = frame.get("PitOutTime", pd.Series(index=frame.index, dtype="object"))
        frame["IsPitInLap"] = pit_in.notna()
        frame["IsPitOutLap"] = pit_out.notna()
        frame["IsPitLap"] = pit_in.notna() | pit_out.notna()
    else:
        frame["IsPitLap"] = False

    columns = [
        "Season",
        "EventName",
        "SessionName",
        "LapNumber",
        "Driver",
        "Team",
        "Compound",
        "Stint",
        "TyreLife",
        "LapTimeSeconds",
        "Sector1Seconds",
        "Sector2Seconds",
        "Sector3Seconds",
        "IsPitLap",
        "IsAccurate", "TrackStatus", "Deleted", "IsPitInLap", "IsPitOutLap",
        "FastF1Generated",  # unfinished retirement laps added by FastF1
        "Position",  # position at the end of the lap (race-like sessions)
    ]
    existing = [column for column in columns if column in frame.columns]
    return frame[existing].dropna(subset=["Driver", "LapNumber"])


def _load_fastest_lap_telemetry(session: Any, laps: pd.DataFrame) -> pd.DataFrame:
    telemetry_frames: list[pd.DataFrame] = []
    for driver in sorted(laps["Driver"].dropna().unique()):
        try:
            driver_laps = session.laps.pick_drivers(driver).pick_quicklaps()
            fastest_lap = driver_laps.pick_fastest()
            telemetry = fastest_lap.get_car_data().add_distance()
            telemetry["ElapsedSeconds"] = telemetry["Time"].dt.total_seconds()
            telemetry["ElapsedSeconds"] -= telemetry["ElapsedSeconds"].iloc[0]
            telemetry["Driver"] = driver
            telemetry["LapNumber"] = int(fastest_lap["LapNumber"])
            telemetry_frames.append(
                telemetry[
                    [
                        "Driver",
                        "LapNumber",
                        "Distance", "ElapsedSeconds",
                        "Speed",
                        "Throttle",
                        "Brake",
                        "RPM",
                        "nGear",
                        "DRS",
                    ]
                ]
            )
        except Exception as exc:  # FastF1 raises many types for missing data.
            logger.warning("Télémétrie indisponible pour %s : %s", driver, exc)
            continue

    if not telemetry_frames:
        return empty_telemetry()
    return pd.concat(telemetry_frames, ignore_index=True)


def _timedelta_seconds(series: pd.Series | None) -> pd.Series:
    if series is None:
        return pd.Series(dtype="float64")
    if hasattr(series, "dt"):
        return series.dt.total_seconds()
    return pd.to_timedelta(series, errors="coerce").dt.total_seconds()


def _load_session(request: SessionRequest, telemetry: bool) -> Any:
    try:
        import fastf1
    except ImportError as exc:
        raise RuntimeError("FastF1 non installé : installe les dépendances ou utilise la démo.") from exc
    cache.ensure_private_dir(config.CACHE_DIR)
    fastf1.Cache.enable_cache(str(config.CACHE_DIR))
    session = fastf1.get_session(request.season, request.event_key, request.fastf1_session_code)
    session.load(laps=True, telemetry=telemetry, weather=False, messages=True)
    return session


def load_telemetry(source: str, request: SessionRequest, drivers: tuple[str, ...]) -> pd.DataFrame:
    """Load telemetry on demand; persist successful results separately per driver."""
    drivers = tuple(sorted(set(drivers)))
    if not drivers or source == "Jolpica":
        return empty_telemetry()
    if source == "Demo locale":
        frame = build_demo_telemetry()
        return frame[frame.Driver.isin(drivers)]
    if source == "OpenF1":
        from f1_analysis.openf1 import load_openf1_telemetry
        return load_openf1_telemetry(request, drivers)
    frames, missing = [], []
    for driver in drivers:
        cached = cache.read_frame(
            _cache_key(request, f"telemetry:{driver}"),
            cache.ttl_for_season(request.season),
            frozenset({"Driver", "Distance"}),
        )
        if cached is None:
            missing.append(driver)
        else:
            frames.append(cached[0])
    if missing:
        session = _load_session(request, telemetry=True)
        available = session.laps[session.laps.Driver.isin(missing)]
        loaded = _load_fastest_lap_telemetry(session, available)
        if not loaded.empty and "TeamColor" in session.results:
            loaded["TeamColor"] = loaded.Driver.map(session.results.set_index("Abbreviation").TeamColor)
        for driver in missing:
            frame = loaded[loaded.Driver.eq(driver)].copy()
            if not frame.empty:
                cache.write_frame(_cache_key(request, f"telemetry:{driver}"), frame, {})
                frames.append(frame)
    return pd.concat(frames, ignore_index=True) if frames else empty_telemetry()
