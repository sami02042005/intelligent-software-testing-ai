"""Journalisation de la plateforme.

Un fichier ``data/logs/platform.log`` conserve les détails techniques
(utile pour diagnostiquer un appel Gemini), tandis que la console reste
lisible. Les erreurs affichées à l'utilisateur sont toujours des messages
français courts ; la pile complète va dans le journal.
"""
from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

_CONFIGURED = False
LOG_DIR = Path(__file__).resolve().parent.parent / "data" / "logs"
LOG_FILE = LOG_DIR / "platform.log"


def configure_logging(level: int = logging.INFO) -> None:
    """Configure une seule fois la racine des journaux."""
    global _CONFIGURED
    if _CONFIGURED:
        return
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
    )

    file_handler = RotatingFileHandler(LOG_FILE, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    file_handler.setFormatter(formatter)
    file_handler.setLevel(logging.DEBUG)

    console = logging.StreamHandler()
    console.setFormatter(formatter)
    console.setLevel(level)

    root = logging.getLogger("istai")
    if not root.handlers:
        root.addHandler(file_handler)
        root.addHandler(console)
    root.setLevel(logging.DEBUG)
    root.propagate = False
    _CONFIGURED = True


def get_logger(name: str) -> logging.Logger:
    """Retourne un journal enfant de ``istai`` (configuration paresseuse)."""
    configure_logging()
    return logging.getLogger(f"istai.{name}")
