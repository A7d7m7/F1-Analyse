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

    def flaky(source, request, drivers):
        if drivers == ('LEC',):
            raise RuntimeError('timeout')
        frame = build_demo_telemetry()
        return frame[frame.Driver.isin(drivers)]

    app = _app(monkeypatch, telemetry_loader=flaky)
    app.radio(key='analysis_section').set_value('Télémétrie').run()
    assert not app.exception
    assert any('LEC' in warning.value for warning in app.warning)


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
