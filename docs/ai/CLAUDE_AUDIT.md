# Audit Claude Code — état initial (commit `3e2226f`, 2026-12-20)

Audit écrit **avant** lecture de l'audit Codex. Chaque constat porte une preuve reproductible.

## Référence mesurée

| Mesure | Valeur | Commande |
|---|---|---|
| Tests | 26 passés, 0 échec, ~4 s | `.venv/bin/python -m pytest -q` |
| `prepare_laps` / `race_summary` / `cumulative_gap` (1 237 tours réels) | 8,5 / 20 / 20 ms | `timeit` sur le cache Jolpica Monaco 2024 |
| `build_report` | 161 ms, 4,84 Mo (Plotly embarqué) | idem |
| Rendu AppTest démo : 1er run / sections | 363 ms / 63–263 ms | `streamlit.testing.v1.AppTest` |
| Exactitude | Monaco 2024 : LEC 1er, PIA +7,152 s — conforme au résultat officiel | cache Jolpica |

Conclusion performance : **aucun chantier de performance justifié** à ce volume.

## Constats

| Id | Prio | Constat | Preuve |
|---|---|---|---|
| C1 | **P0** | Résolution Jolpica par **nom** de GP : en 2026, « Spanish Grand Prix (Barcelona-Catalunya) » charge **silencieusement la course de Madrid** (Jolpica : `Barcelona Grand Prix` = Barcelone, `Spanish Grand Prix` = Madrid). Données fausses présentées comme correctes. | Comparaison calendrier embarqué ↔ `api.jolpi.ca/ergast/f1/2026/` |
| C2 | P1 | « Sao Paulo Grand Prix » introuvable en mode Jolpica pour 2024, 2025 et 2026 (`São` accentué, localité `São Paulo`). | idem, `jolpica.py:48-53` |
| C3 | P1 | Calendriers **codés en dur** (`schedule.py:15-231`) : 2026 faux (Bahreïn/Arabie annulés, 23 manches, numéros de manche décalés, « Brazilian GP »), aucune saison 2027, seules 2018-2026 sélectionnables alors que Jolpica fournit les temps au tour depuis 1996. `_fastf1_event_options` est du code mort (toujours court-circuité). | `schedule.py:238-249` |
| C4 | P1 | Dépendance circulaire `data_loader` ↔ `jolpica` et import de fonctions privées (`_read_prepared`, `_write_prepared`) : la persistance du cache n'a pas de module propre. | `jolpica.py:38`, `data_loader.py:36` |
| C5 | P1 | `except Exception: continue` dans l'extraction télémétrie : toute erreur (y compris bug) est avalée sans trace. Aucune journalisation dans le projet. | `data_loader.py:141` |
| C6 | P2 | `@st.fragment(run_every="2s")` : le panneau compte F1 relance un rerun partiel **toutes les 2 s, pour chaque onglet ouvert, en permanence**, avec lecture disque du jeton, même hors connexion. | `dashboard.py:98` |
| C7 | P2 | `fillna(False)` sur colonnes objet → `FutureWarning` pandas ; sous pandas 3, `~` sur dtype objet applique un NON binaire entier (`~False == -1`) et fausserait `IsCleanLap`. | exécution de `prepare_laps` avec `Deleted` objet |
| C8 | P2 | Course sans temps au tour (avant 1996, ou données non publiées) : Jolpica renvoie des lignes de `NaN` au lieu d'un message explicite. Un pilote DNS reçoit un tour 1 fantôme. | `jolpica.py:90` |
| C9 | P2 | TTL du cache préparé de 6 h appliqué aussi aux saisons passées (données immuables) : retéléchargements inutiles soumis au quota Jolpica. | `data_loader.py:161` |
| C10 | P3 | Marqueur d'arrêt `#111827` quasi invisible sur le thème sombre ; libellé « Pit stop » appliqué aussi au tour de sortie. | `plots.py:50` |
| C11 | P3 | Coéquipiers tracés avec **la même couleur** : courbes indiscernables (ex. VER/PER). | `plots.py:18-27` |
| C12 | P3 | Langue incohérente : accents manquants (« Selectionne », « donnees », « Reference ecart »), libellés anglais (« Lap », « Pit stop »). | `dashboard.py`, `plots.py` |
| C13 | P3 | Lisibilité : one-liners très denses (`jolpica.py`, `report.py`, `comparison.py`), typage absent hors `metrics`, rapport HTML qui déverse les colonnes internes anglaises. | lecture |
| C14 | P3 | Industrialisation : pas de CI, dépendances non bornées, `requests` utilisé mais non déclaré, `pytest` dans les dépendances d'exécution, `pyproject.toml` sans `[project]`, `sys.path` modifié par le dashboard. | `requirements.txt`, `pyproject.toml` |

## Choix de l'auteur à remettre en cause

- **Calendrier embarqué « pour la stabilité de l'UI »** : c'est l'inverse, il est faux dès qu'un calendrier change. La source de vérité doit être la source de données (Jolpica), le calendrier embarqué ne servant que de secours hors ligne.
- **Identifier une course par son nom** : les noms changent (São/Sao, Spanish/Barcelona). La clé stable est `(saison, manche)`.
- Le reste de la méthodologie est **solide** et doit être préservé : refus d'extrapoler, distinction tours propres / non vérifiés, priorité au classement officiel, échappement HTML, cache JSON (pas de pickle), écriture atomique.

## Pistes d'innovation (avant arbitrage)

1. **Graphique des positions tour par tour** : `Position` est déjà chargé depuis Jolpica mais jamais affiché.
2. **Significativité de l'écart de rythme** : intervalle de confiance bootstrap de la différence de médianes entre deux pilotes — répond à « l'écart est-il réel ou du bruit ? ».
3. **Détection d'undercut/overcut** à partir des positions et des tours d'arrêt.
4. **Historique 1996+** via Jolpica (découle de C3).
