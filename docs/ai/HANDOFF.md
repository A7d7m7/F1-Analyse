# Passation

Pour reprendre le projet après une interruption :

1. Lire [CURRENT_STATE.md](CURRENT_STATE.md) (état, prochaine action), puis [BACKLOG.md](BACKLOG.md).
2. Environnement : `python -m venv .venv && .venv/bin/pip install -e ".[dev]"` (Python ≥ 3.11), puis `.venv/bin/python -m pytest`.
3. Lancer : `.venv/bin/python -m streamlit run app/dashboard.py`.
4. Mettre à jour les calendriers embarqués une fois par an : `python scripts/update_calendar.py` (respecte le quota Jolpica, ~1 min).
5. Collaboration avec Codex : `codex exec -s workspace-write -C <worktree> "<consigne>" < /dev/null` — **fermer stdin**, sinon Codex attend indéfiniment. Les consignes utilisées sont dans [specs/](specs/). Donner à Codex un périmètre de fichiers explicite et travailler dans des worktrees séparés.

Pièges connus :
- Jolpica limite les rafales : un chargement à froid enchaîne ~18 requêtes. Ne pas réduire `REQUEST_PAUSE_SECONDS`.
- Les noms de Grand Prix changent d'une source et d'une année à l'autre : toujours passer `round`.
- `CACHE_VERSION` (cache.py) doit être incrémenté si le format des tables préparées change.
