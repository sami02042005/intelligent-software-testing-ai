"""Analyse et validation de la réponse JSON du modèle.

Le parseur ne devine jamais : chaque rejet est **classé** et le message dit
exactement ce qui ne va pas. ``InvalidResponseError.reason`` vaut :

``empty``     réponse vide ;
``no_json``   aucun document JSON dans le texte (réponse en prose) ;
``truncated`` document JSON commencé mais non refermé (réponse coupée) ;
``syntax``    document complet mais **mal formé** (souvent un guillemet double
              non échappé à l'intérieur d'une valeur française) ;
``shape``     JSON valide mais pas de la forme attendue (tableau de cas ou
              objet ``{"test_cases": [...]}``) ;
``field``     cas incomplet (champ obligatoire absent) ;
``value``     champ présent mais inexploitable (type, enum, liste vide…).

Deux modes de validation d'un cas :

- ``on_invalid="raise"`` (défaut) : la première anomalie interrompt l'analyse ;
  c'est le mode utilisé par la génération, qui déclenche ensuite une tentative
  de réparation ;
- ``on_invalid="skip"`` : les cas invalides sont écartés et signalés dans
  ``warnings``. Aucun cas invalide n'est jamais enregistré, quel que soit le
  mode.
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

#: Clé objet acceptée en plus du tableau nu.
CASES_KEY = "test_cases"

#: Paires clé/valeur acceptées pour ``test_data`` (le schéma impose cle/valeur).
_PAIR_KEY_NAMES = ("cle", "clé", "key", "champ", "nom")
_PAIR_VALUE_NAMES = ("valeur", "value", "val")

OnInvalid = Literal["raise", "skip"]

_FENCE_START = re.compile(r"^\s*```[a-zA-Z0-9_-]*\s*")
_FENCE_END = re.compile(r"\s*```\s*$")


# ----------------------------------------------------------------------
# Extraction du JSON
# ----------------------------------------------------------------------
def _strip_markdown_fences(text: str) -> str:
    """Retire une éventuelle clôture ```…``` (le modèle en ajoute parfois)."""
    stripped = text.strip()
    if not stripped.startswith("```"):
        return stripped
    stripped = _FENCE_START.sub("", stripped)
    return _FENCE_END.sub("", stripped).strip()


def _scan_json_value(text: str, start: int) -> tuple[int, bool]:
    """Scanne un document JSON depuis ``start`` en ignorant les chaînes.

    Retourne ``(index_de_fin, complet)``. ``complet`` vaut ``False`` lorsque le
    document s'arrête sans que l'accolade/crochet ouvrant ne soit refermé :
    c'est la signature d'une réponse tronquée.
    """
    opening = text[start]
    closing = "}" if opening == "{" else "]"
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == opening:
            depth += 1
        elif char == closing:
            depth -= 1
            if depth == 0:
                return index, True
    return len(text), False


def _first_json_start(text: str) -> int:
    positions = [pos for pos in (text.find("{"), text.find("[")) if pos != -1]
    return min(positions) if positions else -1


def _excerpt(text: str, position: int, radius: int = 90) -> str:
    start = max(0, position - radius)
    end = min(len(text), position + radius)
    return text[start:end].replace("\n", "\\n")


def _decode(raw: str) -> tuple[Any, str]:
    """Décode la réponse brute et retourne ``(payload, mode)``.

    ``mode`` documente le chemin emprunté : ``clean``, ``fenced`` ou
    ``embedded`` (JSON entouré de texte). Toute anomalie lève une
    ``InvalidResponseError`` classée.
    """
    text = (raw or "").strip()
    if not text:
        raise InvalidResponseError(
            "La réponse du modèle est vide.", reason="empty", retryable=True
        )

    fenced = text.startswith("```")
    body = _strip_markdown_fences(text)
    if not body:
        raise InvalidResponseError(
            "La réponse du modèle est vide.", reason="empty", retryable=True
        )

    try:
        return json.loads(body), "fenced" if fenced else "clean"
    except json.JSONDecodeError:
        pass

    start = _first_json_start(body)
    if start == -1:
        raise InvalidResponseError(
            "La réponse du modèle ne contient aucun JSON (réponse en texte libre).",
            reason="no_json",
            retryable=True,
            details=f"Réponse reçue ({len(body)} caractères) : {body[:240]!r}",
        )

    end, complete = _scan_json_value(body, start)
    if not complete:
        raise InvalidResponseError(
            "La réponse JSON est incomplète : le document s'arrête avant sa fermeture "
            "(réponse tronquée, budget de tokens épuisé).",
            reason="truncated",
            retryable=True,
            details=(
                f"{len(body)} caractères reçus, document ouvert à la position {start} "
                f"toujours non refermé. Fin reçue : {body[-160:]!r}"
            ),
        )

    snippet = body[start : end + 1]
    remainder = body[end + 1 :].strip()
    if remainder[:1] in {"{", "["}:
        second_end, second_complete = _scan_json_value(body, end + 1 + body[end + 1 :].find(remainder[:1]))
        if second_complete and second_end > end:
            raise InvalidResponseError(
                "La réponse contient plusieurs documents JSON : un seul est attendu.",
                reason="shape",
                retryable=True,
                details=f"Premier document : {snippet[:160]!r} | début du second : {remainder[:160]!r}",
            )

    try:
        return json.loads(snippet), "embedded"
    except json.JSONDecodeError as exc:
        raise InvalidResponseError(
            "Le JSON renvoyé par le modèle est mal formé : "
            f"syntaxe invalide ligne {exc.lineno}, colonne {exc.colno} ({exc.msg}).",
            reason="syntax",
            retryable=True,
            details=(
                f"Zone fautive : {_excerpt(snippet, exc.pos)!r}. "
                "Cause la plus fréquente : un guillemet double non échappé à "
                "l'intérieur d'une valeur."
            ),
        ) from exc


def _extract_cases(payload: Any) -> list[Any]:
    """Contrôle la forme du document : tableau ou objet ``test_cases``."""
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        value = payload.get(CASES_KEY)
        if isinstance(value, list):
            return value
        raise InvalidResponseError(
            f"L'objet JSON reçu ne contient pas la clé « {CASES_KEY} » attendue.",
            reason="shape",
            retryable=True,
            details=f"Clés reçues : {sorted(payload)}",
        )
    raise InvalidResponseError(
        f"Le JSON doit être un tableau de cas de test ou un objet « {CASES_KEY} » "
        f"(reçu : {type(payload).__name__}).",
        reason="shape",
        retryable=True,
        details=f"Valeur reçue : {str(payload)[:160]!r}",
    )


# ----------------------------------------------------------------------
# Validation d'un cas
# ----------------------------------------------------------------------
def _normalize_test_data(value: Any, index: int) -> dict[str, Any]:
    """Normalise ``test_data`` : objet libre ou liste de paires clé/valeur.

    Le schéma de réponse imposé au modèle produit une liste de paires
    ``[{"cle": …, "valeur": …}]`` (seule forme objet libre acceptée par l'API
    Gemini). L'objet libre reste accepté pour les réponses hors schéma.
    """
    if isinstance(value, dict):
        return {str(key): val for key, val in value.items()}
    if isinstance(value, list):
        data: dict[str, Any] = {}
        for position, pair in enumerate(value, start=1):
            if not isinstance(pair, dict):
                raise InvalidResponseError(
                    f"Le cas n°{index} : la paire n°{position} de test_data n'est pas un objet.",
                    reason="value",
                )
            lowered = {str(key).lower(): val for key, val in pair.items()}
            key = next((lowered[name] for name in _PAIR_KEY_NAMES if name in lowered), None)
            val = next((lowered[name] for name in _PAIR_VALUE_NAMES if name in lowered), None)
            if key in (None, "") or val is None:
                raise InvalidResponseError(
                    f"Le cas n°{index} : la paire n°{position} de test_data doit contenir "
                    "« cle » et « valeur ».",
                    reason="value",
                    details=f"Paire reçue : {pair!r}",
                )
            data[str(key)] = val
        return data
    raise InvalidResponseError(
        f"Le cas n°{index} doit contenir un objet test_data "
        f"(ou une liste de paires clé/valeur) ; reçu : {type(value).__name__}.",
        reason="value",
    )


def validate_case(item: Any, index: int, expected_story_ids: set[str]) -> dict[str, Any]:
    """Valide un cas isolé et retourne sa forme normalisée.

    Lève ``InvalidResponseError`` (``reason`` = ``field`` ou ``value``) si le cas
    n'est pas exploitable. Aucune donnée n'est complétée ni inventée.
    """
    if not isinstance(item, dict):
        raise InvalidResponseError(
            f"Le cas n°{index} n'est pas un objet JSON (reçu : {type(item).__name__}).",
            reason="shape",
        )

    missing = [field for field in REQUIRED_FIELDS if field not in item]
    if missing:
        raise InvalidResponseError(
            f"Le cas n°{index} ne contient pas les champs obligatoires : {', '.join(missing)}.",
            reason="field",
            retryable=True,
            details=f"Champs reçus : {sorted(item)}",
        )

    story_id = str(item["user_story_id"]).strip()
    if story_id not in expected_story_ids:
        raise InvalidResponseError(
            f"Le cas n°{index} référence une User Story inconnue : {story_id}.",
            reason="value",
            details=f"User Stories attendues : {sorted(expected_story_ids)}",
        )

    test_type = str(item["test_type"]).strip().lower()
    if test_type not in {"positive", "negative"}:
        raise InvalidResponseError(
            f"Le cas n°{index} a un test_type invalide : {item['test_type']}.",
            reason="value",
        )

    steps = item["steps"]
    if not isinstance(steps, list) or not steps or not all(
        isinstance(step, str) and step.strip() for step in steps
    ):
        raise InvalidResponseError(
            f"Le cas n°{index} doit contenir une liste d'étapes non vide.", reason="value"
        )

    for field in ("objective", "preconditions", "expected_result", "technique", "acceptance_criterion"):
        if not str(item[field]).strip():
            raise InvalidResponseError(
                f"Le cas n°{index} a un champ {field} vide.", reason="value"
            )

    automation_id = item.get("automation_id")
    if isinstance(automation_id, str) and automation_id.strip().lower() in {"", "null", "none", "n/a"}:
        automation_id = None

    return {
        "user_story_id": story_id,
        "objective": str(item["objective"]).strip(),
        "preconditions": str(item["preconditions"]).strip(),
        "test_data": _normalize_test_data(item["test_data"], index),
        "steps": [str(step).strip() for step in steps],
        "expected_result": str(item["expected_result"]).strip(),
        "test_type": test_type,
        "technique": str(item["technique"]).strip(),
        "acceptance_criterion": str(item["acceptance_criterion"]).strip(),
        "automation_id": str(automation_id).strip() if automation_id not in (None, "") else None,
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
    payload, mode = _decode(raw)
    items = _extract_cases(payload)
    if not items:
        raise InvalidResponseError(
            "La réponse JSON ne contient aucun cas de test.", reason="shape", retryable=True
        )

    parsed: list[dict[str, Any]] = []
    for index, item in enumerate(items, start=1):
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
            reason="shape",
            retryable=True,
            details=f"{len(items)} cas reçus (format d'extraction : {mode}), tous invalides.",
        )
    return parsed
