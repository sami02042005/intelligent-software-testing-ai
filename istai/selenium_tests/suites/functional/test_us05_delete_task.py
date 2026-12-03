"""US-05 — Suppression de tâches (5 cas automatisés)."""
from __future__ import annotations

from istai.selenium_tests.helpers import PASSWORD, submit_post_with_csrf, unique_email
from istai.selenium_tests.pages.auth_pages import LoginPage, register_new_user
from istai.selenium_tests.pages.tasks_page import TasksPage


def test_us05_delete_task(driver, base_url):
    tasks = register_new_user(driver, base_url, unique_email("us05.delete"), PASSWORD)
    tasks.add_task("Tâche à supprimer")
    tasks.delete("Tâche à supprimer", accept=True)
    assert not tasks.has_task("Tâche à supprimer")
    assert tasks.counts() == {"total": 0, "active": 0, "done": 0}


def test_us05_delete_cancel(driver, base_url):
    tasks = register_new_user(driver, base_url, unique_email("us05.cancel"), PASSWORD)
    tasks.add_task("Tâche conservée")
    tasks.delete("Tâche conservée", accept=False)
    assert tasks.has_task("Tâche conservée")


def test_us05_delete_other_user(driver, base_url):
    email_b = unique_email("us05.owner")
    tasks_b = register_new_user(driver, base_url, email_b, PASSWORD)
    tasks_b.add_task("Tâche de B")
    task_id = tasks_b.task_id("Tâche de B")
    LoginPage(driver, base_url).logout()

    tasks_a = register_new_user(driver, base_url, unique_email("us05.intruder"), PASSWORD)
    submit_post_with_csrf(driver, f"{base_url}/tasks/{task_id}/delete")
    tasks_a.wait.until(lambda d: d.find_elements("css selector", "[data-testid='error-page']"))
    assert "404" in driver.page_source

    LoginPage(driver, base_url).logout()
    tasks_b_again = TasksPage(driver, base_url)
    LoginPage(driver, base_url).login(email_b, PASSWORD)
    tasks_b_again.wait_loaded()
    assert tasks_b_again.has_task("Tâche de B")


def test_us05_delete_persistence(driver, base_url):
    tasks = register_new_user(driver, base_url, unique_email("us05.persist"), PASSWORD)
    tasks.add_task("Tâche éphémère")
    tasks.delete("Tâche éphémère", accept=True)
    driver.refresh()
    tasks.wait_loaded()
    assert not tasks.has_task("Tâche éphémère")


def test_us05_delete_unknown_id(driver, base_url):
    tasks = register_new_user(driver, base_url, unique_email("us05.unknown"), PASSWORD)
    submit_post_with_csrf(driver, f"{base_url}/tasks/999999/delete")
    tasks.wait.until(lambda d: d.find_elements("css selector", "[data-testid='error-page']"))
    assert "404" in driver.page_source
