# Architecture technique

Vue d'ensemble pour le lecteur du carnet : [Obsidian/Architecture.md](Obsidian/Architecture.md).

```text
dashboard.py ──▶ schedule.load_calendar ──▶ jolpica.fetch_schedule ──▶ cache (JSON)
     │                                └──▶ data/calendar_fallback.json (hors ligne)
     ├──▶ data_loader.load_dataset(source, SessionRequest(season, event, session, round))
     │        ├── Jolpica  ─▶ jolpica.load_jolpica_dataset ─▶ normalise()
     │        ├── FastF1   ─▶ _load_session ─▶ _normalise_laps ─▶ _attach_results
     │        └── Démo     ─▶ sample_data
     ├──▶ metrics.prepare_laps ─▶ summarise(race_summary | session_summary)
     ├──▶ stats.pace_difference · comparison.(telemetry_delta, gain_zones, simulate_strategy)
     └──▶ plots.* · report.build_report
```

## Contrat de données « tours » (une ligne par pilote et par tour)

| Colonne | Obligatoire | Sens |
|---|---|---|
| `Driver`, `LapNumber`, `LapTimeSeconds` | oui | clé `(Driver, LapNumber)` unique après validation ; temps `NaN` si inconnu |
| `Team`, `TeamColor` | non | couleurs des graphiques |
| `IsPitInLap`, `IsPitOutLap`, `IsPitLap` | non | arrêts (comptés sur les entrées) |
| `IsAccurate`, `Deleted`, `TrackStatus` | non | filtre « tour propre » (FastF1) |
| `PaceMode = "unverified"` | non | Jolpica : rythme hors stands non certifié |
| `FastF1Generated` | non | tour fictif : jamais compté comme parcouru |
| `OfficialPosition`, `ResultStatus`, `OfficialLaps`, `OfficialRaceTimeSeconds`, `OfficialPitStops` | non | classement officiel, prioritaire |
| `Position` | non | position en fin de tour (graphique des positions) |
| `Compound`, `Stint`, `TyreLife`, `Sector*Seconds` | non | stratégie et secteurs |

`metrics.prepare_laps` est la frontière de validation : tout calcul en aval suppose ses garanties.

## Cache

- Mémoire Streamlit : `cached_dataset` (1 h, 12 entrées), `cached_driver_telemetry` (par pilote), `cached_calendar` (12 h).
- Disque `data/cache/prepared/*.json` : clé = SHA-256 de `(CACHE_VERSION, source, saison, manche, session, type)`. TTL 30 j (saisons passées) / 6 h. Schéma minimal vérifié à la lecture.
- FastF1 garde son propre cache HTTP (pickle) dans `data/cache` : dossiers créés en 0700.

## Sessions

`config.RACE_LIKE_SESSIONS = {"Race", "Sprint"}` : seules ces sessions ont écart cumulé, tours de retard, positions, simulation. Les autres utilisent `session_summary` (meilleur tour).
