"""Construction des prompts (Prompt Engineering) pour la génération boîte noire."""
from __future__ import annotations

import json
from typing import Any, Iterable

from istai.selenium_tests.catalog import CATALOG

OUTPUT_SCHEMA = {
    "user_story_id": "US-01",
    "objective": "Objectif mesurable du test",
    "preconditions": "État initial requis",
    "test_data": {"champ": "valeur"},
    "steps": ["Étape 1", "Étape 2"],
    "expected_result": "Résultat observable attendu",
    "test_type": "positive | negative",
    "technique": "Classes d'équivalence | Valeurs limites | Table de décision | Transition d'états | Scénario nominal | Robustesse",
    "acceptance_criterion": "AC-01",
    "automation_id": "Identifiant du catalogue ou null",
}


def _story_block(details: dict[str, Any]) -> dict[str, Any]:
    """Normalise une User Story, qu'elle soit plate ou imbriquée."""
    story = details.get("story") or details
    return {
        "id": story["id"],
        "titre": story["title"],
        "user_story": story["description"],
        "criteres_acceptation": [
            {"code": row["code"], "description": row["description"]}
            for row in details.get("criteria", [])
        ],
        "regles_metier": [
            {"code": row["code"], "description": row["description"]}
            for row in details.get("rules", [])
        ],
    }


def build_prompt(
    stories: Iterable[dict[str, Any]],
    *,
    tests_per_story: int = 5,
) -> str:
    """Construit un prompt demandant une sortie JSON strictement exploitable."""
    story_blocks = [_story_block(details) for details in stories]
    automation_catalog = [
        {"automation_id": key, "suites": sorted(mapping)}
        for key, mapping in CATALOG.items()
    ]
    return f"""Tu es un ingénieur QA senior certifié ISTQB. Ta mission est de concevoir des cas de test
boîte noire à partir d'exigences fonctionnelles, sans inventer de fonctionnalités absentes.

RÈGLES DE CONCEPTION
- Produis exactement {tests_per_story} cas de test par User Story.
- Couvre au minimum : un scénario positif, un scénario négatif, une classe d'équivalence,
  une valeur limite et, lorsque pertinent, une combinaison de conditions métier ou une
  transition d'états.
- Chaque cas doit être indépendant, reproductible et vérifiable par son résultat attendu.
- Les données de test doivent être concrètes (pas de placeholders comme <valeur>).
- Ne crée pas de doublons. Utilise les codes de critères d'acceptation fournis.
- Si le cas correspond à un scénario automatisable du catalogue, renseigne son automation_id.
  Sinon, mets automation_id à null (le cas restera manuel). N'invente jamais un automation_id.

USER STORIES ET RÈGLES MÉTIER
{json.dumps(story_blocks, ensure_ascii=False, indent=2)}

CATALOGUE DES SCÉNARIOS AUTOMATISABLES
{json.dumps(automation_catalog, ensure_ascii=False)}

FORMAT DE SORTIE OBLIGATOIRE
Retourne UNIQUEMENT un tableau JSON valide (sans Markdown, sans commentaire) dont chaque
élément respecte exactement cette structure :
{json.dumps(OUTPUT_SCHEMA, ensure_ascii=False, indent=2)}

Contraintes de valeurs :
- test_type vaut "positive" ou "negative".
- steps est un tableau d'au moins deux chaînes.
- test_data est un objet JSON (utilise {{}} si aucune donnée).
- acceptance_criterion reprend un code AC de la User Story concernée.
"""
