"""Tests du workflow de génération : découpage, atomicité, catégorisation.

Le client Gemini est remplacé par un double déterministe (aucun appel réseau) :
ces tests vérifient le service et la persistance SQLite, pas le fournisseur.
Les tests d'intégration avec le vrai SDK sont dans ``test_llm_error_mapping.py``.
"""
from __future__ import annotations

import json
import re
import sqlite3

import pytest

from istai.database import test_cases as test_repo
from istai.database.seed import seed_demo_data
from istai.llm.errors import LLMUnavailableError
from istai.llm.gemini_client import GeminiClient
from istai.services.errors import PersistenceError
from istai.services.test_generation_service import generate_for_stories

CASE_TEMPLATE = {
    "objective": "Vérifier un comportement",
    "preconditions": "Utilisateur connecté",
    "test_data": {"titre": "valeur"},
    "steps": ["Étape 1", "Étape 2"],
    "expected_result": "Le comportement attendu est observable",
    "test_type": "positive",
    "technique": "Classes d'équivalence",
    "acceptance_criterion": "AC-01",
    "automation_id": None,
}


def _story_id_from_prompt(prompt: str) -> str:
    """Récupère l'identifiant de la User Story contenue dans le prompt."""
    match = re.search(r'"id":\s*"(US-\d+)"', prompt)
    assert match, "le prompt doit contenir l'identifiant de la User Story"
    return match.group(1)


class ScriptedClient(GeminiClient):
    """Client déterministe : répond selon un scénario, sans réseau."""

    def __init__(self, responses, *, cases_per_call=2):
        super().__init__(api_key="cle-de-test")
        self.responses = list(responses)
        self.cases_per_call = cases_per_call
        self.prompts: list[str] = []

    def generate_json(self, prompt: str, **kwargs) -> str:
        self.prompts.append(prompt)
        story_id = _story_id_from_prompt(prompt)
        item = self.responses.pop(0) if self.responses else "ok"
        if isinstance(item, Exception):
            raise item
        cases = [
            {**CASE_TEMPLATE, "user_story_id": story_id, "objective": f"Cas {index + 1}"}
            for index in range(self.cases_per_call)
        ]
        return json.dumps(cases)


@pytest.mark.unit
def test_one_gemini_call_per_user_story(platform_db):
    client = ScriptedClient([])
    result = generate_for_stories(platform_db, ["US-01", "US-02", "US-03"], client=client)
    assert result["calls"] == 3
    assert len(client.prompts) == 3
    assert result["created"] == 6
    assert result["per_story"] == {"US-01": 2, "US-02": 2, "US-03": 2}
    # un prompt par User Story reste court
    assert all(len(prompt) < 8000 for prompt in client.prompts)


@pytest.mark.unit
def test_generated_cases_are_persisted_with_metadata(platform_db):
    client = ScriptedClient([])
    result = generate_for_stories(platform_db, ["US-04"], client=client)
    cases = test_repo.list_test_cases(platform_db, story_id="US-04")
    assert len(cases) == 2
    assert {case["status"] for case in cases} == {"generated"}
    assert {case["source"] for case in cases} == {"gemini"}
    assert {case["generation_id"] for case in cases} == {result["generation_id"]}
    generation = test_repo.list_generations(platform_db)[0]
    assert generation["status"] == "success"
    assert generation["test_count"] == 2


@pytest.mark.unit
def test_previous_cases_become_obsolete_only_after_success(platform_db):
    before = test_repo.list_test_cases(platform_db, story_id="US-05")
    assert len(before) == 5
    client = ScriptedClient([])
    generate_for_stories(platform_db, ["US-05"], client=client)
    active = test_repo.list_test_cases(platform_db, story_id="US-05")
    assert len(active) == 2
    obsolete = test_repo.list_test_cases(
        platform_db, story_id="US-05", status="obsolete", include_obsolete=True
    )
    assert len(obsolete) == 5


@pytest.mark.unit
def test_llm_failure_leaves_database_untouched_and_is_logged(platform_db):
    before = len(test_repo.list_test_cases(platform_db))
    client = ScriptedClient([LLMUnavailableError()])
    with pytest.raises(LLMUnavailableError):
        generate_for_stories(platform_db, ["US-01", "US-02"], client=client)

    # aucun cas écrit, aucune mise en obsolescence
    assert len(test_repo.list_test_cases(platform_db)) == before
    assert test_repo.list_test_cases(platform_db, story_id="US-01", status="validated")
    # la trace d'audit conserve la cause exacte
    generation = test_repo.list_generations(platform_db)[0]
    assert generation["status"] == "error"
    assert "indisponible" in generation["error"]


