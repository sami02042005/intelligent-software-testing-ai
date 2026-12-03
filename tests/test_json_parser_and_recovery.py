"""JSON du modèle : classification, sortie structurée et réparation limitée.

Trois niveaux sont couverts :

1. **parseur** (aucun réseau) : réponse valide, Markdown, texte libre, JSON
   tronqué, guillemets non échappés, forme inattendue, champ manquant ;
2. **client** (vrai SDK ``google-genai`` face au serveur HTTP local) : schéma
   envoyé sur le fil, repli si l'API refuse le schéma, troncature détectée ;
3. **service** : une réponse inexploitable déclenche exactement une réparation,
   sans doublon, et un second échec n'écrit rien en base.
"""
from __future__ import annotations

import json
import re

import pytest

from istai.database import test_cases as test_repo
from istai.llm.errors import (
    InvalidResponseError,
    LLMResponseTruncatedError,
)
from istai.llm.gemini_client import GeminiClient
from istai.llm.parser import parse_test_cases
from istai.llm.prompts import TEST_CASES_SCHEMA, build_story_prompt
from istai.services.test_generation_service import generate_for_stories


# ----------------------------------------------------------------------
# Jeux de données
# ----------------------------------------------------------------------
def make_case(story_id: str = "US-01", index: int = 1, **overrides):
    case = {
        "user_story_id": story_id,
        "objective": f"Vérifier le comportement attendu (cas {index})",
        "preconditions": "Un utilisateur non authentifié",
        "test_data": [{"cle": "email", "valeur": f"demo{index}@example.com"}],
        "steps": ["Ouvrir la page", "Saisir les données", "Valider"],
        "expected_result": "Le message de confirmation est affiché",
        "test_type": "positive",
        "technique": "Classes d'équivalence",
        "acceptance_criterion": "AC-01",
        "automation_id": "null",
    }
    case.update(overrides)
    return case


def cases_json(story_id: str = "US-01", count: int = 3, *, wrapper: bool = False, **overrides):
    cases = [make_case(story_id, index, **overrides) for index in range(1, count + 1)]
    payload = {"test_cases": cases} if wrapper else cases
    return json.dumps(payload, ensure_ascii=False)


def _story_id_from_prompt(prompt: str) -> str:
    match = re.search(r'"id":\s*"(US-\d+)"', prompt)
    assert match, "le prompt doit contenir l'identifiant de la User Story"
    return match.group(1)


class RecordingClient(GeminiClient):
    """Client déterministe : rejoue une file de réponses et note les appels."""

    def __init__(self, responses=None):
        super().__init__(api_key="cle-de-test")
        self.queue = list(responses or [])
        self.calls: list[tuple[str, dict]] = []

    def generate_json(self, prompt: str, **kwargs):
        self.calls.append((prompt, kwargs))
        item = self.queue.pop(0) if self.queue else None
        if isinstance(item, Exception):
            raise item
        if isinstance(item, str):
            return item
        if callable(item):
            return item(prompt)
        story_id = _story_id_from_prompt(prompt)
        return cases_json(story_id, kwargs.get("cases", 3))

    @property
    def prompts(self):
        return [prompt for prompt, _ in self.calls]


# ----------------------------------------------------------------------
# 1. Parseur — réponses valides
# ----------------------------------------------------------------------
@pytest.mark.unit
def test_clean_array_is_accepted():
    parsed = parse_test_cases(cases_json(), {"US-01"})
    assert len(parsed) == 3
    assert parsed[0]["preconditions"]


@pytest.mark.unit
def test_object_wrapper_is_accepted():
    parsed = parse_test_cases(cases_json(wrapper=True), {"US-01"})
    assert len(parsed) == 3


@pytest.mark.unit
def test_markdown_fences_are_accepted():
    raw = "```json\n" + cases_json() + "\n```"
    assert len(parse_test_cases(raw, {"US-01"})) == 3


@pytest.mark.unit
def test_surrounding_prose_is_accepted():
    raw = "Voici les cas demandés :\n" + cases_json() + "\nBon courage."
    assert len(parse_test_cases(raw, {"US-01"})) == 3


