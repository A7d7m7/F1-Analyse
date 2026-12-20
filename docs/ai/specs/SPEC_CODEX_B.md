# Codex task B — chart UX (branch feat/plots-ux)

Context: read docs/ai/CODEX_AUDIT.md (finding CX-15) and docs/ai/BACKLOG.md (B9, B15). You own ONLY:
src/f1_analysis/plots.py and tests/test_plots.py (new). Do NOT edit any other file.
Python: /home/adm777/Documents/git/F1-Analyse/.venv/bin/python  — run tests with: /home/adm777/Documents/git/F1-Analyse/.venv/bin/python -m pytest -q -p no:cacheprovider
No network. Keep every existing public function name and signature (dashboard.py and report.py call them).
Plotly only (already a dependency). UI language: French, with accents.

## B1 Teammates distinguishable (CX-15)
driver_colors() keeps team colours. Add a stable per-driver style: within the selected drivers, the 1st driver of a
team gets solid line + circle markers, the 2nd "dash" + "diamond", further ones "dot" + "square". Apply it in
plot_lap_times, plot_rolling_pace, plot_cumulative_gap, plot_telemetry (line_dash / marker symbol per trace).
Unknown drivers without team colour must get distinct colours from a qualitative palette (not all "#aabbcc").

## B2 Pit markers
plot_lap_times: separate traces "Entrée aux stands" (pit-in laps) and "Sortie des stands" (pit-out laps), with
contrasting colours readable on plotly_dark (e.g. white-ish and amber), hover text in French with driver and lap.

## B3 French labels
All axis titles / legends / hovers in French ("Tour", "Temps au tour (s)", "Écart vs XXX (s)", "Pneu", "Secteur",
"Distance (m)", ...). Compound names may stay as data values.

## B4 New chart plot_positions(laps, drivers) -> go.Figure
Position per lap from column "Position" (provided by Jolpica; may be missing or NaN). y axis reversed (P1 on top,
integer ticks), x "Tour", one line per driver with the same colours/dashes as B1, pit-in laps marked. If the
column is absent or all NaN for the selected drivers, raise ValueError("Positions tour par tour indisponibles pour
cette source.").

## B5 Accessibility basics
Every figure has a meaningful layout title or axis titles (no empty labels); hovertemplates show formatted values.

## Tests (tests/test_plots.py)
Use build_demo_laps()/build_demo_telemetry() and small fixtures. Assert: two teammates get same colour but different
dash; pit-in and pit-out traces exist with expected x values; axis titles are French; plot_positions y axis is
reversed and raises the ValueError when Position is missing; unknown drivers get distinct colours.
All existing tests must keep passing.

At the end print a summary: what changed, test count, anything not done.
