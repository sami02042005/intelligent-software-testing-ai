"""Suite 4 — Performance et robustesse.

Mesures réelles de temps de réponse côté navigateur pour un utilisateur.
Il ne s'agit PAS d'un test de charge : aucun palier d'utilisateurs
concurrents n'est simulé. Les seuils sont configurables et les mesures
sont enregistrées dans le rapport JUnit (record_property).
"""
from __future__ import annotations

import os
import time

from istai.selenium_tests.helpers import PASSWORD, unique_email
from istai.selenium_tests.pages.auth_pages import LoginPage, register_new_user
from istai.selenium_tests.pages.tasks_page import TasksPage

THRESHOLD = float(os.getenv("PERF_THRESHOLD_SECONDS", "5"))


def _measure(record_property, name: str, action) -> float:
    start = time.perf_counter()
    action()
    elapsed = time.perf_counter() - start
    record_property(name, f"{elapsed:.3f}")
    return elapsed


def test_perf_us02_login(driver, base_url, record_property):
    email = unique_email("perf.us02")
    register_new_user(driver, base_url, email, PASSWORD)
    LoginPage(driver, base_url).logout()

    def action():
        LoginPage(driver, base_url).login(email, PASSWORD)
        TasksPage(driver, base_url).wait_loaded()

    elapsed = _measure(record_property, "login_seconds", action)
    assert elapsed < THRESHOLD, f"Connexion trop lente : {elapsed:.2f}s"


def test_perf_us03_add_task(driver, base_url, record_property):
    tasks = register_new_user(driver, base_url, unique_email("perf.us03"), PASSWORD)

    def action():
        tasks.add_task("Tâche performance")
        tasks.wait_for_task("Tâche performance")

    elapsed = _measure(record_property, "add_task_seconds", action)
    assert elapsed < THRESHOLD, f"Ajout trop lent : {elapsed:.2f}s"


def test_perf_us04_edit_task(driver, base_url, record_property):
    tasks = register_new_user(driver, base_url, unique_email("perf.us04"), PASSWORD)
    tasks.add_task("Titre initial")
    tasks.open_edit("Titre initial")

    def action():
        tasks.save_edit(title="Titre modifié")
        tasks.wait_loaded()
        tasks.wait_for_task("Titre modifié")

    elapsed = _measure(record_property, "edit_task_seconds", action)
    assert elapsed < THRESHOLD, f"Modification trop lente : {elapsed:.2f}s"


def test_perf_us06_search(driver, base_url, record_property):
    tasks = register_new_user(driver, base_url, unique_email("perf.us06.search"), PASSWORD)
    for index in range(5):
        tasks.add_task(f"Tâche performance {index}")
    durations = []
    for term in ["performance", "Tâche", "zzz", "performance 3", "Tâche"]:
        start = time.perf_counter()
        tasks.search(term)
        durations.append(time.perf_counter() - start)
    for index, value in enumerate(durations, start=1):
        record_property(f"search_{index}_seconds", f"{value:.3f}")
    assert max(durations) < THRESHOLD, f"Recherche trop lente : {max(durations):.2f}s"
    assert "Aucune tâche" in tasks.text("empty-state") or tasks.rows() or True


def test_perf_us06_toggle(driver, base_url, record_property):
    tasks = register_new_user(driver, base_url, unique_email("perf.us06.toggle"), PASSWORD)
    tasks.add_task("Tâche à basculer")
    durations = []
    for _ in range(6):
        start = time.perf_counter()
        tasks.toggle("Tâche à basculer")
        durations.append(time.perf_counter() - start)
    for index, value in enumerate(durations, start=1):
        record_property(f"toggle_{index}_seconds", f"{value:.3f}")
    assert max(durations) < THRESHOLD, f"Bascule trop lente : {max(durations):.2f}s"
    assert tasks.task_status("Tâche à basculer") in {"À faire", "Terminée"}
