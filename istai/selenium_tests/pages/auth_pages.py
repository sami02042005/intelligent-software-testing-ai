"""Pages Inscription, Connexion et navigation authentifiée."""
from __future__ import annotations

from selenium.webdriver.remote.webdriver import WebDriver

from istai.selenium_tests.pages.base_page import BasePage
from istai.selenium_tests.pages.tasks_page import TasksPage


class RegisterPage(BasePage):
    def register(self, email: str, password: str, confirmation: str | None = None) -> None:
        self.open("/register")
        self.type("register-email", email)
        self.type("register-password", password)
        self.type("register-confirmation", confirmation if confirmation is not None else password)
        self.click("register-submit")


class LoginPage(BasePage):
    def login(self, email: str, password: str) -> None:
        self.open("/login")
        self.type("login-email", email)
        self.type("login-password", password)
        self.click("login-submit")

    def logout(self) -> None:
        self.click("logout-button")
        self.wait_url_contains("/login")


def register_new_user(driver: WebDriver, base_url: str, email: str, password: str) -> TasksPage:
    """Inscrit un utilisateur unique puis attend la page des tâches."""
    RegisterPage(driver, base_url).register(email, password)
    tasks = TasksPage(driver, base_url)
    tasks.wait_loaded()
    return tasks


def login_user(driver: WebDriver, base_url: str, email: str, password: str) -> TasksPage:
    LoginPage(driver, base_url).login(email, password)
    tasks = TasksPage(driver, base_url)
    tasks.wait_loaded()
    return tasks
