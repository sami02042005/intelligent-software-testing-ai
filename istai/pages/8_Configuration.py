"""Configuration de Gemini, des bases et de l'environnement d'exécution."""
from __future__ import annotations

import os

import streamlit as st

from config.settings import (
    GEMINI_MAX_ATTEMPTS,
    GEMINI_MAX_OUTPUT_TOKENS,
    GEMINI_MODEL,
    GEMINI_RESPONSE_SCHEMA,
    GEMINI_TIMEOUT_SECONDS,
    PLATFORM_DB_PATH,
    SELENIUM_BROWSER,
    SELENIUM_HEADLESS,
    TARGET_BASE_URL,
    TODO_DB_PATH,
)
from istai.database.seed import seed_demo_data
from istai.llm.errors import LLMError
from istai.llm.gemini_client import GeminiClient
from istai.services.execution_service import detect_browsers
from istai.ui import db_session, setup_page, show_llm_error

setup_page("Configuration", "Gemini, bases de données, navigateurs et données de démonstration", "⚙️")

client = GeminiClient()
st.subheader("Gemini (Google Gen AI)")
col1, col2 = st.columns(2)
with col1:
    st.markdown(f"**Clé API :** {'configurée ' + client.masked_key() if client.configured else 'absente'}")
    st.markdown(f"**Modèle :** `{GEMINI_MODEL}`")
with col2:
    st.markdown(f"**SDK :** `google-genai`")
    st.markdown("**Emplacement :** variable `GEMINI_API_KEY` du fichier `.env`")
    st.markdown(
        f"**Délai / tentatives :** {GEMINI_TIMEOUT_SECONDS:.0f} s / {GEMINI_MAX_ATTEMPTS}"
    )
    st.markdown(f"**Sortie structurée :** `{GEMINI_RESPONSE_SCHEMA}`")
    st.caption(
        "Un appel Gemini par User Story, schéma JSON imposé au modèle"
        + (
            f" — budget de sortie : {GEMINI_MAX_OUTPUT_TOKENS} tokens."
            if GEMINI_MAX_OUTPUT_TOKENS
            else " — budget de sortie : 4096 tokens (défaut)."
        )
    )

if not client.configured:
    st.warning(
        "Aucune clé n'est chargée. Créez un fichier `.env` à la racine du projet à partir de "
        "`.env.example`, renseignez `GEMINI_API_KEY`, puis redémarrez Streamlit. "
        "La clé n'est jamais demandée dans l'interface et n'est jamais commitée."
    )
    st.code(
        "copy .env.example .env   # Windows PowerShell\n"
        "notepad .env             # renseignez GEMINI_API_KEY\n"
        "streamlit run app.py",
        language="powershell",
    )
else:
    if st.button("🔌 Tester la connexion Gemini", type="primary"):
        try:
            with st.spinner("Appel réel à l'API Gemini…"):
                response = client.test_connection()
            st.success("Connexion Gemini réussie.")
            st.code(response, language="json")
        except LLMError as exc:
            show_llm_error(exc)

st.divider()
st.subheader("Environnement")
col_a, col_b = st.columns(2)
with col_a:
    st.markdown(f"**Base plateforme :** `{PLATFORM_DB_PATH}`")
    st.markdown(f"**Base To-Do List :** `{TODO_DB_PATH}`")
    st.markdown(f"**URL cible Selenium :** `{TARGET_BASE_URL}`")
with col_b:
    st.markdown(f"**Navigateur par défaut :** `{SELENIUM_BROWSER}`")
    st.markdown(f"**Mode headless :** `{SELENIUM_HEADLESS}`")
    st.markdown(f"**Seuil performance :** `{os.getenv('PERF_THRESHOLD_SECONDS', '5')} s`")
    st.markdown("**Journal technique :** `data/logs/platform.log`")

st.markdown("**Navigateurs détectés sur le PATH :**")
for browser, path in detect_browsers().items():
    st.write(f"- {browser} : {path or 'non détecté'}")

st.divider()
st.subheader("Données de démonstration")
st.write(
    "Réinitialise les 6 User Stories et les 30 cas de test de démonstration, et efface "
    "l'historique des exécutions. Utile avant une présentation."
)
with st.form("reset_demo"):
    confirm = st.checkbox("Je confirme la réinitialisation complète des données de démonstration")
    reset = st.form_submit_button("Réinitialiser les données de démonstration")
    if reset:
        if not confirm:
            st.error("Cochez la confirmation pour réinitialiser.")
        else:
            with db_session() as conn:
                seed_demo_data(conn, force=True)
            st.success("Données de démonstration réinitialisées.")
            st.rerun()
