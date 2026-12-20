"""Season calendars.

The source of truth is the Jolpica calendar (rounds change: cancellations,
renamed events). A snapshot bundled with the package keeps the app usable
offline; regenerate it with ``python scripts/update_calendar.py``.
"""
from __future__ import annotations

from datetime import date
from functools import lru_cache
import json
import logging
from pathlib import Path
from typing import NamedTuple, TypedDict

logger = logging.getLogger(__name__)

FALLBACK_PATH = Path(__file__).with_name("data") / "calendar_fallback.json"
FIRST_JOLPICA_SEASON = 1996  # first season with lap times
FIRST_FASTF1_SEASON = 2018  # first season with FastF1 timing data
FIRST_OPENF1_SEASON = 2023  # first season covered by OpenF1


class EventOption(TypedDict):
    round: int
    name: str
    location: str
    country: str
    date: str


class Calendar(NamedTuple):
    events: list[EventOption]
    online: bool


@lru_cache(maxsize=1)
def _fallback_calendars() -> dict[int, list[EventOption]]:
    raw = json.loads(FALLBACK_PATH.read_text(encoding="utf-8"))
    return {int(season): events for season, events in raw.items()}


def available_seasons(source: str = "Jolpica", today: date | None = None) -> list[int]:
    """Selectable seasons for a source, most recent first."""
    last = (today or date.today()).year
    if source == "FastF1":
        first = FIRST_FASTF1_SEASON
    elif source == "OpenF1":
        first = FIRST_OPENF1_SEASON
    elif source == "Jolpica":
        first = FIRST_JOLPICA_SEASON
    else:  # The demo does not depend on the calendar: offer the bundled seasons.
        return sorted(_fallback_calendars(), reverse=True)
    return list(range(last, first - 1, -1))


def event_options_for_season(season: int) -> list[EventOption]:
    """Bundled (offline) calendar of a season; empty if unknown."""
    return [dict(event) for event in _fallback_calendars().get(season, [])]  # type: ignore[misc]


def load_calendar(season: int) -> Calendar:
    """Live Jolpica calendar, falling back to the bundled snapshot when offline."""
    from f1_analysis.jolpica import JolpicaError, fetch_schedule

    try:
        events = fetch_schedule(season)
        if events:
            return Calendar(events, online=True)
    except JolpicaError as exc:
        logger.warning("Calendrier %s indisponible en ligne : %s", season, exc)
    return Calendar(event_options_for_season(season), online=False)


def format_event_option(event: EventOption) -> str:
    return f"R{event['round']:02d} - {event['name']} ({event['location']})"
