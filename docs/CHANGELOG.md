# Changelog

Format : [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/). Détail narratif : [Obsidian/Journal des changements.md](Obsidian/Journal%20des%20changements.md).

## [1.3.0] — 2026-12-20

### Ajouté
- Source **OpenF1** (gratuite, 2023+) : tours, secteurs, pneus, arrêts, positions, classement officiel, tours propres via les messages de course, télémétrie. Premier chargement ~4 s au lieu de ~9 s.
- Écart cumulé mesuré à la ligne par horodatage quand la source le permet.

### Corrigé
- Artefacts de packaging (`egg-info`) retirés du suivi Git.

## [1.2.0] — 2026-12-20

### Corrigé
- Course chargée par (saison, manche) : plus de mauvaise course (Barcelone/Madrid 2026) ni de São Paulo introuvable.
- FastF1 : pilotes classés sans tour conservés, tours générés exclus, temps officiel pour l'écart final.
- Temps total jamais affiché si un tour manque ; doublons, valeurs invalides et types filtrés ; `0:60.000`.
- Zones de gain qui conservent l'écart total ; qualifications sans écart cumulé ni tours de retard négatifs.
- Drapeaux booléens stricts (sémantique pandas 3) ; cache au schéma inattendu rechargé.
- KPI sans mesure valide ; flèche verte trompeuse ; graphique écrasé par un tour de drapeau rouge.

### Ajouté
- Calendrier Jolpica en ligne et saisons 1996 → année en cours ; instantané hors ligne et script de mise à jour.
- Positions tour par tour ; significativité bootstrap de l'écart de rythme.
- Paquet installable, dépendances bornées, `requirements.lock`, CI GitHub Actions.

### Modifié
- Cache JSON dédié (30 j saisons passées), nouvelle tentative sur HTTP 429, télémétrie mise en cache par pilote, panneau de connexion rafraîchi seulement en attente, libellés en français, coéquipiers distinguables.
