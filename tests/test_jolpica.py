from types import SimpleNamespace
import pandas as pd
import pytest
from f1_analysis.jolpica import normalise, _pages
from f1_analysis.data_loader import SessionRequest
from f1_analysis.metrics import race_summary, prepare_laps
from f1_analysis.report import build_report


def sample():
    results=[dict(Driver={'driverId':'a','code':'AAA'}, Constructor={'name':'Ferrari'}, position='1', laps='3',status='Finished', Time={'millis':'180000'}),dict(Driver={'driverId':'b','code':'BBB'},Constructor={'name':'McLaren'},position='2',laps='0',status='Did not start')]
    laps=[{'number':str(i),'Timings':[{'driverId':'a','time':'1:00.000','position':'1'}]} for i in range(1,4)]
    return normalise(results,laps,[{'driverId':'a','lap':'2','duration':'22.3'}],SessionRequest(2024,'Test','Race'),'Test')


def test_unverified_pace_preserves_dns_and_official_counts():
    frame=sample()
    prepared=prepare_laps(frame)
    assert not prepared.IsCleanLap.any()
    assert prepared.IsPaceLap.sum()==1
    summary=race_summary(frame).set_index('Driver')
    assert summary.loc['BBB','Laps']==0
    assert summary.loc['AAA','PitStops']==1
    assert summary.loc['AAA','MedianPace']=='1:00.000'
    assert pd.isna(summary.loc['BBB','GapToLeaderSeconds'])


def test_pagination_counts_timings_not_laps(monkeypatch):
    monkeypatch.setattr('f1_analysis.jolpica.time.sleep',lambda _:None)
    offsets=[]
    class Client:
        def get(self,url,params,timeout):
            offsets.append(params['offset'])
            rows=[{'number':'1','Timings':[{'driverId':'a'},{'driverId':'b'}]}] if params['offset']==0 else [{'number':'2','Timings':[{'driverId':'a'}]}]
            return SimpleNamespace(status_code=200,raise_for_status=lambda:None,json=lambda:{'MRData':{'total':'3','RaceTable':{'Races':[{'Laps':rows}]}}})
    assert len(_pages(Client(),'2024/8/laps','Laps'))==2
    assert offsets==[0,2]


def test_429_is_actionable(monkeypatch):
    waits=[]
    monkeypatch.setattr('f1_analysis.jolpica.time.sleep',waits.append)
    class Client:
        def get(self,*args,**kwargs):
            return SimpleNamespace(status_code=429,headers={'Retry-After':'120'})
    with pytest.raises(RuntimeError,match='Limite Jolpica'):
        _pages(Client(),'2024',None)
    assert waits==[10.0,10.0]  # bounded retries, Retry-After capped


def test_transient_429_is_retried(monkeypatch):
    monkeypatch.setattr('f1_analysis.jolpica.time.sleep',lambda _:None)
    answers=[SimpleNamespace(status_code=429,headers={}),
             SimpleNamespace(status_code=200,raise_for_status=lambda:None,json=lambda:{'MRData':{'total':'1','RaceTable':{'Races':[{'round':'1'}]}}})]
    class Client:
        def get(self,*args,**kwargs):
            return answers.pop(0)
    assert _pages(Client(),'2024',None)==[{'round':'1'}]


def test_jolpica_report_has_capability_limits():
    html=build_report(sample(),dict(source='Jolpica',season=2024,event='Test',session='Race'),['AAA'],'AAA')
    assert 'sans filtrage Safety Car' in html
    assert 'Pneus, secteurs, télémétrie et simulation indisponibles' in html
    assert '<h2>Relais</h2>' not in html


def test_jolpica_sections_offline(monkeypatch):
    from streamlit.testing.v1 import AppTest
    from pathlib import Path
    import f1_analysis.data_loader as loader
    import streamlit as st
    st.cache_data.clear()
    frame=sample()
    monkeypatch.setattr(loader,'load_dataset',lambda *args:(frame,pd.DataFrame(),dict(source='Jolpica',season=2024,event='Test',session='Race')))
    app=AppTest.from_file(Path(__file__).resolve().parents[1]/'app/dashboard.py',default_timeout=30).run()
    assert not app.exception
    for section in ['Rythme','Stratégie','Télémétrie','Simulation','Données et rapport']:
        app.radio(key='analysis_section').set_value(section).run()
        assert not app.exception,section
    app.button(key='report').click().run()
    assert not app.exception
    st.cache_data.clear()


