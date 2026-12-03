"""Paramètres partagés, chargés depuis les variables d'environnement.

Le fichier .env est lu s'il existe. Aucune clé n'est codée en dur.
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _path_from_env(name: str, default: str) -> Path:
    raw = os.getenv(name, default)
    path = Path(raw)
    if not path.is_absolute():
        path = BASE_DIR / path
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


PLATFORM_DB_PATH = _path_from_env("PLATFORM_DB_PATH", "data/platform.db")
TODO_DB_PATH = _path_from_env("TODO_DB_PATH", "data/todo.db")

TARGET_APP_HOST = os.getenv("TARGET_APP_HOST", "127.0.0.1")
TARGET_APP_PORT = int(os.getenv("TARGET_APP_PORT", "5000"))
TARGET_BASE_URL = os.getenv("TARGET_BASE_URL", f"http://127.0.0.1:{TARGET_APP_PORT}")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash").strip()


def _int_from_env(name: str, default: int, minimum: int = 1) -> int:
    try:
        return max(minimum, int(os.getenv(name, str(default))))
    except (TypeError, ValueError):
        return default


def _float_from_env(name: str, default: float, minimum: float = 1.0) -> float:
    try:
        return max(minimum, float(os.getenv(name, str(default))))
    except (TypeError, ValueError):
        return default


#: Délai maximal d'un appel Gemini (secondes). Le SDK n'applique aucun délai par défaut.
GEMINI_TIMEOUT_SECONDS = _float_from_env("GEMINI_TIMEOUT_SECONDS", 180.0, 10.0)
#: Nombre total de tentatives (1 = aucune reprise) pour les erreurs transitoires.
GEMINI_MAX_ATTEMPTS = _int_from_env("GEMINI_MAX_ATTEMPTS", 3, 1)
#: Budget de tokens de sortie (0 = laisser la valeur du modèle).
GEMINI_MAX_OUTPUT_TOKENS = _int_from_env("GEMINI_MAX_OUTPUT_TOKENS", 0, 0)

#: Sortie structurée : ``auto`` (schéma envoyé puis désactivé si l'API le refuse),
#: ``on`` (toujours) ou ``off``.
GEMINI_RESPONSE_SCHEMA = os.getenv("GEMINI_RESPONSE_SCHEMA", "auto").strip().lower()

SELENIUM_BROWSER = os.getenv("SELENIUM_BROWSER", "chrome").strip().lower()
SELENIUM_HEADLESS = os.getenv("SELENIUM_HEADLESS", "true").strip().lower() in {"1", "true", "yes", "on"}

EXPORTS_DIR = BASE_DIR / "istai" / "exports"
EXPORTS_DIR.mkdir(parents=True, exist_ok=True)

SUITES = {
    "functional": "Tests fonctionnels",
    "cross_browser": "Tests cross-browser",
    "responsive": "Tests responsive design",
    "performance": "Tests de performance et robustesse",
}

BROWSERS = ("chrome", "firefox")
VIEWPORTS = {
    "mobile": (375, 667),
    "tablet": (768, 1024),
    "desktop": (1366, 768),
}

TEST_CASE_STATUSES = ("generated", "validated", "rejected", "obsolete")
