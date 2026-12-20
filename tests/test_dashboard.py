from pathlib import Path
from streamlit.testing.v1 import AppTest


def test_dashboard_sections_and_export():
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / 'app/dashboard.py', default_timeout=30)
    app.session_state['data_source'] = 'Demo locale'
    app.run()
    assert not app.exception
    for section in ['Rythme', 'Stratégie', 'Télémétrie', 'Simulation', 'Données et rapport']:
        app.radio(key='analysis_section').set_value(section).run()
        assert not app.exception, section
    app.button(key='report').click().run()
    assert not app.exception


def _app(monkeypatch, frame=None, telemetry_loader=None):
    import pandas as pd
    import streamlit as st
    import f1_analysis.data_loader as loader
    st.cache_data.clear()
    if frame is not None:
        meta = dict(source='Demo locale', season=2024, event='Test', session='Race')
        monkeypatch.setattr(loader, 'load_dataset', lambda *args: (frame, pd.DataFrame(), meta))
    if telemetry_loader is not None:
        monkeypatch.setattr(loader, 'load_telemetry', telemetry_loader)
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / 'app/dashboard.py', default_timeout=30)
    app.session_state['data_source'] = 'Demo locale'
    return app.run()


def test_kpis_say_unavailable_without_valid_measurement(monkeypatch):
    from f1_analysis.sample_data import build_demo_laps
    laps = build_demo_laps()
    laps['TrackStatus'] = None  # no lap can be certified clean
    app = _app(monkeypatch, frame=laps)
    assert not app.exception
    values = [metric.value for metric in app.metric]
    assert values[1] == 'Indisponible' and values[2] == 'Indisponible'


def test_partial_telemetry_failure_names_missing_driver(monkeypatch):
    from f1_analysis.sample_data import build_demo_telemetry
    calls = []

    def flaky(source, request, drivers):
        calls.append(drivers)
        frame = build_demo_telemetry()
        return frame[frame.Driver.isin(drivers) & frame.Driver.ne('LEC')]  # LEC fails

    app = _app(monkeypatch, telemetry_loader=flaky)
    app.radio(key='analysis_section').set_value('Télémétrie').run()
    assert not app.exception
    assert any('LEC' in warning.value for warning in app.warning)
    assert calls == [('HAM', 'LEC')]  # one batched load, not one per driver
    app.run()
    assert len(calls) == 2  # a partial result is not cached: the next run retries


def test_non_starter_as_reference_does_not_crash(monkeypatch):
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    from test_jolpica import sample  # AAA finished, BBB did not start
    app = _app(monkeypatch, frame=sample())
    app.sidebar.multiselect[0].set_value(['AAA', 'BBB']).run()
    app.sidebar.selectbox[-1].set_value('BBB').run()
    assert not app.exception
    assert any('aucun temps au tour pour BBB' in info.value for info in app.info)


def test_qualifying_has_no_race_progress_views(monkeypatch):
    import streamlit as st
    st.cache_data.clear()
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / 'app/dashboard.py', default_timeout=30)
    app.session_state['data_source'] = 'Demo locale'
    app.run()
    app.selectbox(key='session_Demo locale').set_value('Qualifying').run()
    assert not app.exception
    titles = ' '.join(md.value for md in app.markdown)
    assert 'Écart cumulé' not in titles and 'Positions tour par tour' not in titles
    assert app.metric[0].label == 'Plus rapide de la sélection'


def test_openf1_source_renders_every_section(monkeypatch):
    import sys
    import pandas as pd
    import streamlit as st
    import f1_analysis.data_loader as loader
    from f1_analysis.sample_data import build_demo_telemetry
    sys.path.insert(0, str(Path(__file__).parent))
    from test_openf1 import frame
    st.cache_data.clear()
    meta = dict(source='OpenF1', season=2024, event='Canadian Grand Prix', session='Race')
    monkeypatch.setattr(loader, 'load_dataset', lambda *args: (frame(), pd.DataFrame(), meta))
    monkeypatch.setattr(loader, 'load_telemetry', lambda source, request, drivers: build_demo_telemetry().query('Driver in @drivers').assign(Driver=lambda f: f.Driver.map({'VER': 'NOR', 'LEC': 'SAR'}).fillna(f.Driver)))
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / 'app/dashboard.py', default_timeout=30)
    app.session_state['data_source'] = 'OpenF1'
    app.run()
    assert not app.exception
    assert any('Rythme propre OpenF1' in caption.value for caption in app.caption)
    for section in ['Rythme', 'Stratégie', 'Télémétrie', 'Simulation', 'Données et rapport']:
        app.radio(key='analysis_section').set_value(section).run()
        assert not app.exception, section
