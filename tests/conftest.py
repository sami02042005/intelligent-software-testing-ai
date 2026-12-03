"""Fixtures partagées des tests unitaires (aucun navigateur requis)."""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from istai.database.connection import connect, init_db
from istai.database.seed import seed_demo_data


@pytest.fixture()
def platform_db(tmp_path: Path) -> sqlite3.Connection:
    """Base de plateforme isolée, remplie avec les données de démonstration."""
    db_path = tmp_path / "platform.db"
    init_db(db_path)
    conn = connect(db_path)
    seed_demo_data(conn, force=True)
    conn.commit()
    yield conn
    conn.close()


@pytest.fixture()
def empty_platform_db(tmp_path: Path) -> sqlite3.Connection:
    """Base de plateforme vide (schéma seul)."""
    db_path = tmp_path / "empty.db"
    init_db(db_path)
    conn = connect(db_path)
    yield conn
    conn.close()


@pytest.fixture()
def fake_gemini():
    """Faux endpoint Gemini local, piloté par le VRAI SDK google-genai."""
    from tests.gemini_fake_server import FakeGeminiServer

    server = FakeGeminiServer().start()
    try:
        yield server
    finally:
        server.stop()
