"""Local JSON cache for prepared data.

JSON only (never pickle): a cache file can be read without executing code.
Writes are atomic so an interrupted run never leaves a half-written file.
"""
from __future__ import annotations

from datetime import date
from hashlib import sha256
from io import StringIO
import json
import logging
import os
from pathlib import Path
import tempfile
import time
from typing import Any

import pandas as pd

from f1_analysis import config

logger = logging.getLogger(__name__)

CACHE_VERSION = "v3"
RECENT_TTL_SECONDS = 6 * 3600
ARCHIVE_TTL_SECONDS = 30 * 24 * 3600


def ttl_for_season(season: int, today: date | None = None) -> int:
    """Past seasons are immutable: keep them longer than the current one."""
    current_year = (today or date.today()).year
    return ARCHIVE_TTL_SECONDS if season < current_year else RECENT_TTL_SECONDS


def ensure_private_dir(directory: Path) -> None:
    """Create cache folders readable by the current user only.

    FastF1 stores its own HTTP cache with pickle in ``CACHE_DIR``: other local
    accounts must not be able to plant files there. Existing folders are left
    as they are (they may be shared on purpose).
    """
    for folder in reversed([directory, *directory.parents]):
        if not folder.exists():
            folder.mkdir(mode=0o700, exist_ok=True)


def cache_path(*key: object) -> Path:
    digest = sha256(json.dumps([CACHE_VERSION, *key], default=str).encode()).hexdigest()
    return config.CACHE_DIR / "prepared" / f"{digest}.json"


def read_json(key: tuple[object, ...], ttl_seconds: int) -> Any | None:
    path = cache_path(*key)
    try:
        if time.time() - path.stat().st_mtime > ttl_seconds:
            return None
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        logger.warning("Cache illisible ignoré (%s) : %s", path.name, exc)
        return None


def write_json(key: tuple[object, ...], payload: Any) -> None:
    path = cache_path(*key)
    temporary: Path | None = None
    try:
        ensure_private_dir(path.parent)
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, suffix=".tmp", delete=False
        ) as handle:
            temporary = Path(handle.name)
            json.dump(payload, handle, ensure_ascii=False)
        os.replace(temporary, path)
        temporary = None
    except OSError as exc:
        # Persisting the cache must never prevent showing data that loaded fine.
        logger.warning("Écriture du cache impossible (%s) : %s", path.name, exc)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def read_frame(
    key: tuple[object, ...],
    ttl_seconds: int,
    required_columns: frozenset[str] = frozenset(),
) -> tuple[pd.DataFrame, dict[str, Any]] | None:
    """Cached frame, or None when absent, expired, unreadable or of another schema."""
    payload = read_json(key, ttl_seconds)
    if payload is None:
        return None
    try:
        frame = pd.read_json(StringIO(payload["frame"]), orient="table")
        metadata = payload["metadata"]
    except (KeyError, TypeError, ValueError) as exc:
        logger.warning("Cache de données invalide ignoré : %s", exc)
        return None
    missing = required_columns - set(frame.columns)
    if missing or not isinstance(metadata, dict):
        logger.warning("Cache au schéma inattendu ignoré (colonnes manquantes : %s)", sorted(missing))
        return None
    return frame, metadata


def write_frame(key: tuple[object, ...], frame: pd.DataFrame, metadata: dict[str, Any]) -> None:
    write_json(key, {"frame": frame.to_json(orient="table", index=False), "metadata": metadata})
