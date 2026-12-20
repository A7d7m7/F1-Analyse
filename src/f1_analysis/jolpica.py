"""Adapter for the public, Ergast-compatible Jolpica API.

Never invents unavailable data: track status, tyres and deleted laps are unknown
with this source, so laps are flagged as ``PaceMode="unverified"``.
"""
from __future__ import annotations

import time
from typing import Any
import unicodedata

import pandas as pd
import requests

from f1_analysis import cache

BASE_URL = "https://api.jolpi.ca/ergast/f1"
USER_AGENT = "F1-Analyse/1.1 (personal race analysis dashboard)"
PAGE_SIZE = 100
REQUEST_PAUSE_SECONDS = 0.3
RATE_LIMIT_RETRIES = 2
MAX_RETRY_WAIT_SECONDS = 10.0
FIRST_SEASON_WITH_LAPS = 1996


class JolpicaError(RuntimeError):
    """Jolpica could not provide a complete, valid answer."""


def _session() -> requests.Session:
    client = requests.Session()
    client.headers["User-Agent"] = USER_AGENT
    return client


def _pages(client: Any, route: str, field: str | None) -> list[dict[str, Any]]:
    """Fetch every page of a route and flatten ``Races[*][field]`` (or races)."""
    offset = 0
    output: list[dict[str, Any]] = []
    while True:
        try:
            response = _get_with_backoff(client, route, offset)
            if response.status_code == 429:
                raise JolpicaError(
                    "Limite Jolpica atteinte. Réessaie plus tard ; "
                    "les données déjà chargées restent en cache."
                )
            response.raise_for_status()
            data = response.json()["MRData"]
            races = data["RaceTable"]["Races"]
            page = [item for race in races for item in race.get(field, [])] if field else races
            total = int(data.get("total", 0))
        except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
            raise JolpicaError("Jolpica ne répond pas correctement. Réessaie dans quelques instants.") from exc
        output.extend(page)
        # Lap pagination counts individual driver timings, not lap objects.
        count = sum(len(lap["Timings"]) for lap in page) if field == "Laps" else len(page)
        if not count:
            if offset < total:
                raise JolpicaError("Réponse Jolpica incomplète : pagination interrompue.")
            break
        offset += count
        if offset >= total:
            break
        time.sleep(REQUEST_PAUSE_SECONDS)
    return output


def _retry_wait(response: Any, attempt: int) -> float:
    header = getattr(response, "headers", {}).get("Retry-After", "")
    try:
        wait = float(header)
    except (TypeError, ValueError):
        wait = 2.0 * (attempt + 1)
    return min(max(wait, 0.0), MAX_RETRY_WAIT_SECONDS)


def _get_with_backoff(client: Any, route: str, offset: int) -> Any:
    """GET one page, waiting briefly on HTTP 429 instead of failing a whole load."""
    for attempt in range(RATE_LIMIT_RETRIES + 1):
        response = client.get(
            f"{BASE_URL}/{route}/",
            params={"limit": PAGE_SIZE, "offset": offset},
            timeout=(5, 20),
        )
        if response.status_code != 429 or attempt == RATE_LIMIT_RETRIES:
            return response
        time.sleep(_retry_wait(response, attempt))
    return response


def normalise_name(value: str) -> str:
    """Accent- and case-insensitive key: 'São Paulo' and 'Sao Paulo' match."""
    decomposed = unicodedata.normalize("NFKD", value)
    return "".join(char for char in decomposed if not unicodedata.combining(char)).casefold().strip()


def _event_option(race: dict[str, Any]) -> dict[str, Any]:
    location = race.get("Circuit", {}).get("Location", {})
    return {
        "round": int(race["round"]),
        "name": race["raceName"],
        "location": location.get("locality", ""),
        "country": location.get("country", ""),
        "date": race.get("date", ""),
    }


def fetch_schedule(season: int, client: Any | None = None) -> list[dict[str, Any]]:
    """Official calendar of a season, as published by Jolpica (cached on disk)."""
    key = ("jolpica-schedule", season)
    cached = cache.read_json(key, cache.ttl_for_season(season))
    if isinstance(cached, list):
        return cached
    if client is None:
        with _session() as owned:
            races = _pages(owned, str(season), None)
    else:
        races = _pages(client, str(season), None)
    events = [_event_option(race) for race in races]
    if events:
        cache.write_json(key, events)
    return events


def resolve_event(schedule: list[dict[str, Any]], name: str, location: str = "") -> dict[str, Any] | None:
    """Find an event by accent-insensitive name, then by locality."""
    wanted = normalise_name(name)
    match = next((event for event in schedule if normalise_name(event["name"]) == wanted), None)
    if match is None and location:
        place = normalise_name(location)
        candidates = [event for event in schedule if normalise_name(event["location"]) == place]
        # An ambiguous locality (two races at one venue) must not pick one at random.
        match = candidates[0] if len(candidates) == 1 else None
    return match


