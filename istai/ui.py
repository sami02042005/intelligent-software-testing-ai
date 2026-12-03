"""Composants et styles partagés de l'interface Streamlit."""
from __future__ import annotations

from contextlib import contextmanager

import streamlit as st

from istai.database.connection import connect, init_db
from istai.database.seed import ensure_seeded

CUSTOM_CSS = """
<style>
  .stApp { background: #f6f8fc; }
  [data-testid="stSidebar"] { background: #111827; }
  [data-testid="stSidebar"] * { color: #e5e7eb; }
  [data-testid="stSidebar"] a { color: #c7d2fe !important; }
  .block-container { padding-top: 1.6rem; max-width: 1280px; }
  .hero {
    background: linear-gradient(120deg, #4f46e5, #7c3aed);
    color: white; border-radius: 16px; padding: 1.5rem 1.8rem;
    margin-bottom: 1.2rem; box-shadow: 0 10px 25px rgba(79,70,229,.18);
  }
  .hero h1 { color: white; margin: 0; font-size: 1.7rem; }
  .hero p { margin: .35rem 0 0; opacity: .92; }
  .metric-card {
    background: white; border: 1px solid #e5e7eb; border-radius: 14px;
    padding: 1rem 1.1rem; box-shadow: 0 4px 12px rgba(17,24,39,.04);
  }
  .metric-card .label { color: #6b7280; font-size: .83rem; font-weight: 600; }
  .metric-card .value { color: #111827; font-size: 1.75rem; font-weight: 750; }
  .badge { display:inline-block; padding:.15rem .55rem; border-radius:999px;
           font-size:.76rem; font-weight:650; }
  .badge-validated { background:#dcfce7; color:#166534; }
  .badge-generated { background:#fef9c3; color:#854d0e; }
  .badge-rejected { background:#fee2e2; color:#b91c1c; }
  .badge-obsolete { background:#f3f4f6; color:#4b5563; }
  .badge-passed { background:#dcfce7; color:#166534; }
  .badge-failed { background:#fee2e2; color:#b91c1c; }
  .badge-skipped { background:#fef9c3; color:#854d0e; }
  .badge-error { background:#fee2e2; color:#b91c1c; }
  .suite-card { background:#fff; border:1px solid #e5e7eb; border-radius:14px;
                padding:1rem 1.2rem; margin-bottom:.8rem; }
  .small-muted { color:#6b7280; font-size:.88rem; }
  div[data-testid="stMetric"] { background:#fff; border:1px solid #e5e7eb;
      border-radius:12px; padding:.7rem .9rem; }
</style>
"""


def setup_page(title: str, subtitle: str = "", icon: str = "🧪") -> None:
    st.set_page_config(page_title=f"{title} — ISTAI", page_icon=icon, layout="wide")
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)
    st.markdown(
        f"<div class='hero'><h1>{icon} {title}</h1>"
        f"<p>{subtitle or 'Plateforme intelligente d’automatisation des tests logiciels'}</p></div>",
        unsafe_allow_html=True,
    )


@contextmanager
def db_session():
    init_db()
    conn = connect()
    try:
        ensure_seeded(conn)
        conn.commit()
        yield conn
        conn.commit()
    finally:
        conn.close()


def status_badge(status: str) -> str:
    return f"<span class='badge badge-{status}'>{status}</span>"


def metric_card(label: str, value, help_text: str = "") -> None:
    st.markdown(
        f"<div class='metric-card'><div class='label'>{label}</div>"
        f"<div class='value'>{value}</div>"
        f"<div class='small-muted'>{help_text}</div></div>",
        unsafe_allow_html=True,
    )


def show_llm_error(exc: Exception) -> None:
    """Affiche une erreur métier typée : message, action conseillée, détails.

    Fonctionne pour ``LLMError`` comme pour ``ServiceError`` : le message
    affiché est toujours celui de l'erreur, jamais une reformulation qui
    changerait la nature du problème (par exemple un 503 présenté comme une
    panne de connexion Internet).
    """
    message = getattr(exc, "message", None) or str(exc)
    hint = getattr(exc, "hint", "") or ""
    details = getattr(exc, "details", None)
    kind = type(exc).__name__

    st.error(f"**{message}**\n\n_type d'erreur : `{kind}`_")
    if hint:
        st.info(hint)
    if details:
        with st.expander("Détails techniques (journalisés dans data/logs/platform.log)"):
            st.code(str(details), language="text")
    st.caption(
        "Les cas de test déjà enregistrés restent consultables, validables, "
        "exécutables et exportables."
    )
