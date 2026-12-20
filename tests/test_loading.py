from types import SimpleNamespace
import time
import pandas as pd
from f1_analysis import cache
from f1_analysis import data_loader as loader


def setup_cache(monkeypatch, tmp_path):
    # The autouse fixture in conftest.py already isolates config.CACHE_DIR.
    return loader.SessionRequest(2024, 'Monaco Grand Prix', 'Race', round=8)


def test_initial_load_excludes_telemetry_and_reuses_disk(monkeypatch, tmp_path):
    request = setup_cache(monkeypatch, tmp_path)
    calls = []
    laps = pd.DataFrame({'Driver': ['VER'], 'LapNumber': [1], 'Team': ['Red Bull Racing'], 'LapTime': pd.to_timedelta([75], unit='s')})
    def session(request, telemetry):
        calls.append(telemetry)
        return SimpleNamespace(laps=laps, results=pd.DataFrame(), event={})
    monkeypatch.setattr(loader, '_load_session', session)
    first, telemetry, metadata = loader.load_fastf1_dataset(request)
    second, _, _ = loader.load_fastf1_dataset(request)
    assert calls == [False]
    assert telemetry.empty
    pd.testing.assert_frame_equal(first, second)
    assert metadata['source'] == 'FastF1'


def test_telemetry_cache_reused_per_driver(monkeypatch, tmp_path):
    request = setup_cache(monkeypatch, tmp_path)
    loads, extractions = [], []
    def session(request, telemetry):
        loads.append(telemetry)
        return SimpleNamespace(laps=pd.DataFrame({'Driver': ['VER', 'HAM', 'NOR']}), results=pd.DataFrame())
    def extract(session, laps):
        extractions.append(list(laps.Driver))
        return pd.DataFrame({'Driver': laps.Driver.tolist(), 'Distance': [0] * len(laps)})
    monkeypatch.setattr(loader, '_load_session', session)
    monkeypatch.setattr(loader, '_load_fastest_lap_telemetry', extract)
    assert set(loader.load_telemetry('FastF1', request, ('VER', 'HAM')).Driver) == {'VER', 'HAM'}
    assert set(loader.load_telemetry('FastF1', request, ('VER', 'NOR')).Driver) == {'VER', 'NOR'}
    loader.load_telemetry('FastF1', request, ('HAM', 'VER'))
    assert loads == [True, True]
    assert extractions == [['VER', 'HAM'], ['NOR']]


def test_expired_corrupt_and_empty_cache(monkeypatch, tmp_path):
    request = setup_cache(monkeypatch, tmp_path)
    assert loader.load_telemetry('FastF1', request, ()).empty
    key = loader._cache_key(request, 'laps')
    path = cache.cache_path(*key)
    path.parent.mkdir(parents=True)
    path.write_text('invalid json')
    assert cache.read_frame(key, 60) is None
    cache.write_frame(key, pd.DataFrame({'Driver': ['VER']}), {})
    assert cache.read_frame(key, 60) is not None
    monkeypatch.setattr(cache.time, 'time', lambda: path.stat().st_mtime + 61)
    assert cache.read_frame(key, 60) is None


def test_session_flags_disable_weather_and_enable_messages(monkeypatch, tmp_path):
    import sys
    request = setup_cache(monkeypatch, tmp_path)
    flags = []
    fake = SimpleNamespace(Cache=SimpleNamespace(enable_cache=lambda path: None), get_session=lambda *args: SimpleNamespace(load=lambda **kwargs: flags.append(kwargs)))
    monkeypatch.setitem(sys.modules, 'fastf1', fake)
    calls = []
    fake.get_session = lambda *args: calls.append(args) or SimpleNamespace(load=lambda **kwargs: flags.append(kwargs))
    loader._load_session(request, telemetry=False)
    assert flags == [dict(laps=True, telemetry=False, weather=False, messages=True)]
    assert calls == [(2024, 8, 'R')]  # FastF1 is addressed by round, not by a name that may differ
