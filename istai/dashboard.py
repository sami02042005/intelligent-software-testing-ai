"""Tableau de bord de la plateforme intelligente de test.

Lancement : streamlit run app.py
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from istai.database import runs as run_repo
from istai.database import test_cases as test_repo
from istai.database import user_stories as story_repo
from istai.ui import db_session, metric_card, setup_page, status_badge

setup_page("Tableau de bord", "Vue d'ensemble des exigences, cas de test et exécutions")

with db_session() as conn:
    stories = story_repo.list_user_stories(conn)
    status_counts = test_repo.count_by_status(conn)
    total_cases = sum(status_counts.values())
    automated = conn.execute(
        "SELECT COUNT(*) AS n FROM test_cases WHERE automation_id IS NOT NULL AND status != 'obsolete'"
    ).fetchone()["n"]
    runs = [dict(row) for row in run_repo.list_runs(conn, limit=10)]
    stats = run_repo.global_stats(conn)
    open_anomalies = len(run_repo.list_anomalies(conn, only_open=True))

cols = st.columns(5)
with cols[0]:
    metric_card("User Stories", len(stories), "Exigences stables")
with cols[1]:
    metric_card("Cas de test", total_cases, "Tous statuts")
with cols[2]:
    metric_card("Validés", status_counts.get("validated", 0), "Prêts à exécuter")
with cols[3]:
    metric_card("Automatisés", automated, "Scénario Selenium associé")
with cols[4]:
    metric_card("Anomalies ouvertes", open_anomalies, "Détectées à l'exécution")

st.write("")
left, right = st.columns([3, 2])
with left:
    st.subheader("Dernières exécutions")
    if runs:
        frame = pd.DataFrame(runs)
        frame = frame[["id", "suite", "browser", "status", "total", "passed", "failed", "skipped", "duration", "started_at"]]
        frame["duration"] = frame["duration"].map(lambda value: f"{value:.1f}s")
        st.dataframe(frame, use_container_width=True, hide_index=True)
    else:
        st.info("Aucune exécution enregistrée. Utilisez la page « Exécution des tests ». ")

with right:
    st.subheader("Répartition des cas de test")
    if total_cases:
        chart_data = pd.DataFrame(
            {"statut": list(status_counts.keys()), "nombre": list(status_counts.values())}
        ).set_index("statut")
        st.bar_chart(chart_data)
    else:
        st.info("Aucun cas de test.")

st.divider()
col_a, col_b = st.columns(2)
with col_a:
    st.subheader("Processus de démonstration")
    st.markdown(
        """
1. **User Stories** : consulter les 6 exigences et leurs critères.
2. **Génération IA** : produire de nouveaux cas avec Gemini (clé requise).
3. **Validation** : relire, modifier, accepter ou refuser les cas générés.
4. **Exécution** : lancer les cas validés avec Selenium, sans appel au LLM.
5. **Rapports** : analyser les résultats, anomalies et exports JSON/CSV.
"""
    )
with col_b:
    st.subheader("Quatre suites réellement implémentées")
    st.markdown(
        """
- **Functional Testing** : scénarios métier positifs et négatifs.
- **Cross-browser Testing** : Chrome et Firefox si installés.
- **Responsive Design Testing** : mobile, tablette et desktop.
- **Performance & Robustness** : temps de réponse mesurés, sans test de charge.
"""
    )

if runs:
    last = runs[0]
    st.caption(
        f"Dernière exécution : suite {last['suite']} — "
        f"{status_badge(last['status'])} — {last['passed']}/{last['total']} réussis",
        unsafe_allow_html=True,
    )
