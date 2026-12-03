"""Analyse et validation de la réponse JSON du LLM."""
from __future__ import annotations

import json
import re
from typing import Any

from istai.llm.errors import InvalidResponseError

REQUIRED_FIELDS = (
    "user_story_id",
    "objective",
    "preconditions",
    "test_data",
    "steps",
    "expected_result",
    "test_type",
    "technique",
    "acceptance_criterion",
)


def _extract_json_array(raw: str) -> Any:
    text = (raw or "").strip()
    if not text:
        raise InvalidResponseError("La réponse du modèle est vide.")
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    start = text.find("[")
    end = text.rfind("]")
    if start == -1 or end == -1 or end <= start:
        raise InvalidResponseError(
            "La réponse du modèle ne contient pas de tableau JSON de cas de test."
        )
    try:
        return json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise InvalidResponseError(f"JSON invalide dans la réponse du modèle : {exc}") from exc


def parse_test_cases(raw: str, expected_story_ids: set[str]) -> list[dict[str, Any]]:
    payload = _extract_json_array(raw)
    if isinstance(payload, dict):
        payload = payload.get("test_cases") or payload.get("cases")
    if not isinstance(payload, list) or not payload:
        raise InvalidResponseError("La réponse JSON doit être un tableau non vide de cas de test.")

    parsed: list[dict[str, Any]] = []
    for index, item in enumerate(payload, start=1):
        if not isinstance(item, dict):
            raise InvalidResponseError(f"Le cas n°{index} n'est pas un objet JSON.")
        missing = [field for field in REQUIRED_FIELDS if field not in item]
        if missing:
            raise InvalidResponseError(
                f"Le cas n°{index} ne contient pas les champs obligatoires : {', '.join(missing)}."
            )
        story_id = str(item["user_story_id"]).strip()
        if story_id not in expected_story_ids:
            raise InvalidResponseError(
                f"Le cas n°{index} référence une User Story inconnue : {story_id}."
            )
        test_type = str(item["test_type"]).strip().lower()
        if test_type not in {"positive", "negative"}:
            raise InvalidResponseError(
                f"Le cas n°{index} a un test_type invalide : {item['test_type']}."
            )
        steps = item["steps"]
        if not isinstance(steps, list) or not steps or not all(
            isinstance(step, str) and step.strip() for step in steps
        ):
            raise InvalidResponseError(f"Le cas n°{index} doit contenir une liste d'étapes.")
        test_data = item["test_data"]
        if not isinstance(test_data, dict):
            raise InvalidResponseError(f"Le cas n°{index} doit contenir un objet test_data.")
        parsed.append(
            {
                "user_story_id": story_id,
                "objective": str(item["objective"]).strip(),
                "preconditions": str(item["preconditions"]).strip(),
                "test_data": test_data,
                "steps": [str(step).strip() for step in steps],
                "expected_result": str(item["expected_result"]).strip(),
                "test_type": test_type,
                "technique": str(item["technique"]).strip(),
                "acceptance_criterion": str(item["acceptance_criterion"]).strip(),
                "automation_id": (
                    str(item["automation_id"]).strip()
                    if item.get("automation_id") not in (None, "", "null")
                    else None
                ),
            }
        )
    return parsed
