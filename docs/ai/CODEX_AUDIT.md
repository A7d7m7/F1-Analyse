# Independent repository audit

## Summary

The repository is a credible analytical prototype, but several calculations and data contracts need correction before its output can be treated as dependable race analysis.

The strongest aspects are the separation of plotting and calculations from Streamlit, explicit explanations of analytical limitations, conservative clean-lap filtering, bounded Streamlit caches, atomic prepared-cache writes, and offline tests. The main weaknesses concern FastF1 classification, the meaning of reported race times, handling of malformed data, and assumptions shared across incompatible session types.

**No P0 issue was established.** Findings below distinguish reproduced bugs from risks identified through code inspection.

**Verification performed**

- Read all application modules and tests, configuration, and relevant documentation.
- Inspected installed FastF1 implementation where provider semantics mattered.
- Attempted `.venv/bin/python -m pytest -q`, disabling bytecode and pytest-cache writes to preserve read-only operation. Pytest could not initialize its default capture because the sandbox has no writable temporary directory.
- Retried with in-memory capture. Collection still failed because Streamlit’s `AppTest` creates a temporary directory.
- Executed the remaining read-only subset: **19 tests passed**. The four temporary-filesystem tests and three Streamlit tests remain unverified in this environment.
- Ran offline Python probes for classification, penalties, missing/invalid timing, cache validation, telemetry zones, and formatting.
- No network access was used. No repository files were modified; the pre-existing untracked `.agents/` directory remained unchanged.

Tests used Python 3.14.8, FastF1 3.9.0, Streamlit 1.66.1, pandas 2.3.3, NumPy 2.5.4, and Plotly 7.1.0. UX findings are based on implementation inspection, not a browser accessibility audit.

## Findings

1. **CX-1 — P1: FastF1 classification drops drivers and counts unfinished laps**

   **Evidence:** [data_loader.py:58](src/f1_analysis/data_loader.py:58), [data_loader.py:94](src/f1_analysis/data_loader.py:94), [metrics.py:64](src/f1_analysis/metrics.py:64).

   Results are left-joined onto lap records. A classified driver without lap rows disappears. Official completed-lap counts are discarded, and the summary instead uses the maximum lap number.

   Installed FastF1 explicitly generates unfinished retirement-lap records with incremented `LapNumber` and `FastF1Generated=True`. Normalization drops that flag.

   **Reproduced:** A fixture containing a two-lap finisher, a driver with one completed lap plus a generated unfinished lap, and a DNS produced only two drivers. The retiree incorrectly had two completed laps.

   **Fix:** Keep classification as a separate table, retain every result entry, and use official completed-lap counts. Preserve `FastF1Generated` and completion status; do not manufacture completed laps to represent DNS entries.

2. **CX-2 — P2: Official ordering is combined with unofficial gaps**

   **Evidence:** [data_loader.py:58](src/f1_analysis/data_loader.py:58), [metrics.py:80](src/f1_analysis/metrics.py:80).

   FastF1 imports official position and status but discards official race duration. The summary then subtracts accumulated lap times while respecting penalty-adjusted official positions.

   **Reproduced:** With official durations of 60 and 64 seconds, but recorded lap times of 60 and 59 seconds, second place was displayed as **−1.000 seconds behind the winner**, instead of +4.000 seconds.

   **Fix:** Preserve official race duration and use it for classified final gaps. Keep elapsed timing comparisons as a separately named quantity. Do not mix post-penalty classification with unadjusted timing totals.

3. **CX-3 — P2: Qualifying and practice use race-specific calculations**

   **Evidence:** [dashboard.py:165](app/dashboard.py:165), [dashboard.py:203](app/dashboard.py:203), [metrics.py:82](src/f1_analysis/metrics.py:82).

   Qualifying and practice are selectable, but both receive `race_summary`, cumulative race-gap charts, and “laps behind” calculations. Drivers’ nth laps in these sessions are independent attempts, not comparable race-progress checkpoints.

   **Reproduced:** A qualifying fixture with the first classified driver completing 20 laps and others completing 58 produced `LapsBehind = -38`.

   **Fix:** Dispatch summaries by session type. Qualifying should preserve Q1/Q2/Q3 results and compare valid timed attempts; practice should emphasize run and stint comparisons. Restrict race-progress calculations to Race and Sprint.

4. **CX-4 — P2: Missing timing is still exported as a complete race time**

   **Evidence:** [metrics.py:53](src/f1_analysis/metrics.py:53), [metrics.py:68](src/f1_analysis/metrics.py:68), [metrics.py:97](src/f1_analysis/metrics.py:97).

   The gap-validity checks correctly reject incomplete timing, but `cumsum()` resumes after missing values. Its last available value becomes `RaceTimeSeconds` and formatted `RaceTime`.

   **Reproduced:** `[60, NaN, 62]` produced `RaceTime = "2:02.000"` despite an unknown lap duration. This misleading total reaches the HTML report and can influence fallback ordering.

   **Fix:** Track timing completeness explicitly. Return unavailable race duration when timing is incomplete, unless an official duration exists. If useful, expose the partial total as `ObservedTimedSeconds` with coverage.

