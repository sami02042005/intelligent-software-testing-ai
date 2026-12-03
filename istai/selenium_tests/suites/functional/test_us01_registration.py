"""US-01 — Inscription (5 cas automatisés)."""
from __future__ import annotations

from istai.selenium_tests.helpers import PASSWORD, unique_email
from istai.selenium_tests.pages.auth_pages import RegisterPage
from istai.selenium_tests.pages.tasks_page import TasksPage


def test_us01_register_valid(driver, base_url):
    email = unique_email("us01.valid")
    page = RegisterPage(driver, base_url)
    page.register(email, PASSWORD)
    tasks = TasksPage(driver, base_url)
    tasks.wait_loaded()
    assert "Mes tâches" in driver.page_source
    assert tasks.text("current-user") == email


def test_us01_invalid_email(driver, base_url):
    page = RegisterPage(driver, base_url)
    page.register("adresse-invalide", PASSWORD)
    assert "format de l'adresse e-mail est invalide" in page.text("flash-error")


def test_us01_short_password(driver, base_url):
    page = RegisterPage(driver, base_url)
    page.register(unique_email("us01.short"), "Aa1")
    assert "au moins 8 caractères" in page.text("flash-error")


def test_us01_duplicate_email(driver, base_url):
    email = unique_email("us01.duplicate")
    page = RegisterPage(driver, base_url)
    page.register(email, PASSWORD)
    TasksPage(driver, base_url).wait_loaded()
    driver.find_element("css selector", "[data-testid='logout-button']").click()
    page.wait_url_contains("/login")
    page.register(email, PASSWORD)
    assert "déjà utilisée" in page.text("flash-error")


def test_us01_empty_fields(driver, base_url):
    page = RegisterPage(driver, base_url)
    page.open("/register")
    page.click("register-submit")
    messages = page.all_flash_text()
    assert "obligatoire" in messages
