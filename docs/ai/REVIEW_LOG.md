# Journal des revues

## R1 · Audits indépendants (2026-12-20)
- Codex a audité en lecture seule **avant** de voir l'audit Claude (fichier retiré du dépôt pendant son audit). Codex sans réseau ; Claude avec.
- Désaccords tranchés par expérience : voir [BACKLOG.md](BACKLOG.md#arbitrage-des-désaccords).
- Constats Codex reproduits par Claude avant acceptation : CX-4 (`2:02.000` avec un tour manquant), CX-5 (doublon → +60 s), CX-11 (zones = 1,96 s pour 2 s), CX-16 (`0:60.000`), existence de `FastF1Generated` et `results.Laps` dans FastF1 3.9.

## R2 · Revue par Claude des implémentations Codex
- Tâche A (`metrics`, `comparison`, `stats`) : acceptée. Remarques corrigées à l'intégration : constante `{"Race","Sprint"}` dupliquée → `config.RACE_LIKE_SESSIONS` ; arrondi d'affichage des zones déplacé dans l'interface.
- Tâche B (`plots`) : acceptée avec une correction — marqueurs forcés sur la télémétrie (illisible) → `markers=False`. Le test Codex correspondant a été restreint aux graphiques par tour, décision consignée ci-dessus (ce n'est pas un affaiblissement : l'assertion reste exacte pour chaque type de graphique).
- Les deux tâches ont respecté le périmètre de fichiers imposé (vérifié par `git status`).

## R3 · Vérification visuelle (navigateur, Jolpica réel, Monaco 2024)
- Calendrier en ligne, classement conforme au résultat officiel, positions, tableau de significativité (ALO vs ALB : +0,417 s, IC [−0,043 ; +1,158] → non distinguable).
- Défauts trouvés puis corrigés : B18, B19, B20.

## R4 · Revue finale contradictoire (Codex) — **interrompue**
- Codex a lancé la revue de `main...fix/calendar-by-round` puis s'est arrêté : « Your workspace is out of credits ». Aucun rapport final n'a été produit.
- Avant l'arrêt, Codex avait confirmé quatre défauts (vérifications en mémoire). **Tous reproduits par Claude puis corrigés avec test** :
  - FR-a : un non-partant choisi comme référence faisait planter la vue générale et le rapport → message explicite.
  - FR-b : en qualifications, le classement ignorait la position officielle (un P16 pouvait passer devant le poleman) → classement officiel d'abord. Ce défaut venait de ma consigne A4 ; les tests Codex qui l'encodaient ont été mis à jour, raison consignée.
  - FR-c : temps officiels FastF1 absents → écarts supprimés alors que le chronométrage observé était complet → repli sur le chronométrage observé, sans jamais mélanger les deux.
  - FR-d : la télémétrie par pilote (B12) rechargeait la session FastF1 une fois par pilote → un chargement groupé ; un résultat partiel n'est pas mis en cache mémoire et seuls les pilotes manquants sont rechargés (cache disque par pilote).
- Claude a complété la revue sur le reste de la liste (documentation vs code, saisons anciennes) : libellés de pilotes sans code avant ~2010 (`damon_hill` → `D. Hill`), tableaux du rapport et des relais en colonnes internes anglaises → français.
- **Limite** : la revue contradictoire complète par un second agent reste à refaire quand les crédits Codex seront disponibles.
