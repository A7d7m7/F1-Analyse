# Tests

```bash
python -m pytest            # 160 tests, ~6 s, hors ligne
```

- `tests/conftest.py` : fixture automatique qui **bloque le réseau** (`requests.Session.get`) et redirige `config.CACHE_DIR` vers un dossier temporaire. Aucun test ne lit le cache réel ni n'appelle une API.
- Appels HTTP simulés par de faux clients (`tests/test_jolpica.py`).
- Interface : `streamlit.testing.v1.AppTest` (sections, KPI, télémétrie partielle, qualifications).

| Fichier | Couvre |
|---|---|
| `test_schedule.py` | saisons par source, calendrier embarqué, repli hors ligne, noms accentués |
| `test_openf1.py` | drapeaux, tours supprimés, relais, positions, résultats, télémétrie, cache, 404/429 |
| `test_jolpica.py` | pagination, 429, résolution par manche, cache, données manquantes |
| `test_loading.py` | FastF1 (classement, tours générés, temps officiels), cache, droits |
| `test_metrics.py`, `test_reliability.py` | validation, classement, écarts, drapeaux |
| `test_comparison.py`, `test_stats.py` | zones de gain, bootstrap |
| `test_plots.py` | styles, marqueurs, axes, positions, tours hors échelle |
| `test_dashboard.py`, `test_f1_auth.py` | parcours Streamlit, connexion locale |

**Non couvert automatiquement** : disponibilité réelle des API, connexion F1 TV réelle, rendu visuel (vérifié manuellement dans un navigateur, voir `ai/REVIEW_LOG.md`).

CI : `.github/workflows/ci.yml` (Python 3.11, 3.13, 3.14). Non exécutée tant que la branche n'est pas poussée.
