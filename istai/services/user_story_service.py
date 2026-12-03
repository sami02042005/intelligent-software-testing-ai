"""Cas d'usage de gestion des User Stories et de leurs exigences."""
from __future__ import annotations

import re
import sqlite3
from typing import Any

from istai.database import user_stories as repo
from istai.services.requirements import compute_requirements_hash


class ValidationError(ValueError):
    pass


def list_stories(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    result = []
    for row in repo.list_user_stories(conn):
        story_id = row["id"]
        result.append(
            {
                **dict(row),
                "criteria": [dict(item) for item in repo.list_criteria(conn, story_id)],
                "rules": [dict(item) for item in repo.list_rules(conn, story_id)],
            }
        )
    return result


def get_story(conn: sqlite3.Connection, story_id: str) -> dict[str, Any] | None:
    details = repo.story_with_details(conn, story_id)
    if details is None:
        return None
    return {
        **dict(details["story"]),
        "criteria": [dict(item) for item in details["criteria"]],
        "rules": [dict(item) for item in details["rules"]],
    }


def next_story_id(conn: sqlite3.Connection) -> str:
    highest = 0
    for row in repo.list_user_stories(conn):
        match = re.match(r"US-(\d+)$", row["id"])
        if match:
            highest = max(highest, int(match.group(1)))
    return f"US-{highest + 1:02d}"


def _validate(title: str, description: str, criteria: list[dict[str, str]]) -> None:
    if not title.strip():
        raise ValidationError("Le titre de la User Story est obligatoire.")
    if not description.strip():
        raise ValidationError("La description de la User Story est obligatoire.")
    if not criteria:
        raise ValidationError("Ajoutez au moins un critère d'acceptation.")
    for criterion in criteria:
        if not criterion["code"].strip() or not criterion["description"].strip():
            raise ValidationError("Chaque critère doit avoir un code et une description.")


def create_story(
    conn: sqlite3.Connection,
    title: str,
    description: str,
    priority: str,
    criteria: list[dict[str, str]],
    rules: list[dict[str, str]],
    story_id: str | None = None,
) -> str:
    _validate(title, description, criteria)
    story_id = story_id or next_story_id(conn)
    if repo.get_user_story(conn, story_id) is not None:
        raise ValidationError(f"La User Story {story_id} existe déjà.")
    requirements_hash = compute_requirements_hash(
        {"id": story_id, "title": title, "description": description}, criteria, rules
    )
    repo.create_user_story(conn, story_id, title.strip(), description.strip(), priority, requirements_hash)
    repo.replace_criteria(conn, story_id, criteria)
    repo.replace_rules(conn, story_id, rules)
    repo.set_requirements_state(conn, story_id, requirements_hash, needs_regeneration=True)
    return story_id


def update_story(
    conn: sqlite3.Connection,
    story_id: str,
    title: str,
    description: str,
    priority: str,
    criteria: list[dict[str, str]],
    rules: list[dict[str, str]],
) -> bool:
    """Met à jour une exigence et signale si les tests doivent être régénérés.

    Retourne True si l'empreinte des exigences a changé.
    """
    existing = repo.get_user_story(conn, story_id)
    if existing is None:
        raise ValidationError("User Story introuvable.")
    _validate(title, description, criteria)
    repo.update_user_story(conn, story_id, title.strip(), description.strip(), priority)
    repo.replace_criteria(conn, story_id, criteria)
    repo.replace_rules(conn, story_id, rules)
    new_hash = compute_requirements_hash(
        {"id": story_id, "title": title, "description": description}, criteria, rules
    )
    changed = new_hash != existing["requirements_hash"]
    repo.set_requirements_state(
        conn, story_id, new_hash, needs_regeneration=changed or bool(existing["needs_regeneration"])
    )
    return changed


def delete_story(conn: sqlite3.Connection, story_id: str) -> None:
    repo.delete_user_story(conn, story_id)
