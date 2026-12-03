"""Analyse et validation de la réponse JSON du LLM.

La validation est stricte : un cas incomplet n'est jamais enregistré en base.
Deux modes sont disponibles :

- ``on_invalid="raise"`` (défaut) : la première anomalie interrompt la
  génération de la User Story concernée ;
- ``on_invalid="skip"`` : les cas invalides sont écartés et signalés dans
  ``warnings``, les cas valides sont conservés. Utilisé par le service pour
  qu'un seul cas mal formé ne fasse pas perdre toute une génération.
"""
from __future__ import annotations

import json
import re
from typing import Any, Literal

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

OnInvalid = Literal["raise", "skip"]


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
            "La réponse du modèle ne contient pas de tableau JSON de cas de test.",
            details=f"Réponse reçue ({len(text)} caractères) : {text[:300]}",
        )
    try:
        return json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise InvalidResponseError(
            "Le JSON renvoyé par le modèle est invalide (réponse probablement tronquée).",
            details=f"{exc} | extrait : {text[start:start + 300]}",
        ) from exc


def validate_case(item: dict[str, Any], index: int, expected_story_ids: set[str]) -> dict[str, Any]:
    """Valide un cas isolé et retourne sa forme normalisée.

    Lève ``InvalidResponseError`` si le cas n'est pas exploitable.
    """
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
        raise InvalidResponseError(f"Le cas n°{index} doit contenir une liste d'étapes non vide.")

    test_data = item["test_data"]
    if not isinstance(test_data, dict):
        raise InvalidResponseError(f"Le cas n°{index} doit contenir un objet test_data.")

    for field in ("objective", "expected_result"):
        if not str(item[field]).strip():
            raise InvalidResponseError(f"Le cas n°{index} a un champ {field} vide.")

    return {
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


def parse_test_cases(
    raw: str,
    expected_story_ids: set[str],
    *,
    on_invalid: OnInvalid = "raise",
    warnings: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Analyse la réponse du LLM et retourne les cas valides.

    ``warnings`` (liste mutable) recueille les cas écartés en mode ``skip``.
    """
    payload = _extract_json_array(raw)
    if isinstance(payload, dict):
        payload = payload.get("test_cases") or payload.get("cases")
    if not isinstance(payload, list) or not payload:
        raise InvalidResponseError("La réponse JSON doit être un tableau non vide de cas de test.")

    parsed: list[dict[str, Any]] = []
    for index, item in enumerate(payload, start=1):
        try:
            parsed.append(validate_case(item, index, expected_story_ids))
        except InvalidResponseError as exc:
            if on_invalid == "raise":
                raise
            if warnings is not None:
                warnings.append(f"Cas n°{index} ignoré : {exc}")
    if not parsed:
        raise InvalidResponseError(
            "Aucun cas de test exploitable dans la réponse du modèle.",
            details=f"{len(payload)} cas reçus, tous invalides.",
        )
    return parsed
