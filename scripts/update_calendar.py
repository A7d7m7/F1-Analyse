"""Regenerate the offline calendar snapshot from Jolpica.

Usage: python scripts/update_calendar.py [first_season] [last_season]
Respects the Jolpica rate limit (a pause between seasons, retries on HTTP 429).
"""
from __future__ import annotations

from datetime import date
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from f1_analysis.jolpica import JolpicaError, _event_option, _pages, _session  # noqa: E402
from f1_analysis.schedule import FALLBACK_PATH, FIRST_JOLPICA_SEASON  # noqa: E402


def main(first: int, last: int) -> None:
    calendars: dict[str, list[dict]] = {}
    with _session() as client:
        for season in range(first, last + 1):
            for attempt in range(5):
                try:
                    races = _pages(client, str(season), None)
                    break
                except JolpicaError as exc:
                    wait = 15 * (attempt + 1)
                    print(f"{season}: {exc} — nouvel essai dans {wait} s", file=sys.stderr)
                    time.sleep(wait)
            else:
                raise SystemExit(f"Échec pour la saison {season}")
            if races:
                calendars[str(season)] = [_event_option(race) for race in races]
            print(f"{season}: {len(races)} courses")
            time.sleep(1.5)
    lines = ",\n".join(
        f' "{season}": [\n' + ",\n".join("  " + json.dumps(event, ensure_ascii=False) for event in events) + "\n ]"
        for season, events in calendars.items()
    )
    FALLBACK_PATH.write_text("{\n" + lines + "\n}\n", encoding="utf-8")
    print(f"Écrit : {FALLBACK_PATH}")


if __name__ == "__main__":
    args = [int(value) for value in sys.argv[1:3]]
    first_season = args[0] if args else FIRST_JOLPICA_SEASON
    last_season = args[1] if len(args) > 1 else date.today().year
    main(first_season, last_season)
