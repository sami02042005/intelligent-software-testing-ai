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

#: Champs obligatoires de chaque cas, dans l'ordre imposé au modèle.
CASE_FIELDS = (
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

#: Exemple de cas complet, montré au modèle (une valeur = une chaîne).
OUTPUT_SCHEMA = {
    "user_story_id": "US-01",
    "objective": "Objectif mesurable du test",
    "preconditions": "État initial requis",
    "test_data": [{"cle": "email", "valeur": "demo@example.com"}],
    "steps": ["Étape 1", "Étape 2"],
    "expected_result": "Résultat observable attendu",
    "test_type": "positive",
    "technique": (
        "Classes d'équivalence, valeurs limites, table de décision, "
        "transition d'états, scénario nominal ou robustesse"
    ),
    "acceptance_criterion": "AC-01",
    "automation_id": "Registre de l'interface",
}

#: Schéma de réponse imposé à l'API Gemini (JSON Schema accepté par le SDK).
#:
#: ``test_data`` est une **liste de paires clé/valeur** : l'API Gemini
#: (Developer API) refuse ``additionalProperties``, seule cette forme permet
#: de garantir un objet libre tout en restant valide côté schéma.
#: ``automation_id`` reste une chaîne : le modèle écrit ``"null"`` ou
#: ``"US01_REGISTER_VALID"``, et le parseur convertit ``"null"`` en ``None``.
TEST_CASES_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "test_cases": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "user_story_id": {"type": "string"},
                    "objective": {"type": "string"},
                    "preconditions": {"type": "string"},
                    "test_data": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "cle": {"type": "string"},
                                "valeur": {"type": "string"},
                            },
                            "required": ["cle", "valeur"],
                        },
                    },
                    "steps": {"type": "array", "items": {"type": "string"}},
                    "expected_result": {"type": "string"},
                    "test_type": {"type": "string", "enum": ["positive", "negative"]},
                    "technique": {"type": "string"},
                    "acceptance_criterion": {"type": "string"},
                    "automation_id": {"type": "string"},
                },
                "required": list(CASE_FIELDS),
            },
        }
    },
    "required": ["test_cases"],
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
- Tous les champs de chaque cas sont remplis : un cas incomplet est rejeté.
- Ne crée pas de doublons. Utilise les codes de critères d'acceptation fournis.
- Si le cas correspond à un scénario automatisable du catalogue, renseigne son automation_id.
  Sinon, mets automation_id à null (le cas restera manuel). N'invente jamais un automation_id."""


def _output_format() -> str:
    return f"""FORMAT DE SORTIE OBLIGATOIRE
Retourne UNIQUEMENT un objet JSON valide, sans Markdown, sans clôture ```, sans commentaire
et sans aucun texte avant ou après, de cette forme exacte :

{{"test_cases": [ <cas n°1>, <cas n°2>, … ]}}

Structure d'un cas (les neuf clés ci-dessous sont OBLIGATOIRES et toujours présentes) :
{json.dumps(OUTPUT_SCHEMA, ensure_ascii=False, indent=2)}

Contraintes de valeurs — elles évitent un JSON refusé :
- user_story_id : exactement l'identifiant fourni dans la User Story.
- objective, preconditions, expected_result, technique, acceptance_criterion : chaînes non vides.
- test_data : tableau de paires {{"cle": "nom du champ", "valeur": "valeur saisie"}}
  (utilise [] si aucune donnée n'est nécessaire).
- steps : tableau d'au moins deux chaînes, une étape = une action.
- test_type : exactement "positive" ou "negative".
- acceptance_criterion : un code AC réellement présent dans la User Story.
- automation_id : un identifiant du catalogue, sinon "null".
- N'utilise JAMAIS de guillemet double (") à l'intérieur d'une valeur : pour citer un
  libellé d'interface, emploie des apostrophes ou des guillemets simples ('…'). Un
  guillemet double non échappé rend le JSON invalide.
- Chaque valeur tient sur une seule ligne, sans retour à la ligne."""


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


def build_repair_prompt(
    original_prompt: str,
    *,
    defect: str,
    received: str,
    tests_per_story: int,
) -> str:
    """Prompt de **réparation** : rejoue la demande en expliquant le défaut.

    Envoy uniquement après une réponse inexploitable (JSON mal formé,
    tronqué, forme inattendue ou champ manquant). Il ne s'agit pas d'un
    deuxième appel identique : le défaut constaté et un extrait de la réponse
    fautive sont fournis au modèle.
    """
    excerpt = (received or "").strip()
    if len(excerpt) > 1200:
        excerpt = excerpt[:600] + " … " + excerpt[-600:]
    return f"""{original_prompt}

CORRECTION DEMANDÉE
La réponse précédente a été refusée par le validateur automatique pour la raison suivante :
{defect}

Extrait de la réponse refusée (ne le recopie pas tel quel) :
{excerpt}

Réponds à nouveau, en respectant strictement le FORMAT DE SORTIE OBLIGATOIRE :
- un unique objet JSON {{"test_cases": [...]}} ;
- exactement {tests_per_story} cas, tous complets (les neuf clés obligatoires) ;
- aucune clôture Markdown, aucun texte autour du JSON ;
- aucun guillemet double à l'intérieur des valeurs ;
- test_data sous forme de paires {{"cle": …, "valeur": …}}.
"""
