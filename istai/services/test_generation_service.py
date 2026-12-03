"""Orchestration de la génération IA des cas de test.

"Generate Tests" appelle le LLM puis persiste les cas.
"Run Tests" n'utilise jamais ce module : il exécute les cas déjà validés.
"""
from __future__ import annotations

import sqlite3
import uuid
from typing import Any

from config.settings import GEMINI_MODEL
from istai.database import test_cases as test_repo
from istai.database import user_stories as story_repo
from istai.llm.errors import LLMError
from istai.llm.gemini_client import GeminiClient
from istai.llm.parser import parse_test_cases
from istai.llm.prompts import build_prompt
from istai.selenium_tests.catalog import CATALOG
from istai.services.requirements import compute_requirements_hash
from istai.services.user_story_service import get_story


def generate_for_stories(
    conn: sqlite3.Connection,
    story_ids: list[str],
    *,
    tests_per_story: int = 5,
    client: GeminiClient | None = None,
) -> dict[str, Any]:
    """Génère et enregistre les cas de test pour les User Stories demandées."""
    if not story_ids:
        raise LLMError("Sélectionnez au moins une User Story.")
    client = client or GeminiClient()
    generation_id = f"GEN-{uuid.uuid4().hex[:12]}"
    model = client.model or GEMINI_MODEL

    stories = []
    for story_id in story_ids:
        details = get_story(conn, story_id)
        if details is None:
            raise LLMError(f"User Story introuvable : {story_id}")
        stories.append(details)

    prompt = build_prompt(stories, tests_per_story=tests_per_story)
    try:
        raw = client.generate_json(prompt)
        generated = parse_test_cases(raw, set(story_ids))
    except LLMError as exc:
        test_repo.create_generation(
            conn, generation_id, story_ids, model, "error", 0, error=str(exc)
        )
        conn.commit()
        raise
    except Exception as exc:
        test_repo.create_generation(
            conn, generation_id, story_ids, model, "error", 0, error=str(exc)
        )
        conn.commit()
        raise LLMError(f"Échec inattendu de la génération : {exc}") from exc

    # Trace de génération créée avant les cas de test (contrainte de clé étrangère).
    test_repo.create_generation(conn, generation_id, story_ids, model, "running", 0)

    # La génération a réussi : on remplace les anciens cas des US concernées.
    for story_id in story_ids:
        test_repo.mark_obsolete_for_story(conn, story_id)

    created = 0
    warnings: list[str] = []
    for story_id in story_ids:
        story = story_repo.get_user_story(conn, story_id)
        criteria = [dict(row) for row in story_repo.list_criteria(conn, story_id)]
        rules = [dict(row) for row in story_repo.list_rules(conn, story_id)]
        requirements_hash = compute_requirements_hash(story, criteria, rules)
        story_cases = [case for case in generated if case["user_story_id"] == story_id]
        next_number = test_repo.next_test_number(conn, story_id)
        for offset, case in enumerate(story_cases):
            automation_id = case.get("automation_id")
            if automation_id and automation_id not in CATALOG:
                warnings.append(
                    f"{case['objective']} : automation_id inconnu « {automation_id} » ignoré."
                )
                automation_id = None
            suites = ["functional"]
            if automation_id:
                suites = sorted(CATALOG[automation_id].keys())
            case_id = f"TC-{story_id.replace('-', '')}-{next_number + offset:03d}"
            test_repo.create_test_case(
                conn,
                {
                    **case,
                    "id": case_id,
                    "automation_id": automation_id,
                    "suites": suites,
                    "status": "generated",
                    "source": "gemini",
                    "generation_id": generation_id,
                    "requirements_hash": requirements_hash,
                },
            )
            created += 1
        story_repo.set_requirements_state(
            conn, story_id, requirements_hash, needs_regeneration=False
        )

    test_repo.update_generation(conn, generation_id, status="success", test_count=created)
    conn.commit()
    return {
        "generation_id": generation_id,
        "created": created,
        "warnings": warnings,
        "model": model,
    }
