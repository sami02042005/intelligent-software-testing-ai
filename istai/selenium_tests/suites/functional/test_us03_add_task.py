"""US-03 — Ajout de tâches (5 cas automatisés)."""
from __future__ import annotations

from datetime import date, timedelta

from istai.selenium_tests.helpers import PASSWORD, unique_email
from istai.selenium_tests.pages.auth_pages import register_new_user
from istai.selenium_tests.pages.tasks_page import TasksPage


def _future_date(days: int = 30) -> str:
    return (date.today() + timedelta(days=days)).isoformat()


def test_us03_add_valid(driver, base_url):
    email = unique_email("us03.valid")
    tasks = register_new_user(driver, base_url, email, PASSWORD)
    tasks.add_task(
        "Préparer le rapport",
        description="Version finale",
        priority="high",
        due_date=_future_date(),
    )
    row = tasks.wait_for_task("Préparer le rapport")
    assert row.find_element("css selector", "[data-testid='task-status']").text == "À faire"
    assert tasks.counts() == {"total": 1, "active": 1, "done": 0}


def test_us03_empty_title(driver, base_url):
    tasks = register_new_user(driver, base_url, unique_email("us03.empty"), PASSWORD)
    tasks.add_task("   ")
    assert "titre de la tâche est obligatoire" in tasks.all_flash_text()
    assert tasks.counts()["total"] == 0


def test_us03_title_too_long(driver, base_url):
    tasks = register_new_user(driver, base_url, unique_email("us03.long"), PASSWORD)
    tasks.add_task("x" * 101)
    assert "ne doit pas dépasser 100 caractères" in tasks.all_flash_text()
    assert tasks.counts()["total"] == 0


def test_us03_past_due_date(driver, base_url):
    tasks = register_new_user(driver, base_url, unique_email("us03.past"), PASSWORD)
    tasks.add_task("Tâche en retard", due_date="2020-01-01")
    assert "ne peut pas être dans le passé" in tasks.all_flash_text()
    assert tasks.counts()["total"] == 0


def test_us03_special_chars(driver, base_url):
    tasks = register_new_user(driver, base_url, unique_email("us03.xss"), PASSWORD)
    payload = "<script>alert('xss')</script>"
    tasks.add_task(payload, description="<b>test</b>")
    assert tasks.has_task(payload)
    assert payload not in driver.page_source
