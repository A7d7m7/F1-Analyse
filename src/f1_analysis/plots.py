from __future__ import annotations

import re

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from f1_analysis.config import COMPOUND_COLORS, DRIVER_COLORS
from f1_analysis.metrics import cumulative_gap, prepare_laps


PLOT_TEMPLATE = "plotly_dark"


def driver_colors(frame, drivers):
    """Keep source/team colours and assign separate fallbacks to unknown drivers."""
    colors = {}
    team_palette = {
        "Red Bull Racing": "#3671C6", "Ferrari": "#E8002D",
        "McLaren": "#FF8000", "Mercedes": "#27F4D2",
    }
    for driver in drivers:
        rows = frame[frame.Driver.eq(driver)]
        color = (
            str(rows.TeamColor.dropna().iloc[0]).lstrip("#")
            if "TeamColor" in rows and rows.TeamColor.notna().any() else ""
        )
        team = rows.Team.dropna().iloc[0] if "Team" in rows and rows.Team.notna().any() else ""
        colors[driver] = (
            "#" + color if re.fullmatch(r"[0-9a-fA-F]{6}", color)
            else team_palette.get(team, DRIVER_COLORS.get(driver))
        )

    used = {color.lower() for color in colors.values() if color}
    palette = [color for color in px.colors.qualitative.Light24 if color.lower() not in used]
    palette = palette or px.colors.qualitative.Light24
    unknown = [driver for driver, color in colors.items() if color is None]
    for index, driver in enumerate(unknown):
        colors[driver] = palette[index % len(palette)]
    return colors


def _driver_styles(frame, drivers, colors):
    """Assign styles before filtering laps, in the user's selected driver order."""
    styles = {}
    team_counts = {}
    variants = [("solid", "circle"), ("dash", "diamond"), ("dot", "square")]
    for driver in dict.fromkeys(drivers):
        rows = frame[frame.Driver.eq(driver)]
        teams = rows.Team.dropna() if "Team" in rows else pd.Series(dtype=str)
        team = ("team", teams.iloc[0]) if len(teams) and teams.iloc[0] else ("color", colors[driver].lower())
        index = team_counts.get(team, 0)
        styles[driver] = variants[min(index, 2)]
        team_counts[team] = index + 1
    return styles


def _value_hover(x_title, y_title, x_format=".0f", y_format=".3f"):
    return (
        "Pilote : %{customdata[0]}<br>"
        f"{x_title} : %{{x:{x_format}}}<br>"
        f"{y_title} : %{{y:{y_format}}}<extra></extra>"
    )


def _line_chart(
    frame, source, drivers, *, x, y, y_title, x_title="Tour",
    height=390, x_format=".0f", y_format=".3f", markers=True,
):
    colors = driver_colors(source, drivers)
    styles = _driver_styles(source, drivers, colors)
    fig = px.line(
        frame,
        x=x,
        y=y,
        color="Driver",
        color_discrete_map=colors,
        category_orders={"Driver": list(dict.fromkeys(drivers))},
        custom_data=["Driver"],
        markers=markers,
        template=PLOT_TEMPLATE,
        labels={x: x_title, y: y_title, "Driver": "Pilote"},
    )
    for trace in fig.data:
        dash, symbol = styles[trace.name]
        trace.update(
            line_dash=dash,
            marker_symbol=symbol,
            connectgaps=False,
            hovertemplate=_value_hover(x_title, y_title, x_format, y_format),
        )
    fig.update_layout(
        height=height, xaxis_title=x_title, yaxis_title=y_title,
        legend_title_text="Pilote", margin=dict(l=10, r=10, t=30, b=10),
    )
    return fig