@pytest.mark.unit
def test_legacy_object_test_data_is_normalised():
    parsed = parse_test_cases(
        cases_json(test_data={"email": "a@b.com", "mot_de_passe": "Secret123"}), {"US-01"}
    )
    assert parsed[0]["test_data"] == {"email": "a@b.com", "mot_de_passe": "Secret123"}


@pytest.mark.unit
def test_pair_list_test_data_becomes_a_dict():
    parsed = parse_test_cases(
        cases_json(test_data=[{"cle": "email", "valeur": "a@b.com"}]), {"US-01"}
    )
    assert parsed[0]["test_data"] == {"email": "a@b.com"}


@pytest.mark.unit
def test_string_null_automation_id_becomes_none():
    parsed = parse_test_cases(cases_json(automation_id="null"), {"US-01"})
    assert parsed[0]["automation_id"] is None


# ----------------------------------------------------------------------
# 2. Parseur — réponses invalides, chacune avec sa cause exacte
# ----------------------------------------------------------------------
@pytest.mark.unit
def test_empty_response_is_classified_as_empty():
    with pytest.raises(InvalidResponseError) as excinfo:
        parse_test_cases("   \n  ", {"US-01"})
    assert excinfo.value.reason == "empty"


@pytest.mark.unit
def test_free_text_response_is_classified_as_no_json():
    with pytest.raises(InvalidResponseError) as excinfo:
        parse_test_cases("Je ne peux pas générer ces cas de test.", {"US-01"})
    assert excinfo.value.reason == "no_json"


@pytest.mark.unit
def test_truncated_json_is_classified_as_truncated():
    raw = cases_json()[:120]
    with pytest.raises(InvalidResponseError) as excinfo:
        parse_test_cases(raw, {"US-01"})
    error = excinfo.value
    assert error.reason == "truncated"
    assert "incomplète" in error.message


@pytest.mark.unit
def test_truncation_after_full_cases_is_detected():
    """Six cas complets puis un septième coupé : la troncature reste visible."""
    raw = cases_json(count=6).rstrip("]") + ', {"user_story_id": "US-01", "obj'
    with pytest.raises(InvalidResponseError) as excinfo:
        parse_test_cases(raw, {"US-01"})
    assert excinfo.value.reason == "truncated"


@pytest.mark.unit
def test_unescaped_double_quotes_are_classified_as_syntax_error():
    raw = cases_json().replace(
        '"Le message de confirmation est affiché"',
        '"Le message "Compte créé" est affiché"',
        1,
    )
    with pytest.raises(InvalidResponseError) as excinfo:
        parse_test_cases(raw, {"US-01"})
    error = excinfo.value
    assert error.reason == "syntax"
    assert "mal formé" in error.message
    assert "ligne" in error.message


@pytest.mark.unit
def test_truncation_is_not_reported_as_syntax_error():
    """Les deux causes ne doivent jamais être confondues."""
    with pytest.raises(InvalidResponseError) as truncated:
        parse_test_cases(cases_json()[:90], {"US-01"})
    assert truncated.value.reason == "truncated"
    assert "probablement tronquée" not in truncated.value.message


@pytest.mark.unit
@pytest.mark.parametrize(
    "payload",
    ['"une chaîne"', "42", "null", '{"cases": []}', '{"resultats": [1, 2]}'],
)
def test_unexpected_shapes_are_rejected(payload):
    with pytest.raises(InvalidResponseError) as excinfo:
        parse_test_cases(payload, {"US-01"})
    assert excinfo.value.reason == "shape"


@pytest.mark.unit
def test_two_json_documents_are_rejected():
    raw = cases_json() + "\n" + cases_json(count=1)
    with pytest.raises(InvalidResponseError) as excinfo:
        parse_test_cases(raw, {"US-01"})
    assert excinfo.value.reason == "shape"


@pytest.mark.unit
def test_missing_field_is_reported_with_its_name():
    case = make_case()
    case.pop("technique")
    with pytest.raises(InvalidResponseError) as excinfo:
        parse_test_cases(json.dumps([case]), {"US-01"})
    assert excinfo.value.reason == "field"
    assert "technique" in excinfo.value.message


