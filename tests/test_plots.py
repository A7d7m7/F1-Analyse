import pandas as pd
import pytest

from f1_analysis import plots
from f1_analysis.sample_data import build_demo_laps, build_demo_telemetry


@pytest.fixture
def teammates():
    return pd.DataFrame(
        [
            {
                "Driver": driver,
                "Team": "Équipe A" if driver != "DDD" else "Équipe B",
                "TeamColor": "125ABC" if driver != "DDD" else "#FF8000",
                "LapNumber": lap,
                "LapTimeSeconds": 70.0 + lap,
                "IsAccurate": True,
                "TrackStatus": "1",
                "IsPitLap": lap in (2, 3),
                "IsPitInLap": lap == 2,
                "IsPitOutLap": lap == 3,
                "Position": position,
                "Distance": lap * 100,
                "Speed": 200.0 + lap,
            }
            for position, driver in enumerate(["AAA", "BBB", "CCC", "DDD"], 1)
            for lap in range(1, 6)
        ]
    )


def make_chart(name, frame, drivers):
    chart = getattr(plots, name, None)
    assert callable(chart), f"Graphique manquant : {name}"
    if name == "plot_cumulative_gap":
        return chart(frame, drivers, "BBB")
    if name == "plot_telemetry":
        return chart(frame, drivers, "Speed")
    return chart(frame, drivers)


@pytest.mark.parametrize("name", [
    "plot_lap_times", "plot_rolling_pace", "plot_cumulative_gap",
    "plot_telemetry", "plot_positions",
])
def test_teammates_have_consistent_styles_in_selection_order(teammates, name):
    fig = make_chart(name, teammates, ["BBB", "DDD", "AAA", "CCC"])
    traces = {trace.name: trace for trace in fig.data}
    for driver, dash, symbol in [
        ("BBB", "solid", "circle"), ("AAA", "dash", "diamond"),
        ("CCC", "dot", "square"), ("DDD", "solid", "circle"),
    ]:
        assert traces[driver].line.dash == dash
        assert traces[driver].marker.symbol == symbol
        # Lap charts show one marker per lap; telemetry (hundreds of samples) is lines only.
        assert ("markers" in traces[driver].mode) == (name != "plot_telemetry")
    assert {traces[driver].line.color for driver in ["AAA", "BBB", "CCC"]} == {"#125ABC"}
    assert traces["DDD"].line.color == "#FF8000"


def test_filtered_out_teammate_does_not_change_other_driver_style(teammates):
    teammates.loc[teammates.Driver.eq("BBB"), "IsAccurate"] = False
    fig = plots.plot_rolling_pace(teammates, ["BBB", "AAA"])
    assert [trace.name for trace in fig.data] == ["AAA"]
    assert fig.data[0].line.dash == "dash"
    assert fig.data[0].marker.symbol == "diamond"


def test_telemetry_uses_known_teammates_without_team_metadata():
    telemetry = build_demo_telemetry()
    teammate = telemetry[telemetry.Driver.eq("VER")].assign(Driver="PER")
    fig = plots.plot_telemetry(pd.concat([telemetry, teammate]), ["PER", "VER"], "Speed")
    traces = {trace.name: trace for trace in fig.data}
    assert traces["VER"].line.color == traces["PER"].line.color == "#3671C6"
    assert traces["PER"].line.dash == "solid"
    assert traces["VER"].line.dash == "dash"


def test_unknown_drivers_get_distinct_palette_colors():
    drivers = ["AAA", "BBB", "CCC"]
    frame = pd.DataFrame({"Driver": drivers, "TeamColor": [None, "invalid", ""]})
    colors = plots.driver_colors(frame, drivers)
    assert len(set(colors.values())) == 3
    assert "#aabbcc" not in colors.values()
    assert colors == plots.driver_colors(frame.iloc[::-1], drivers)


def test_team_colors_take_precedence_and_named_teams_keep_their_colors():
    frame = pd.DataFrame({
        "Driver": ["VER", "AAA", "BBB"],
        "Team": ["Ferrari", "Ferrari", None],
        "TeamColor": ["ABCDEF", None, None],
    })
    colors = plots.driver_colors(frame, ["VER", "AAA", "BBB", "HAM"])
    assert colors["VER"] == "#ABCDEF"
    assert colors["AAA"] == "#E8002D"
    assert colors["HAM"] == "#27F4D2"


