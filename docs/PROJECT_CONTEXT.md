# Contexte du projet

**But** : tableau de bord Streamlit d'analyse de course F1 (rythme, écarts, stratégie, télémétrie), destiné à un portfolio et à un usage personnel local. Analyse **après session**, pas temps réel.

**Principe directeur** : ne jamais présenter une donnée absente ou incertaine comme observée. Les limites sont affichées dans l'interface et le rapport.

**Sources**
- Jolpica (gratuit, défaut) : résultats, temps au tour (1996+), arrêts, positions. Pas de drapeaux, pneus, secteurs ni télémétrie.
- FastF1 (compte F1 TV) : tours propres, pneus, secteurs, télémétrie (2018+).
- Démo : données synthétiques déterministes, indépendantes du circuit.

**Contraintes** : Python ≥ 3.11 ; quota Jolpica (rafales et horaire) ; connexion F1 partagée par l'instance locale (pas de multi-utilisateur) ; tests entièrement hors ligne.

**Langue** : interface et documentation en français ; code et commentaires en anglais.

Voir aussi : [ARCHITECTURE.md](ARCHITECTURE.md), [TECHNICAL_DECISIONS.md](TECHNICAL_DECISIONS.md), [ai/CURRENT_STATE.md](ai/CURRENT_STATE.md).
