# F1 Race Strategy Analytics

[![CI](https://github.com/A7d7m7/F1-Analyse/actions/workflows/ci.yml/badge.svg)](https://github.com/A7d7m7/F1-Analyse/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%20%7C%203.13%20%7C%203.14-blue)

**Comprendre la performance en Formule 1 à travers les données.**

Un dashboard interactif pour comparer les pilotes, explorer leur rythme en course et replacer leurs performances dans leur contexte : arrêts aux stands, relais et télémétrie selon la source disponible.

Développé en **Python** avec **Streamlit**, **pandas**, **NumPy** et **Plotly**, le projet associe visualisation, intégration d’API et calculs statistiques. Deux sources **gratuites et sans compte** : **Jolpica** (par défaut, courses depuis 1996) et **OpenF1** (2023 et après, avec pneus, secteurs et télémétrie). Une démonstration locale fonctionne sans réseau, et FastF1 donne accès aux archives détaillées avec un abonnement F1 TV.

[Prise en main](#prise-en-main) · [Fonctionnalités](#fonctionnalités) · [Sources de données](#sources-de-données) · [Méthodologie](#méthodologie-et-limites) · [Architecture](#architecture) · [Tests](#tests) · [Dépannage](#dépannage)

## Pourquoi ce projet ?

Un classement final indique qui termine devant. Il explique moins facilement comment une course s’est construite.

Ce projet permet d’explorer plusieurs questions :

- Quel pilote maintient le rythme le plus régulier ?
- À quels moments les écarts se creusent-ils ?
- Comment les arrêts influencent-ils les temps observés ?
- Où un pilote gagne-t-il du temps sur un tour rapide, lorsque la télémétrie est disponible ?

L’objectif est de rendre ces analyses accessibles tout en distinguant **les observations, les estimations et les données indisponibles**.

## Fonctionnalités

### Comparer les performances

Sélection de la saison, du Grand Prix et des pilotes, puis consultation des résultats, du nombre de tours, du meilleur chrono et du rythme médian. Le classement privilégie les résultats officiels ; les retards en tours sont distingués des écarts en secondes.

### Explorer le rythme et les écarts

Graphiques interactifs des temps au tour, médiane mobile, écarts cumulés et **positions tour par tour**. Les entrées et sorties des stands sont identifiées, les trous de chronométrage ne sont pas extrapolés et un tour aberrant (drapeau rouge) ne rend plus le graphique illisible : il est signalé hors échelle.

Un tableau répond à la question « **l’écart de rythme est-il réel ou du bruit ?** » : différence des médianes par rapport au pilote de référence, avec un intervalle de confiance bootstrap à 95 % et un verdict explicite (« Plus rapide », « Plus lent » ou « Non distinguable »).

En qualifications et en essais, chaque tour est une tentative indépendante : le classement se fait au meilleur tour propre, sans écart cumulé ni tour de retard.

### Examiner les arrêts et les stratégies

Avec Jolpica, affichage des tours d’arrêt et des durées enregistrées. Avec OpenF1, FastF1 ou la démo, accès supplémentaire aux gommes, aux relais (y compris l’âge des pneus montés) et à une estimation de la variation des temps par relais.

### Approfondir avec la télémétrie

Avec OpenF1 (gratuit), FastF1 ou la démo : comparaison de la vitesse, de l’accélérateur, du freinage, du régime moteur, des rapports et du DRS. Un alignement par distance permet de visualiser l’écart temporel et les portions où un pilote gagne du temps.

### Explorer un scénario alternatif

Un modèle pédagogique permet d’avancer ou de retarder un arrêt et d’observer l’effet théorique d’une dégradation linéaire des pneus. Ses hypothèses et ses limites sont affichées dans l’interface. Cette fonction est désactivée avec Jolpica.

### Partager les résultats

Tableau de lecture en français, chronos formatés, filtre par pilote, vue technique complète, export CSV et génération d’un **rapport HTML autonome** contenant graphiques, statistiques et constats calculés.

## Sources de données

| Capacité | Jolpica · gratuit | OpenF1 · gratuit | FastF1 · détaillé | Démo locale |
|---|---|---|---|---|
| Compte requis | Non | Non | F1 TV pour les archives | Non |
| Saisons | 1996 → année en cours | 2023 → année en cours | 2018 → année en cours | Indépendante du calendrier |
| Premier chargement d’une course (mesuré) | ~9 s | ~4 s | Variable | Immédiat |
| Données | Réelles | Réelles | Réelles, selon disponibilité | Synthétiques |
| Sessions | Course | Course, qualifications, sprint, essais | Course, qualifications, sprint, essais | Exploration de l’interface |
| Résultats et temps au tour | Oui | Oui | Oui | Générés |
| Positions tour par tour | Oui | Oui | Oui (course, sprint) | Non |
| Rythme | Hors stands, sans validation SC/VSC | Hors SC, VSC, drapeau rouge et tours supprimés | Tours propres (TrackStatus = 1) | Indicateurs simulés |
| Arrêts | Tours et durées enregistrées | Tours et durée d’immobilisation | Tours de stands | Simulés |
| Pneus et relais | Indisponibles | Oui | Oui | Simulés |
| Secteurs et télémétrie | Indisponibles | Oui (≈ 3,7 Hz) | Oui | Simulés |
| Simulation pédagogique | Désactivée | Course et sprint | Course et sprint | Course et sprint |
| Exports CSV et HTML | Oui | Oui | Oui | Oui |

**Jolpica et OpenF1 suffisent pour démarrer gratuitement.** OpenF1 est plus rapide et plus riche (pneus, secteurs, télémétrie), mais ne couvre que 2023 et après. Avec OpenF1, l’écart cumulé se mesure à la ligne grâce aux horodatages de début de tour : un tour sans durée (drapeau rouge) n’interrompt pas la série. Les drapeaux jaunes locaux ne sont pas filtrés du rythme. Les fonctions qui nécessitent des données absentes affichent une explication ; elles ne sont pas alimentées avec des données inventées.

La démo produit les mêmes performances synthétiques quel que soit le circuit sélectionné. Elle sert à explorer l’application, pas à analyser le Grand Prix affiché.

## Prise en main

### Prérequis

- Python **3.11 ou supérieur** (exigence de Streamlit) et `pip` ;
- une connexion Internet pour les sources réelles ;
- un navigateur web.

Les commandes ci-dessous utilisent un environnement virtuel pour isoler les dépendances.

### 1. Récupérer le projet

```bash
git clone https://github.com/A7d7m7/F1-Analyse.git
cd F1-Analyse
```

### 2. Créer et activer l’environnement

**Linux / macOS**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

**Windows · PowerShell**

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Sur Kali, Debian ou Ubuntu récents, installer sans environnement virtuel provoque l’erreur `externally-managed-environment` : c’est voulu par le système. Activer `.venv` (ou appeler directement `.venv/bin/pip` et `.venv/bin/python`), ne pas utiliser `--break-system-packages`.

### 3. Installer et lancer

```bash
python -m pip install -r requirements.txt
python -m streamlit run app/dashboard.py
```

Variantes : `pip install -r requirements-dev.txt` ajoute pytest ; `pip install -e ".[dev]"` installe le paquet `f1_analysis` ; `pip install -r requirements.lock` reproduit l’environnement vérifié (Python 3.14).

Ouvrir [localhost:8501](http://localhost:8501). Pour arrêter le serveur, utiliser `Ctrl+C` dans le terminal.

### Premier parcours conseillé

1. Garder la source **Jolpica** et sélectionner **2024 → Monaco Grand Prix → Race**.
2. Choisir deux pilotes et un pilote de référence.
3. Explorer **Vue générale** (écarts, positions), puis **Rythme** (significativité de l’écart).
4. Passer à **OpenF1** sur la même course : **Stratégie** affiche les pneus, **Télémétrie** compare vitesse et freinage, **Simulation** déplace un arrêt.
5. Dans **Données et rapport**, préparer puis télécharger le rapport HTML.

Le premier chargement d’une course prend quelques secondes (~4 s avec OpenF1, ~9 s avec Jolpica) ; les suivants sont instantanés grâce au cache local.

Une course future ou dont les résultats ne sont pas encore publiés affiche un message explicite.

## Connexion optionnelle à FastF1

L’accès aux archives détaillées F1 nécessite une authentification avec un abonnement F1 TV approprié. Le [mainteneur de FastF1 décrit ce changement d’accès](https://github.com/theOehrly/Fast-F1/issues/978).

Dans la barre latérale :

1. Ouvrir **Connexion au compte F1**.
2. Cliquer sur **Se connecter à F1 TV**, puis ouvrir le lien proposé.
3. Suivre le parcours navigateur FastF1, qui utilise une extension.
4. Après connexion, cliquer sur **Utiliser FastF1**.

Une alternative est disponible dans le terminal, avec l’environnement virtuel activé :

```bash
python -m fastf1 auth f1tv --authenticate
```

Le panneau permet aussi d’annuler la connexion ou de se déconnecter. Le dashboard ne demande pas le mot de passe dans ses widgets ; FastF1 gère le jeton sur la machine locale.

> La connexion F1 est partagée par cette instance locale. Ce mécanisme n’est pas une gestion de comptes séparés pour un déploiement public multi-utilisateur.

## Méthodologie et limites

### Identification des courses

Une course est identifiée par **(saison, manche)**, jamais par son nom : les noms varient selon les sources et les années (« São Paulo » / « Sao Paulo », « Spanish Grand Prix » désignant Madrid en 2026). Le calendrier vient de Jolpica ; hors ligne, une copie embarquée prend le relais et l’interface le signale.

### Classement et écarts

Les résultats officiels sont prioritaires. À défaut, l’ordre indicatif repose sur le nombre de tours parcourus puis le temps cumulé. Un pilote ayant parcouru moins de tours ne passe donc pas devant simplement parce que son temps total est plus court.

Les écarts cumulés comparent **un même numéro de tour** : ils ne représentent pas un intervalle en direct. Les données manquantes interrompent les comparaisons et un temps total n’est jamais affiché si un tour manque. Avec OpenF1, l’écart est mesuré à la ligne grâce à l’heure de début de chaque tour : un tour sans durée (drapeau rouge) n’interrompt pas la série. L’écart final utilise les temps officiels (pénalités incluses) lorsqu’ils sont disponibles, avec chacune des trois sources réelles. Les pilotes classés sans aucun tour (non-partants) restent dans le classement.

### Significativité de l’écart de rythme

Intervalle bootstrap percentile à 95 % de la différence des médianes (2 000 rééchantillonnages, graine fixe : résultat reproductible), à partir d’au moins cinq tours de rythme par pilote. Les tours d’un même pilote ne sont pas indépendants (carburant, pneus, trafic) : l’intervalle décrit la variabilité de ces tours, pas une cause.

### Rythme

- **Jolpica** : exclusion du tour d’arrêt et du tour suivant. Sans drapeaux ni statut de suppression, le rythme peut encore inclure Safety Car, VSC et trafic. Aucun tour n’est certifié propre.
- **OpenF1** : exclusion des tours de stands, des tours supprimés par les commissaires (sauf s’ils sont rétablis) et des tours qui chevauchent une période de Safety Car, de VSC ou de drapeau rouge, d’après les messages de la direction de course. Les drapeaux jaunes locaux ne sont pas filtrés.
- **FastF1 et démo** : utilisation des tours avec temps positif, indicateur de précision valide, non supprimés, hors stands et avec statut de piste entièrement vert. Un statut inconnu est exclu.

Ces filtres réduisent certains biais sans rendre identiques les conditions de chaque pilote.

### Arrêts, pneus et simulation

La durée de stands Jolpica peut inclure entrée, sortie ou interruption sous drapeau rouge. Elle n’est ni une perte nette de temps en course ni seulement la durée du changement de pneus.

La pente des temps par relais est une estimation statistique, influencée aussi par le carburant et le trafic. Au moins quatre tours propres sont nécessaires ; ce n’est pas une mesure isolée de l’usure des pneus.

La simulation utilise un rythme médian constant, une dégradation linéaire saisie par l’utilisateur et une perte fixe aux stands. Elle ignore notamment le trafic, le carburant, la météo et les réactions adverses. **Elle ne prédit pas le résultat réel et ne recommande pas une stratégie optimale.**

Les constats du rapport sont calculés à partir des données. Aucun modèle d’intelligence artificielle n’est entraîné dans la version actuelle.

## Performance et cache

- Cache mémoire Streamlit pour les données chargées, avec expiration après une heure.
- Cache JSON des données préparées dans `data/cache/prepared` (jamais de pickle), réutilisable après redémarrage : 30 jours pour les saisons passées, dont les données ne changent plus, 6 heures pour la saison en cours. Une entrée illisible ou d’un autre schéma est rechargée.
- Pagination Jolpica des chronos (100 par page, ~16 pages par course), requêtes espacées, délais réseau bornés et nouvelle tentative brève en cas de limite (HTTP 429).
- OpenF1 : une requête par type de données (~8 par séance) ; télémétrie limitée au meilleur tour de chaque pilote sélectionné, mise en cache par pilote.
- Dossiers de cache créés avec des droits réservés à l’utilisateur : le cache FastF1 utilise pickle.
- Télémétrie FastF1 chargée uniquement dans sa section, avec extraction et cache par pilote : un pilote en échec est nommé et retenté, sans masquer les autres.
- Calcul des vues uniquement lorsqu’elles sont sélectionnées.

Le premier téléchargement télémétrique FastF1 peut rester long : les flux sont récupérés pour la session entière avant extraction des tours utiles. Les fichiers préparés expirés sont remplacés au prochain accès ; aucune purge globale automatique n’est implémentée.

Le projet est destiné à **l’analyse après session**, pas au suivi en temps réel. Les délais dépendent du réseau, des limites API et de la disponibilité des sources.

## Architecture

```text
F1-Analyse/
├── app/
│   └── dashboard.py          # Interface, navigation et filtres
├── src/f1_analysis/
│   ├── jolpica.py            # API gratuite : calendrier, pagination, normalisation
│   ├── openf1.py             # API gratuite 2023+ : tours, pneus, drapeaux, télémétrie
│   ├── data_loader.py        # Routage des sources, FastF1 et classement officiel
│   ├── cache.py              # Cache JSON sur disque (écriture atomique, TTL)
│   ├── metrics.py            # Validation des tours, classements, synthèses
│   ├── stats.py              # Intervalle de confiance de l’écart de rythme
│   ├── comparison.py         # Écarts télémétriques et simulation
│   ├── plots.py              # Graphiques interactifs Plotly
│   ├── report.py             # Rapport HTML autonome
│   ├── f1_auth.py            # Connexion locale au compte F1
│   ├── sample_data.py        # Démonstration reproductible
│   ├── schedule.py           # Saisons et calendriers (Jolpica, secours hors ligne)
│   ├── data/                 # Instantané des calendriers 1996-2026
│   └── config.py             # Paramètres et palettes
├── scripts/update_calendar.py # Régénère l’instantané des calendriers
├── tests/                    # Tests de calculs, intégration simulée et interface
├── docs/
│   ├── Obsidian/             # Méthodes, architecture et journal des évolutions
│   ├── ai/                   # Audits, backlog, état courant et passation
│   └── Guide-presentation.md # Présentation du projet et questions fréquentes
├── .github/workflows/ci.yml  # Tests sur Python 3.11, 3.13 et 3.14
├── .streamlit/config.toml    # Thème de l’application
├── pyproject.toml            # Paquet, dépendances bornées, pytest
└── requirements*.txt / .lock # Exécution, développement, environnement figé
```

La logique de calcul est séparée de l’interface pour pouvoir tester les méthodes sans lancer de serveur web.

## Tests

Avec l’environnement virtuel activé :

```bash
python -m pytest
```

La suite couvre notamment :

- les abandons, les non-partants, les tours générés par FastF1, les pénalités et les données de chronométrage manquantes ou corrompues (doublons, valeurs négatives ou infinies) ;
- la résolution des courses par manche, les calendriers et les noms accentués ;
- OpenF1 : neutralisations (SC, VSC, drapeau rouge), tours supprimés puis rétablis, relais, positions, télémétrie, écart mesuré par horodatage ;
- le filtrage du rythme et le comptage des arrêts ;
- la pagination Jolpica et la gestion des limites de requêtes ;
- la réutilisation, l’expiration et la corruption du cache ;
- l’alignement télémétrique, la conservation de l’écart total par zones et les scénarios de simulation ;
- l’intervalle de confiance de l’écart de rythme ;
- les styles des graphiques (coéquipiers distinguables, marqueurs d’arrêt) ;
- les exports HTML et les vues Streamlit avec `AppTest` ;
- le parcours local de connexion F1, sans identifiants réels.

Les 160 tests fonctionnent **hors ligne** : une fixture bloque le réseau et isole le cache. L’intégration continue les exécute sur Python 3.11, 3.13 et 3.14. Ils ne garantissent pas la disponibilité des API ni la validité d’un abonnement F1 TV. La connexion réelle reste à effectuer par le propriétaire du compte.

## Dépannage

| Symptôme | Cause | Solution |
|---|---|---|
| `externally-managed-environment` à l’installation | `pip` du système utilisé au lieu de celui de `.venv` | `source .venv/bin/activate`, puis relancer l’installation |
| Erreur du type `unexpected keyword argument` après une mise à jour du code | Le serveur Streamlit garde en mémoire l’ancienne version des modules de `src/` | Arrêter le serveur (`Ctrl+C`) et le relancer |
| « Limite Jolpica atteinte » ou « Limite OpenF1 atteinte » | Quota de requêtes de l’API dépassé | Patienter quelques minutes ; les courses déjà chargées restent disponibles |
| « Calendrier hors ligne » dans la barre latérale | Jolpica injoignable | Copie embarquée utilisée ; vérifier la connexion |
| Push refusé (`403` ou `workflow scope`) | Jeton GitHub sans droit d’écriture ou sans droit sur les workflows | Jeton à accès fin : *Contents* et *Workflows* en *Read and write* |

## Compétences mises en pratique

| Domaine | Mise en œuvre |
|---|---|
| Intégration de données | Trois API (Jolpica, OpenF1, FastF1), pagination, limites de débit, normalisation vers un contrat commun |
| Analyse | Agrégations, médianes mobiles, régression linéaire et interpolation |
| Visualisation | Graphiques interactifs, unités explicites et tableaux de lecture |
| Développement Python | Modules séparés, cache et gestion des erreurs |
| Qualité | 160 tests hors ligne, intégration continue, validation sur données réelles, documentation des hypothèses |
| Restitution | Exports CSV, rapport HTML et documentation technique |

## Pistes d’évolution

Ces éléments sont des améliorations envisagées, pas des fonctionnalités disponibles :

- comparer les rythmes à conditions comparables (gomme, âge du pneu, phase de course) avec OpenF1 ou FastF1 ;
- détecter les undercuts et overcuts à partir des positions et des tours d’arrêt ;
- construire un modèle de stratégie par gomme avec hypothèses calibrées et erreur mesurée ;
- publier une démonstration accessible en ligne avec des données adaptées au partage public.

## Documentation et contributions

Le [journal des versions](docs/CHANGELOG.md) résume les évolutions ; l’[architecture technique](docs/ARCHITECTURE.md) décrit le contrat de données commun aux sources. Le dossier [docs/Obsidian](docs/Obsidian/Accueil.md) peut être ouvert comme coffre Obsidian. Il reste également consultable comme ensemble de fichiers Markdown. Le [guide de présentation](docs/Guide-presentation.md) rassemble une présentation courte et les réponses aux questions techniques.

Pour proposer une amélioration ou signaler un problème, ouvrir une [issue](https://github.com/A7d7m7/F1-Analyse/issues) avec la source sélectionnée, la saison, le Grand Prix et les étapes de reproduction. Ne pas joindre de mot de passe, de jeton ou de cookie de connexion.

## Sources et crédits

- [Jolpica F1](https://github.com/jolpica/jolpica-f1) — résultats, temps au tour, arrêts et calendriers.
- [OpenF1](https://openf1.org) — tours, pneus, positions, messages de course et télémétrie (2023+).
- [FastF1](https://github.com/theOehrly/Fast-F1) — accès aux données détaillées F1.
- [Streamlit](https://streamlit.io/) — interface web Python.
- [Plotly](https://plotly.com/python/) — visualisations interactives.
- [pandas](https://pandas.pydata.org/) et [NumPy](https://numpy.org/) — traitement et calcul numérique.

Projet indépendant, non affilié à Formula 1, à la FIA ou aux écuries. Les données restent soumises aux conditions de leurs fournisseurs.
