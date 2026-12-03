"""Gestion des User Stories, critères d'acceptation et règles métier."""
from __future__ import annotations

import streamlit as st

from istai.services import user_story_service as service
from istai.ui import db_session, setup_page

setup_page("User Stories", "Exigences stables, critères d'acceptation et règles métier", "📘")


def parse_requirement_lines(text: str, prefix: str) -> list[dict[str, str]]:
    items = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if "|" in line:
            code, description = line.split("|", 1)
        elif ":" in line:
            code, description = line.split(":", 1)
        else:
            code, description = f"{prefix}-{len(items) + 1:02d}", line
        items.append({"code": code.strip(), "description": description.strip()})
    return items


def format_requirements(items: list[dict]) -> str:
    return "\n".join(f"{item['code']} | {item['description']}" for item in items)


mode = st.radio("Action", ["Consulter / modifier", "Ajouter une User Story"], horizontal=True)

if mode == "Ajouter une User Story":
    with db_session() as conn:
        suggested_id = service.next_story_id(conn)
    with st.form("create_story"):
        st.subheader(f"Nouvelle exigence ({suggested_id})")
        title = st.text_input("Titre *", placeholder="Ex. Gestion du profil")
        description = st.text_area(
            "User Story *",
            placeholder="En tant que ... je veux ... afin de ...",
            height=100,
        )
        priority = st.selectbox("Priorité", ["high", "medium", "low"], index=1)
        criteria_text = st.text_area(
            "Critères d'acceptation * (un par ligne : CODE | description)",
            "AC-01 | Premier critère",
            height=120,
        )
        rules_text = st.text_area(
            "Règles métier (un par ligne : CODE | description)", "", height=100
        )
        submitted = st.form_submit_button("Créer la User Story", type="primary")
        if submitted:
            try:
                with db_session() as conn:
                    story_id = service.create_story(
                        conn,
                        title,
                        description,
                        priority,
                        parse_requirement_lines(criteria_text, "AC"),
                        parse_requirement_lines(rules_text, "RG"),
                    )
                st.success(f"User Story {story_id} créée. Pensez à générer ses cas de test.")
                st.rerun()
            except service.ValidationError as exc:
                st.error(str(exc))
    st.stop()

with db_session() as conn:
    stories = service.list_stories(conn)

st.caption(
    "Les User Stories sont initialisées une seule fois et ne sont pas recréées au "
    "redémarrage. Toute modification d'un critère signale que les tests doivent être régénérés."
)

for story in stories:
    suffix = " — ⚠️ régénération recommandée" if story["needs_regeneration"] else ""
    with st.expander(f"{story['id']} — {story['title']} (priorité {story['priority']}){suffix}"):
        st.write(story["description"])
        col1, col2 = st.columns(2)
        with col1:
            st.markdown("**Critères d'acceptation**" if "AC-01" else "**Critères d'acceptation**")
            for criterion in story["criteria"]:
                st.markdown(f"- **{criterion['code']}** : {criterion['description']}")
        with col2:
            st.markdown("**Règles métier**" if "RG-01" else "**Règles métier**")
            for rule in story["rules"]:
                st.markdown(f"- **{rule['code']}** : {rule['description']}")

        with st.form(f"edit_{story['id']}"):
            st.markdown("##### Modifier l'exigence")
            title = st.text_input("Titre", value=story["title"], key=f"title_{story['id']}")
            description = st.text_area(
                "Description", value=story["description"], height=90, key=f"desc_{story['id']}"
            )
            priority = st.selectbox(
                "Priorité",
                ["high", "medium", "low"],
                index=["high", "medium", "low"].index(story["priority"]),
                key=f"priority_{story['id']}",
            )
            criteria_text = st.text_area(
                "Critères (CODE | description, un par ligne)",
                value=format_requirements(story["criteria"]),
                height=130,
                key=f"criteria_{story['id']}",
            )
            rules_text = st.text_area(
                "Règles métier (CODE | description, un par ligne)",
                value=format_requirements(story["rules"]),
                height=110,
                key=f"rules_{story['id']}",
            )
            saved = st.form_submit_button("Enregistrer les modifications", type="primary")
            if saved:
                try:
                    with db_session() as conn:
                        changed = service.update_story(
                            conn,
                            story["id"],
                            title,
                            description,
                            priority,
                            parse_requirement_lines(criteria_text, "AC"),
                            parse_requirement_lines(rules_text, "RG"),
                        )
                    if changed:
                        st.warning(
                            "Exigences modifiées : les cas existants sont conservés mais "
                            "une régénération est recommandée."
                        )
                    else:
                        st.success("Modifications enregistrées (exigences inchangées).")
                    st.rerun()
                except service.ValidationError as exc:
                    st.error(str(exc))

        with st.form(f"delete_{story['id']}"):
            confirm = st.checkbox(
                "Je confirme la suppression de cette User Story et de ses cas de test",
                key=f"confirm_delete_{story['id']}",
            )
            deleted = st.form_submit_button("Supprimer définitivement")
            if deleted:
                if not confirm:
                    st.error("Cochez la confirmation avant de supprimer.")
                else:
                    with db_session() as conn:
                        service.delete_story(conn, story["id"])
                    st.success(f"{story['id']} supprimée.")
                    st.rerun()
