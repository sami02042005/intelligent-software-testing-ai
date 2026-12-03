"""Persistance des User Stories, critères d'acceptation et règles métier."""
from __future__ import annotations

import sqlite3
from typing import Any, Iterable


def list_user_stories(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return list(conn.execute("SELECT * FROM user_stories ORDER BY id").fetchall())


def get_user_story(conn: sqlite3.Connection, story_id: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM user_stories WHERE id = ?", (story_id,)).fetchone()


def create_user_story(
    conn: sqlite3.Connection,
    story_id: str,
    title: str,
    description: str,
    priority: str,
    requirements_hash: str,
) -> None:
    conn.execute(
        """
        INSERT INTO user_stories (id, title, description, priority, requirements_hash)
        VALUES (?, ?, ?, ?, ?)
        """,
        (story_id, title, description, priority, requirements_hash),
    )


def update_user_story(
    conn: sqlite3.Connection,
    story_id: str,
    title: str,
    description: str,
    priority: str,
) -> None:
    conn.execute(
        """
        UPDATE user_stories
        SET title = ?, description = ?, priority = ?, updated_at = datetime('now')
        WHERE id = ?
        """,
        (title, description, priority, story_id),
    )


def delete_user_story(conn: sqlite3.Connection, story_id: str) -> None:
    conn.execute("DELETE FROM user_stories WHERE id = ?", (story_id,))


def set_requirements_state(
    conn: sqlite3.Connection,
    story_id: str,
    requirements_hash: str,
    needs_regeneration: bool,
) -> None:
    conn.execute(
        """
        UPDATE user_stories
        SET requirements_hash = ?, needs_regeneration = ?, updated_at = datetime('now')
        WHERE id = ?
        """,
        (requirements_hash, 1 if needs_regeneration else 0, story_id),
    )


def list_criteria(conn: sqlite3.Connection, story_id: str) -> list[sqlite3.Row]:
    return list(
        conn.execute(
            "SELECT * FROM acceptance_criteria WHERE user_story_id = ? ORDER BY position, id",
            (story_id,),
        ).fetchall()
    )


def replace_criteria(
    conn: sqlite3.Connection, story_id: str, criteria: Iterable[dict[str, str]]
) -> None:
    conn.execute("DELETE FROM acceptance_criteria WHERE user_story_id = ?", (story_id,))
    for position, criterion in enumerate(criteria, start=1):
        conn.execute(
            """
            INSERT INTO acceptance_criteria (user_story_id, code, description, position)
            VALUES (?, ?, ?, ?)
            """,
            (story_id, criterion["code"], criterion["description"], position),
        )


def list_rules(conn: sqlite3.Connection, story_id: str) -> list[sqlite3.Row]:
    return list(
        conn.execute(
            "SELECT * FROM business_rules WHERE user_story_id = ? ORDER BY id", (story_id,)
        ).fetchall()
    )


def replace_rules(
    conn: sqlite3.Connection, story_id: str, rules: Iterable[dict[str, str]]
) -> None:
    conn.execute("DELETE FROM business_rules WHERE user_story_id = ?", (story_id,))
    for rule in rules:
        conn.execute(
            "INSERT INTO business_rules (user_story_id, code, description) VALUES (?, ?, ?)",
            (story_id, rule["code"], rule["description"]),
        )


def story_with_details(conn: sqlite3.Connection, story_id: str) -> dict[str, Any] | None:
    story = get_user_story(conn, story_id)
    if story is None:
        return None
    return {
        "story": story,
        "criteria": list_criteria(conn, story_id),
        "rules": list_rules(conn, story_id),
    }
