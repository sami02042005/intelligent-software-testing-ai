"""Catalogue des cas de test persistés et exports JSON/CSV."""
from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from config.settings import SUITES
from istai.services import test_case_service as service
from istai.services.user_story_service import list_stories
from istai.ui import db_session, setup_page

setup_page("Cas de test", "Référentiel persistant, filtres et exports", "📋")

with db_session() as conn:
    stories = list_stories(conn)

col1, col2, col3, col4 = st.columns(4)
with col1:
    status_filter = st.selectbox(
        "Statut", ["all", "generated", "validated", "rejected", "obsolete"],
        format_func=lambda value: "Tous" if value == "all" else value,
    )
with col2:
    story_filter = st.selectbox(
        "User Story", ["all"] + [story["id"] for story in stories],
        format_func=lambda value: "Toutes" if value == "all" else value,
    )
with col3:
    suite_filter = st.selectbox(
        "Suite", ["all"] + list(SUITES),
        format_func=lambda value: "Toutes" if value == "all" else SUITES[value],
    )
with col4:
    search = st.text_input("Recherche", placeholder="ID ou objectif")

filters = {
    "story_id": None if story_filter == "all" else story_filter,
    "status": None if status_filter == "all" else status_filter,
    "suite": None if suite_filter == "all" else suite_filter,
    "search": search or None,
    "include_obsolete": status_filter in {"all", "obsolete"},
}

with db_session() as conn:
    cases = service.list_cases(conn, **filters)
    json_export = service.export_json(conn, **filters)
    csv_export = service.export_csv(conn, **filters)

st.caption(f"{len(cases)} cas de test affiché(s).")

col_j, col_c = st.columns(2)
with col_j:
    st.download_button(
        "⬇️ Exporter en JSON",
        data=json_export.encode("utf-8"),
        file_name="test_cases.json",
        mime="application/json",
        use_container_width=True,
    )
with col_c:
    st.download_button(
        "⬇️ Exporter en CSV",
        data=csv_export.encode("utf-8-sig"),
        file_name="test_cases.csv",
        mime="text/csv",
        use_container_width=True,
    )

if cases:
    frame = pd.DataFrame(
        [
            {
                "ID": case["id"],
                "US": case["user_story_id"],
                "Objectif": case["objective"],
                "Type": case["test_type"],
                "Technique": case["technique"],
                "Statut": case["status"],
                "Automatisation": case["automation_id"] or "manuel",
                "Suites": ", ".join(case["suites"]),
            }
            for case in cases
        ]
    )
    st.dataframe(frame, use_container_width=True, hide_index=True)

    selected_id = st.selectbox("Consulter un cas en détail", [case["id"] for case in cases])
    selected = next(case for case in cases if case["id"] == selected_id)
    st.json({key: selected[key] for key in (
        "id", "user_story_id", "objective", "preconditions", "test_data", "steps",
        "expected_result", "test_type", "technique", "acceptance_criterion",
        "automation_id", "status", "source", "suites", "created_at", "updated_at",
    )})
else:
    st.info("Aucun cas de test pour ces filtres.")
