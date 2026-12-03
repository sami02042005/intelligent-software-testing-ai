"""Point d'entrée de la plateforme intelligente de test.

Lancement (depuis la racine du projet) :

    streamlit run app.py

Ce fichier ajoute la racine du projet au chemin d'import puis déclare les
pages via ``st.navigation``. Cela garantit que les imports ``config`` et
``istai`` fonctionnent quel que soit le répertoire courant, sous Windows
comme sous Linux.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402  (import après ajustement du chemin)

PAGES = [
    st.Page("istai/dashboard.py", title="Tableau de bord", icon="🏠", default=True),
    st.Page("istai/pages/1_User_Stories.py", title="User Stories", icon="📘"),
    st.Page("istai/pages/2_Generation_Tests.py", title="Génération des tests", icon="🤖"),
    st.Page("istai/pages/3_Validation_Tests.py", title="Validation des tests", icon="✅"),
    st.Page("istai/pages/4_Test_Cases.py", title="Cas de test", icon="📋"),
    st.Page("istai/pages/5_Execution.py", title="Exécution des tests", icon="▶️"),
    st.Page("istai/pages/6_Suites.py", title="Suites de tests", icon="🗂️"),
    st.Page("istai/pages/7_Historique_Rapports.py", title="Historique & rapports", icon="📊"),
    st.Page("istai/pages/8_Configuration.py", title="Configuration", icon="⚙️"),
]

st.navigation(PAGES).run()
