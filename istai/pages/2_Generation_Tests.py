"""Génération automatique des cas de test avec Gemini."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from istai.llm.errors import LLMError
from istai.llm.gemini_client import GeminiClient
from istai.llm.prompts import build_prompt
from istai.logging_config import get_logger
from istai.services.errors import ServiceError
from istai.services.test_generation_service import (
    MAX_CASES_PER_STORY,
    MIN_CASES_PER_STORY,
    generate_for_stories,
)
from istai.services.user_story_service import get_story, list_stories
from istai.ui import db_session, setup_page, show_llm_error

logger = get_logger("pages.generation")

setup_page("Génération des tests", "Generate Tests : analyse des exigences et appel au LLM", "🤖")

client = GeminiClient()
col1, col2 = st.columns([2, 1])
with col1:
    if client.configured:
        st.success(f"Gemini configuré — modèle : `{client.model}` — clé : {client.masked_key()}")
        st.caption(
            f"Délai par appel : {client.timeout_seconds:.0f} s · "
            f"tentatives : {client.max_attempts} · un appel Gemini par User Story."
        )
    else:
        st.warning(
            "Gemini n'est pas configuré : la génération IA est désactivée. "
            "Renseignez GEMINI_API_KEY dans le fichier .env (voir page Configuration)."
        )
with col2:
    st.page_link("istai/pages/8_Configuration.py", label="Ouvrir la configuration", icon="⚙️")

with db_session() as conn:
    stories = list_stories(conn)

story_labels = {
    story["id"]: f"{story['id']} — {story['title']}"
    + (" ⚠️" if story["needs_regeneration"] else "")
    for story in stories
}
selected = st.multiselect(
    "User Stories à analyser",
    options=list(story_labels),
    default=list(story_labels),
    format_func=lambda story_id: story_labels[story_id],
)
tests_per_story = st.slider(
    "Nombre de cas de test par User Story",
    MIN_CASES_PER_STORY,
    MAX_CASES_PER_STORY,
    5,
    help=(
        "Chaque User Story est envoyée dans un appel séparé : un nombre élevé de cas "
        "allonge la réponse et augmente le risque de troncature ou de surcharge."
    ),
)

col_a, col_b = st.columns(2)
with col_a:
    generate_clicked = st.button(
        "✨ Generate Tests", type="primary", use_container_width=True, disabled=not selected
    )
with col_b:
    preview_clicked = st.button(
        "👁️ Prévisualiser le prompt", use_container_width=True, disabled=not selected
    )

if preview_clicked:
    with db_session() as conn:
        details = [get_story(conn, story_id) for story_id in selected]
    st.info(
        "Aperçu du prompt multi-User Stories (usage pédagogique). La génération réelle "
        "envoie un prompt par User Story, plus court et plus fiable."
    )
    st.code(build_prompt(details, tests_per_story=tests_per_story), language="text")

if generate_clicked:
    if not client.configured:
        st.warning(
            "**Aucune clé API Gemini n'est configurée.**\n\n"
            "_type d'erreur : `MissingAPIKeyError`_"
        )
        st.info(
            "Copiez .env.example vers .env, renseignez GEMINI_API_KEY puis redémarrez "
            "Streamlit."
        )
    else:
        progress_bar = st.progress(0.0, text="Préparation de la génération…")

        def _progress(index: int, total: int, story_id: str) -> None:
            progress_bar.progress(
                (index - 1) / max(total, 1),
                text=f"Appel Gemini {index}/{total} — {story_id}",
            )

        try:
            with st.spinner("Gemini analyse les exigences et génère les cas de test…"):
                with db_session() as conn:
                    result = generate_for_stories(
                        conn,
                        selected,
                        tests_per_story=tests_per_story,
                        client=client,
                        progress=_progress,
                    )
            progress_bar.progress(1.0, text="Génération terminée")
            st.success(
                f"{result['created']} cas de test générés avec {result['model']} "
                f"({result['calls']} appel(s) Gemini, génération {result['generation_id']})."
            )
            if result["per_story"]:
                st.caption(
                    "Répartition : "
                    + ", ".join(f"{story} = {count}" for story, count in result["per_story"].items())
                )
            for warning in result["warnings"]:
                st.warning(warning)
            st.info(
                "Les cas générés sont en statut « generated ». Validez-les dans la page "
                "Validation avant toute exécution."
            )
        except (LLMError, ServiceError) as exc:
            progress_bar.empty()
            logger.warning("Échec de génération (%s) : %s", type(exc).__name__, exc)
            show_llm_error(exc)
        except Exception as exc:  # jamais présenté comme une erreur réseau
            progress_bar.empty()
            logger.exception("Erreur imprévue dans la page de génération")
            st.error(
                "**Une erreur imprévue est survenue dans la plateforme.**\n\n"
                f"_type d'erreur : `{type(exc).__name__}`_"
            )
            st.info(
                "Consultez data/logs/platform.log : la cause exacte y est enregistrée. "
                "Il ne s'agit pas nécessairement d'un problème de connexion."
            )
            with st.expander("Détails techniques"):
                st.code(f("{type(exc).__name__}: {exc}"), language="text")

st.divider()
st.subheader("Historique des générations")
with db_session() as conn:
    from istai.database import test_cases as test_repo

    generations = [dict(row) for row in test_repo.list_generations(conn)]
if generations:
    frame = pd.DataFrame(generations)
    st.dataframe(
        frame[["id", "user_story_ids", "model", "status", "test_count", "error", "created_at"]],
        use_container_width=True,
        hide_index=True,
    )
else:
    st.info("Aucune génération enregistrée.")

st.caption(
    "La régénération remplace les anciens cas des User Stories sélectionnées (ils passent en "
    "statut « obsolete » et restent consultables). Les autres User Stories ne sont pas touchées."
)
