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