def _add_pit_markers(fig, frame, y, y_title, *, include_exit=True, y_format=".3f"):
    events = [("IsPitInLap", "Entrée aux stands", "#f8fafc", "x")]
    if include_exit:
        events.append(("IsPitOutLap", "Sortie des stands", "#fbbf24", "cross"))
    for flag, name, color, symbol in events:
        if flag == "IsPitInLap" and flag not in frame:
            flag = "IsPitLap"
        if flag not in frame:
            continue
        pit_laps = frame[frame[flag].eq(True).fillna(False) & frame[y].notna()]
        if pit_laps.empty:
            continue
        fig.add_trace(go.Scatter(
            x=pit_laps["LapNumber"],
            y=pit_laps[y],
            mode="markers",
            marker=dict(size=11, symbol=symbol, color=color),
            name=name,
            customdata=pit_laps[["Driver"]].to_numpy(),
            hovertemplate=name + "<br>" + _value_hover("Tour", y_title, y_format=y_format),
        ))


OUTLIER_FACTOR = 1.4  # pit laps are ~+25 %; red flags or stoppages are far above


def _readable_lap_range(times: pd.Series) -> tuple[list[float], int] | None:
    """Y range excluding extreme laps (e.g. a red flag lasting 40 min), and their count."""
    valid = times.dropna()
    if len(valid) < 4:
        return None
    upper = float(valid.median()) * OUTLIER_FACTOR
    hidden = int(valid.gt(upper).sum())
    if not hidden:
        return None
    lower = float(valid.min())
    padding = (upper - lower) * 0.05
    return [lower - padding, upper + padding], hidden


def plot_lap_times(laps: pd.DataFrame, drivers: list[str]) -> go.Figure:
    frame = prepare_laps(laps)
    frame = frame[frame["Driver"].isin(drivers)]
    fig = _line_chart(
        frame, laps, drivers, x="LapNumber", y="LapTimeSeconds",
        y_title="Temps au tour (s)", height=440,
    )
    _add_pit_markers(fig, frame, "LapTimeSeconds", "Temps au tour (s)")
    readable = _readable_lap_range(frame["LapTimeSeconds"])
    if readable is not None:
        y_range, hidden = readable
        fig.update_yaxes(range=y_range)
        fig.add_annotation(
            text=f"{hidden} tour(s) hors échelle (> {y_range[1]:.0f} s : drapeau rouge, incident…)",
            xref="paper", yref="paper", x=0, y=1.06, showarrow=False, xanchor="left",
            font=dict(size=12, color="#fbbf24"),
        )
    return fig


def plot_rolling_pace(laps: pd.DataFrame, drivers: list[str]) -> go.Figure:
    frame = prepare_laps(laps)
    frame = frame[frame["Driver"].isin(drivers) & frame["IsPaceLap"]]
    return _line_chart(
        frame, laps, drivers, x="LapNumber", y="RollingPace3",
        y_title="Rythme médian sur 3 tours (s)",
    )


def plot_cumulative_gap(laps: pd.DataFrame, drivers: list[str], reference_driver: str) -> go.Figure:
    gaps = cumulative_gap(laps, reference_driver)
    gaps = gaps[gaps["Driver"].isin(drivers)]
    fig = _line_chart(
        gaps, laps, drivers, x="LapNumber", y="GapSeconds",
        y_title=f"Écart vs {reference_driver} (s)",
    )
    fig.add_hline(y=0, line_width=1, line_dash="dot", line_color="#6b7280")
    return fig


def plot_positions(laps: pd.DataFrame, drivers: list[str]) -> go.Figure:
    """Show race positions without inventing positions for missing source data."""
    frame = laps[laps["Driver"].isin(drivers)].copy()
    if "Position" not in frame or not frame["Position"].notna().any():
        raise ValueError("Positions tour par tour indisponibles pour cette source.")
    frame = frame.sort_values(["Driver", "LapNumber"])
    fig = _line_chart(
        frame, laps, drivers, x="LapNumber", y="Position",
        y_title="Position", y_format=".0f",
    )
    fig.update_yaxes(autorange="reversed", dtick=1, tickformat=".0f")
    _add_pit_markers(fig, frame, "Position", "Position", include_exit=False, y_format=".0f")
    return fig


