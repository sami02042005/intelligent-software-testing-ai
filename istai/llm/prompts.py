"""Construction des prompts (Prompt Engineering) pour la génération boîte noire.

Deux granularités sont proposées :

- ``build_story_prompt`` : **un appel Gemini par User Story**. C'est ce que
  utilise le service de génération. Un prompt court (≈ 5,5 ko) et une sortie
  de 5 cas seulement réduisent fortement les risques de surcharge (HTTP 503),
  de délai dépassé et de réponse tronquée.
- ``build_prompt`` : plusieurs User Stories dans un seul prompt, conservé
  pour la prévisualisation pédagogique dans l'interface (bouton
  « Prévisualiser le prompt »).
"""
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
    "technique": (
        "Classes d'équivalence | Valeurs limites | Table de décision | "
        "Transition d'états | Scénario nominal | Robustesse"
    ),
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


def _design_rules(tests_per_story: int) -> str:
    return f"""RÈGLES DE CONCEPTION
- Produis exactement {tests_per_story} cas de test pour la User Story fournie.
- Couvre au minimum : un scénario positif, un scénario négatif, une classe d'équivalence,
  une valeur limite et, lorsque pertinent, une combinaison de conditions métier ou une
  transition d'états.
- Chaque cas doit être indépendant, reproductible et vérifiable par son résultat attendu.
- Les données de test doivent être concrètes (pas de placeholders comme <valeur>).
- Ne crée pas de doublons. Utilise les codes de critères d'acceptation fournis.
- Si le cas correspond à un scénario automatisable du catalogue, renseigne son automation_id.
  Sinon, mets automation_id à null (le cas restera manuel). N'invente jamais un automation_id."""


def _output_format() -> str:
    return f"""FORMAT DE SORTIE OBLIGATOIRE
Retourne UNIQUEMENT un tableau JSON valide (sans Markdown, sans commentaire) dont chaque
élément respecte exactement cette structure :
{json.dumps(OUTPUT_SCHEMA, ensure_ascii=False, indent=2)}

Contraintes de valeurs :
- test_type vaut "positive" ou "negative".
- steps est un tableau d'au moins deux chaînes.
- test_data est un objet JSON (utilise {{}} si aucune donnée).
- acceptance_criterion reprend un code AC de la User Story concernée.
- Les neuf champs de la structure sont obligatoires pour chaque cas."""


def _catalog_json() -> str:
    return json.dumps(
        [
            {"automation_id": key, "suites": sorted(mapping)}
            for key, mapping in CATALOG.items()
        ],
        ensure_ascii=False,
    )


ROLE = (
    "Tu es un ingénieur QA senior certifié ISTQB. Ta mission est de concevoir des cas de test\n"
    "boîte noire à partir d'exigences fonctionnelles, sans inventer de fonctionnalités absentes."
)


def build_story_prompt(details: dict[str, Any], *, tests_per_story: int = 5) -> str:
    """Prompt court pour **une seule** User Story (utilisé par la génération)."""
    story_block = _story_block(details)
    return f"""{ROLE}

{_design_rules(tests_per_story)}

USER STORY ET RÈGLES MÉTIER
{json.dumps([story_block], ensure_ascii=False, indent=2)}

CATALOGUE DES SCÉNARIOS AUTOMATISABLES
{_catalog_json()}

{_output_format()}
"""


def build_prompt(
    stories: Iterable[dict[str, Any]],
    *,
    tests_per_story: int = 5,
) -> str:
    """Prompt multi-User Stories (prévisualisation et usage pédagogique).

    La génération réelle appelle ``build_story_prompt`` une fois par User Story :
    un appel unique pour 30 cas produit des réponses longues, plus exposées aux
    erreurs 503, aux délais dépassés et aux réponses tronquées.
    """
    story_blocks = [_story_block(details) for details in stories]
    return f"""{ROLE}

{_design_rules(tests_per_story)}

USER STORIES ET RÈGLES MÉTIER
{json.dumps(story_blocks, ensure_ascii=False, indent=2)}

CATALOGUE DES SCÉNARIOS AUTOMATISABLES
{_catalog_json()}

{_output_format()}
"""