@pytest.mark.unit
def test_skip_mode_keeps_valid_cases_and_warns():
    case = make_case(index=2)
    case.pop("steps")
    raw = json.dumps([make_case(index=1), case, make_case(index=3)])
    warnings: list[str] = []
    parsed = parse_test_cases(raw, {"US-01"}, on_invalid="skip", warnings=warnings)
    assert len(parsed) == 2
    assert warnings and "ignoré" in warnings[0]


@pytest.mark.unit
@pytest.mark.parametrize(
    "overrides",
    [
        {"test_type": "positif"},
        {"steps": []},
        {"test_data": "email=a@b.com"},
        {"test_data": [{"cle": "email"}]},
        {"expected_result": "   "},
    ],
)
def test_unusable_values_are_classified_as_value(overrides):
    with pytest.raises(InvalidResponseError) as excinfo:
        parse_test_cases(cases_json(**overrides), {"US-01"})
    assert excinfo.value.reason == "value"


@pytest.mark.unit
def test_unknown_story_still_rejected():
    with pytest.raises(InvalidResponseError) as excinfo:
        parse_test_cases(cases_json("US-02"), {"US-01"})
    assert excinfo.value.reason == "value"
    assert "inconnue" in excinfo.value.message


# ----------------------------------------------------------------------
# 3. Client — sortie structurée et repli
# ----------------------------------------------------------------------
@pytest.mark.unit
def test_structured_output_is_sent_on_the_wire(fake_gemini):
    fake_gemini.mode = "ok"
    fake_gemini.text = cases_json(wrapper=True)
    client = GeminiClient(api_key="k", base_url=fake_gemini.base_url, max_attempts=1)
    client.generate_json("prompt", response_schema=TEST_CASES_SCHEMA)

    body = json.loads(fake_gemini.requests[-1]["body"])
    config = body["generationConfig"]
    assert config["responseMimeType"] == "application/json"
    assert config["maxOutputTokens"] >= 1024
    schema = config["responseSchema"]
    assert schema["type"] == "OBJECT"
    assert "test_cases" in schema["properties"]
    required = schema["properties"]["test_cases"]["items"]["required"]
    assert "technique" in required and "acceptance_criterion" in required


@pytest.mark.unit
def test_schema_rejected_by_api_falls_back_and_retries(fake_gemini):
    fake_gemini.sequence = ["schema_rejected", "ok"]
    fake_gemini.text = cases_json(wrapper=True)
    client = GeminiClient(api_key="k", base_url=fake_gemini.base_url, max_attempts=1)

    text = client.generate_json("prompt", response_schema=TEST_CASES_SCHEMA)

    assert len(parse_test_cases(text, {"US-01"})) == 3
    assert fake_gemini.request_count() == 2
    second = json.loads(fake_gemini.requests[-1]["body"])
    assert "responseSchema" not in second["generationConfig"]
    assert client.schema_enabled is False


@pytest.mark.unit
def test_schema_off_mode_never_sends_schema(fake_gemini):
    fake_gemini.text = cases_json()
    client = GeminiClient(api_key="k", base_url=fake_gemini.base_url, max_attempts=1)
    client.response_schema_mode = "off"
    client.schema_enabled = False
    client.generate_json("prompt", response_schema=TEST_CASES_SCHEMA)
    body = json.loads(fake_gemini.requests[-1]["body"])
    assert "responseSchema" not in body["generationConfig"]


@pytest.mark.unit
def test_max_tokens_is_never_a_success(fake_gemini):
    fake_gemini.mode = "max_tokens"
    client = GeminiClient(api_key="k", base_url=fake_gemini.base_url, max_attempts=1)
    with pytest.raises(LLMResponseTruncatedError):
        client.generate_json("prompt", response_schema=TEST_CASES_SCHEMA)


@pytest.mark.unit
def test_truncated_body_with_stop_reason_is_rejected_downstream(fake_gemini):
    """Cas réel : finish_reason=STOP mais texte coupé (le parseur tranche)."""
    fake_gemini.mode = "ok"
    fake_gemini.finish_reason = "STOP"
    fake_gemini.text = cases_json()[:150]
    client = GeminiClient(api_key="k", base_url=fake_gemini.base_url, max_attempts=1)
    raw = client.generate_json("prompt", response_schema=TEST_CASES_SCHEMA)
    assert client.last_finish_reason == "STOP"
    with pytest.raises(InvalidResponseError) as excinfo:
        parse_test_cases(raw, {"US-01"})
    assert excinfo.value.reason == "truncated"