5. **CX-5 — P1: Lap validation allows silent corruption and uncaught failures**

   **Evidence:** [metrics.py:15](src/f1_analysis/metrics.py:15), [metrics.py:84](src/f1_analysis/metrics.py:84), [dashboard.py:184](app/dashboard.py:184).

   Validation checks column presence but not uniqueness, numeric ordering, finite values, or valid lap numbers. Preparation and summary execution occur outside the dashboard’s loading-error handler.

   **Reproduced:**

   - Duplicating lap 1 inflated a three-lap total from 183 to 243 seconds; the completeness test accepted it.
   - A negative duration reduced race time and still permitted a valid gap.
   - String lap numbers were sorted lexically before conversion, causing the summary to take the wrong final cumulative value.
   - Infinite duration and empty-summary inputs raised exceptions.

   **Fix:** Normalize types before sorting; validate positive integral lap numbers and unique `(Driver, LapNumber)` keys; reject nonfinite/invalid durations while preserving explicit missing values. Define empty-data behavior and catch a dedicated validation exception at the UI boundary.

6. **CX-6 — P1: Syntactically valid but unusable cache entries are trusted**

   **Evidence:** [data_loader.py:173](src/f1_analysis/data_loader.py:173), [dashboard.py:184](app/dashboard.py:184).

   Prepared-cache reads validate JSON parsing, not the application schema, requested identity, metadata, or value constraints. A structurally wrong table is treated as a successful hit, preventing a fresh load.

   **Reproduced:** A valid pandas JSON table containing only `unexpected` was accepted by `_read_prepared`; `prepare_laps` then failed with missing required columns.

   **Fix:** Validate a versioned cache envelope and dataset schema before returning a hit. Treat invalid entries as misses, record a sanitized diagnostic, and reload. Include source, session identity, normalization version, and retrieval time in the envelope.

7. **CX-7 — P1: FastF1’s pickle cache requires a stronger filesystem trust boundary**

   **Evidence:** [data_loader.py:206](src/f1_analysis/data_loader.py:206), [config.py:3](src/f1_analysis/config.py:3). Installed FastF1 `req.py:575` calls `pickle.load`.

   The application’s prepared cache uses JSON, but enabling FastF1’s cache also enables deserialization of provider cache files using pickle. The inspected `data/cache` and `data/cache/prepared` directories have mode **0775**, permitting group writes.

   A principal able to replace those upstream cache files crosses a code-execution trust boundary when they are loaded. This is a conditional local/shared-storage risk; no remote exploit or malicious file was established.

   **Fix:** Use a dedicated cache directory owned by the application account, with restrictive permissions such as 0700. Validate ownership and permissions before enabling upstream caching. Never import untrusted FastF1 cache directories or share them through writable multi-user volumes.

8. **CX-8 — P1: Installation is not reproducible against a defined supported environment**

   **Evidence:** [requirements.txt:1](requirements.txt:1), [pyproject.toml:1](pyproject.toml:1), [README.md:73](README.md:73).

   Most direct requirements specify only lower bounds; there is no lockfile. `pyproject.toml` contains only pytest configuration, without project metadata or a declared Python range. The documented Python 3.10 minimum was not exercised; the installed Streamlit release requires Python 3.11+.

   `requests` is imported directly but is available through transitive dependencies rather than being declared directly.

   **Fix:** Declare project metadata, direct runtime dependencies, and a tested Python range. Commit a reproducible dependency lock, separate development dependencies, and test the lowest supported environment alongside the primary deployment environment.

9. **CX-9 — P1: Tests do not establish numerical correctness, and no CI enforces them**

   **Evidence:** [test_reliability.py:39](tests/test_reliability.py:39), [test_dashboard.py:5](tests/test_dashboard.py:5), [pyproject.toml:1](pyproject.toml:1). No CI workflow is tracked.

   The telemetry “known delta” test only checks positivity. UI tests mostly assert that sections do not throw. Existing classification fixtures do not model FastF1-generated unfinished laps, and penalties are not tested against official durations.

   Consequently, several reproduced errors coexist with passing tests.

   **Fix:** Add small numerical regression fixtures for CX-1 through CX-6 and CX-11. Assert exact results and invariants: zone gains conserve total delta, official classification survives missing laps, and incomplete timing cannot produce complete duration. Add CI for the full offline suite and supported Python environments, including connected FastF1 behavior through realistic mocks.

