# Architecture

`app/dashboard.py` orchestre les filtres et les vues Streamlit. Les transformations restent dans des modules Python testables sans serveur. Référence technique détaillée : `docs/ARCHITECTURE.md`.

1. `schedule.py` propose les saisons selon la source et charge le calendrier Jolpica, avec une copie embarquée (`data/calendar_fallback.json`) hors ligne.
2. `jolpica.py` interroge l’API gratuite par **saison et manche** : résultats, tours paginés, arrêts.
3. `data_loader.py` route les sources, charge FastF1 et fusionne le classement officiel (pilotes sans tour, temps officiels).
4. `cache.py` conserve les données préparées en JSON, avec écriture atomique et durée de validité selon la saison.
5. `sample_data.py` produit une démonstration reproductible, identique quel que soit le circuit.
6. `metrics.py` valide les tours, filtre le rythme, produit les synthèses (course ou séance) et les écarts.
7. `stats.py` estime l’incertitude de l’écart de rythme par bootstrap.
8. `comparison.py` aligne la télémétrie par distance, découpe l’écart en zones et calcule un scénario d’arrêt.
9. `plots.py` produit les graphiques Plotly (couleurs d’équipe, styles par coéquipier).
10. `report.py` construit un HTML autonome avec Plotly embarqué et les métadonnées échappées.

Seule la section sélectionnée est calculée. Le cache mémoire Streamlit est borné en nombre d’entrées et en durée.
