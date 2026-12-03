"""Revue humaine : consulter, modifier, accepter ou refuser les cas générés."""
from __future__ import annotations

import json

import streamlit as st

from config.settings import SUITES
from istai.selenium_tests.catalog import CATALOG
from istai.services import test_case_service as service
from istai.services.user_story_service import list_stories
from istai.ui import db_session, setup_page, status_badge

setup_page("Validation des tests", "Human-in-the-loop : relecture, modification et décision", "✅")

with db_session() as conn:
    stories = list_stories(conn)

col1, col2, col3 = st.columns(3)
with col1:
    status_filter = st.selectbox(
        "Statut",
        ["generated", "validated", "rejected", "obsolete", "all"],
        format_func=lambda value: {
            "generated": "À valider",
            "validated": "Validés",
            "rejected": "Refusés",
            "obsolete": "Obsolètes",
            "all": "Tous",
        }[value],
    )
with col2:
    story_filter = st.selectbox(
        "User Story",
        ["all"] + [story["id"] for story in stories],
        format_func=lambda value: "Toutes" if value == "all" else value,
    )
with col3:
    search = st.text_input("Recherche", placeholder="ID ou objectif")

with db_session() as conn:
    cases = service.list_cases(
        conn,
        story_id=None if story_filter == "all" else story_filter,
        status=None if status_filter == "all" else status_filter,
        search=search or None,
        include_obsolete=status_filter in {"obsolete", "all"},
    )

st.caption(f"{len(cases)} cas affiché(s). Les cas validés sont les seuls exécutés par « Run Tests ». ")

if not cases:
    st.info("Aucun cas de test ne correspond à ces filtres.")

for case in cases:
    header = f"{case['id']} — {case['objective']} [{case['status']}]"
    with st.expander(header):
        st.markdown(
            f"{status_badge(case['status'])} &nbsp; **{case['user_story_id']}** &nbsp; "
            f"Type : `{case['test_type']}` &nbsp; Technique : {case['technique']} &nbsp; "
            f"Critère : {case['acceptance_criterion']} &nbsp; Source : {case['source']}",
            unsafe_allow_html=True,
        )
        st.markdown(f"**Préconditions :** {case['preconditions'] or '—'}")
        st.markdown("**Données de test :**")
        st.json(case["test_data"])
        st.markdown("**Étapes :**")
        for index, step in enumerate(case["steps"], start=1):
            st.markdown(f"{index}. {step}")
        st.markdown(f"**Résultat attendu :** {case['expected_result']}")
        st.markdown(f"**Suites :** {', '.join(case['suites'])}")
        st.markdown(f"**Automatisation :** `{case['automation_id'] or 'manuelle'}`")
        if case["validation_comment"]:
            st.info(f"Commentaire de validation : {case['validation_comment']}")

        with st.form(f"edit_case_{case['id']}"):
            st.markdown("##### Modifier le cas de test")
            objective = st.text_area("Objectif", value=case["objective"], key=f"obj_{case['id']}")
            preconditions = st.text_area(
                "Préconditions", value=case["preconditions"], key=f"pre_{case['id']}"
            )
            test_data_text = st.text_area(
                "Données de test (JSON)",
                value=json.dumps(case["test_data"], ensure_ascii=False, indent=2),
                height=110,
                key=f"data_{case['id']}",
            )
            steps_text = st.text_area(
                "Étapes (une par ligne)",
                value="\n".join(case["steps"]),
                height=120,
                key=f"steps_{case['id']}",
            )
            expected = st.text_area(
                "Résultat attendu", value=case["expected_result"], key=f"exp_{case['id']}"
            )
            col_a, col_b = st.columns(2)
            with col_a:
                test_type = st.selectbox(
                    "Type",
                    ["positive", "negative"],
                    index=["positive", "negative"].index(case["test_type"]),
                    key=f"type_{case['id']}",
                )
                technique = st.text_input(
                    "Technique", value=case["technique"], key=f"tech_{case['id']}"
                )
            with col_b:
                criterion = st.text_input(
                    "Critère couvert",
                    value=case["acceptance_criterion"],
                    key=f"crit_{case['id']}",
                )
                automation_options = [""] + sorted(CATALOG)
                current_automation = case["automation_id"] or ""
                automation_id = st.selectbox(
                    "Scénario automatisé",
                    automation_options,
                    index=automation_options.index(current_automation)
                    if current_automation in automation_options
                    else 0,
                    key=f"auto_{case['id']}",
                )
            suites = st.multiselect(
                "Suites",
                options=list(SUITES),
                default=[s for s in case["suites"] if s in SUITES],
                format_func=lambda value: SUITES[value],
                key=f"suites_{case['id']}",
            )
            saved = st.form_submit_button("💾 Enregistrer les modifications")
            if saved:
                try:
                    payload = {
                        "objective": objective,
                        "preconditions": preconditions,
                        "test_data": json.loads(test_data_text or "{}"),
                        "steps": [line.strip() for line in steps_text.splitlines() if line.strip()],
                        "expected_result": expected,
                        "test_type": test_type,
                        "technique": technique,
                        "acceptance_criterion": criterion,
                        "automation_id": automation_id or None,
                        "suites": suites or ["functional"],
                    }
                    with db_session() as conn:
                        service.update_case(conn, case["id"], payload)
                    st.success("Cas de test mis à jour.")
                    st.rerun()
                except (json.JSONDecodeError, service.TestCaseValidationError) as exc:
                    st.error(f"Modification invalide : {exc}")

        with st.form(f"decision_{case['id']}"):
            comment = st.text_input(
                "Commentaire de validation", value=case["validation_comment"], key=f"comment_{case['id']}"
            )
            col_v, col_r, col_g = st.columns(3)
            with col_v:
                accepted = st.form_submit_button("✅ Accepter", type="primary")
            with col_r:
                rejected = st.form_submit_button("❌ Refuser")
            with col_g:
                reset = st.form_submit_button("↩️ Remettre à valider")
            if accepted or rejected or reset:
                new_status = "validated" if accepted else "rejected" if rejected else "generated"
                with db_session() as conn:
                    service.set_status(conn, case["id"], new_status, comment)
                st.success(f"Statut mis à jour : {new_status}.")
                st.rerun()
