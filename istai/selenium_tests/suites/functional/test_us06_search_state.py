"""US-06 — Recherche et changement d'état (5 cas automatisés)."""
from __future__ import annotations

from istai.selenium_tests.helpers import PASSWORD, unique_email
from istai.selenium_tests.pages.auth_pages import register_new_user


def test_us06_search_exact(driver, base_url):
    tasks = register_new_user(driver, base_url, unique_email("us06.exact"), PASSWORD)
    tasks.add_task("Acheter du lait")
    tasks.add_task("Acheter du pain")
    tasks.search("Acheter du lait")
    rows = tasks.rows()
    assert len(rows) == 1
    assert rows[0].find_element("css selector", "[data-testid='task-title']").text == "Acheter du lait"


def test_us06_search_partial(driver, base_url):
    tasks = register_new_user(driver, base_url, unique_email("us06.partial"), PASSWORD)
    tasks.add_task("Préparer la soutenance")
    tasks.add_task("Faire les courses")
    tasks.search("souten")
    rows = tasks.rows()
    assert len(rows) == 1
    assert "soutenance" in rows[0].text


def test_us06_search_no_result(driver, base_url):
    tasks = register_new_user(driver, base_url, unique_email("us06.none"), PASSWORD)
    tasks.add_task("Une tâche")
    tasks.search("zzz-aucun-resultat")
    assert "Aucune tâche ne correspond" in tasks.text("empty-state")


def test_us06_toggle_complete(driver, base_url):
    tasks = register_new_user(driver, base_url, unique_email("us06.done"), PASSWORD)
    tasks.add_task("Tâche à terminer")
    tasks.toggle("Tâche à terminer")
    assert tasks.task_status("Tâche à terminer") == "Terminée"
    assert tasks.counts() == {"total": 1, "active": 0, "done": 1}


def test_us06_toggle_reopen(driver, base_url):
    tasks = register_new_user(driver, base_url, unique_email("us06.reopen"), PASSWORD)
    tasks.add_task("Tâche à rouvrir")
    tasks.toggle("Tâche à rouvrir")
    tasks.toggle("Tâche à rouvrir")
    assert tasks.task_status("Tâche à rouvrir") == "À faire"
    assert tasks.counts() == {"total": 1, "active": 1, "done": 0}
