"""Adapter for the free OpenF1 API (https://openf1.org), seasons 2023 onwards.

Compared with Jolpica it provides sectors, tyres (stints), positions, race
control messages and car telemetry, in one request per endpoint.

Clean laps are derived from race control: a lap overlapping a Safety Car,
Virtual Safety Car or red-flag period is not green; deleted laps are parsed
from the stewards' messages. Local yellow flags are NOT filtered.
"""
from __future__ import annotations

import re
import time
from typing import Any
from urllib.parse import quote

import numpy as np
import pandas as pd
import requests

from f1_analysis import cache

BASE_URL = "https://api.openf1.org/v1"
USER_AGENT = "F1-Analyse/1.2 (personal race analysis dashboard)"
FIRST_SEASON = 2023
RATE_LIMIT_RETRIES = 3
MAX_RETRY_WAIT_SECONDS = 10.0
REQUEST_PAUSE_SECONDS = 0.4

TRACK_GREEN, TRACK_SC, TRACK_RED, TRACK_VSC = "1", "4", "5", "6"
DELETED_PATTERN = re.compile(r"CAR (\d+) \([A-Z]+\) TIME [\d:.]+ (DELETED|REINSTATED).*?\bLAP (\d+)")


class OpenF1Error(RuntimeError):
    """OpenF1 could not provide a complete, valid answer."""


def _session() -> requests.Session:
    client = requests.Session()
    client.headers["User-Agent"] = USER_AGENT
    return client


def _query(filters: dict[str, object]) -> str:
    # Operators belong to the key ("date>=") and must stay unencoded; values
    # are encoded ('+00:00' would otherwise be read as a space).
    return "&".join(f"{key}={quote(str(value), safe=':')}" for key, value in filters.items())


def _get(client: Any, endpoint: str, **filters: object) -> list[dict[str, Any]]:
    url = f"{BASE_URL}/{endpoint}?{_query(filters)}"
    for attempt in range(RATE_LIMIT_RETRIES + 1):
        try:
            response = client.get(url, timeout=(5, 30))
        except requests.RequestException as exc:
            raise OpenF1Error("OpenF1 ne répond pas. Réessaie dans quelques instants.") from exc
        if response.status_code == 429 and attempt < RATE_LIMIT_RETRIES:
            time.sleep(min(2.0 * (attempt + 1), MAX_RETRY_WAIT_SECONDS))
            continue
        if response.status_code == 429:
            raise OpenF1Error("Limite OpenF1 atteinte. Réessaie plus tard ; les données déjà chargées restent en cache.")
        if response.status_code == 404:
            return []  # OpenF1 answers 404 "No results found" for an empty selection
        try:
            response.raise_for_status()
            payload = response.json()
        except (requests.RequestException, ValueError) as exc:
            raise OpenF1Error("Réponse OpenF1 invalide. Réessaie dans quelques instants.") from exc
        if not isinstance(payload, list):
            raise OpenF1Error("Réponse OpenF1 inattendue.")
        return payload
    raise OpenF1Error("Limite OpenF1 atteinte.")  # pragma: no cover - loop always returns


def _timestamp(value: object) -> pd.Timestamp:
    return pd.to_datetime(value, utc=True, errors="coerce", format="ISO8601")


def find_session(client: Any, season: int, event_date: str | None, event_name: str, session_label: str) -> dict[str, Any]:
    """Session of the weekend that contains the race date (names differ between sources)."""
    from f1_analysis.jolpica import normalise_name

    meetings = [
        meeting for meeting in _get(client, "meetings", year=season)
        if not meeting.get("is_cancelled") and "testing" not in str(meeting.get("meeting_name", "")).casefold()
    ]
    meeting = None
    if event_date:
        meeting = next((
            m for m in meetings
            if str(m.get("date_start", ""))[:10] <= event_date <= str(m.get("date_end", "") or m.get("date_start", ""))[:10]
        ), None)
    if meeting is None:
        wanted = normalise_name(event_name)
        meeting = next((m for m in meetings if normalise_name(str(m.get("meeting_name", ""))) == wanted), None)
    if meeting is None:
        raise ValueError("Grand Prix absent d’OpenF1 pour cette saison (course annulée ou future).")
    time.sleep(REQUEST_PAUSE_SECONDS)
    sessions = _get(client, "sessions", meeting_key=meeting["meeting_key"])
    session = next((s for s in sessions if s.get("session_name") == session_label), None)
    if session is None:
        raise ValueError(f"Session « {session_label} » absente de ce week-end dans OpenF1.")
    return {**session, "meeting_name": meeting.get("meeting_name", event_name)}


