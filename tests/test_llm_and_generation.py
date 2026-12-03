"""Tests du parser de réponses LLM et de la gestion d'erreurs Gemini."""
from __future__ import annotations

import json

import pytest

from istai.llm.errors import (
    InvalidResponseError,
    LLMError,
    MissingAPIKeyError,
)
from istai.llm.gemini_client import GeminiClient
from istai.llm.parser import parse_test_cases

VALID_CASE = {
    "user_story_id": "US-01",
    "objective": "Vérifier une inscription valide",
    "preconditions": "Aucun compte existant",
    "test_data": {"email": "a@b.com", "password": "Secret123"},
    "steps": ["Saisir l'e-mail", "Valider"],
    "expected_result": "La session est ouverte",
    "test_type": "positive",
    "technique": "Classes d'équivalence",
    "acceptance_criterion": "AC-02",
    "automation_id": "US01_REGISTER_VALID",
}


@pytest.mark.unit
def test_parser_accepts_clean_json_array():
    parsed = parse_test_cases(json.dumps([VALID_CASE]), {"US-01"})
    assert len(parsed) == 1
    assert parsed[0]["automation_id"] == "US01_REGISTER_VALID"


@pytest.mark.unit
def test_parser_accepts_markdown_fenced_json():
    raw = "```json\n" + json.dumps([VALID_CASE]) + "\n```"
    assert len(parse_test_cases(raw, {"US-01"})) == 1


@pytest.mark.unit
def test_parser_extracts_array_from_surrounding_text():
    raw = "Voici les cas de test :\n" + json.dumps([VALID_CASE]) + "\nBonne chance."
    assert len(parse_test_cases(raw, {"US-01"})) == 1


@pytest.mark.unit
def test_parser_accepts_object_with_test_cases_key():
    raw = json.dumps({"test_cases": [VALID_CASE]})
    assert len(parse_test_cases(raw, {"US-01"})) == 1


@pytest.mark.unit
def test_parser_rejects_empty_response():
    with pytest.raises(InvalidResponseError):
        parse_test_cases("   ", {"US-01"})


@pytest.mark.unit
def test_parser_rejects_non_json_response():
    with pytest.raises(InvalidResponseError):
        parse_test_cases("Je ne peux pas répondre à cette demande.", {"US-01"})


@pytest.mark.unit
def test_parser_rejects_missing_mandatory_field():
    incomplete = {key: value for key, value in VALID_CASE.items() if key != "expected_result"}
    with pytest.raises(InvalidResponseError, match="champs obligatoires"):
        parse_test_cases(json.dumps([incomplete]), {"US-01"})


@pytest.mark.unit
def test_parser_rejects_unknown_user_story():
    with pytest.raises(InvalidResponseError, match="User Story inconnue"):
        parse_test_cases(json.dumps([VALID_CASE]), {"US-06"})


@pytest.mark.unit
def test_parser_rejects_invalid_test_type():
    payload = dict(VALID_CASE, test_type="exploratoire")
    with pytest.raises(InvalidResponseError, match="test_type"):
        parse_test_cases(json.dumps([payload]), {"US-01"})


@pytest.mark.unit
def test_parser_rejects_empty_steps():
    payload = dict(VALID_CASE, steps=[])
    with pytest.raises(InvalidResponseError, match="étapes"):
        parse_test_cases(json.dumps([payload]), {"US-01"})


@pytest.mark.unit
def test_client_reports_missing_api_key():
    client = GeminiClient(api_key="")
    assert client.configured is False
    with pytest.raises(MissingAPIKeyError):
        client.generate_json("prompt")


@pytest.mark.unit
def test_client_masks_api_key():
    client = GeminiClient(api_key="abcd1234efgh5678")
    assert client.configured is True
    masked = client.masked_key()
    assert masked.endswith("5678")
    assert "abcd1234" not in masked


@pytest.mark.unit
@pytest.mark.parametrize(
    "message,expected",
    [
        ("API key not valid. Please pass a valid API key.", "invalide"),
        ("RESOURCE_EXHAUSTED: quota exceeded", "quota"),
        # Correction du bug : un dépassement de délai n'est PAS une panne de
        # connexion Internet, il doit être présenté comme un délai dépassé.
        ("Connection timed out", "délai"),
        ("403 PERMISSION_DENIED", "accès"),
    ],
)
def test_client_maps_provider_errors(message, expected):
    client = GeminiClient(api_key="fake")
    error = client._map_exception(Exception(message))
    assert isinstance(error, LLMError)
    assert expected.lower() in str(error).lower()


@pytest.mark.unit
def test_timeout_text_is_not_classified_as_connection_error():
    from istai.llm.errors import LLMConnectionError, LLMTimeoutError

    error = GeminiClient(api_key="fake")._map_exception(Exception("Connection timed out"))
    assert isinstance(error, LLMTimeoutError)
    assert not isinstance(error, LLMConnectionError)


@pytest.mark.unit
def test_generation_service_returns_clear_error_without_key(empty_platform_db):
    from istai.database.seed import seed_demo_data
    from istai.services.test_generation_service import generate_for_stories

    seed_demo_data(empty_platform_db, force=True)
    empty_platform_db.commit()
    with pytest.raises(MissingAPIKeyError):
        generate_for_stories(
            empty_platform_db,
            ["US-01"],
            tests_per_story=5,
            client=GeminiClient(api_key=""),
        )


@pytest.mark.unit
def test_generation_failure_is_persisted(empty_platform_db):
    from istai.database.seed import seed_demo_data
    from istai.database import test_cases as test_repo
    from istai.services.test_generation_service import generate_for_stories

    seed_demo_data(empty_platform_db, force=True)
    empty_platform_db.commit()

    class BrokenClient(GeminiClient):
        def __init__(self):
            super().__init__(api_key="clef-de-test")

        def generate_json(self, prompt: str, **kwargs) -> str:
            raise InvalidResponseError("Réponse IA invalide (test)")

    with pytest.raises(InvalidResponseError):
        generate_for_stories(
            empty_platform_db, ["US-02"], tests_per_story=5, client=BrokenClient()
        )
    generations = test_repo.list_generations(empty_platform_db)
    assert generations[0]["status"] == "error"
    assert "invalide" in generations[0]["error"]


@pytest.mark.unit
def test_generation_persists_cases_and_marks_previous_ones_obsolete(empty_platform_db):
    from istai.database.seed import seed_demo_data
    from istai.database import test_cases as test_repo
    from istai.services.test_generation_service import generate_for_stories

    seed_demo_data(empty_platform_db, force=True)
    empty_platform_db.commit()
    before = len(test_repo.list_test_cases(empty_platform_db, story_id="US-05"))
    assert before == 5

    class FakeClient(GeminiClient):
        def __init__(self):
            super().__init__(api_key="clef-de-test")

        def generate_json(self, prompt: str, **kwargs) -> str:
            return json.dumps([dict(VALID_CASE, user_story_id="US-05", automation_id=None)])

    result = generate_for_stories(
        empty_platform_db, ["US-05"], tests_per_story=1, client=FakeClient()
    )
    assert result["created"] == 1
    active = test_repo.list_test_cases(empty_platform_db, story_id="US-05")
    assert len(active) == 1, "les anciens cas sont remplacés, pas dupliqués"
    assert active[0]["source"] == "gemini"
    assert active[0]["status"] == "generated"
    obsolete = test_repo.list_test_cases(
        empty_platform_db, story_id="US-05", include_obsolete=True, status="obsolete"
    )
    assert len(obsolete) == before