10. **CX-10 — P2: Partial telemetry failures are silently cached as success**

    **Evidence:** [data_loader.py:141](src/f1_analysis/data_loader.py:141), [dashboard.py:76](app/dashboard.py:76), [dashboard.py:311](app/dashboard.py:311).

    Extraction catches every exception and silently skips the driver. If any driver succeeds, the nonempty result is cached for an hour under the complete requested-driver tuple. The UI displays only available drivers without identifying which failed.

    A transient failure can therefore remove a driver for an hour, even after reopening the section.

    **Fix:** Return per-driver results and structured failure reasons. Cache successful extractions individually, display missing drivers explicitly, and provide targeted retry. Log unexpected exceptions with session and driver context, excluding credentials.

11. **CX-11 — P2: Telemetry gain zones omit boundary intervals**

    **Evidence:** [comparison.py:22](src/f1_analysis/comparison.py:22).

    `gain_zones` partitions sample indices into disjoint groups, then subtracts each group’s endpoints. Changes between the final sample of one group and the first sample of the next are omitted.

    **Reproduced:** A linear delta increasing from 0 to 2 seconds produced displayed zone changes summing to **1.960 seconds**. The discrepancy originates before rounding.

    **Fix:** Define shared distance boundaries and interpolate delta at each boundary, or aggregate consecutive delta increments. Test that unrounded zone changes sum to the complete endpoint difference.

12. **CX-12 — P2: Calendar selection cannot discover new seasons, and fallback matching is ambiguous**

    **Evidence:** [schedule.py:234](src/f1_analysis/schedule.py:234), [schedule.py:238](src/f1_analysis/schedule.py:238), [jolpica.py:48](src/f1_analysis/jolpica.py:48).

    Available seasons come exclusively from bundled calendar keys. Every selectable season therefore returns the bundled calendar before the live-calendar branch can run. New seasons and calendar changes require a code release.

    When event names differ, Jolpica chooses the first race matching locality. Locality is not unique: the repository itself contains multiple races at Spielberg, Silverstone, and Sakhir in the same season.

    **Fix:** Use stable provider event identities and validated cross-source mappings. Prefer a cached provider calendar with an explicitly dated offline fallback. Reject ambiguous mappings instead of selecting the first locality match.

    No timezone conversion bug was established: this schedule model stores no session dates or times to validate.

13. **CX-13 — P2: Adding a telemetry driver reloads the full session**

    **Evidence:** [data_loader.py:228](src/f1_analysis/data_loader.py:228), [dashboard.py:76](app/dashboard.py:76), [test_loading.py:42](tests/test_loading.py:42).

    Any missing driver triggers `_load_session(..., telemetry=True)`, loading the session’s telemetry again. Disk caching may avoid downloads but does not eliminate session reconstruction and full-data loading. The existing test explicitly expects a second full load when one driver is added.

    The outer Streamlit cache also stores overlapping driver combinations, duplicating telemetry in memory.

    **Fix:** Cache extraction per session and driver. Use bounded, synchronized reuse of a loaded session or a compact extraction store, with explicit memory eviction. Measure cold load, adding one driver, and repeated selection changes separately.

14. **CX-14 — P3: KPI cards declare a winner when every value is missing**

    **Evidence:** [dashboard.py:213](app/dashboard.py:213).

    Best-lap and median-pace cards sort and select the first row without checking whether any valid measurement exists.

    **Reproduced:** Setting all track statuses to unknown caused the best-clean-lap card’s underlying selection to choose `VER` with `BestLap = "-"`.

    **Fix:** Filter to nonmissing measurements before selecting a driver. If none remain, show “Indisponible” with the relevant reason and eligible-lap count.

15. **CX-15 — P3: Teammates are visually indistinguishable in comparison charts**

    **Evidence:** [plots.py:18](src/f1_analysis/plots.py:18), [plots.py:33](src/f1_analysis/plots.py:33), [plots.py:164](src/f1_analysis/plots.py:164).

    Both teammates receive the same team color, and lines have no driver-specific dash pattern. This directly impairs a common task: comparing teammates. Unknown drivers can also share the same fallback color. Pit markers use a very dark color against the dark plotting theme.

    **Fix:** Retain team color but assign stable driver-specific line dashes and marker symbols. Use contrasting pit markers and provide a textual comparison summary. This also reduces reliance on color perception.

16. **CX-16 — P3: Lap-time formatting can produce an impossible clock value**

    **Evidence:** [metrics.py:7](src/f1_analysis/metrics.py:7).

    Minutes are calculated before seconds are rounded, so rounding can cross the minute boundary without carrying.

    **Reproduced:** `format_lap_time(59.9999)` returns **`0:60.000`** rather than `1:00.000`. This can affect calculated averages even when input timing has millisecond precision.

    **Fix:** Round the complete duration to integer milliseconds first, then divide into minutes, seconds, and milliseconds. Handle nonfinite values explicitly.