def neutralised_periods(race_control: list[dict[str, Any]]) -> list[tuple[pd.Timestamp, pd.Timestamp, str]]:
    """Track-wide SC / VSC / red-flag periods, each closed by the next green or clear track flag."""
    periods: list[tuple[pd.Timestamp, pd.Timestamp, str]] = []
    current: tuple[pd.Timestamp, str] | None = None
    for message in sorted(race_control, key=lambda m: str(m.get("date", ""))):
        text = str(message.get("message") or "").upper()
        moment = _timestamp(message.get("date"))
        if pd.isna(moment):
            continue
        status = None
        if message.get("category") == "SafetyCar" and "DEPLOYED" in text:
            status = TRACK_VSC if "VIRTUAL" in text else TRACK_SC
        elif message.get("flag") == "RED" and message.get("scope") == "Track":
            status = TRACK_RED
        if status is not None:
            if current is None:
                current = (moment, status)
            elif status == TRACK_RED:  # a red flag supersedes a running SC/VSC
                periods.append((current[0], moment, current[1]))
                current = (moment, status)
            continue
        ends = message.get("scope") == "Track" and message.get("flag") in {"GREEN", "CLEAR", "CHEQUERED"}
        if current is not None and ends:
            periods.append((current[0], moment, current[1]))
            current = None
    if current is not None:
        periods.append((current[0], pd.Timestamp.max.tz_localize("UTC"), current[1]))
    return periods


def deleted_laps(race_control: list[dict[str, Any]]) -> set[tuple[int, int]]:
    """(driver_number, lap) whose time was deleted and not reinstated."""
    deleted: set[tuple[int, int]] = set()
    for message in sorted(race_control, key=lambda m: str(m.get("date", ""))):
        match = DELETED_PATTERN.search(str(message.get("message") or ""))
        if not match:
            continue
        key = (int(match[1]), int(match[3]))
        if match[2] == "DELETED":
            deleted.add(key)
        else:
            deleted.discard(key)
    return deleted


def _track_status(starts: pd.Series, ends: pd.Series, periods: list[tuple[pd.Timestamp, pd.Timestamp, str]]) -> pd.Series:
    status = pd.Series(TRACK_GREEN, index=starts.index, dtype=object)
    status[starts.isna() | ends.isna()] = None  # unknown timing: never certified clean
    for begin, end, code in periods:
        overlaps = starts.lt(end) & ends.gt(begin)
        status[overlaps & status.notna()] = code
    return status


def _result_status(result: dict[str, Any]) -> str:
    if result.get("dsq"):
        return "Disqualifié"
    if result.get("dns"):
        return "Non-partant"
    if result.get("dnf"):
        return "Abandon"
    return "Arrivé"


def normalise(
    laps: list[dict[str, Any]],
    drivers: list[dict[str, Any]],
    stints: list[dict[str, Any]],
    pits: list[dict[str, Any]],
    positions: list[dict[str, Any]],
    results: list[dict[str, Any]],
    race_control: list[dict[str, Any]],
    request: Any,
    event: str,
) -> pd.DataFrame:
    """One row per (driver, lap) following the project's lap contract (docs/ARCHITECTURE.md)."""
    names = {d["driver_number"]: d for d in drivers}
    frame = pd.DataFrame(laps)
    if frame.empty:
        raise ValueError("Temps au tour pas encore publiés par OpenF1 pour cette session.")
    frame = frame.dropna(subset=["driver_number", "lap_number"]).copy()
    number = frame["driver_number"].astype(int)
    frame["LapNumber"] = frame["lap_number"].astype(int)
    frame["DriverNumber"] = number
    frame["Driver"] = number.map(lambda n: names.get(n, {}).get("name_acronym") or str(n))
    frame["Team"] = number.map(lambda n: names.get(n, {}).get("team_name"))
    frame["TeamColor"] = number.map(lambda n: names.get(n, {}).get("team_colour"))
    frame["LapTimeSeconds"] = pd.to_numeric(frame.get("lap_duration"), errors="coerce")
    for sector in (1, 2, 3):
        frame[f"Sector{sector}Seconds"] = pd.to_numeric(frame.get(f"duration_sector_{sector}"), errors="coerce")
    starts = _timestamp(frame["date_start"])
    ends = starts + pd.to_timedelta(frame["LapTimeSeconds"], unit="s")
    frame["LapStartTime"] = frame["date_start"]

    pit_laps = {(int(p["driver_number"]), int(p["lap_number"])) for p in pits if p.get("lap_number")}
    pit_duration = {
        (int(p["driver_number"]), int(p["lap_number"])): p.get("stop_duration") or p.get("pit_duration")
        for p in pits if p.get("lap_number")
    }
    keys = list(zip(number, frame["LapNumber"]))
    frame["IsPitInLap"] = [key in pit_laps for key in keys]
    frame["IsPitOutLap"] = frame.get("is_pit_out_lap", False).fillna(False).astype(bool)
    frame["IsPitLap"] = frame["IsPitInLap"] | frame["IsPitOutLap"]
    frame["PitDurationSeconds"] = pd.to_numeric(pd.Series([pit_duration.get(key) for key in keys], index=frame.index), errors="coerce")
    frame["TrackStatus"] = _track_status(starts, ends, neutralised_periods(race_control))
    removed = deleted_laps(race_control)
    frame["Deleted"] = [key in removed for key in keys]
    frame["IsAccurate"] = frame["LapTimeSeconds"].notna()

    _attach_stints(frame, number, stints)
    frame["Position"] = _lap_positions(number, ends, positions)

    frame["Season"] = request.season
    frame["EventName"] = event
    frame["SessionName"] = request.session_label
    columns = [
        "Season", "EventName", "SessionName", "LapNumber", "Driver", "Team", "TeamColor",
        "LapTimeSeconds", "Sector1Seconds", "Sector2Seconds", "Sector3Seconds",
        "IsPitLap", "IsPitInLap", "IsPitOutLap", "PitDurationSeconds", "IsAccurate", "TrackStatus",
        "Deleted", "Compound", "Stint", "TyreLife", "Position", "LapStartTime", "DriverNumber",
    ]
    frame = frame[columns].reset_index(drop=True)
    return _attach_results(frame, results, names, request)


