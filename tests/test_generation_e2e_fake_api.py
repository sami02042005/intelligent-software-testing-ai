"""Génération de bout en bout : vrai SDK, vrai HTTP, vraie base SQLite.

Le serveur ``fake_gemini`` remplace **uniquement** l'endpoint distant : le SDK
``google-genai``, la sérialisation des requêtes, la lecture des réponses, la
classification des erreurs, le parsing et la persistance SQLite sont réels.
Aucune clé n'est utilisée et aucune requête n'atteint Google.
"""
from __future__ import annotations

import json
import re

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


@pytest.mark.unit
def test_six_tests_per_story_with_structured_output(platform_db, fake_gemini):
    """Scénario exact du rapport : 6 cas pour une User Story, sortie structurée.

    Le vrai SDK envoie le schéma, reçoit ``{"test_cases": [...]}`` avec des
    paires clé/valeur et 6 cas, puis la chaîne complète (parsing → SQLite)
    aboutit sans réparation.
    """
    fake_gemini.mode = "ok"
    cases = [
        {
            "user_story_id": "US-01",
            "objective": f"Cas n°{index} : vérifier la règle de saisie",
            "preconditions": "Aucune session ouverte",
            "test_data": [{"cle": "email", "valeur": f"demo{index}@example.com"}],
            "steps": ["Ouvrir /register", "Saisir les champs", "Valider le formulaire"],
            "expected_result": "Le compte est créé et la session est ouverte",
            "test_type": "positive" if index % 2 else "negative",
            "technique": "Classes d'équivalence",
            "acceptance_criterion": "AC-02",
            "automation_id": "US01_REGISTER_VALID" if index == 1 else "null",
        }
        for index in range(1, 7)
    ]
    fake_gemini.text = json.dumps({"test_cases": cases}, ensure_ascii=False)

    client = _client(fake_gemini)
    result = generate_for_stories(platform_db, ["US-01"], tests_per_story=6, client=client)

    assert result["calls"] == 1  # aucune réparation nécessaire
    assert result["created"] == 6
    assert fake_gemini.request_count() == 1

    body = json.loads(fake_gemini.requests[-1]["body"])
    assert body["generationConfig"]["responseSchema"]["properties"]["test_cases"]

    persisted = test_repo.list_test_cases(platform_db, story_id="US-01")
    assert len(persisted) == 6
    assert persisted[0]["test_data"] == {"email": "demo1@example.com"}
    assert persisted[1]["automation_id"] is None


@pytest.mark.unit
def test_six_stories_with_six_cases_each_and_repairs(platform_db, fake_gemini):
    """Scénario du rapport : 6 User Stories × 6 cas, avec réponse à réparer.

    Chaque premier appel renvoie un JSON mal formé (guillemet double non
    échappé) ; le prompt de réparation, lui, reçoit une réponse conforme. Le
    vrai SDK, la sérialisation HTTP, le parsing et SQLite sont exercés.
    """
    repair_requests: list[str] = []

    def answer(body: str) -> str:
        prompt = json.loads(body)["contents"][0]["parts"][0]["text"]
        story_id = re.search(r'"id":\s*"(US-\d+)"', prompt).group(1)
        if "CORRECTION DEMANDÉE" in prompt:
            repair_requests.append(story_id)
        else:
            # première réponse : guillemets doubles non échappés dans une valeur
            payload = json.loads(_cases_payload(story_id, 6))
            payload[0]["expected_result"] = "MARQUEUR"
            text = json.dumps(payload, ensure_ascii=False)
            return text.replace(
                "MARQUEUR", 'Le message "Compte créé" s\'affiche', 1
            )
        return _cases_payload(story_id, 6)

    fake_gemini.text_factory = answer
    client = _client(fake_gemini)

    stories = [f"US-0{index}" for index in range(1, 7)]
    result = generate_for_stories(platform_db, stories, tests_per_story=6, client=client)

    assert result["created"] == 36
    assert result["calls"] == 12  # 6 appels + 6 réparations
    assert sorted(repair_requests) == sorted(stories)

    ids = [case["id"] for case in test_repo.list_test_cases(platform_db, include_obsolete=True)]
    assert len(ids) == len(set(ids)), "aucun doublon d'identifiant"
    generation = test_repo.list_generations(platform_db)[0]
    assert generation["status"] == "success"
    assert generation["test_count"] == 36