class RecordingClient:
    """Minimal fake of requests.Session answering Ergast-shaped payloads."""

    def __init__(self, payloads):
        self.payloads, self.urls = payloads, []
        self.headers = {}

    def get(self, url, params, timeout):
        self.urls.append(url)
        route = url.split('/f1/')[1].strip('/')
        races = self.payloads.get(route, [])
        field = {'results': 'Results', 'laps': 'Laps', 'pitstops': 'PitStops'}[route.rsplit('/', 1)[-1]]
        items = [item for race in races for item in race.get(field, [])]
        total = sum(len(lap['Timings']) for lap in items) if field == 'Laps' else len(items)
        return SimpleNamespace(status_code=200, raise_for_status=lambda: None,
                               json=lambda: {'MRData': {'total': str(total), 'RaceTable': {'Races': races}}})

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def race_payloads(with_laps=True):
    result = dict(Driver={'driverId': 'a', 'code': 'AAA'}, Constructor={'name': 'Ferrari'}, position='1', laps='2', status='Finished', Time={'millis': '150000'})
    laps = [{'number': str(i), 'Timings': [{'driverId': 'a', 'time': '1:15.000', 'position': '1'}]} for i in (1, 2)]
    return {
        '2026/7/results': [{'raceName': 'Barcelona Grand Prix', 'Results': [result]}],
        '2026/7/laps': [{'Laps': laps}] if with_laps else [],
        '2026/7/pitstops': [{'PitStops': []}],
    }


def test_round_is_used_directly_and_cached(monkeypatch):
    from f1_analysis.data_loader import SessionRequest
    import f1_analysis.jolpica as jolpica
    monkeypatch.setattr(jolpica.time, 'sleep', lambda _: None)
    client = RecordingClient(race_payloads())
    monkeypatch.setattr(jolpica, '_session', lambda: client)
    request = SessionRequest(2026, 'Barcelona Grand Prix', 'Race', round=7)
    frame, _, metadata = jolpica.load_jolpica_dataset(request)
    assert all('/2026/7/' in url for url in client.urls)  # no name lookup, no wrong race
    assert metadata['round'] == 7 and metadata['event'] == 'Barcelona Grand Prix'
    assert len(frame) == 2
    calls = len(client.urls)
    jolpica.load_jolpica_dataset(request)
    assert len(client.urls) == calls  # served from the disk cache


def test_missing_lap_timings_are_reported_not_invented(monkeypatch):
    from f1_analysis.data_loader import SessionRequest
    import f1_analysis.jolpica as jolpica
    monkeypatch.setattr(jolpica.time, 'sleep', lambda _: None)
    monkeypatch.setattr(jolpica, '_session', lambda: RecordingClient(race_payloads(with_laps=False)))
    with pytest.raises(ValueError, match='Temps au tour'):
        jolpica.load_jolpica_dataset(SessionRequest(2026, 'Barcelona Grand Prix', 'Race', round=7))


def test_seasons_without_lap_times_are_refused_early():
    from f1_analysis.data_loader import SessionRequest
    import f1_analysis.jolpica as jolpica
    with pytest.raises(ValueError, match='1996'):
        jolpica.load_jolpica_dataset(SessionRequest(1990, 'Monaco Grand Prix', 'Race', round=4))


def test_driver_label_without_code_stays_unambiguous():
    from f1_analysis.jolpica import driver_label
    assert driver_label({'driverId': 'max_verstappen', 'code': 'VER'}) == 'VER'
    michael = driver_label({'driverId': 'michael_schumacher', 'givenName': 'Michael', 'familyName': 'Schumacher'})
    ralf = driver_label({'driverId': 'ralf_schumacher', 'givenName': 'Ralf', 'familyName': 'Schumacher'})
    assert (michael, ralf) == ('M. Schumacher', 'R. Schumacher')
    assert driver_label({'driverId': 'x'}) == 'x'