def _attach_stints(frame: pd.DataFrame, number: pd.Series, stints: list[dict[str, Any]]) -> None:
    frame["Compound"], frame["Stint"], frame["TyreLife"] = None, np.nan, np.nan
    for stint in stints:
        if stint.get("lap_start") is None:
            continue
        last = stint.get("lap_end") or frame["LapNumber"].max()
        rows = number.eq(stint["driver_number"]) & frame["LapNumber"].between(stint["lap_start"], last)
        frame.loc[rows, "Compound"] = stint.get("compound") or "UNKNOWN"
        frame.loc[rows, "Stint"] = stint.get("stint_number")
        age = stint.get("tyre_age_at_start") or 0
        frame.loc[rows, "TyreLife"] = age + frame.loc[rows, "LapNumber"] - stint["lap_start"] + 1


def _lap_positions(number: pd.Series, ends: pd.Series, positions: list[dict[str, Any]]) -> pd.Series:
    """Position at the end of each lap: last position update not after the lap end."""
    result = pd.Series(np.nan, index=number.index)
    if not positions:
        return result
    table = pd.DataFrame(positions)
    table["moment"] = _timestamp(table["date"])
    table = table.dropna(subset=["moment"]).sort_values("moment")
    laps = pd.DataFrame({"driver_number": number, "moment": ends, "row": number.index}).dropna(subset=["moment"])
    if laps.empty:
        return result
    merged = pd.merge_asof(
        laps.sort_values("moment"), table[["driver_number", "moment", "position"]],
        on="moment", by="driver_number", direction="backward",
    )
    result.loc[merged["row"]] = merged["position"].to_numpy()
    return result


def _attach_results(frame: pd.DataFrame, results: list[dict[str, Any]], names: dict[int, dict], request: Any) -> pd.DataFrame:
    if not results:
        return frame
    from f1_analysis.config import RACE_LIKE_SESSIONS

    race_like = request.session_label in RACE_LIKE_SESSIONS
    rows = []
    for result in results:
        info = names.get(result.get("driver_number"), {})
        duration = result.get("duration")
        rows.append({
            "Driver": info.get("name_acronym") or str(result.get("driver_number")),
            "Team": info.get("team_name"),
            "OfficialPosition": result.get("position"),
            "ResultStatus": _result_status(result),
            **({
                "OfficialLaps": result.get("number_of_laps"),
                "OfficialRaceTimeSeconds": float(duration) if isinstance(duration, (int, float)) and not result.get("dnf") else np.nan,
            } if race_like else {}),
        })
    table = pd.DataFrame(rows).drop_duplicates("Driver")
    missing = table.loc[~table["Driver"].isin(frame["Driver"])]
    if not missing.empty:
        # Classified drivers without any lap (non-starters) stay in the classification.
        placeholders = missing[["Driver", "Team"]].assign(
            Season=request.season, EventName=frame["EventName"].iloc[0], SessionName=request.session_label,
            LapNumber=1, LapTimeSeconds=np.nan, IsPitLap=False, FastF1Generated=True,
        )
        frame = pd.concat([frame, placeholders], ignore_index=True)
    return frame.merge(table.drop(columns=["Team"]), on="Driver", how="left")


