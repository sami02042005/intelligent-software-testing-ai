"""Suite 2 — Cross-browser : mêmes scénarios sur Chrome et Firefox.

Chaque test est paramétré avec les deux navigateurs. Si un navigateur
n'est pas installé, son exécution est ignorée avec un motif explicite.
"""
from __future__ import annotations

import pytest

from istai.selenium_tests.helpers import PASSWORD, unique_email
from istai.selenium_tests.pages.auth_pages import LoginPage, register_new_user
from istai.selenium_tests.pages.tasks_page import TasksPage

pytestmark = pytest.mark.parametrize("browser_name", ["chrome", "firefox"], indirect=True)


def test_cross_us01_register(driver, base_url, browser_name):
    email = unique_email("cross.us01")
    tasks = register_new_user(driver, base_url, email, PASSWORD)
    assert tasks.text("current-user") == email


def test_cross_us02_login(driver, base_url, browser_name):
    email = unique_email("cross.us02")
    register_new_user(driver, base_url, email, PASSWORD)
    LoginPage(driver, base_url).logout()
    tasks = TasksPage(driver, base_url)
    LoginPage(driver, base_url).login(email, PASSWORD)
    tasks.wait_loaded()
    assert tasks.text("current-user") == email


def test_cross_us03_add_task(driver, base_url, browser_name):
    tasks = register_new_user(driver, base_url, unique_email("cross.us03"), PASSWORD)
    tasks.add_task("Tâche cross-browser")
    assert tasks.has_task("Tâche cross-browser")


def test_cross_us05_delete_task(driver, base_url, browser_name):
    tasks = register_new_user(driver, base_url, unique_email("cross.us05"), PASSWORD)
    tasks.add_task("Tâche à supprimer")
    tasks.delete("Tâche à supprimer", accept=True)
    assert not tasks.has_task("Tâche à supprimer")


def test_cross_us06_search(driver, base_url, browser_name):
    tasks = register_new_user(driver, base_url, unique_email("cross.us06.search"), PASSWORD)
    tasks.add_task("Préparer la démo")
    tasks.search("démo")
    assert len(tasks.rows()) == 1


def test_cross_us06_toggle(driver, base_url, browser_name):
    tasks = register_new_user(driver, base_url, unique_email("cross.us06.toggle"), PASSWORD)
    tasks.add_task("Tâche à terminer")
    tasks.toggle("Tâche à terminer")
    assert tasks.task_status("Tâche à terminer") == "Terminée"
