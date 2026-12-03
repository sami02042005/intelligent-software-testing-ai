"""Exécution des cas validés avec Selenium (sans appel au LLM)."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from config.settings import SUITES
from istai.database import runs as run_repo
from istai.database import test_cases as test_repo
from istai.services.execution_service import (
    RUNS_DIR,
    detect_browsers,
    run_suite,
    run_summary,
    suite_nodes,
)
from istai.ui import db_session, metric_card, setup_page, status_badge

setup_page("Exécution des tests", "Run Tests : rejeu des cas validés, sans appel à Gemini", "▶️")

st.info(
    "Cette page exécute les cas de test **déjà générés et validés**. Aucun appel au LLM "
    "n'est effectué. Les résultats proviennent du rapport JUnit de pytest/Selenium."
)

browsers = detect_browsers()
with st.expander("Environnement d'exécution", expanded=not any(browsers.values())):
    for name, path in browsers.items():
        if path:
            st.success(f"{name} détecté : {path}")
        else:
            st.warning(
                f"{name} non détecté sur le PATH. Les tests {name} seront ignorés (skipped) "
                "s'il ne peut pas être démarré par Selenium Manager."
            )
    st.caption("Les suites cross-browser exigent Chrome et Firefox si installés.")

col1, col2 = st.columns(2)
with col1:
    suite = st.selectbox(
        "Suite à exécuter",
        list(SUITES),
        format_func=lambda value: SUITES[value],
    )
with col2:
    browser = st.selectbox("Navigateur principal", ["chrome", "firefox"])

with db_session() as conn:
    validated_cases = test_repo.list_test_cases(conn, suite=suite, status="validated")

case_ids = [case["id"] for case in validated_cases]
scenario_count = len(suite_nodes(suite))

full_suite = st.checkbox(
    f"Exécuter toute la suite ({scenario_count} scénarios du catalogue)",
    value=True,
    help=(
        "Décochez pour ne rejouer que les cas validés sélectionnés ci-dessous. "
        "L'exécution complète correspond exactement à "
        "« pytest istai/selenium_tests/suites/<suite> »."
    ),
)
selected_cases = st.multiselect(
    "Cas validés à exécuter",
    options=case_ids,
    default=case_ids,
    format_func=lambda case_id: next(
        f"{case_id} — {case['objective']}" for case in validated_cases if case["id"] == case_id
    ),
    disabled=full_suite,
)
if not full_suite and not selected_cases:
    st.info("Sélectionnez au moins un cas validé, ou réactivez l'exécution de toute la suite.")
if not case_ids:
    st.warning(
        "Aucun cas validé dans cette suite. Validez des cas dans la page « Validation des tests »."
    )

run_disabled = not full_suite and not selected_cases
if st.button("▶️ Run Tests", type="primary", disabled=run_disabled):
    with st.spinner(f"Exécution de la suite {SUITES[suite]}… Cette opération peut prendre quelques minutes."):
        with db_session() as conn:
            run_id = run_suite(
                conn,
                suite,
                browser=browser,
                test_case_ids=None if full_suite else selected_cases,
                triggered_by="ui",
            )
    st.session_state["last_run_id"] = run_id
    st.success(f"Exécution terminée (run #{run_id}).")

run_id = st.session_state.get("last_run_id")
if run_id:
    with db_session() as conn:
        summary = run_summary(conn, int(run_id))
    if summary:
        run = summary["run"]
        results = summary["results"]
        st.divider()
        st.subheader(f"Résultats de l'exécution #{run_id} — {SUITES[run['suite']]}")
        cols = st.columns(6)
        with cols[0]:
            metric_card("Statut", run["status"], f"Run #{run_id}")
        with cols[1]:
            metric_card("Total", run["total"])
        with cols[2]:
            metric_card("Réussis", run["passed"])
        with cols[3]:
            metric_card("Échecs", run["failed"])
        with cols[4]:
            metric_card("Erreurs", run["errors"])
        with cols[5]:
            metric_card("Ignorés", run["skipped"])
        st.caption(f"Durée totale : {run['duration']:.1f}s — navigateur : {run['browser']}")

        if results:
            frame = pd.DataFrame(results)
            display = frame[["test_case_id", "status", "duration", "browser", "viewport", "node_id"]].copy()
            display["duration"] = display["duration"].map(lambda value: f"{value:.2f}s")
            st.dataframe(display, use_container_width=True, hide_index=True)
            failures = [row for row in results if row["status"] in {"failed", "error"}]
            if failures:
                st.error(f"{len(failures)} anomalie(s) détectée(s) :")
                for failure in failures:
                    with st.expander(f"{failure['test_case_id'] or failure['node_id']} — {failure['status']}"):
                        st.code(failure["message"] or "Aucun message", language="text")
        else:
            st.warning(
                "Aucun résultat JUnit. Consultez le journal : navigateur absent, erreur de "
                "démarrage ou délai dépassé."
            )

        log_path = RUNS_DIR / f"run_{run_id}.log"
        if log_path.exists():
            with st.expander("Journal pytest"):
                lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
                st.code("\n".join(lines[-120:]), language="text")