def test_lap_times_separate_pit_entry_and_exit_with_readable_hover():
    fig = plots.plot_lap_times(build_demo_laps(), ["VER"])
    traces = {trace.name: trace for trace in fig.data}
    assert "Entrée aux stands" in traces
    assert "Sortie des stands" in traces
    for name, laps in [("Entrée aux stands", [21, 42]), ("Sortie des stands", [22, 43])]:
        trace = traces[name]
        assert list(trace.x) == laps
        assert list(trace.customdata[:, 0]) == ["VER", "VER"]
        assert "Pilote" in trace.hovertemplate
        assert "Tour" in trace.hovertemplate
        assert "%{x:.0f}" in trace.hovertemplate
        assert "%{y:.3f}" in trace.hovertemplate
        assert trace.marker.color in {"#f8fafc", "#fbbf24"}
    assert traces["Entrée aux stands"].marker.color != traces["Sortie des stands"].marker.color


@pytest.mark.parametrize("name,y_title", [
    ("plot_lap_times", "Temps au tour (s)"),
    ("plot_rolling_pace", "Rythme médian sur 3 tours (s)"),
    ("plot_cumulative_gap", "Écart vs BBB (s)"),
    ("plot_positions", "Position"),
])
def test_lap_chart_labels_and_hover_are_french(teammates, name, y_title):
    fig = make_chart(name, teammates, ["BBB", "AAA"])
    assert fig.layout.xaxis.title.text == "Tour"
    assert fig.layout.yaxis.title.text == y_title
    assert fig.layout.legend.title.text == "Pilote"
    for trace in fig.data:
        assert "Tour" in trace.hovertemplate
        assert "Pilote" in trace.hovertemplate
        assert "%{x:.0f}" in trace.hovertemplate
        assert "%{y:" in trace.hovertemplate


@pytest.mark.parametrize("metric,label", [
    ("Speed", "Vitesse (km/h)"), ("Throttle", "Accélérateur (%)"),
    ("Brake", "Frein synthétique (%)"), ("RPM", "Régime (tr/min)"),
    ("nGear", "Rapport"), ("DRS", "Code DRS"),
    ("ElapsedSeconds", "Temps écoulé (s)"),
])
def test_telemetry_labels_and_hover_are_french(metric, label):
    fig = plots.plot_telemetry(build_demo_telemetry(), ["VER"], metric)
    assert fig.layout.xaxis.title.text == "Distance (m)"
    assert fig.layout.yaxis.title.text == label
    assert fig.layout.legend.title.text == "Pilote"
    assert "Distance (m)" in fig.data[0].hovertemplate
    assert label in fig.data[0].hovertemplate
    assert "Pilote" in fig.data[0].hovertemplate
    assert "%{x:" in fig.data[0].hovertemplate
    assert "%{y:" in fig.data[0].hovertemplate


def test_boolean_brake_label_matches_hover():
    telemetry = build_demo_telemetry()
    telemetry["Brake"] = telemetry.Brake.gt(50)
    fig = plots.plot_telemetry(telemetry, ["VER"], "Brake")
    assert fig.layout.yaxis.title.text == "Frein actif (0/1)"
    assert "Frein actif (0/1)" in fig.data[0].hovertemplate


def test_strategy_has_french_labels_and_formatted_lap_ranges():
    fig = plots.plot_strategy(build_demo_laps(), ["VER"])
    assert fig.layout.xaxis.title.text == "Tour"
    assert fig.layout.yaxis.title.text == "Pilote"
    assert fig.layout.legend.title.text == "Pneu"
    for trace in fig.data:
        assert "Pilote" in trace.hovertemplate
        assert "Pneu" in trace.hovertemplate
        assert "Tours" in trace.hovertemplate
        assert "%{base:.0f}" in trace.hovertemplate
        assert "%{customdata[0]:.0f}" in trace.hovertemplate