def load_jolpica_dataset(request: Any) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    from f1_analysis.data_loader import LAP_COLUMNS, empty_telemetry

    if request.session_label != "Race":
        raise ValueError("Le mode Jolpica analyse uniquement les courses (Race).")
    if request.season < FIRST_SEASON_WITH_LAPS:
        raise ValueError(f"Jolpica ne fournit les temps au tour qu’à partir de {FIRST_SEASON_WITH_LAPS}.")

    with _session() as client:
        round_number = request.round
        event_name = request.event
        if round_number is None:
            event = resolve_event(fetch_schedule(request.season, client), request.event)
            if event is None:
                raise ValueError("Grand Prix absent du calendrier Jolpica pour cette saison.")
            round_number, event_name = event["round"], event["name"]

        key = ("jolpica-race", request.season, round_number)
        cached = cache.read_frame(key, cache.ttl_for_season(request.season), LAP_COLUMNS)
        if cached is not None:
            return cached[0], empty_telemetry(), cached[1]

        route = f"{request.season}/{round_number}"
        results = _pages(client, f"{route}/results", "Results")
        if not results:
            raise ValueError("Résultats indisponibles : course future ou non encore publiée.")
        time.sleep(REQUEST_PAUSE_SECONDS)
        timings = _pages(client, f"{route}/laps", "Laps")
        if not timings:
            raise ValueError("Temps au tour pas encore publiés par Jolpica pour cette course.")
        time.sleep(REQUEST_PAUSE_SECONDS)
        stops = _pages(client, f"{route}/pitstops", "PitStops")

    frame = normalise(results, timings, stops, request, event_name)
    metadata = {
        "source": "Jolpica",
        "season": request.season,
        "round": round_number,
        "event": event_name,
        "session": "Race",
        "drivers": sorted(frame["Driver"].unique().tolist()),
    }
    cache.write_frame(key, frame, metadata)
    return frame, empty_telemetry(), metadata


def _seconds(value: object) -> float:
    """'1:23.456' -> 83.456 ; empty -> NaN."""
    if not value:
        return float("nan")
    result = 0.0
    for part in str(value).split(":"):
        result = result * 60 + float(part)
    return result


def driver_label(info: dict[str, Any]) -> str:
    """Three-letter code when published (modern seasons), else 'D. Hill'.

    Older seasons often lack codes; family names alone are ambiguous
    (M. and R. Schumacher raced together from 1997 to 2006).
    """
    if info.get("code"):
        return info["code"]
    given, family = info.get("givenName", ""), info.get("familyName", "")
    return f"{given[:1]}. {family}" if given and family else family or info["driverId"]


def _official_time(result: dict[str, Any]) -> float:
    millis = result.get("Time", {}).get("millis")
    return float(millis) / 1000 if millis else float("nan")


def normalise(
    results: list[dict[str, Any]],
    laps: list[dict[str, Any]],
    stops: list[dict[str, Any]],
    request: Any,
    event: str,
) -> pd.DataFrame:
    """One row per (driver, lap), with official result columns repeated."""
    timings = {
        (timing["driverId"], int(lap["number"])): timing
        for lap in laps
        for timing in lap["Timings"]
    }
    stops_by_driver: dict[str, dict[int, list[float]]] = {}
    for stop in stops:
        if stop.get("lap"):
            durations = stops_by_driver.setdefault(stop["driverId"], {})
            durations.setdefault(int(stop["lap"]), []).append(_seconds(stop.get("duration")))

    rows: list[dict[str, Any]] = []
    for result in results:
        info = result["Driver"]
        driver_id = info["driverId"]
        driver_stops = stops_by_driver.get(driver_id, {})
        completed = int(result["laps"])
        # Keep every classified driver, DNS / zero-lap entries included.
        for number in range(1, max(completed, 1) + 1):
            timing = timings.get((driver_id, number), {})
            durations = driver_stops.get(number)
            rows.append({
                "Season": request.season,
                "EventName": event,
                "SessionName": "Race",
                "Driver": driver_label(info),
                "Team": result["Constructor"]["name"],
                "LapNumber": number,
                "LapTimeSeconds": _seconds(timing.get("time")),
                "IsPitInLap": number in driver_stops,
                "IsPitOutLap": number - 1 in driver_stops,
                "IsPitLap": number in driver_stops or number - 1 in driver_stops,
                "PitDurationSeconds": sum(durations) if durations else float("nan"),
                "OfficialPosition": int(result["position"]),
                "ResultStatus": result["status"],
                "OfficialLaps": completed,
                "OfficialPitStops": sum(len(v) for v in driver_stops.values()),
                "OfficialRaceTimeSeconds": _official_time(result),
                "PaceMode": "unverified",
                "TrackStatus": None,
                "IsAccurate": False,
                "Position": int(timing["position"]) if timing.get("position") else None,
            })
    return pd.DataFrame(rows)
