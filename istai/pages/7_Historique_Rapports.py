"""Historique des exécutions, rapports, statistiques et anomalies."""
from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from config.settings import SUITES
from istai.database import runs as run_repo
from istai.services.execution_service import run_summary
from istai.ui import db_session, metric_card, setup_page

setup_page("Historique & rapports", "Résultats d'exécution, statistiques et anomalies", "📊")

with db_session() as conn:
    runs = [dict(row) for row in run_repo.list_runs(conn, limit=100)]
    stats = run_repo.global_stats(conn)
    anomalies = [dict(row) for row in run_repo.list_anomalies(conn, limit=100)]

cols = st.columns(4)
with cols[0]:
    metric_card("Exécutions", stats["runs"])
with cols[1]:
    metric_card("Tests réussis", stats["passed"])
with cols[2]:
    metric_card("Tests en échec", stats["failed"])
with cols[3]:
    metric_card("Tests ignorés", stats["skipped"])

st.divider()
st.subheader("Historique des exécutions")
if not runs:
    st.info("Aucune exécution enregistrée. Lancez une suite depuis la page Exécution.")
    st.stop()

frame = pd.DataFrame(runs)
frame["duration"] = frame["duration"].map(lambda value: round(float(value), 2))
st.dataframe(
    frame[["id", "suite", "browser", "status", "total", "passed", "failed", "skipped", "errors", "duration", "started_at"]],
    use_container_width=True,
    hide_index=True,
)

run_id = st.selectbox(
    "Sélectionner une exécution",
    [run["id"] for run in runs],
    format_func=lambda value: f"Run #{value} — "
    + next(f"{run['suite']} ({run['status']})" for run in runs if run["id"] == value),
)

with db_session() as conn:
    summary = run_summary(conn, int(run_id))
run = summary["run"]
results = summary["results"]

st.markdown(f"### Run #{run_id} — {SUITES[run['suite']]}")
st.caption(
    f"Statut : {run['status']} | Navigateur : {run['browser']} | "
    f"Début : {run['started_at']} | Fin : {run['finished_at']} | Durée : {run['duration']:.1f}s"
)

col1, col2 = st.columns([2, 1])
with col1:
    if results:
        result_frame = pd.DataFrame(results)
        st.dataframe(
            result_frame[["test_case_id", "status", "duration", "browser", "viewport", "node_id"]],
            use_container_width=True,
            hide_index=True,
        )
        export_json = json.dumps({"run": run, "results": results}, ensure_ascii=False, indent=2)
        export_csv = result_frame.to_csv(index=False)
        col_j, col_c = st.columns(2)
        with col_j:
            st.download_button(
                "Exporter ce rapport (JSON)",
                export_json.encode("utf-8"),
                file_name=f"rapport_run_{run_id}.json",
                mime="application/json",
            )
        with col_c:
            st.download_button(
                "Exporter les résultats (CSV)",
                export_csv.encode("utf-8-sig"),
                file_name=f"resultats_run_{run_id}.csv",
                mime="text/csv",
            )
    else:
        st.info("Aucun résultat enregistré pour cette exécution.")
with col2:
    if results:
        counts = pd.Series([row["status"] for row in results]).value_counts()
        st.bar_chart(counts)

st.divider()

st.subheader("Anomalies détectées")
open_anomalies = [anomaly for anomaly in anomalies if not anomaly["resolved"]]
if not anomalies:
    st.success("Aucune anomalie enregistrée.")
else:
    st.caption(f"{len(open_anomalies)} anomalie(s) ouverte(s) sur {len(anomalies)} au total.")
    for anomaly in anomalies:
        label = f"#{anomaly['id']} — {anomaly['title']} ({anomaly['severity']})"
        with st.expander(label, expanded=not anomaly["resolved"]):
            st.write(anomaly["description"] or "Aucun détail.")
            st.caption(f"Run : {anomaly['run_id']} | Cas : {anomaly['test_case_id']} | {anomaly['created_at']}")
            if not anomaly["resolved"]:
                if st.button("Marquer comme résolue", key=f"resolve_{anomaly['id']}"):
                    with db_session() as conn:
                        run_repo.resolve_anomaly(conn, anomaly["id"])
                    st.success("Anomalie résolue.")
                    st.rerun()
            else:
                st.success("Anomalie résolue.")
