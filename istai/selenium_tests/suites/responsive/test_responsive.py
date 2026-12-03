"""Suite 3 — Responsive design.

Chaque scénario est exécuté en mobile (375x667), tablette (768x1024)
et desktop (1366x768). On vérifie la visibilité des composants, l'absence
de défilement horizontal et la possibilité d'effectuer l'action métier.
"""
from __future__ import annotations

import pytest

from istai.selenium_tests.helpers import PASSWORD, unique_email
from istai.selenium_tests.pages.auth_pages import LoginPage, RegisterPage, register_new_user
from istai.selenium_tests.pages.tasks_page import TasksPage

pytestmark = pytest.mark.parametrize("viewport", ["mobile", "tablet", "desktop"], indirect=True)


def assert_no_horizontal_scroll(driver) -> None:
    inner = driver.execute_script("return window.innerWidth")
    scroll = driver.execute_script(
        "return Math.max(document.documentElement.scrollWidth, document.body.scrollWidth)"
    )
    assert scroll <= inner + 2, f"Débordement horizontal : {scroll}px > {inner}px"


def test_responsive_us01_register(driver, base_url, viewport):
    page = RegisterPage(driver, base_url)
    page.open("/register")
    assert page.visible("register-form")
    assert_no_horizontal_scroll(driver)
    email = unique_email(f"responsive.us01.{viewport}")
    page.register(email, PASSWORD)
    tasks = TasksPage(driver, base_url)
    tasks.wait_loaded()
    assert tasks.visible("add-task-form")
    assert_no_horizontal_scroll(driver)


def test_responsive_us02_login(driver, base_url, viewport):
    email = unique_email(f"responsive.us02.{viewport}")
    register_new_user(driver, base_url, email, PASSWORD)
    LoginPage(driver, base_url).logout()
    page = LoginPage(driver, base_url)
    page.open("/login")
    assert page.visible("login-form")
    assert_no_horizontal_scroll(driver)
    page.login(email, PASSWORD)
    tasks = TasksPage(driver, base_url)
    tasks.wait_loaded()
    assert_no_horizontal_scroll(driver)


def test_responsive_us03_add_task(driver, base_url, viewport):
    tasks = register_new_user(driver, base_url, unique_email(f"responsive.us03.{viewport}"), PASSWORD)
    tasks.add_task("Tâche responsive", description="Vérification mobile")
    assert tasks.has_task("Tâche responsive")
    assert_no_horizontal_scroll(driver)


def test_responsive_us06_search(driver, base_url, viewport):
    tasks = register_new_user(driver, base_url, unique_email(f"responsive.us06.{viewport}"), PASSWORD)
    tasks.add_task("Tâche à rechercher")
    tasks.search("rechercher")
    assert tasks.visible("search-input")
    assert len(tasks.rows()) == 1
    assert_no_horizontal_scroll(driver)


def test_responsive_us06_toggle(driver, base_url, viewport):
    tasks = register_new_user(driver, base_url, unique_email(f"responsive.us06t.{viewport}"), PASSWORD)
    tasks.add_task("Tâche responsive")
    tasks.toggle("Tâche responsive")
    assert tasks.task_status("Tâche responsive") == "Terminée"
    assert_no_horizontal_scroll(driver)