def plot_strategy(laps: pd.DataFrame, drivers: list[str]) -> go.Figure:
    frame = prepare_laps(laps)
    frame = frame[frame["Driver"].isin(drivers)].copy()
    if "Stint" not in frame:
        frame["Stint"] = 1
    if "Compound" not in frame:
        frame["Compound"] = "UNKNOWN"

    stints = (
        frame.groupby(["Driver", "Stint", "Compound"])
        .agg(StartLap=("LapNumber", "min"), EndLap=("LapNumber", "max"))
        .reset_index()
    )

    fig = go.Figure()
    for _, row in stints.iterrows():
        compound = str(row["Compound"] or "UNKNOWN")
        fig.add_trace(
            go.Bar(
                y=[row["Driver"]],
                x=[row["EndLap"] - row["StartLap"] + 1],
                base=[row["StartLap"]],
                orientation="h",
                marker_color=COMPOUND_COLORS.get(compound, COMPOUND_COLORS["UNKNOWN"]),
                marker_line=dict(color="#111827", width=1 if compound == "HARD" else 0),
                name=compound,
                customdata=[[row["EndLap"], compound]],
                hovertemplate=(
                    "Pilote : %{y}<br>Pneu : %{customdata[1]}<br>"
                    "Tours %{base:.0f}–%{customdata[0]:.0f}<extra></extra>"
                ),
                showlegend=compound not in {trace.name for trace in fig.data},
            )
        )
    fig.update_layout(
        template=PLOT_TEMPLATE,
        height=300,
        barmode="stack",
        xaxis_title="Tour",
        yaxis_title="Pilote",
        legend_title_text="Pneu",
        margin=dict(l=10, r=10, t=30, b=10),
    )
    return fig


def plot_sector_box(laps: pd.DataFrame, drivers: list[str]) -> go.Figure:
    frame = prepare_laps(laps)
    frame = frame[frame["Driver"].isin(drivers)]
    frame = frame[frame["IsCleanLap"]]
    sectors = frame.melt(
        id_vars=["Driver", "LapNumber"],
        value_vars=[column for column in ["Sector1Seconds", "Sector2Seconds", "Sector3Seconds"] if column in frame],
        var_name="Sector",
        value_name="Seconds",
    ).dropna()
    sectors["Sector"] = sectors["Sector"].map({
        "Sector1Seconds": "Secteur 1", "Sector2Seconds": "Secteur 2", "Sector3Seconds": "Secteur 3",
    })
    fig = px.box(
        sectors,
        x="Sector",
        y="Seconds",
        color="Driver",
        color_discrete_map=driver_colors(laps, drivers),
        custom_data=["Driver"],
        template=PLOT_TEMPLATE,
        labels={"Sector": "Secteur", "Seconds": "Temps (s)", "Driver": "Pilote"},
    )
    fig.update_traces(hovertemplate=(
        "Pilote : %{customdata[0]}<br>Secteur : %{x}<br>"
        "Temps (s) : %{y:.3f}<extra></extra>"
    ))
    fig.update_layout(
        height=360, xaxis_title="Secteur", yaxis_title="Temps (s)",
        legend_title_text="Pilote", margin=dict(l=10, r=10, t=30, b=10),
    )
    return fig


def plot_telemetry(telemetry: pd.DataFrame, drivers: list[str], metric: str) -> go.Figure:
    frame = telemetry[telemetry["Driver"].isin(drivers)]
    label = {
        "Speed": "Vitesse (km/h)", "Throttle": "Accélérateur (%)",
        "Brake": "Frein actif (0/1)", "RPM": "Régime (tr/min)",
        "nGear": "Rapport", "DRS": "Code DRS", "ElapsedSeconds": "Temps écoulé (s)",
    }.get(metric, "Valeur")
    if metric == "Brake" and not frame.empty and pd.to_numeric(frame["Brake"]).max() > 1:
        label = "Frein synthétique (%)"
    value_format = ".0f" if metric in {"RPM", "nGear", "DRS"} or label == "Frein actif (0/1)" else ".3f"
    return _line_chart(
        frame, telemetry, drivers, x="Distance", y=metric,
        x_title="Distance (m)", y_title=label, height=430,
        x_format=".1f", y_format=value_format,
        markers=False,  # hundreds of samples per lap: markers would hide the curve
    )