@pytest.mark.unit
def test_finish_reason_and_usage_are_recorded(fake_gemini):
    fake_gemini.text = cases_json()
    client = GeminiClient(api_key="k", base_url=fake_gemini.base_url, max_attempts=1)
    client.generate_json("prompt")
    assert client.last_finish_reason == "STOP"
    assert client.last_usage["prompt"] == 120


# ----------------------------------------------------------------------
# 4. Service — réparation limitée, sans doublon, transaction préservée
# ----------------------------------------------------------------------
@pytest.mark.unit
def test_valid_first_answer_costs_one_call(platform_db):
    client = RecordingClient()
    result = generate_for_stories(platform_db, ["US-01"], client=client)
    assert result["calls"] == 1
    assert result["created"] == 3


@pytest.mark.unit
def test_invalid_answer_triggers_exactly_one_repair(platform_db):
    client = RecordingClient([cases_json()[:80]])  # tronqué → réparation
    result = generate_for_stories(platform_db, ["US-02"], client=client)

    assert result["calls"] == 2
    assert len(client.calls) == 2
    repair_prompt, repair_kwargs = client.calls[1]
    assert "CORRECTION DEMANDÉE" in repair_prompt
    assert repair_kwargs.get("temperature") == 0.0
    assert result["created"] == 3
    assert any("réparation" in warning for warning in result["warnings"])
    ids = [case["id"] for case in test_repo.list_test_cases(platform_db, story_id="US-02")]
    assert len(ids) == len(set(ids))


@pytest.mark.unit
def test_markdown_answer_does_not_trigger_repair(platform_db):
    client = RecordingClient(["```json\n" + cases_json("US-03") + "\n```"])
    result = generate_for_stories(platform_db, ["US-03"], client=client)
    assert result["calls"] == 1
    assert result["created"] == 3


@pytest.mark.unit
def test_two_invalid_answers_abort_and_write_nothing(platform_db):
    before = len(test_repo.list_test_cases(platform_db, include_obsolete=True))
    client = RecordingClient([cases_json()[:80], cases_json()[:80]])

    with pytest.raises(InvalidResponseError) as excinfo:
        generate_for_stories(platform_db, ["US-04"], client=client)

    assert excinfo.value.reason == "truncated"
    assert "US-04" in excinfo.value.message
    assert len(client.calls) == 2  # jamais plus d'une réparation
    assert len(test_repo.list_test_cases(platform_db, include_obsolete=True)) == before
    generation = test_repo.list_generations(platform_db)[0]
    assert generation["status"] == "error"


@pytest.mark.unit
def test_missing_field_is_repaired_before_any_write(platform_db):
    broken = make_case(index=1)
    broken.pop("acceptance_criterion")
    client = RecordingClient([json.dumps([make_case(index=1), broken])])

    result = generate_for_stories(platform_db, ["US-05"], client=client)
    assert result["calls"] == 2
    assert result["created"] == 3
    # la réponse partielle n'a jamais atteint SQLite
    cases = test_repo.list_test_cases(platform_db, story_id="US-05")
    assert len(cases) == 3
    assert all(case["acceptance_criterion"] for case in cases)


@pytest.mark.unit
def test_truncated_response_retries_with_double_budget(platform_db):
    client = RecordingClient(
        [LLMResponseTruncatedError(), lambda prompt: cases_json(_story_id_from_prompt(prompt))]
    )
    result = generate_for_stories(platform_db, ["US-06"], client=client)

    assert result["calls"] == 2
    _, kwargs = client.calls[1]
    assert kwargs["max_output_tokens"] >= 8192
    assert result["created"] == 3


@pytest.mark.unit
def test_repair_prompt_contains_the_defect_and_the_schema_rules():
    broken = cases_json()[:100]
    prompt = build_story_prompt(
        {"story": {"id": "US-01", "title": "T", "description": "D"}, "criteria": [], "rules": []}
    )
    from istai.llm.prompts import build_repair_prompt

    repair = build_repair_prompt(
        prompt, defect="JSON incomplet", received=broken, tests_per_story=6
    )
    assert "JSON incomplet" in repair
    assert "exactement 6 cas" in repair
    assert "guillemet" in repair
