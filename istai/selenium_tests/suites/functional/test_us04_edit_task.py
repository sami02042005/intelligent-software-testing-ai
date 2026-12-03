"""US-04 — Modification de tâches (5 cas automatisés)."""
from __future__ import annotations

from istai.selenium_tests.helpers import PASSWORD, unique_email
from istai.selenium_tests.pages.auth_pages import LoginPage, register_new_user
from istai.selenium_tests.pages.tasks_page import TasksPage


def test_us04_edit_title(driver, base_url):
    tasks = register_new_user(driver, base_url, unique_email("us04.edit"), PASSWORD)
    tasks.add_task("Ancien titre")
    tasks.open_edit("Ancien titre")
    tasks.save_edit(title="Nouveau titre")
    tasks.wait_loaded()
    assert tasks.has_task("Nouveau titre")
    assert not tasks.has_task("Ancien titre")
    assert "modifiée avec succès" in tasks.all_flash_text()


def test_us04_edit_empty_title(driver, base_url):
    tasks = register_new_user(driver, base_url, unique_email("us04.empty"), PASSWORD)
    tasks.add_task("Tâche à conserver")
    tasks.open_edit("Tâche à conserver")
    tasks.save_edit(title="")
    assert "titre de la tâche est obligatoire" in tasks.all_flash_text()


def test_us04_edit_cancel(driver, base_url):
    tasks = register_new_user(driver, base_url, unique_email("us04.cancel"), PASSWORD)
    tasks.add_task("Titre initial")
    tasks.open_edit("Titre initial")
    tasks.type("edit-title-input", "Titre modifié puis annulé")
    tasks.cancel_edit()
    assert tasks.has_task("Titre initial")


def test_us04_edit_other_user(driver, base_url):
    email_b = unique_email("us04.owner")
    tasks_b = register_new_user(driver, base_url, email_b, PASSWORD)
    tasks_b.add_task("Tâche privée de B")
    task_id = tasks_b.task_id("Tâche privée de B")
    LoginPage(driver, base_url).logout()

    register_new_user(driver, base_url, unique_email("us04.intruder"), PASSWORD)
    driver.get(f"{base_url}/tasks/{task_id}/edit")
    page = TasksPage(driver, base_url)
    assert page.exists("error-page")
    assert "404" in driver.page_source


def test_us04_edit_title_limit(driver, base_url):
    tasks = register_new_user(driver, base_url, unique_email("us04.limit"), PASSWORD)
    tasks.add_task("Titre court")
    long_title = "a" * 100
    tasks.open_edit("Titre court")
    tasks.save_edit(title=long_title)
    tasks.wait_loaded()
    assert tasks.has_task(long_title)
