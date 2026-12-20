# Backlog priorisé

Fusion de [CLAUDE_AUDIT.md](CLAUDE_AUDIT.md) (C-n) et [CODEX_AUDIT.md](CODEX_AUDIT.md) (CX-n).
Statut : ✅ fait · 🔄 en cours · ⏸ reporté (justification).

## Arbitrage des désaccords

| Sujet | Claude | Codex | Arbitrage (preuve) |
|---|---|---|---|
| Calendrier / résolution par nom | P0 | P2 (CX-12), « aucun P0 établi » | **P0** : Codex n'avait pas de réseau. Mesure en ligne : 2026 « Spanish GP (Barcelona) » charge Madrid ; São Paulo introuvable 2024-2026. |
| Cache pickle FastF1 (CX-7) | — | P1 | **P3** : exploiter suppose un accès en écriture au dossier de l'utilisateur, qui donne déjà l'exécution de code. Correctif peu coûteux retenu (dossier créé en 0700). |
| Performance | aucun chantier | CX-13 rechargement session télémétrie | **⏸** : non mesurable sans abonnement F1 TV ; le cache par pilote existe déjà. Documenté. |
| Qualifs/essais traités comme une course (CX-3) | non vu | P2 | **P2 confirmé** : `LapsBehind` négatif reproduit. |
| Marqueurs sur tous les graphiques (test Codex) | non | oui | **Claude** : la télémétrie compte des centaines de points par tour, les marqueurs masquent la courbe. Test restreint aux graphiques par tour. |

## Tâches

| Id | Prio | Problème → solution | Agent | Statut |
|---|---|---|---|---|
| B1 | P0 | C1/C2/C3/CX-12 : course identifiée par manche, calendrier Jolpica en ligne + instantané | Claude | ✅ `5710a8d` |
| B2 | P1 | C4/CX-17 : module `cache.py`, fin du cycle d'import | Claude | ✅ `5710a8d` |
| B3 | P1 | 429 Jolpica : nouvelle tentative bornée (`Retry-After` plafonné) | Claude | ✅ `5710a8d` |
| B4 | P2 | C7 : drapeaux booléens stricts (sémantique pandas 3) | Claude | ✅ `2e0b41e` |
| B5 | P2 | C6 : panneau compte F1 rafraîchi seulement pendant une connexion | Claude | ✅ `5710a8d` |
| B6 | P1 | CX-4/CX-5/CX-16 : validation des tours (doublons, types, non-finis), temps total indisponible si incomplet, format `0:60.000` | Codex | ✅ |
| B7 | P2 | CX-3 : synthèse propre aux qualifications/essais | Codex (calcul) + Claude (UI) | ✅ |
| B8 | P2 | CX-11 : zones de gain qui conservent l'écart total | Codex | ✅ |
| B9 | P3 | C10/C11/C12/CX-15 : coéquipiers distinguables, marqueurs d'arrêt visibles, libellés français | Codex | ✅ |
| B10 | P1 | CX-1/CX-2 : FastF1 — tous les classés conservés, tours générés exclus, temps officiel | Claude | ✅ |
| B11 | P2 | CX-6 : entrée de cache valide JSON mais schéma inattendu = absence | Claude | ✅ |
| B12 | P2 | CX-10/C5 : télémétrie — pilotes manquants affichés, échec non mis en cache | Claude | ✅ |
| B13 | P3 | CX-14 : KPI « Indisponible » sans mesure valide | Claude | ✅ |
| B14 | P1 | C14/CX-8/CX-9 : `[project]`, dépendances bornées, `requests` déclaré, dev séparé, CI GitHub Actions | Claude | ✅ |
| B15 | P4 | Positions tour par tour (donnée Jolpica déjà chargée, jamais affichée) | Codex (graphique) + Claude (UI) | ✅ |
| B16 | P4 | Écart de rythme : intervalle de confiance bootstrap | Codex (calcul) + Claude (UI) | ✅ |
| B17 | P3 | CX-7 : dossier de cache créé en 0700 | Claude | ✅ |
| — | ⏸ | CX-13 performance télémétrie FastF1 | — | non mesurable sans compte |
| — | ⏸ | Idées Codex 1, 2, 4, 5 (estimateur comparable, undercut, timestamps, alignement par secteurs) | — | demandent FastF1 authentifié pour être évaluées |

## Ajouts en cours de route (vérification visuelle)

| Id | Prio | Problème → solution | Agent | Statut |
|---|---|---|---|---|
| B18 | P3 | Monaco 2024 : tour 1 ≈ 2 500 s (drapeau rouge) écrase le graphique → axe borné, tours hors échelle comptés | Claude | ✅ |
| B19 | P3 | KPI : chrono affiché comme « delta » avec flèche verte → texte « PILOTE · temps » | Claude | ✅ |
| B20 | P3 | En-têtes du tableau de synthèse en anglais → français | Claude | ✅ |
| B21 | P4 | Positions FastF1 jetées par le normaliseur → conservées | Claude | ✅ |