@pytest.mark.unit
def test_partial_failure_between_stories_rolls_back_everything(platform_db):
    """US-01 réussit, US-02 échoue : rien ne doit être enregistré (tout ou rien)."""
    before = len(test_repo.list_test_cases(platform_db, include_obsolete=True))
    client = ScriptedClient(["ok", LLMUnavailableError()])
    with pytest.raises(LLMUnavailableError):
        generate_for_stories(platform_db, ["US-01", "US-02"], client=client)
    after = len(test_repo.list_test_cases(platform_db, include_obsolete=True))
    assert after == before
    assert len(client.prompts) == 2  # les deux appels ont bien eu lieu


@pytest.mark.unit
def test_database_error_is_reported_as_persistence_error(platform_db, monkeypatch):
    """Une panne SQLite ne doit jamais être présentée comme une erreur Gemini."""

    def broken_create(*args, **kwargs):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(test_repo, "create_test_case", broken_create)
    before = len(test_repo.list_test_cases(platform_db, include_obsolete=True))
    client = ScriptedClient([])
    with pytest.raises(PersistenceError) as excinfo:
        generate_for_stories(platform_db, ["US-03"], client=client)

    error = excinfo.value
    assert "SQLite" in str(error)
    assert "GEMINI" not in str(error).upper()
    assert "database is locked" in (error.details or "")
    generation = test_repo.list_generations(platform_db)[0]
    assert generation["status"] == "error"
    assert "persistance" in generation["error"]
    # rollback complet : aucune génération partielle en base
    assert len(test_repo.list_test_cases(platform_db, include_obsolete=True)) == before


@pytest.mark.unit
def test_invalid_case_is_never_saved_alongside_valid_ones(platform_db):
    """Un cas incomplet n'est plus ignoré en silence.

    Comportement corrigé : la réponse est refusée, une **réparation** est
    demandée (2e appel), et si la réparation reproduit le défaut la génération
    est annulée sans rien écrire. Aucun cas valide n'est enregistré à côté
    d'un cas rejeté.
    """
    from istai.llm.errors import InvalidResponseError

    class MixedClient(ScriptedClient):
        def generate_json(self, prompt: str, **kwargs) -> str:
            self.prompts.append(prompt)
            story_id = _story_id_from_prompt(prompt)
            return json.dumps(
                [
                    {**CASE_TEMPLATE, "user_story_id": story_id, "objective": "Cas valide"},
                    {"user_story_id": story_id, "objective": "Cas incomplet"},
                ]
            )

    before = len(test_repo.list_test_cases(platform_db, include_obsolete=True))
    client = MixedClient([])
    with pytest.raises(InvalidResponseError, match="champs obligatoires"):
        generate_for_stories(platform_db, ["US-06"], client=client)

    assert len(client.prompts) == 2  # appel nominal + une réparation
    assert len(test_repo.list_test_cases(platform_db, include_obsolete=True)) == before


@pytest.mark.unit
def test_truncated_or_invalid_json_aborts_without_writing(empty_platform_db):
    seed_demo_data(empty_platform_db, force=True)
    empty_platform_db.commit()

    class BrokenJsonClient(ScriptedClient):
        def generate_json(self, prompt: str, **kwargs) -> str:
            self.prompts.append(prompt)
            return '[{"user_story_id": "US-01", "objec'

    before = len(test_repo.list_test_cases(empty_platform_db, include_obsolete=True))
    from istai.llm.errors import InvalidResponseError

    with pytest.raises(InvalidResponseError):
        generate_for_stories(empty_platform_db, ["US-01"], client=BrokenJsonClient([]))
    assert len(test_repo.list_test_cases(empty_platform_db, include_obsolete=True)) == before


@pytest.mark.unit
def test_progress_callback_reports_each_story(platform_db):
    seen = []
    generate_for_stories(
        platform_db,
        ["US-01", "US-02"],
        client=ScriptedClient([]),
        progress=lambda index, total, story_id: seen.append((index, total, story_id)),
    )
    assert seen == [(1, 2, "US-01"), (2, 2, "US-02")]


@pytest.mark.unit
def test_invalid_cases_per_story_value_is_rejected(platform_db):
    from istai.llm.errors import LLMError

    with pytest.raises(LLMError):
        generate_for_stories(platform_db, ["US-01"], tests_per_story=0, client=ScriptedClient([]))
