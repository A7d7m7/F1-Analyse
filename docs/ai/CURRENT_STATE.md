# État courant — 2026-12-20

**Branche** : `main` (fusion locale en avance rapide de `fix/calendar-by-round`). **Rien n'est poussé.**

## Terminé
B1 → B21 et FR-a → FR-d (voir [BACKLOG.md](BACKLOG.md), [REVIEW_LOG.md](REVIEW_LOG.md)).
Tests : **149 passés, 0 avertissement**, ~6 s, hors ligne (base : 26 tests, 15 avertissements).
Installation propre vérifiée sous Python 3.13 ; application vérifiée dans un navigateur (Jolpica réel, Monaco 2024).

## Mesures (même jeu : Jolpica Monaco 2024, 1 237 tours)

| Mesure | Avant | Après |
|---|---|---|
| `prepare_laps` | 8,5 ms | 11,8 ms (validation ajoutée) |
| `race_summary` | 20,2 ms | 24,6 ms |
| `cumulative_gap` | 20,1 ms | 24,0 ms |
| `pace_difference` (nouveau, 2 000 tirages) | — | 16,6 ms |
| Rendu AppTest démo : 1er run / Rythme | 363 / 127 ms | 382 / 156 ms |

## Non fait / limites
- **Revue finale contradictoire Codex interrompue** (crédits épuisés) : à relancer (`docs/ai/HANDOFF.md`).
- Mode FastF1 non testé avec un vrai compte F1 TV (tests sur doubles uniquement) ; CX-13 non mesuré.
- CI définie mais jamais exécutée (pas de push).
- Quota horaire Jolpica atteint pendant les vérifications : chargement 2026 manche 2 non revérifié en ligne après la dernière modification.

## Prochaine action concrète
Relancer une revue Codex de `3e2226f..main` quand les crédits seront disponibles, puis pousser après accord du propriétaire.
