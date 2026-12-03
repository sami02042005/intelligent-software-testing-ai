"""Orchestration de la génération IA des cas de test.

« Generate Tests » appelle le LLM puis persiste les cas.
« Run Tests » n'utilise jamais ce module : il exécute les cas déjà validés.

Choix de conception (correction du bug « Impossible de joindre le service
Gemini ») :

1. **un appel Gemini par User Story** au lieu d'un appel unique pour 30 cas :
   prompt plus court, sortie plus courte, donc beaucoup moins de réponses
   tronquées, de délais dépassés et de HTTP 503 ;
2. **validation avant écriture** : aucun cas invalide n'atteint SQLite ;
3. **écriture transactionnelle** : tout ou rien, jamais de génération
   partiellement enregistrée ;
4. **séparation stricte des erreurs** : une erreur SQLite devient une
   ``PersistenceError``, une erreur Gemini reste une ``LLMError`` ;
5. la ligne d'audit de la génération survit à un échec pour le diagnostic.
"""
from __future__ import annotations

import sqlite3
import uuid
from typing import Any, Callable

from config.settings import GEMINI_MODEL
from istai.database import test_cases as test_repo
from istai.database import user_stories as story_repo
from istai.llm.errors import InvalidResponseError, LLMError, LLMResponseTruncatedError
from istai.llm.gemini_client import DEFAULT_MAX_OUTPUT_TOKENS, MAX_OUTPUT_TOKENS_CEILING, GeminiClient
from istai.llm.parser import parse_test_cases
from istai.llm.prompts import TEST_CASES_SCHEMA, build_repair_prompt, build_story_prompt
from istai.logging_config import get_logger
from istai.selenium_tests.catalog import CATALOG
from istai.services.errors import GenerationIncompleteError, PersistenceError
from istai.services.requirements import compute_requirements_hash
from istai.services.user_story_service import get_story

logger = get_logger("services.generation")

ProgressCallback = Callable[[int, int, str], None]

MIN_CASES_PER_STORY = 1
MAX_CASES_PER_STORY = 10

#: Une seule tentative de réparation par User Story (jamais de boucle).
MAX_REPAIR_ATTEMPTS = 1


def _defect_summary(exc: InvalidResponseError) -> str:
    """Texte court décrivant le défaut, injecté dans le prompt de réparation."""
    labels = {
        "empty": "réponse vide",
        "no_json": "aucun JSON dans la réponse (texte libre)",
        "truncated": "JSON incomplet : la réponse s'arrête avant la fin",
        "syntax": "JSON mal formé (syntaxe invalide)",
        "shape": "forme JSON inattendue (tableau ou objet « test_cases » attendu)",
        "field": "champ obligatoire manquant dans un cas",
        "value": "valeur de champ inexploitable",
    }
    label = labels.get(exc.reason or "", "réponse inexploitable")
    return f"{label}. Détail : {exc.message}"


