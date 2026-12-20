# Décisions techniques

Format court : contexte → décision → conséquences. Les plus récentes en bas.

## TD-1 · Identifier une course par `(saison, manche)`, pas par son nom

- **Contexte** : les noms varient selon la source et l'année (`São Paulo` / `Sao Paulo`, `Spanish Grand Prix` désignant Madrid en 2026). La résolution par nom chargeait silencieusement la mauvaise course.
- **Décision** : `SessionRequest.round` porte la manche ; Jolpica (`/{saison}/{manche}/…`) et FastF1 (`get_session(saison, manche, …)`) sont adressés par manche. La résolution par nom ne subsiste qu'en secours, insensible aux accents, et refuse une localité ambiguë.
- **Conséquences** : clés de cache par manche (`CACHE_VERSION = v3` invalide les anciennes entrées).

## TD-2 · Calendrier : Jolpica en ligne, instantané JSON hors ligne

- **Contexte** : 200 lignes de calendriers codés en dur, faux dès qu'une manche est annulée (2026), sans saison suivante.
- **Décision** : `schedule.load_calendar()` interroge Jolpica (cache disque) et retombe sur `src/f1_analysis/data/calendar_fallback.json`, généré par `scripts/update_calendar.py`. Saisons Jolpica : 1996 → année courante (premiers temps au tour en 1996, mesuré : 0 tour en 1995, 1 044 en 1996 manche 5). FastF1 : 2018 → année courante.
- **Conséquences** : aucune modification de code requise au changement d'année ; l'interface signale un calendrier hors ligne.

## TD-3 · Cache JSON dédié, TTL selon l'ancienneté

- **Décision** : module `cache.py` (JSON uniquement, jamais pickle ; écriture atomique ; erreurs journalisées). TTL 30 jours pour les saisons passées (données immuables), 6 h pour la saison en cours.
- **Conséquences** : supprime le cycle d'import `data_loader` ↔ `jolpica` et les imports de fonctions privées ; moins de requêtes soumises au quota Jolpica.

## TD-4 · Pas de chantier de performance

- **Contexte** : mesures initiales — `race_summary` 20 ms sur 1 237 tours réels, rendu d'une section ≤ 0,3 s.
- **Décision** : aucune optimisation ; la complexité ajoutée ne serait pas justifiée. Seule correction : le panneau compte F1 ne se rafraîchit plus toutes les 2 s en permanence, uniquement pendant une connexion en attente.
