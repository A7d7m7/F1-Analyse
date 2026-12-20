from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
from html import escape
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from f1_analysis.f1_auth import F1Login
from f1_analysis.comparison import telemetry_delta, gain_zones, simulate_strategy
from f1_analysis.report import STINT_COLUMNS, build_report
from f1_analysis.config import DEFAULT_EVENT, DEFAULT_SEASON, RACE_LIKE_SESSIONS, SESSION_LABELS
from f1_analysis.data_loader import SessionRequest, load_dataset, load_telemetry
from f1_analysis.metrics import driver_options, prepare_laps, stint_summary, summarise
from f1_analysis.stats import pace_difference
from f1_analysis.plots import (
    plot_cumulative_gap,
    plot_positions,
    plot_lap_times,
    plot_rolling_pace,
    plot_sector_box,
    plot_strategy,
    plot_telemetry,
)
from f1_analysis.schedule import available_seasons, event_options_for_season, format_event_option, load_calendar


st.set_page_config(
    page_title="F1 Race Strategy Analytics",
    page_icon=":racing_car:",
    layout="wide",
)


st.markdown(
    """
    <style>
    .main .block-container {
        padding-top: 1.5rem;
        padding-bottom: 2rem;
        max-width: 1320px;
    }
    [data-testid="stMetricValue"] {
        font-size: 1.8rem;
    }
    [data-testid="stMetricLabel"] {
        color: #aebbd0;
    }
    [data-testid="stMetric"] { background:#161f2e; border:1px solid #2b394e; border-top:3px solid #ff3344; padding:18px; border-radius:12px; }
    .section-title {
        font-size: 1.05rem;
        font-weight: 700;
        margin: 0.25rem 0 0.75rem;
    }
    .muted {
        color: #aebbd0;
        font-size: 0.95rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data(show_spinner=False, max_entries=12, ttl=3600)
def cached_dataset(source: str, season: int, event: str, session_label: str, round_number: int | None, event_date: str | None = None):
    request = SessionRequest(season=season, event=event, session_label=session_label, round=round_number, date=event_date)
    return load_dataset(source, request)


class PartialTelemetry(Exception):
    """Raised, hence never cached by Streamlit, when some drivers are missing."""

    def __init__(self, frame: pd.DataFrame, missing: list[str]):
        super().__init__(", ".join(missing))
        self.frame, self.missing = frame, missing


@st.cache_data(show_spinner=False, max_entries=24, ttl=3600)
def cached_telemetry(source: str, season: int, event: str, session_label: str, round_number: int | None, event_date: str | None, drivers: tuple[str, ...]):
    """One batched load (a single FastF1 session). Only complete results are cached in memory;
    drivers that succeeded are also kept on disk, so a retry only loads the missing ones."""
    frame = load_telemetry(source, SessionRequest(season, event, session_label, round_number, event_date), drivers)
    loaded = set(frame["Driver"]) if "Driver" in frame else set()
    missing = sorted(set(drivers) - loaded)
    if missing:
        raise PartialTelemetry(frame, missing)
    return frame


def load_selected_telemetry(drivers: list[str]) -> tuple[pd.DataFrame, list[str]]:
    try:
        return cached_telemetry(source, int(season), event.strip(), session_label, int(selected_event["round"]), selected_event.get("date") or None, tuple(sorted(set(drivers)))), []
    except PartialTelemetry as partial:
        return partial.frame, partial.missing
    except Exception:  # FastF1 raises many types; every driver is reported as missing.
        return pd.DataFrame(), sorted(set(drivers))


@st.cache_data(show_spinner=False, max_entries=40, ttl=12 * 3600)
def cached_calendar(season: int):
    return load_calendar(season)


@st.cache_resource
def f1_login():
    return F1Login()


def select_fastf1():
    st.session_state["data_source"] = "FastF1"


def f1_account_panel():
    login = f1_login()
    st.subheader("Compte F1 TV")
    st.caption("Connexion locale à cette machine, partagée par les onglets du dashboard. Abonnement F1 TV adapté requis. Le parcours navigateur FastF1 utilise une extension indiquée sur sa page de connexion.")
    if login.connected():
        st.success("Compte F1 connecté")
        if st.button("Utiliser FastF1", key="use_f1", on_click=select_fastf1):
            cached_dataset.clear()
            cached_telemetry.clear()
            st.rerun()
        if st.button("Déconnecter le compte F1", key="disconnect_f1"):
            login.disconnect()
            cached_dataset.clear()
            cached_telemetry.clear()
            st.rerun()
    elif login.running():
        st.info("Connexion en attente, expiration après 5 minutes.")
        if login.url:
            st.link_button("Ouvrir la connexion F1", login.url)
        else:
            st.caption("Préparation du lien de connexion…")
        if st.button("Annuler la connexion", key="cancel_f1"):
            login.cancel()
            st.rerun()
    else:
        st.caption("Compte non connecté ou session expirée.")
        if login.process is not None:
            st.warning("Connexion terminée sans session valide. Tu peux réessayer.")
        if st.button("Se connecter à F1 TV", key="connect_f1"):
            login.start()
            st.rerun()


def poll_pending_login():
    """Refresh only while a login is pending, then hand back to a full rerun."""
    if not f1_login().running():
        st.rerun()
    f1_account_panel()


def render_account_panel():
    if f1_login().running():
        st.fragment(poll_pending_login, run_every="2s")()
    else:
        f1_account_panel()


def metric_card(label: str, value: object) -> None:
    st.metric(label=label, value=value)


with st.sidebar:
    st.title("F1 Analytics")
    source = st.radio(
        "Source", ["Jolpica", "OpenF1", "Demo locale", "FastF1"], horizontal=False, key="data_source",
        captions=["Gratuit · courses depuis 1996", "Gratuit · 2023+, pneus, secteurs, télémétrie", "Hors ligne · données synthétiques", "Compte F1 TV"],
    )

    with st.expander("Connexion au compte F1", expanded=source == "FastF1"):
        render_account_panel()

    season_options = available_seasons(source)
    season_index = season_options.index(DEFAULT_SEASON) if DEFAULT_SEASON in season_options else 0
    season = st.selectbox("Saison", season_options, index=season_index)

    if source == "Demo locale":
        event_options, calendar_online = event_options_for_season(int(season)), False
    else:
        event_options, calendar_online = cached_calendar(int(season))
    if not event_options:
        st.error("Aucun Grand Prix publié pour cette saison.")
        st.stop()

    default_event_index = next(
        (index for index, option in enumerate(event_options) if option["name"] == DEFAULT_EVENT),
        0,
    )
    event_labels = [format_event_option(option) for option in event_options]
    selected_event_label = st.selectbox(
        "Grand Prix / circuit",
        event_labels,
        index=default_event_index,
        key=f"event_{season}",
    )
    selected_event = event_options[event_labels.index(selected_event_label)]
    event = selected_event["name"]
    session_label = st.selectbox("Session", ["Race"] if source == "Jolpica" else list(SESSION_LABELS.keys()), index=0, key=f"session_{source}")

    st.divider()
    st.caption(f"Circuit sélectionné : {selected_event['location']} – {selected_event['country']}")
    if source != "Demo locale" and not calendar_online:
        st.caption("Calendrier hors ligne : copie embarquée, possiblement moins à jour.")
    st.caption("Premier chargement d’une course : ~4 s avec OpenF1, ~9 s avec Jolpica ; ensuite instantané (cache local).")


if source == "FastF1" and not f1_login().connected():
    st.info("Connecte ton compte F1 dans la barre latérale, puis clique sur Utiliser FastF1. Jolpica reste accessible sans compte.")
    st.stop()

try:
    with st.spinner("Chargement des temps, pneus et résultats — sans télémétrie…"):
        laps, telemetry, metadata = cached_dataset(source, int(season), event.strip(), session_label, int(selected_event["round"]), selected_event.get("date") or None)
except Exception as exc:
    st.error(str(exc))
    st.info("Bascule sur « Demo locale » pour explorer le tableau de bord sans connexion.")
    st.stop()

laps = prepare_laps(laps)
drivers = driver_options(laps)

if not drivers:
    st.warning("Aucun pilote disponible dans les données chargées.")
    st.stop()

default_selection = drivers[:2] if len(drivers) >= 2 else drivers
selected_drivers = st.sidebar.multiselect("Pilotes", drivers, default=default_selection)
if not selected_drivers:
    st.warning("Sélectionne au moins un pilote.")
    st.stop()

reference_driver = st.sidebar.selectbox(
    "Référence des écarts",
    selected_drivers,
    index=0,
)

race_like = session_label in RACE_LIKE_SESSIONS
summary = summarise(laps, session_label)
filtered_summary = summary[summary["Driver"].isin(selected_drivers)]

st.caption("RACE ENGINEERING / PERFORMANCE LAB")
st.title("F1 · Centre d’analyse")
st.markdown(
    f"<span class='muted'>{metadata['season']} - {escape(str(metadata['event']))} - {metadata['session']} | Source : {metadata['source']}</span>",
    unsafe_allow_html=True,
)

leader = filtered_summary.iloc[0]


def best_by(summary: pd.DataFrame, column: str) -> str:
    """'DRV · m:ss.sss' for the lowest valid measurement, or 'Indisponible'."""
    valid = summary.dropna(subset=[column])
    if valid.empty:
        return "Indisponible"
    row = valid.sort_values(column).iloc[0]
    return f"{row['Driver']} · {row[column.removesuffix('Seconds')]}"  # BestLapSeconds -> BestLap


best_lap_text = best_by(filtered_summary, "BestLapSeconds")
median_text = best_by(filtered_summary, "MedianPaceSeconds")
total_pit_stops = int(filtered_summary["PitStops"].sum())

kpi_1, kpi_2, kpi_3, kpi_4 = st.columns(4)
with kpi_1:
    metric_card("Premier de la sélection" if race_like else "Plus rapide de la sélection", leader["Driver"])
with kpi_2:
    metric_card(("Meilleur tour hors stands" if source == "Jolpica" else "Meilleur tour propre"), best_lap_text)
with kpi_3:
    metric_card(("Médiane hors stands" if source == "Jolpica" else "Rythme médian propre"), median_text)
with kpi_4:
    metric_card("Arrêts de la sélection", total_pit_stops)

if source == "Demo locale":
    st.info("Démonstration synthétique : le circuit et la session choisis ne modifient pas les performances générées. Les tours 30 à 32 illustrent une Safety Car.")
if "OfficialPosition" not in laps:
    st.caption("Ordre indicatif : tours parcourus, puis temps cumulé. Les statuts d’arrivée ne sont pas disponibles.")
if source == "Jolpica":
    st.info("Jolpica : temps hors tour d’arrêt et tour suivant. Les drapeaux, suppressions de tours et pneus sont inconnus : le rythme peut inclure Safety Car, VSC ou trafic. Aucun tour n’est certifié propre.")
elif source == "OpenF1":
    st.caption("Rythme propre OpenF1 : hors stands, tours non supprimés, hors Safety Car, VSC et drapeau rouge (messages de la direction de course). Les drapeaux jaunes locaux ne sont pas filtrés.")
else:
    st.caption("Rythme propre : tours précis et non supprimés, hors entrée/sortie des stands, avec TrackStatus = 1. Un statut inconnu est exclu.")
section = st.radio("Analyse", ["Vue générale", "Rythme", "Stratégie", "Télémétrie", "Simulation", "Données et rapport"], horizontal=True, key="analysis_section")


if section == "Vue générale":
    left, right = st.columns([1.1, 0.9])
    with left:
        if race_like:
            st.markdown("<div class='section-title'>Écart cumulé en course</div>", unsafe_allow_html=True)
            try:
                st.plotly_chart(plot_cumulative_gap(laps, selected_drivers, reference_driver), width="stretch")
            except ValueError as exc:  # e.g. a non-starter chosen as reference
                st.info(f"{exc} Choisis une autre référence dans la barre latérale.")
            st.caption("Écart au même numéro de tour : ce graphique ne représente pas un intervalle en direct. Aucune extrapolation après un abandon ; une donnée manquante interrompt la série.")
        else:
            st.markdown("<div class='section-title'>Temps au tour</div>", unsafe_allow_html=True)
            st.plotly_chart(plot_lap_times(laps, selected_drivers), width="stretch")
            st.caption("Hors course, chaque tour est une tentative indépendante : pas d’écart cumulé ni de tours de retard. Classement officiel s’il existe, sinon meilleur tour propre ; écart mesuré au meilleur tour propre de la séance.")
    with right:
        st.markdown("<div class='section-title'>Synthèse pilotes</div>", unsafe_allow_html=True)
        display_cols = [
            "Driver",
            "Team",
            "Laps",
            "BestLap",
            "MedianPace",
            "PitStops",
            "ResultStatus", "Gap",
            *([] if source == "Jolpica" else ["CleanLaps"]),
        ]
        st.dataframe(
            filtered_summary[display_cols],
            hide_index=True,
            width="stretch",
            column_config={
                "Driver": "Pilote", "Team": "Écurie", "Laps": "Tours", "BestLap": "Meilleur tour",
                "MedianPace": "Rythme médian", "PitStops": "Arrêts", "ResultStatus": "Statut",
                "Gap": "Écart", "CleanLaps": "Tours propres",
            },
            alt="Synthèse des pilotes sélectionnés",
        )
    if race_like and "Position" in laps and laps["Position"].notna().any():
        st.markdown("<div class='section-title'>Positions tour par tour</div>", unsafe_allow_html=True)
        try:
            st.plotly_chart(plot_positions(laps, selected_drivers), width="stretch")
            st.caption("Position officielle à la fin de chaque tour, selon la source. Les marqueurs indiquent les entrées aux stands.")
        except ValueError as exc:
            st.info(str(exc))

if section == "Rythme":
    st.markdown("<div class='section-title'>Temps au tour</div>", unsafe_allow_html=True)
    st.plotly_chart(plot_lap_times(laps, selected_drivers), width="stretch")
    st.caption("Temps bruts : croix sur le tour d’arrêt et le tour suivant. Rythme Jolpica hors stands, sans filtrage SC/VSC ; les autres sources utilisent les tours propres.")
    left, right = st.columns(2)
    with left:
        st.markdown("<div class='section-title'>Rythme médian mobile</div>", unsafe_allow_html=True)
        st.plotly_chart(plot_rolling_pace(laps, selected_drivers), width="stretch")
    with right:
        st.markdown("<div class='section-title'>Distribution par secteur</div>", unsafe_allow_html=True)
        if source == "Jolpica":
            st.info("Temps par secteur indisponibles avec Jolpica.")
        else:
            st.plotly_chart(plot_sector_box(laps, selected_drivers), width="stretch")

if section == "Rythme" and len(selected_drivers) >= 2:
    st.markdown("<div class='section-title'>L’écart de rythme est-il significatif ?</div>", unsafe_allow_html=True)
    rows = []
    for driver in [d for d in selected_drivers if d != reference_driver]:
        try:
            result = pace_difference(laps, driver, reference_driver)
        except ValueError as exc:
            rows.append({"Pilote": driver, "Écart médian (s)": None, "IC 95 % (s)": str(exc), "Conclusion": "Indisponible"})
            continue
        rows.append({
            "Pilote": driver,
            "Écart médian (s)": round(result["difference"], 3),
            "IC 95 % (s)": f"[{result['ci_low']:+.3f} ; {result['ci_high']:+.3f}]",
            "Tours comparés": f"{result['n_driver']} / {result['n_reference']}",
            "Conclusion": ("Plus rapide" if result["difference"] < 0 else "Plus lent") if result["conclusive"] else "Non distinguable",
        })
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", alt=f"Écart de rythme médian par rapport à {reference_driver}")
    st.caption(f"Différence des médianes des tours de rythme par rapport à {reference_driver}, intervalle bootstrap à 95 %. « Non distinguable » : l’intervalle contient zéro. Les tours ne sont pas indépendants (carburant, pneus, trafic) : l’intervalle mesure la variabilité de ces tours, pas une cause.")

if section == "Stratégie" and source == "Jolpica":
    st.subheader("Arrêts aux stands")
    stops = laps[laps.Driver.isin(selected_drivers) & laps.IsPitInLap][["Driver", "LapNumber", "PitDurationSeconds"]]
    st.dataframe(stops.rename(columns={"Driver": "Pilote", "LapNumber": "Tour", "PitDurationSeconds": "Durée enregistrée (s)"}), hide_index=True)
    st.caption("La durée Jolpica peut inclure entrée, sortie et interruption sous drapeau rouge ; elle ne mesure pas uniquement l’immobilisation et n’est pas une perte de temps nette.")
    st.info("Gommes, âge des pneus et dégradation indisponibles. Aucun relais pneus n’est reconstitué.")

if section == "Stratégie" and source != "Jolpica":
    st.markdown("<div class='section-title'>Stratégie pneus</div>", unsafe_allow_html=True)
    st.plotly_chart(plot_strategy(laps, selected_drivers), width="stretch")
    st.caption("Pente en secondes par tour : variation observée, influencée par le carburant et le trafic. Moins de quatre tours propres : estimation indisponible.")
    st.markdown("<div class='section-title'>Relais et dégradation</div>", unsafe_allow_html=True)
    stints = stint_summary(laps).query("Driver in @selected_drivers")
    st.dataframe(
        stints[list(STINT_COLUMNS)].rename(columns=STINT_COLUMNS),
        hide_index=True,
        width="stretch",
        alt="Relais par pilote : pneu, tours, rythme moyen et pente",
    )

if section == "Télémétrie" and source == "Jolpica":
    st.info("Jolpica ne fournit pas de télémétrie : vitesse, freinage et écart par distance indisponibles. Le mode démo permet d’explorer ces graphiques synthétiques.")

if section == "Télémétrie" and source != "Jolpica":
    st.caption("La télémétrie se charge à la demande. FastF1 télécharge les flux de la session au premier accès ; seuls les meilleurs tours des pilotes sélectionnés sont extraits et conservés.")
    with st.spinner("Chargement de la télémétrie des pilotes sélectionnés…"):
        telemetry, telemetry_failed = load_selected_telemetry(selected_drivers)
    if telemetry_failed:
        st.warning(f"Télémétrie indisponible pour : {', '.join(telemetry_failed)}. Rouvre cette section pour réessayer.")
    if telemetry.empty:
        st.warning("Aucune télémétrie disponible pour cette session.")
    else:
        metric = st.selectbox("Signal", ["Speed", "Throttle", "Brake", "RPM", "nGear", "DRS"])
        available_telemetry_drivers = sorted(set(selected_drivers) & set(telemetry["Driver"].unique()))
        if not available_telemetry_drivers:
            st.warning("Aucun des pilotes sélectionnés n’a de télémétrie chargée.")
        else:
            st.plotly_chart(plot_telemetry(telemetry, available_telemetry_drivers, metric), width="stretch")
            st.caption("Meilleur tour rapide disponible de chaque pilote, potentiellement à des moments différents. Frein réel : signal binaire ; frein démo : intensité synthétique en %. DRS : code brut FastF1.")
            if len(available_telemetry_drivers) >= 2 and "ElapsedSeconds" in telemetry:
                compared = st.selectbox("Pilote à comparer", [d for d in available_telemetry_drivers if d != reference_driver]) if reference_driver in available_telemetry_drivers else available_telemetry_drivers[1]
                ref = reference_driver if reference_driver in available_telemetry_drivers else available_telemetry_drivers[0]
                try:
                    delta = telemetry_delta(telemetry, compared, ref)
                    fig = px.line(delta, x="Distance", y="DeltaSeconds", template="plotly_dark", labels={"Distance": "Distance (m)", "DeltaSeconds": f"Écart {compared} − {ref} (s)"})
                    st.plotly_chart(fig, width="stretch")
                    st.caption("Interpolation sur la distance commune. Écart positif : pilote comparé plus lent. Une variation négative indique une zone où il gagne du temps. Résolution indicative, sans attribution automatique aux virages.")
                    st.dataframe(
                        gain_zones(delta), hide_index=True,
                        column_config={
                            "Début (m)": st.column_config.NumberColumn(format="%.0f"),
                            "Fin (m)": st.column_config.NumberColumn(format="%.0f"),
                            "Variation écart (s)": st.column_config.NumberColumn(format="%+.3f"),
                        },
                    )
                    st.plotly_chart(plot_telemetry(telemetry, [compared, ref], "Brake"), width="stretch")
                except ValueError as exc:
                    st.warning(str(exc))

if section == "Données et rapport":
    st.subheader("Détail des tours")
    st.caption("Une lecture simplifiée des chronos. Les données techniques complètes restent disponibles dans la vue brute et l’export CSV.")
    filtered_laps = laps[laps["Driver"].isin(selected_drivers)].copy()
    controls = st.columns([2, 1])
    with controls[0]:
        table_driver = st.selectbox("Pilote affiché", ["Tous les pilotes", *selected_drivers], key="table_driver")
    with controls[1]:
        table_mode = st.selectbox("Affichage", ["Vue lisible", "Données brutes"], key="table_mode")
    shown = filtered_laps if table_driver == "Tous les pilotes" else filtered_laps[filtered_laps.Driver.eq(table_driver)]
    shown = shown.sort_values(["LapNumber", "Driver"]).reset_index(drop=True)
    st.caption(f"{len(shown):,} lignes · {shown.Driver.nunique()} pilote(s) · Temps en minutes:secondes")
    if table_mode == "Données brutes":
        st.dataframe(shown, hide_index=True, height=520, row_height=40, width="stretch", alt="Données techniques des tours sélectionnés")
    else:
        table = pd.DataFrame({
            "Tour": shown["LapNumber"],
            "Pilote": shown["Driver"],
            "Écurie": shown["Team"],
            "Chrono": shown["LapTimeFormatted"],
            "Type de tour": shown.apply(lambda r: "Arrêt aux stands" if r.IsPitInLap else ("Après arrêt" if r.IsPitOutLap else "En piste"), axis=1),
        })
        if "PitDurationSeconds" in shown:
            table["Durée aux stands (s)"] = shown["PitDurationSeconds"]
        styles = pd.DataFrame("", index=table.index, columns=table.columns)
        for i in table.index:
            styles.loc[i, :] = "background-color: #192330; color: #d6dfe9" if i % 2 == 0 else "background-color: #141d28; color: #d6dfe9"
        styles["Chrono"] += "; color: #edf3f8; font-weight: 600"
        styles["Pilote"] += "; color: #9bc1e5; font-weight: 600"
        styles.loc[table["Type de tour"].ne("En piste"), "Type de tour"] += "; color: #e6c58b"
        styled = table.style.apply(lambda _: styles, axis=None)
        st.dataframe(
            styled, hide_index=True, width="stretch", height=520, row_height=44,
            column_config={
                "Tour": st.column_config.NumberColumn("Tour", width="small", format="%d"),
                "Pilote": st.column_config.TextColumn("Pilote", width="small"),
                "Écurie": st.column_config.TextColumn("Écurie", width="medium"),
                "Chrono": st.column_config.TextColumn("Chrono · min:s", width="small"),
                "Type de tour": st.column_config.TextColumn("Type de tour", width="medium"),
                "Durée aux stands (s)": st.column_config.NumberColumn("Stands · s", format="%.3f", help="Durée enregistrée, pas une perte nette. Une interruption peut y être incluse."),
            },
            alt="Chronos par pilote et par tour avec identification des arrêts aux stands",
        )
        st.caption("Les durées absentes sont indiquées par un tiret. Le rythme Jolpica n’est pas filtré des Safety Cars.")
    csv = filtered_laps.to_csv(index=False).encode("utf-8")
    st.download_button(
        "Télécharger les tours en CSV",
        data=csv,
        file_name="f1_laps_analysis.csv",
        mime="text/csv",
    )

    if st.button("Préparer le rapport HTML", key="report"):
        report = build_report(laps, metadata, selected_drivers, reference_driver)
        st.download_button("Télécharger le rapport HTML autonome", report, file_name="rapport_f1.html", mime="text/html")

if section == "Simulation" and source == "Jolpica":
    st.info("Simulation désactivée avec Jolpica : gommes, âge des pneus et rythme sous drapeau vert inconnus. Utilise la démo pour explorer le modèle pédagogique.")

if section == "Simulation" and source != "Jolpica":
    st.subheader("Déplacer un arrêt aux stands")
    st.info("Modèle pédagogique : rythme médian constant + pente linéaire selon l’âge du pneu + perte fixe aux stands. Même gomme et même nombre d’arrêts. Trafic, carburant, météo, Safety Car et interactions entre pilotes ne sont pas simulés. Aucune prédiction du résultat réel.")
    simulation_driver = st.selectbox("Pilote simulé", selected_drivers)
    observed_stops = laps.loc[laps.Driver.eq(simulation_driver) & laps.IsPitInLap, "LapNumber"].astype(int).tolist()
    if session_label not in ["Race", "Sprint"]:
        st.warning("La simulation est réservée aux courses et aux sprints.")
    elif not observed_stops:
        st.warning("Aucun arrêt observé pour ce pilote.")
    else:
        stop = st.selectbox("Arrêt observé (tour)", observed_stops)
        shift = st.slider("Décalage (tours)", -10, 10, -5)
        loss = st.number_input("Perte aux stands (s)", min_value=0.0, value=21.5, step=0.5)
        slope = st.number_input("Dégradation supposée (s/tour d’âge)", min_value=0.0, value=0.04, step=0.01)
        try:
            simulation = simulate_strategy(laps, simulation_driver, stop, shift, loss, slope)
            st.metric("Écart final alternatif − initial (s)", f"{simulation.iloc[-1]['Écart alternatif (s)']:+.3f}")
            st.caption("Négatif = gain théorique. La perte aux stands est identique dans les deux scénarios : elle s’annule dans l’écart final.")
            st.plotly_chart(px.line(simulation, x="Tour", y="Écart alternatif (s)", template="plotly_dark"), width="stretch")
            st.download_button("Exporter le scénario CSV", simulation.to_csv(index=False), "scenario.csv", "text/csv")
        except ValueError as exc:
            st.warning(str(exc))
