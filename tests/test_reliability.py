import numpy as np
import pandas as pd
import pytest
from f1_analysis.metrics import prepare_laps, race_summary, cumulative_gap
from f1_analysis.sample_data import build_demo_laps, build_demo_telemetry
from f1_analysis.comparison import telemetry_delta, simulate_strategy
from f1_analysis.report import build_report


def test_retirement_and_lapped_driver_never_lead_on_shorter_time():
    laps = build_demo_laps()
    laps = laps[~((laps.Driver.eq('HAM') & laps.LapNumber.gt(10)) | (laps.Driver.eq('NOR') & laps.LapNumber.gt(57)))]
    result = race_summary(laps).set_index('Driver')
    assert result.index[0] in ['VER', 'LEC']
    assert np.isnan(result.loc['HAM', 'GapToLeaderSeconds'])
    assert result.loc['NOR', 'LapsBehind'] == 1


def test_filters_and_pit_count():
    laps = build_demo_laps()
    frame = prepare_laps(laps)
    assert not frame.loc[frame.TrackStatus.eq('4'), 'IsCleanLap'].any()
    assert not frame.loc[frame.IsPitOutLap, 'IsCleanLap'].any()
    assert race_summary(laps).PitStops.sum() == 8
    laps['TrackStatus'] = None
    assert not prepare_laps(laps).IsCleanLap.any()


def test_official_position_and_missing_timing():
    laps = build_demo_laps()
    laps['OfficialPosition'] = laps.Driver.map({'HAM': 1, 'VER': 2, 'LEC': 3, 'NOR': 4})
    assert race_summary(laps).iloc[0].Driver == 'HAM'
    laps.loc[laps.Driver.eq('VER') & laps.LapNumber.eq(5), 'LapTimeSeconds'] = np.nan
    gaps = cumulative_gap(laps, 'LEC')
    assert gaps.loc[gaps.Driver.eq('VER'), 'LapNumber'].max() == 4
    assert race_summary(laps).set_index('Driver').loc['VER', 'Laps'] == 58


def test_telemetry_identity_and_known_delta():
    telemetry = build_demo_telemetry()
    assert telemetry_delta(telemetry, 'VER', 'VER').DeltaSeconds.abs().max() == 0
    telemetry.loc[telemetry.Driver.eq('HAM'), 'ElapsedSeconds'] *= 2
    delta = telemetry_delta(telemetry, 'HAM', 'VER')
    assert delta.iloc[-1].DeltaSeconds > 0


def test_simulation_identity_and_invalid_stop():
    laps = build_demo_laps()
    assert simulate_strategy(laps, 'VER', 21, 0, 21.5, .04)['Écart alternatif (s)'].abs().max() == 0
    with pytest.raises(ValueError):
        simulate_strategy(laps, 'VER', 21, 30, 21.5, .04)


def test_report_is_self_contained_and_escapes_metadata():
    report = build_report(build_demo_laps(), {'season': 2024, 'event': '<script>oops</script>', 'session': 'Race', 'source': 'Demo'}, ['VER', 'HAM'], 'VER')
    assert '<script>oops</script>' not in report
    assert '&lt;script&gt;' in report
    import re
    assert not re.search(r'<script[^>]+src=[\"\']https?://', report)
    assert 'plotly.js' in report


def test_flags_from_object_columns_keep_boolean_semantics():
    import warnings
    laps = pd.DataFrame({
        'Driver': ['A'] * 3, 'LapNumber': [1, 2, 3], 'LapTimeSeconds': [80.0, 81.0, 82.0],
        'IsAccurate': pd.Series([True, None, True], dtype=object),
        'Deleted': pd.Series([None, False, True], dtype=object),
        'TrackStatus': ['1', '1', '1'],
    })
    with warnings.catch_warnings():
        warnings.simplefilter('error')  # no pandas downcasting FutureWarning
        frame = prepare_laps(laps)
    assert frame.IsCleanLap.tolist() == [True, False, False]
    assert frame.IsCleanLap.dtype == bool


def test_report_with_non_starter_reference_explains_missing_gap():
    import sys, pathlib
    sys.path.insert(0, str(pathlib.Path(__file__).parent))
    from test_jolpica import sample
    html = build_report(sample(), {'season': 2024, 'event': 'Test', 'session': 'Race', 'source': 'Jolpica'}, ['AAA', 'BBB'], 'BBB')
    assert 'aucun temps au tour pour BBB' in html


def test_qualifying_respects_official_classification():
    from f1_analysis.metrics import session_summary
    laps = pd.DataFrame({
        'Driver': ['POL', 'POL', 'P16', 'P16'], 'Team': 'T', 'LapNumber': [1, 2, 1, 2],
        'LapTimeSeconds': [80.0, 79.0, 79.5, 81.0], 'IsAccurate': True,
        'TrackStatus': ['1', '4', '1', '1'],  # pole lap set under a flag: not "clean"
        'OfficialPosition': [1, 1, 16, 16],
    })
    assert session_summary(laps).Driver.tolist() == ['POL', 'P16']


def test_missing_official_times_fall_back_to_complete_observed_timing():
    laps = pd.DataFrame({
        'Driver': ['A', 'A', 'B', 'B'], 'Team': 'T', 'LapNumber': [1, 2, 1, 2],
        'LapTimeSeconds': [60.0, 60.0, 60.5, 60.5], 'OfficialPosition': [1, 1, 2, 2],
        'OfficialRaceTimeSeconds': np.nan,
    })
    assert race_summary(laps).Gap.tolist() == ['+0.000 s', '+1.000 s']


def test_report_summary_uses_readable_french_columns():
    html = build_report(build_demo_laps(), {'season': 2024, 'event': 'Demo', 'session': 'Race', 'source': 'Demo'}, ['VER'], 'VER')
    assert '<th>Rythme médian</th>' in html
    assert 'MedianPaceSeconds' not in html and 'AveragePaceSeconds' not in html
