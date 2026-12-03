"""US-02 — Connexion et déconnexion (5 cas automatisés)."""
from __future__ import annotations

from istai.selenium_tests.helpers import PASSWORD, unique_email
from istai.selenium_tests.pages.auth_pages import LoginPage, RegisterPage, register_new_user
from istai.selenium_tests.pages.tasks_page import TasksPage


def test_us02_login_valid(driver, base_url):
    email = unique_email("us02.login")
    register_new_user(driver, base_url, email, PASSWORD)
    LoginPage(driver, base_url).logout()
    tasks = TasksPage(driver, base_url)
    LoginPage(driver, base_url).login(email, PASSWORD)
    tasks.wait_loaded()
    assert tasks.text("current-user") == email


def test_us02_wrong_password(driver, base_url):
    email = unique_email("us02.wrong")
    register_new_user(driver, base_url, email, PASSWORD)
    LoginPage(driver, base_url).logout()
    page = LoginPage(driver, base_url)
    page.login(email, "MauvaisMotDePasse")
    assert "E-mail ou mot de passe incorrect" in page.text("flash-error")


def test_us02_unknown_user(driver, base_url):
    page = LoginPage(driver, base_url)
    page.login(unique_email("us02.unknown"), PASSWORD)
    assert "E-mail ou mot de passe incorrect" in page.text("flash-error")


def test_us02_empty_fields(driver, base_url):
    page = LoginPage(driver, base_url)
    page.open("/login")
    page.click("login-submit")
    assert "Veuillez saisir" in page.text("flash-error")


def test_us02_logout(driver, base_url):
    email = unique_email("us02.logout")
    register_new_user(driver, base_url, email, PASSWORD)
    login_page = LoginPage(driver, base_url)
    login_page.logout()
    assert login_page.exists("login-form")
    driver.get(f"{base_url}/tasks")
    login_page.wait_url_contains("/login")
    assert "Veuillez vous connecter" in login_page.text("flash-error")
