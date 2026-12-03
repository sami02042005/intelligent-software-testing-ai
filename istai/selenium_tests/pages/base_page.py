"""Page Object de base : attentes explicites et sélecteurs data-testid."""
from __future__ import annotations

from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait


class BasePage:
    def __init__(self, driver: WebDriver, base_url: str, timeout: int = 10):
        self.driver = driver
        self.base_url = base_url.rstrip("/")
        self.wait = WebDriverWait(driver, timeout)

    def open(self, path: str = "/") -> None:
        self.driver.get(f"{self.base_url}{path}")

    def by_testid(self, testid: str) -> tuple[str, str]:
        return By.CSS_SELECTOR, f"[data-testid='{testid}']"

    def find(self, testid: str) -> WebElement:
        return self.wait.until(EC.presence_of_element_located(self.by_testid(testid)))

    def visible(self, testid: str) -> WebElement:
        return self.wait.until(EC.visibility_of_element_located(self.by_testid(testid)))

    def click(self, testid: str) -> None:
        self.wait.until(EC.element_to_be_clickable(self.by_testid(testid))).click()

    def type(self, testid: str, value: str, *, clear: bool = True) -> None:
        element = self.visible(testid)
        if clear:
            element.clear()
        element.send_keys(value)

    def set_value_js(self, testid: str, value: str) -> None:
        """Utile pour les champs date dont le comportement varie selon le navigateur."""
        element = self.visible(testid)
        self.driver.execute_script(
            "arguments[0].value = arguments[1];"
            "arguments[0].dispatchEvent(new Event('input', {bubbles: true}));"
            "arguments[0].dispatchEvent(new Event('change', {bubbles: true}));",
            element,
            value,
        )

    def text(self, testid: str) -> str:
        return self.visible(testid).text

    def all(self, testid: str) -> list[WebElement]:
        return self.driver.find_elements(*self.by_testid(testid))

    def exists(self, testid: str) -> bool:
        return len(self.all(testid)) > 0

    def wait_url_contains(self, fragment: str) -> None:
        self.wait.until(EC.url_contains(fragment))

    def page_contains(self, text: str) -> bool:
        return text in self.driver.page_source
