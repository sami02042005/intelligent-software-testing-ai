"""Génération automatique des cas de test avec Gemini."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from istai.llm.errors import LLMError, MissingAPIKeyError
from istai.llm.gemini_client import GeminiClient
from istai.llm.prompts import build_prompt
from istai.services.test_generation_service import generate_for_stories
from istai.services.user_story_service import get_story, list_stories
from istai.ui import db_session, setup_page, show_llm_error

setup_page("Génération des tests", "Generate Tests : analyse des exigences et appel au LLM", "🤖")

client = GeminiClient()
col1, col2 = st.columns([2, 1])
with col1:
    if client.configured:
        st.success(f"Gemini configuré — modèle : `{client.model}` — clé : {client.masked_key()}")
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
tests_per_story = st.slider("Nombre de cas de test par User Story", 3, 8, 5)

col_a, col_b = st.columns(2)
with col_a:
    generate_clicked = st.button(
        "✨ Generate Tests", type="primary", use_container_width=True, disabled=not selected
    )
with col_b:
    preview_clicked = st.button("👁️ Prévisualiser le prompt", use_container_width=True, disabled=not selected)

if preview_clicked:
    with db_session() as conn:
        details = [get_story(conn, story_id) for story_id in selected]
    st.code(build_prompt(details, tests_per_story=tests_per_story), language="text")

if generate_clicked:
    if not client.configured:
        show_llm_error(MissingAPIKeyError(
            "Clé API absente. Ajoutez GEMINI_API_KEY dans .env puis redémarrez Streamlit."
        ))
    else:
        try:
            with st.spinner("Gemini analyse les exigences et génère les cas de test…"):
                with db_session() as conn:
                    result = generate_for_stories(
                        conn, selected, tests_per_story=tests_per_story, client=client
                    )
            st.success(
                f"{result['created']} cas de test générés avec {result['model']} "
                f"(génération {result['generation_id']})."
            )
            for warning in result["warnings"]:
                st.warning(warning)
            st.info("Les cas générés sont en statut « generated ». Validez-les dans la page Validation.")
        except LLMError as exc:
            show_llm_error(exc)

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