def _generate_cases_for_story(
    client: GeminiClient,
    details: dict[str, Any],
    story_id: str,
    tests_per_story: int,
    warnings: list[str],
) -> tuple[list[dict[str, Any]], int]:
    """Produit les cas d'**une** User Story avec une reprise limitée.

    Séquence : appel nominal → (si troncature) nouvel appel avec un budget de
    sortie doublé → (si réponse inexploitable) **une** réparation guidée par le
    défaut constaté. Aucune écriture n'a lieu ici : rien ne peut donc être
    dupliqué.
    """
    prompt = build_story_prompt(details, tests_per_story=tests_per_story)
    calls = 0

    calls += 1  # appel nominal (compté même si l'appel échoue)
    try:
        raw = client.generate_json(prompt, response_schema=TEST_CASES_SCHEMA)
    except LLMResponseTruncatedError as exc:
        budget = min(
            max(int(client.max_output_tokens or 0), DEFAULT_MAX_OUTPUT_TOKENS) * 2,
            MAX_OUTPUT_TOKENS_CEILING,
        )
        logger.warning(
            "%s : réponse tronquée, nouvelle tentative avec max_output_tokens=%d",
            story_id,
            budget,
        )
        warnings.append(
            f"{story_id} : réponse tronquée, nouvel appel avec un budget de {budget} tokens."
        )
        calls += 1
        raw = client.generate_json(
            prompt, response_schema=TEST_CASES_SCHEMA, max_output_tokens=budget
        )

    try:
        cases = parse_test_cases(raw, {story_id})
    except InvalidResponseError as exc:
        logger.warning(
            "%s : réponse rejetée (reason=%s) : %s", story_id, exc.reason, exc.message
        )
        warnings.append(
            f"{story_id} : réponse rejetée ({exc.reason}) — réparation demandée."
        )
        repair_prompt = build_repair_prompt(
            prompt,
            defect=_defect_summary(exc),
            received=str(exc.details or ""),
            tests_per_story=tests_per_story,
        )
        try:
            calls += 1
            repaired = client.generate_json(
                repair_prompt, response_schema=TEST_CASES_SCHEMA, temperature=0.0
            )
            cases = parse_test_cases(repaired, {story_id})
        except InvalidResponseError as second:
            raise InvalidResponseError(
                f"{story_id} : {second.message}",
                hint=second.hint,
                details=second.details,
                retryable=second.retryable,
                reason=second.reason,
            ) from second

    if len(cases) > tests_per_story:
        warnings.append(
            f"{story_id} : {len(cases) - tests_per_story} cas en trop ignorés "
            f"(limite fixée à {tests_per_story})."
        )
        cases = cases[:tests_per_story]
    if len(cases) < tests_per_story:
        warnings.append(
            f"{story_id} : {len(cases)} cas produits au lieu de {tests_per_story} demandés."
        )
    if not cases:
        raise GenerationIncompleteError(
            f"La génération n'a produit aucun cas exploitable pour {story_id}."
        )
    return cases, calls


def _finish_generation(
    conn: sqlite3.Connection,
    generation_id: str,
    status: str,
    test_count: int,
    error: str | None = None,
) -> None:
    """Met à jour la ligne d'audit sans masquer l'erreur d'origine."""
    try:
        test_repo.update_generation(
            conn, generation_id, status=status, test_count=test_count, error=error
        )
        conn.commit()
    except sqlite3.Error:  # pragma: no cover - défense en profondeur
        logger.exception("Impossible de mettre à jour la génération %s", generation_id)