def test_sectors_have_french_categories_and_formatted_hover():
    fig = plots.plot_sector_box(build_demo_laps(), ["VER", "LEC"])
    assert fig.layout.xaxis.title.text == "Secteur"
    assert fig.layout.yaxis.title.text == "Temps (s)"
    assert fig.layout.legend.title.text == "Pilote"
    for trace in fig.data:
        assert set(trace.x) == {"Secteur 1", "Secteur 2", "Secteur 3"}
        assert "Pilote" in trace.hovertemplate
        assert "Secteur" in trace.hovertemplate
        assert "%{y:.3f}" in trace.hovertemplate


def test_positions_reversed_sorted_and_pit_entry_only(teammates):
    frame = teammates.iloc[::-1].copy()
    frame.loc[frame.Driver.eq("BBB") & frame.LapNumber.eq(3), "Position"] = float("nan")
    fig = make_chart("plot_positions", frame, ["BBB", "AAA"])
    assert fig.layout.yaxis.autorange == "reversed"
    assert fig.layout.yaxis.dtick == 1
    traces = {trace.name: trace for trace in fig.data}
    assert set(traces) == {"AAA", "BBB", "Entrée aux stands"}
    assert list(traces["AAA"].x) == [1, 2, 3, 4, 5]
    assert list(traces["AAA"].y) == [1, 1, 1, 1, 1]
    assert pd.isna(traces["BBB"].y[2])
    assert not traces["BBB"].connectgaps
    assert list(traces["Entrée aux stands"].x) == [2, 2]
    assert list(traces["Entrée aux stands"].y) == [1, 2]


@pytest.mark.parametrize("case", ["missing", "nan", "unselected_only", "empty_selection"])
def test_positions_require_available_selected_positions(teammates, case):
    frame = teammates.copy()
    if case == "missing":
        frame = frame.drop(columns="Position")
    elif case == "nan":
        frame["Position"] = float("nan")
    elif case == "unselected_only":
        frame.loc[frame.Driver.eq("AAA"), "Position"] = float("nan")
    chart = getattr(plots, "plot_positions", None)
    assert callable(chart)
    with pytest.raises(ValueError, match=r"^Positions tour par tour indisponibles pour cette source\.$"):
        chart(frame, [] if case == "empty_selection" else ["AAA"])


def test_positions_support_minimal_laps_without_timing_or_pit_flags():
    frame = pd.DataFrame({"Driver": ["AAA", "AAA"], "LapNumber": [2, 1], "Position": [1, 2]})
    fig = make_chart("plot_positions", frame, ["AAA"])
    assert list(fig.data[0].x) == [1, 2]
    assert list(fig.data[0].y) == [2, 1]


def test_plotting_does_not_mutate_input(teammates):
    original = teammates.copy(deep=True)
    for name in ["plot_lap_times", "plot_rolling_pace", "plot_cumulative_gap", "plot_telemetry", "plot_positions"]:
        make_chart(name, teammates, ["BBB", "AAA"])
    pd.testing.assert_frame_equal(teammates, original)


def test_telemetry_lines_have_no_markers():
    from f1_analysis.plots import plot_telemetry
    from f1_analysis.sample_data import build_demo_telemetry
    fig = plot_telemetry(build_demo_telemetry(), ['VER', 'LEC'], 'Speed')
    assert all(trace.mode == 'lines' for trace in fig.data)


def test_lap_chart_keeps_normal_laps_readable_and_reports_outliers():
    import pandas as pd
    from f1_analysis.plots import plot_lap_times
    laps = pd.DataFrame({'Driver': ['A'] * 6, 'Team': 'T', 'LapNumber': range(1, 7),
                         'LapTimeSeconds': [2500.0, 75.0, 75.5, 76.0, 75.2, 75.8]})  # lap 1: red flag
    fig = plot_lap_times(laps, ['A'])
    low, high = fig.layout.yaxis.range
    assert low < 75.0 and 76.0 < high < 200
    assert '1 tour(s) hors échelle' in fig.layout.annotations[0].text


def test_lap_chart_without_outliers_keeps_autorange():
    from f1_analysis.plots import plot_lap_times
    from f1_analysis.sample_data import build_demo_laps
    fig = plot_lap_times(build_demo_laps(), ['VER'])
    assert fig.layout.yaxis.range is None and not fig.layout.annotations
