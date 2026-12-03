"""Présentation et gestion des quatre suites de tests obligatoires."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from config.settings import SUITES
from istai.database import test_cases as test_repo
from istai.selenium_tests.catalog import automations_for_suite
from istai.ui import db_session, setup_page

setup_page("Suites de tests", "Quatre suites distinctes, avec scénarios et mécanismes d'exécution", "🗂️")

SUITE_DETAILS = {
    "functional": {
        "icon": "🧪",
        "description": (
            "Scénarios métier boîte noire : inscription, connexion, ajout, modification, "
            "suppression, recherche et transitions d'état."
        ),
        "mechanism": (
            "Nœuds pytest dédiés, exécutés avec Selenium sur le navigateur choisi. "
            "Chaque cas validé de la suite correspond à un scénario réel du catalogue."
        ),
    },
    "cross_browser": {
        "icon": "🌐",
        "description": "6 scénarios de fumée exécutés sur Chrome et Firefox (12 exécutions).",
        "mechanism": (
            "Paramétrage pytest du navigateur. Chaque scénario est rejoué sur les deux "
            "moteurs. Un navigateur absent est marqué skipped avec son motif, jamais simulé."
        ),
    },
    "responsive": {
        "icon": "📱",
        "description": "5 scénarios exécutés en mobile, tablette et desktop (15 exécutions).",
        "mechanism": (
            "Viewports 375x667, 768x1024 et 1366x768. Vérification de la visibilité des "
            "composants, de l'absence de défilement horizontal et de la faisabilité métier."
        ),
    },
    "performance": {
        "icon": "⏱️",
        "description": "5 scénarios chronométrés, dont des actions répétées de robustesse.",
        "mechanism": (
            "Mesures time.perf_counter côté navigateur, seuil configurable "
            "PERF_THRESHOLD_SECONDS (5 s par défaut), mesures publiées dans JUnit. "
            "Ce ne sont pas des tests de charge multi-utilisateurs."
        ),
    },
}

with db_session() as conn:
    for suite, label in SUITES.items():
        cases = test_repo.list_test_cases(conn, suite=suite)
        validated = [case for case in cases if case["status"] == "validated"]
        details = SUITE_DETAILS[suite]
        with st.expander(
            f"{details['icon']} {label} — {len(cases)} cas ({len(validated)} validés) — "
            f"{len(automations_for_suite(suite))} scénarios automatisés",
            expanded=True,
        ):
            st.write(details["description"])
            st.markdown(f"**Mécanisme d'exécution :** {details['mechanism']}")
            if cases:
                frame = pd.DataFrame(
                    [
                        {
                            "ID": case["id"],
                            "US": case["user_story_id"],
                            "Objectif": case["objective"],
                            "Statut": case["status"],
                            "automation_id": case["automation_id"] or "manuel",
                        }
                        for case in cases
                    ]
                )
                st.dataframe(frame, use_container_width=True, hide_index=True)
            else:
                st.info("Aucun cas associé à cette suite.")
            st.page_link("istai/pages/5_Execution.py", label="Aller à l'exécution", icon="▶️")
