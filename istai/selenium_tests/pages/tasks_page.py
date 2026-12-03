"""Page Object de la liste des tâches et de ses actions."""
from __future__ import annotations

from selenium.common.exceptions import NoAlertPresentException, TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support import expected_conditions as EC

from istai.selenium_tests.pages.base_page import BasePage


class TasksPage(BasePage):
    def wait_loaded(self) -> None:
        self.wait.until(
            lambda d: d.find_elements(*self.by_testid("task-list"))
            or d.find_elements(*self.by_testid("empty-state"))
        )

    def add_task(
        self,
        title: str,
        description: str = "",
        priority: str = "medium",
        due_date: str = "",
    ) -> None:
        self.type("task-title-input", title)
        if description:
            self.type("task-description-input", description)
        if priority:
            self.find("task-priority-input")
            self.driver.find_element(
                By.CSS_SELECTOR, f"[data-testid='task-priority-input'] option[value='{priority}']"
            ).click()
        if due_date:
            self.set_value_js("task-due-date-input", due_date)
        self.click("add-task-submit")
        self.wait_loaded()

    def rows(self) -> list[WebElement]:
        return self.all("task-row")

    def find_row(self, title: str) -> WebElement | None:
        for row in self.rows():
            try:
                if row.find_element(By.CSS_SELECTOR, "[data-testid='task-title']").text == title:
                    return row
            except Exception:
                continue
        return None

    def wait_for_task(self, title: str) -> WebElement:
        def _find(driver):
            for row in driver.find_elements(*self.by_testid("task-row")):
                try:
                    if row.find_element(By.CSS_SELECTOR, "[data-testid='task-title']").text == title:
                        return row
                except Exception:
                    continue
            return False

        return self.wait.until(_find)

    def has_task(self, title: str) -> bool:
        try:
            self.wait_for_task(title)
            return True
        except TimeoutException:
            return False

    def task_id(self, title: str) -> int:
        row = self.wait_for_task(title)
        return int(row.get_attribute("data-task-id"))

    def task_status(self, title: str) -> str:
        row = self.wait_for_task(title)
        return row.find_element(By.CSS_SELECTOR, "[data-testid='task-status']").text

    def toggle(self, title: str) -> None:
        row = self.wait_for_task(title)
        row.find_element(By.CSS_SELECTOR, "[data-testid='task-toggle']").click()
        self.wait_loaded()

    def open_edit(self, title: str) -> None:
        row = self.wait_for_task(title)
        row.find_element(By.CSS_SELECTOR, "[data-testid='task-edit']").click()
        self.visible("edit-task-page")

    def save_edit(
        self,
        title: str | None = None,
        description: str | None = None,
        priority: str | None = None,
        due_date: str | None = None,
    ) -> None:
        if title is not None:
            self.type("edit-title-input", title)
        if description is not None:
            self.type("edit-description-input", description)
        if priority is not None:
            self.driver.find_element(
                By.CSS_SELECTOR,
                f"[data-testid='edit-priority-input'] option[value='{priority}']",
            ).click()
        if due_date is not None:
            self.set_value_js("edit-due-date-input", due_date)
        self.click("edit-save")

    def cancel_edit(self) -> None:
        self.click("edit-cancel")
        self.wait_loaded()

    def delete(self, title: str, *, accept: bool = True) -> None:
        row = self.wait_for_task(title)
        row.find_element(By.CSS_SELECTOR, "[data-testid='task-delete']").click()
        try:
            alert = self.wait.until(EC.alert_is_present())
            if accept:
                alert.accept()
            else:
                alert.dismiss()
        except (NoAlertPresentException, TimeoutException):
            pass
        self.wait_loaded()

    def search(self, term: str, status: str | None = None) -> None:
        self.type("search-input", term)
        if status:
            self.driver.find_element(
                By.CSS_SELECTOR, f"[data-testid='status-filter'] option[value='{status}']"
            ).click()
        self.click("search-submit")
        self.wait_loaded()

    def reset_search(self) -> None:
        self.click("search-reset")
        self.wait_loaded()

    def counts(self) -> dict[str, int]:
        result = {}
        for key in ("total", "active", "done"):
            text = self.text(f"task-count-{key}")
            digits = "".join(ch for ch in text if ch.isdigit())
            result[key] = int(digits or 0)
        return result

    def flash_text(self, category: str = "success") -> str:
        return self.text(f"flash-{category}")

    def all_flash_text(self) -> str:
        return " ".join(element.text for element in self.all("flash-success") + self.all("flash-error"))