17. **CX-17 — P3: Implicit dataframe contracts undermine the otherwise sensible module layout**

    **Evidence:** [data_loader.py:36](src/f1_analysis/data_loader.py:36), [jolpica.py:38](src/f1_analysis/jolpica.py:38), [metrics.py:73](src/f1_analysis/metrics.py:73), [report.py:11](src/f1_analysis/report.py:11).

    The loader imports the Jolpica adapter, which imports private cache helpers from the loader. Source capabilities are inferred from display strings in multiple modules. Optional columns create undocumented dependencies: the presence of `OfficialLaps` causes unconditional access to `OfficialPitStops`.

    Public comparison/report functions and cache helpers also lack explicit types. Repeated preparation in summaries and plots adds copies, sorting, and formatting despite the dashboard already preparing the data.

    **Fix:** Extract shared cache infrastructure and introduce a small typed `SessionDataset` containing laps, results, metadata, and capabilities. Normalize once at the boundary. Keep rendering functions consuming validated data, and use source identifiers independent of UI labels.

## Disagreements-worthy design choices

- **Classification should not be encoded as repeated lap columns.** The current representation forces DNS drivers into synthetic lap rows in Jolpica and loses them in FastF1. Separate classification, lap timing, pit events, and telemetry tables would simplify both correctness and testing.

- **The simulation is an educational arithmetic model, not yet a strategy model.** In [comparison.py:43](src/f1_analysis/comparison.py:43), both alternatives share the same baseline, degradation slope, and stop count. Baseline pace and total pit loss cancel from the final difference. The UI acknowledges this, but the adjustable pit-loss control contributes little to the displayed final comparison. Either emphasize the demonstration of stint-length effects or introduce compound-specific pace and uncertainty.

- **“Local-only authentication” is a deployment assumption, not an enforced boundary.** [dashboard.py:89](app/dashboard.py:89) shares one login resource across sessions, while the UI exposes connect, cancel, and disconnect controls. That is reasonable for one trusted local user and is documented. For broader hosting, explicitly disable these controls or isolate credentials and authorization. Merely deploying the existing app publicly would not create separate user accounts.

- **The telemetry comparison promises more spatial precision than it verifies.** [data_loader.py:121](src/f1_analysis/data_loader.py:121) independently integrates distance for each fastest lap; [comparison.py:9](src/f1_analysis/comparison.py:9) sorts samples and drops duplicate distances without checking elapsed-time monotonicity or internal gaps. Zeroing at the common start is documented and defensible for relative evolution, but it does not validate circuit alignment. Show selected lap numbers, coverage, alignment residuals, and uncertainty before attributing gains to track locations.

- **The demo is reproducible but not internally coherent enough to serve as a numerical oracle.** Generated fastest clean laps are approximately 73.6–74.4 seconds, while generated telemetry durations are approximately 80.2–81.1 seconds and all identify lap 36. Tyre age resets on the pit-in lap in the generator but on the following lap in the simulator. Keep illustrative data, but derive related signals from one consistent synthetic race model.

- **More frameworks would not solve the main architecture problems.** The `src/`, `app/`, and `tests/` layout is appropriate for this project. The useful next abstraction is a validated domain dataset—not a general plugin system. Likewise, splitting the dashboard into many pages should follow distinct analytical workflows, not line-count targets.

## Innovation ideas

1. **P4 — Comparable-lap pace estimator**

   Compare laps matched by compound, tyre age, race phase, and track status; report uncertainty and sample coverage. Evaluate held-out lap-time error against the existing median-pace baseline across several races.

2. **P4 — Undercut and overcut scenario intervals**

   Model compound-specific degradation and distributions of pit loss, with explicit traffic assumptions. Backtest short post-stop windows against observed timing; publish prediction error and interval coverage rather than claiming causal strategy superiority.

3. **P4 — Data-quality timeline**

   Display missing timing, generated laps, deleted laps, neutralizations, and telemetry gaps alongside every analysis. Evaluate detection against curated fixtures and require each exported metric to carry its eligible-data count.

4. **P4 — Race-progress comparison using session timestamps**

   Preserve lap-end timestamps to distinguish same-lap elapsed differences, on-track intervals, and lap deficits. Validate sampled checkpoints against known timing records, including lapped drivers, interruptions, and retirements.

5. **P4 — Sector-constrained telemetry alignment**

   Anchor comparisons at timing-sector boundaries and disclose distance drift. Require local gains to conserve the total compared interval; evaluate residuals against sector-time differences before adding automatic corner attribution.