def generate_for_stories(
    conn: sqlite3.Connection,
    story_ids: list[str],
    *,
    tests_per_story: int = 5,
    client: GeminiClient | None = None,
    progress: ProgressCallback | None = None,
) -> dict[str, Any]:
    """Génère et enregistre les cas de test pour les User Stories demandées.

    Retourne un dictionnaire : ``generation_id``, ``created``, ``warnings``,
    ``model``, ``calls`` et ``per_story``.
    """
    if not story_ids:
        raise LLMError("Sélectionnez au moins une User Story à analyser.")
    if not MIN_CASES_PER_STORY <= tests_per_story <= MAX_CASES_PER_STORY:
        raise LLMError(
            f"Le nombre de cas par User Story doit être compris entre "
            f"{MIN_CASES_PER_STORY} et {MAX_CASES_PER_STORY}."
        )

    client = client or GeminiClient()
    generation_id = f"GEN-{uuid.uuid4().hex[:12]}"
    model = client.model or GEMINI_MODEL

    stories: list[dict[str, Any]] = []
    for story_id in story_ids:
        details = get_story(conn, story_id)
        if details is None:
            raise LLMError(f"User Story introuvable : {story_id}")
        stories.append(details)

    # 1. Ligne d'audit créée dans sa propre transaction : elle subsistera même si
    #    la génération échoue ensuite (traçabilité du diagnostic).
    try:
        test_repo.create_generation(conn, generation_id, story_ids, model, "running", 0)
        conn.commit()
    except sqlite3.Error as exc:
        raise PersistenceError(details=f"{type(exc).__name__}: {exc}") from exc

    # 2. Appels Gemini : un par User Story.
    collected: dict[str, list[dict[str, Any]]] = {}
    warnings: list[str] = []
    calls = 0
    try:
        for index, details in enumerate(stories, start=1):
            story_id = str(details["id"])
            if progress is not None:
                progress(index, len(stories), story_id)
            cases, story_calls = _generate_cases_for_story(
                client, details, story_id, tests_per_story, warnings
            )
            calls += story_calls
            collected[story_id] = cases
    except (LLMError, GenerationIncompleteError) as exc:
        logger.warning(
            "Génération %s interrompue (%s) : %s", generation_id, type(exc).__name__, exc
        )
        _finish_generation(conn, generation_id, "error", 0, error=str(exc))
        raise
    except Exception as exc:  # erreur applicative inattendue, jamais « réseau »
        logger.exception("Erreur inattendue pendant la génération %s", generation_id)
        _finish_generation(
            conn, generation_id, "error", 0, error=f"{type(exc).__name__}: {exc}"
        )
        raise LLMError(
            "Erreur inattendue pendant la génération des cas de test.",
            hint=(
                "Consultez data/logs/platform.log : la cause exacte y est enregistrée. "
                "La connexion Internet n'est pas nécessairement en cause."
            ),
            details=f"{type(exc).__name__}: {exc}",
        ) from exc

    # 3. Persistance transactionnelle : tout ou rien.
    created = 0
    per_story: dict[str, int] = {}
    try:
        with conn:  # transaction : commit si tout réussit, rollback sinon
            for details in stories:
                story_id = str(details["id"])
                story = story_repo.get_user_story(conn, story_id)
                criteria = [dict(row) for row in story_repo.list_criteria(conn, story_id)]
                rules = [dict(row) for row in story_repo.list_rules(conn, story_id)]
                requirements_hash = compute_requirements_hash(story, criteria, rules)

                test_repo.mark_obsolete_for_story(conn, story_id)
                next_number = test_repo.next_test_number(conn, story_id)

                for offset, case in enumerate(collected[story_id]):
                    automation_id = case.get("automation_id")
                    if automation_id and automation_id not in CATALOG:
                        warnings.append(
                            f"{story_id} : automation_id inconnu « {automation_id} » ignoré."
                        )
                        automation_id = None
                    suites = sorted(CATALOG[automation_id].keys()) if automation_id else ["functional"]
                    test_repo.create_test_case(
                        conn,
                        {
                            **case,
                            "id": f"TC-{story_id.replace('-', '')}-{next_number + offset:03d}",
                            "automation_id": automation_id,
                            "suites": suites,
                            "status": "generated",
                            "source": "gemini",
                            "generation_id": generation_id,
                            "requirements_hash": requirements_hash,
                        },
                    )
                    created += 1
                per_story[story_id] = len(collected[story_id])
                story_repo.set_requirements_state(
                    conn, story_id, requirements_hash, needs_regeneration=False
                )
    except sqlite3.Error as exc:
        conn.rollback()
        logger.exception("Échec de persistance de la génération %s", generation_id)
        _finish_generation(
            conn, generation_id, "error", 0, error=f"persistance: {type(exc).__name__}: {exc}"
        )
        raise PersistenceError(details=f"{type(exc).__name__}: {exc}") from exc

    _finish_generation(conn, generation_id, "success", created)
    logger.info(
        "Génération %s terminée : %d cas créés sur %d User Stories (%d appels Gemini)",
        generation_id,
        created,
        len(stories),
        calls,
    )
    return {
        "generation_id": generation_id,
        "created": created,
        "warnings": warnings,
        "model": model,
        "calls": calls,
        "per_story": per_story,
    }