def load_openf1_dataset(request: Any) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    from f1_analysis.data_loader import LAP_COLUMNS, empty_telemetry

    if request.season < FIRST_SEASON:
        raise ValueError(f"OpenF1 couvre les saisons à partir de {FIRST_SEASON}.")
    key = ("openf1", request.season, request.event_key, request.session_label)
    cached = cache.read_frame(key, cache.ttl_for_season(request.season), LAP_COLUMNS)
    if cached is not None:
        return cached[0], empty_telemetry(), cached[1]
    with _session() as client:
        session = find_session(client, request.season, request.date, request.event, request.session_label)
        payloads = {}
        for endpoint in ("laps", "drivers", "stints", "pit", "position", "session_result", "race_control"):
            time.sleep(REQUEST_PAUSE_SECONDS)
            payloads[endpoint] = _get(client, endpoint, session_key=session["session_key"])
    frame = normalise(
        payloads["laps"], payloads["drivers"], payloads["stints"], payloads["pit"], payloads["position"],
        payloads["session_result"], payloads["race_control"], request, request.event,
    )
    metadata = {
        "source": "OpenF1",
        "season": request.season,
        "round": request.round,
        "event": request.event,
        "session": request.session_label,
        "session_key": session["session_key"],
        "drivers": sorted(frame["Driver"].dropna().unique().tolist()),
    }
    cache.write_frame(key, frame, metadata)
    return frame, empty_telemetry(), metadata


def _telemetry_frame(samples: list[dict[str, Any]], driver: str, lap_number: int) -> pd.DataFrame:
    from f1_analysis.data_loader import TELEMETRY_COLUMNS

    table = pd.DataFrame(samples)
    if table.empty:
        return pd.DataFrame(columns=TELEMETRY_COLUMNS)
    table["moment"] = _timestamp(table["date"])
    table = table.dropna(subset=["moment"]).sort_values("moment")
    elapsed = (table["moment"] - table["moment"].iloc[0]).dt.total_seconds().to_numpy()
    speed = pd.to_numeric(table["speed"], errors="coerce").fillna(0).to_numpy() / 3.6
    # Distance by trapezoidal integration of speed over time (as FastF1 add_distance).
    distance = np.concatenate([[0.0], np.cumsum(np.diff(elapsed) * (speed[1:] + speed[:-1]) / 2)])
    return pd.DataFrame({
        "Driver": driver,
        "LapNumber": lap_number,
        "Distance": distance,
        "ElapsedSeconds": elapsed,
        "Speed": table["speed"].to_numpy(),
        "Throttle": table["throttle"].to_numpy(),
        "Brake": (pd.to_numeric(table["brake"], errors="coerce").fillna(0) > 0).astype(int).to_numpy(),
        "RPM": table["rpm"].to_numpy(),
        "nGear": table["n_gear"].to_numpy(),
        "DRS": table["drs"].to_numpy(),
    })


def load_openf1_telemetry(request: Any, drivers: tuple[str, ...]) -> pd.DataFrame:
    """Car data of each driver's fastest clean lap (fastest timed lap as fallback)."""
    from f1_analysis.data_loader import TELEMETRY_COLUMNS, empty_telemetry
    from f1_analysis.metrics import prepare_laps

    laps, _, metadata = load_openf1_dataset(request)
    prepared = prepare_laps(laps)
    frames = []
    with _session() as client:
        for driver in drivers:
            key = ("openf1-telemetry", request.season, request.event_key, request.session_label, driver)
            cached = cache.read_frame(key, cache.ttl_for_season(request.season), frozenset({"Driver", "Distance"}))
            if cached is not None:
                frames.append(cached[0])
                continue
            own = prepared[prepared["Driver"].eq(driver) & prepared["LapTimeSeconds"].notna()]
            candidates = own[own["IsCleanLap"]] if own["IsCleanLap"].any() else own
            if candidates.empty or "LapStartTime" not in candidates:
                continue
            lap = candidates.loc[candidates["LapTimeSeconds"].idxmin()]
            start = _timestamp(lap["LapStartTime"])
            end = start + pd.to_timedelta(lap["LapTimeSeconds"], unit="s")
            number = int(lap["DriverNumber"])
            time.sleep(REQUEST_PAUSE_SECONDS)
            samples = _get(
                client, "car_data", session_key=metadata["session_key"], driver_number=number,
                **{"date>": start.isoformat(), "date<": end.isoformat()},
            )
            frame = _telemetry_frame(samples, driver, int(lap["LapNumber"]))
            if not frame.empty:
                cache.write_frame(key, frame, {})
                frames.append(frame)
    if not frames:
        return empty_telemetry()
    return pd.concat(frames, ignore_index=True)[TELEMETRY_COLUMNS]

