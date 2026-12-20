# Codex task A — metrics correctness (branch feat/metrics-correctness)

Context: read docs/ai/CODEX_AUDIT.md (your own audit) and docs/ai/BACKLOG.md. You own ONLY these files:
src/f1_analysis/metrics.py, src/f1_analysis/comparison.py, src/f1_analysis/stats.py (new),
tests/test_metrics.py, tests/test_comparison.py (new), tests/test_stats.py (new).
Do NOT edit any other file (Claude is editing dashboard.py, data_loader.py, plots.py in parallel).
Python: /home/adm777/Documents/git/F1-Analyse/.venv/bin/python  — run tests with: /home/adm777/Documents/git/F1-Analyse/.venv/bin/python -m pytest -q -p no:cacheprovider
No network. Keep the existing public API backward compatible (dashboard and report call these functions).
Use clear names, type hints, short docstrings; no new dependencies (numpy/pandas only).

## A1 (CX-16) format_lap_time
Round the whole duration to integer milliseconds first, then split. 59.9999 -> "1:00.000". Non-finite or None -> "-".

## A2 (CX-5) validation in prepare_laps
- Define `class LapDataError(ValueError)` in metrics.py; raise it for missing required columns (Driver, LapNumber, LapTimeSeconds).
- Coerce LapNumber and LapTimeSeconds with pd.to_numeric(errors="coerce") BEFORE sorting.
- Drop rows whose LapNumber is NaN, < 1 or non-integral; drop rows with missing Driver.
- LapTimeSeconds that are non-finite or <= 0 become NaN (explicit missing; never negative contributions).
- Duplicate (Driver, LapNumber): keep the first occurrence only (log a warning via logging.getLogger(__name__)).
- "Team" is optional everywhere (race_summary must work without it: Team = None).
- Empty input after cleaning returns an empty, correctly-columned frame; race_summary on it returns an empty frame (no exception).
- Keep _flag() and the IsCleanLap / IsPaceLap semantics exactly.
- If a column FastF1Generated is present and True for a row, that lap is NOT a completed lap: exclude it from Laps count, from timing completeness and from CumulativeRaceTime (treat as not existing for counting), but keep the row.

## A3 (CX-4) incomplete timing
RaceTimeSeconds / RaceTime must be NaN / "-" for a driver whose timing is incomplete (any missing LapTimeSeconds among counted laps or a gap in lap numbers starting at 1), unless OfficialRaceTimeSeconds exists for that driver (then RaceTimeSeconds = official). Fallback ordering (no OfficialPosition) must still put more laps first, then RaceTimeSeconds with NaN last.
Also: only override PitStops with OfficialPitStops if that column exists (CX-17 bug: currently assumed when OfficialLaps exists).

## A4 (CX-3) non-race sessions
Add `session_summary(laps)` for Qualifying/Practice: same output columns as race_summary
(Driver, Team, Laps, BestLapSeconds, BestLap, MedianPaceSeconds, MedianPace, AveragePaceSeconds, CleanLaps, PitStops,
OfficialPosition, ResultStatus, LapsBehind, GapToLeaderSeconds, Gap, RaceTimeSeconds, RaceTime) where:
ordering = BestLapSeconds ascending (clean laps; if a driver has no clean lap use NaN -> last), LapsBehind = 0,
GapToLeaderSeconds = BestLapSeconds - fastest BestLapSeconds, Gap formatted "+0.123 s" or "Indisponible", RaceTime "-".
Add `summarise(laps, session_label: str)` -> race_summary for "Race"/"Sprint", session_summary otherwise.

## A5 (CX-11) gain_zones
Use shared distance boundaries (np.linspace over the delta's distance range, count+1 edges) and np.interp the delta at
each edge; zone change = delta(edge_i+1) - delta(edge_i). Unrounded changes must sum exactly (np.isclose) to
delta_end - delta_start. Keep the French column names ("Début (m)", "Fin (m)", "Variation écart (s)").

## A6 (new) stats.py — is a pace difference real?
`pace_difference(laps, driver, reference, n_boot=2000, seed=0) -> dict` using pace laps (IsPaceLap from prepare_laps):
returns {"driver", "reference", "median_driver", "median_reference", "difference" (driver - reference, s),
"ci_low", "ci_high" (95% percentile bootstrap of the difference of medians, resampling each driver's laps
independently, numpy Generator(seed)), "n_driver", "n_reference", "conclusive": bool (CI excludes 0)}.
Raise ValueError (French message) if either driver has fewer than 5 pace laps. Deterministic for a given seed.
Vectorise the bootstrap (no Python loop over n_boot). Document in the docstring that laps are not independent
(fuel, tyres, traffic): the interval describes sampling variability of these laps, not a causal claim.

## Tests (required, exact assertions)
Regression tests reproducing each audit finding (CX-4, CX-5 duplicates/strings/negative/inf/empty, CX-16, CX-11 sum
conservation, FastF1Generated retirement lap, session_summary ordering and no negative LapsBehind, stats: identical
drivers -> difference 0 and not conclusive; clearly separated synthetic drivers (e.g. 80.0 vs 81.0 +- small noise)
-> conclusive with CI around -1/+1; <5 laps -> ValueError; determinism with seed).
All existing tests must keep passing without weakening any assertion.

At the end print a summary: what changed per item, test count, anything you could not do.
