"""Génération de bout en bout : vrai SDK, vrai HTTP, vraie base SQLite.

Le serveur ``fake_gemini`` remplace **uniquement** l'endpoint distant : le SDK
``google-genai``, la sérialisation des requêtes, la lecture des réponses, la
classification des erreurs, le parsing et la persistance SQLite sont réels.
Aucune clé n'est utilisée et aucune requête n'atteint Google.
"""
from __future__ import annotations

import json

import pytest

from istai.database import test_cases as test_repo
from istai.llm.errors import LLMUnavailableError
from istai.llm.gemini_client import GeminiClient
from istai.services.test_generation_service import generate_for_stories


def _cases_payload(story_id: str, count: int = 5) -> str:
    return json.dumps(
        [
            {
                "user_story_id": story_id,
                "objective": f"Cas généré n°{index + 1}",
                "preconditions": "Aucun compte n'existe avec cette adresse",
                "test_data": {"email": f"demo{index}@example.com", "password": "Secret123"},
                "steps": ["Ouvrir /register", "Saisir les données", "Valider"],
                "expected_result": "Le compte est créé et la session est ouverte",
                "test_type": "positive" if index % 2 == 0 else "negative",
                "technique": "Classes d'équivalence" if index % 2 == 0 else "Valeurs limites",
                "acceptance_criterion": "AC-02",
                "automation_id": "US01_REGISTER_VALID" if index == 0 else None,
            }
            for index in range(count)
        ]
    )


def _client(server, **kwargs) -> GeminiClient:
    options = {
        "api_key": "cle-de-test",
        "model": "gemini-3.5-flash-lite",
        "base_url": server.base_url,
        "max_attempts": 1,
        "timeout_seconds": 30,
    }
    options.update(kwargs)
    return GeminiClient(**options)


@pytest.mark.unit
def test_generation_end_to_end_succeeds_and_persists(platform_db, fake_gemini):
    fake_gemini.mode = "ok"
    fake_gemini.text = _cases_payload("US-01", 5)

    result = generate_for_stories(platform_db, ["US-01"], client=_client(fake_gemini))

    assert result["created"] == 5
    assert result["calls"] == 1
    assert result["model"] == "gemini-3.5-flash-lite"
    assert fake_gemini.request_count() == 1

    cases = test_repo.list_test_cases(platform_db, story_id="US-01")
    assert len(cases) == 5
    assert {case["status"] for case in cases} == {"generated"}
    assert {case["source"] for case in cases} == {"gemini"}
    assert cases[0]["automation_id"] == "US01_REGISTER_VALID"
    assert "cross_browser" in cases[0]["suites"]

    generation = test_repo.list_generations(platform_db)[0]
    assert generation["status"] == "success"
    assert generation["test_count"] == 5

    # les anciens cas de démonstration sont conservés mais obsolètes
    obsolete = test_repo.list_test_cases(
        platform_db, story_id="US-01", status="obsolete", include_obsolete=True
    )
    assert len(obsolete) == 5


@pytest.mark.unit
def test_generation_survives_one_transient_503(platform_db, fake_gemini):
    fake_gemini.sequence = ["http:503", "ok"]
    fake_gemini.text = _cases_payload("US-01", 2)

    result = generate_for_stories(
        platform_db, ["US-01"], client=_client(fake_gemini, max_attempts=2)
    )
    assert result["created"] == 2
    assert fake_gemini.request_count() == 2


@pytest.mark.unit
def test_generation_reports_unavailable_service_not_internet(platform_db, fake_gemini):
    fake_gemini.mode = "http:503"
    with pytest.raises(LLMUnavailableError) as excinfo:
        generate_for_stories(platform_db, ["US-01"], client=_client(fake_gemini))

    message = str(excinfo.value).lower()
    assert "connexion internet" not in message
    assert "impossible de joindre" not in message

    generation = test_repo.list_generations(platform_db)[0]
    assert generation["status"] == "error"
    assert "indisponible" in generation["error"]


@pytest.mark.unit
def test_generation_reports_quota_exceeded_distinctly(platform_db, fake_gemini):
    from istai.llm.errors import QuotaExceededError

    fake_gemini.mode = "http:429"
    with pytest.raises(QuotaExceededError):
        generate_for_stories(platform_db, ["US-01"], client=_client(fake_gemini))
    assert test_repo.list_generations(platform_db)[0]["status"] == "error"


@pytest.mark.unit
def test_invalid_model_is_reported_without_writing(platform_db, fake_gemini):
    from istai.llm.errors import LLMModelError

    fake_gemini.mode = "http:404"
    before = len(test_repo.list_test_cases(platform_db, include_obsolete=True))
    with pytest.raises(LLMModelError):
        generate_for_stories(platform_db, ["US-01"], client=_client(fake_gemini))
    assert len(test_repo.list_test_cases(platform_db, include_obsolete=True)) == before
