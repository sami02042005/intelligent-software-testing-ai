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
