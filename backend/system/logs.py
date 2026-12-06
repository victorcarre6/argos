"""Journalisation locale des flux Argos."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path

LOG_DIR = Path(os.environ.get("LOG_DIR", "/var/log/app"))
STREAMS = ("api", "collect", "telegram")
_FORMATTER = logging.Formatter(
    "%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S%z",
)


def configure_logging() -> None:
    """Ouvre un fichier par flux logique ; sans répertoire accessible, reste sur stderr."""
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
    except OSError:
        logging.basicConfig(level=logging.INFO)
        return
    for stream in STREAMS:
        logger = logging.getLogger(stream)
        logger.setLevel(logging.INFO)
        if logger.handlers:
            continue
        try:
            handler = RotatingFileHandler(
                LOG_DIR / f"{stream}.log",
                maxBytes=5 * 1024 * 1024,
                backupCount=3,
                encoding="utf-8",
            )
        except OSError:
            logging.basicConfig(level=logging.INFO)
            continue
        logger.propagate = False
        handler.setFormatter(_FORMATTER)
        logger.addHandler(handler)
