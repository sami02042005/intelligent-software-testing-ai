"""Page Object de base : attentes explicites, sélecteurs data-testid et résilience.

Les pages Flask se réaffichent (redirection après formulaire, filtrage JS…) :
un élément localisé puis le DOM remplacé devient **périmé**
(``StaleElementReferenceException``). Chaque interaction critique est donc
rejouée en **relocalisant** l'élément, avec un nombre de tentatives borné et une
attente explicite — sans jamais masquer un vrai échec fonctionnel.
"""
from __future__ import annotations

import time

from selenium.common.exceptions import StaleElementReferenceException
from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

#: Nombre total de tentatives lorsqu'un élément devient périmé en cours d'action.
STALE_ATTEMPTS = 4
#: Pause entre deux relocalisations (secondes).
STALE_RETRY_DELAY = 0.15

#: Messages flash affichés par l'application cible, du plus prioritaire au moins.
FLASH_TESTIDS = ("flash-error", "flash-success", "flash-info", "flash-warning")


class BasePage:
    def __init__(self, driver: WebDriver, base_url: str, timeout: int = 10):
        self.driver = driver
        self.base_url = base_url.rstrip("/")
        self.wait = WebDriverWait(driver, timeout)

    def open(self, path: str = "/") -> None:
        self.driver.get(f"{self.base_url}{path}")

    def by_testid(self, testid: str) -> tuple[str, str]:
        return By.CSS_SELECTOR, f"[data-testid='{testid}']"

    # ------------------------------------------------------------------
    # Résilience aux éléments périmés
    # ------------------------------------------------------------------
    def _retry_on_stale(self, action, *, attempts: int = STALE_ATTEMPTS, delay: float = STALE_RETRY_DELAY):
        """Exécute ``action`` en la rejouant si l'élément est devenu périmé.

        ``action`` doit **relocaliser** l'élément à chaque appel. La dernière
        exception est propagée une fois les tentatives épuisées : un vrai
        problème applicatif doit rester un échec visible.
        """
        last_error: Exception | None = None
        for attempt in range(1, max(attempts, 1) + 1):
            try:
                return action()
            except StaleElementReferenceException as exc:
                last_error = exc
                if attempt >= attempts:
                    break
                time.sleep(delay)
        assert last_error is not None
        raise last_error

    # ------------------------------------------------------------------
    # Interactions
    # ------------------------------------------------------------------
    def find(self, testid: str) -> WebElement:
        return self.wait.until(EC.presence_of_element_located(self.by_testid(testid)))

    def visible(self, testid: str) -> WebElement:
        return self.wait.until(EC.visibility_of_element_located(self.by_testid(testid)))

    def click(self, testid: str) -> None:
        def _do():
            # La relocalisation se fait à chaque tentative : l'élément cliquable
            # peut avoir été remplacé entre l'attente et le clic.
            self.wait.until(EC.element_to_be_clickable(self.by_testid(testid))).click()

        self._retry_on_stale(_do)

    def type(self, testid: str, value: str, *, clear: bool = True) -> None:
        def _do():
            element = self.visible(testid)
            if clear:
                element.clear()
            element.send_keys(value)

        self._retry_on_stale(_do)

    def set_value_js(self, testid: str, value: str) -> None:
        """Utile pour les champs date dont le comportement varie selon le navigateur."""

        def _do():
            element = self.visible(testid)
            self.driver.execute_script(
                "arguments[0].value = arguments[1];"
                "arguments[0].dispatchEvent(new Event('input', {bubbles: true}));"
                "arguments[0].dispatchEvent(new Event('change', {bubbles: true}));",
                element,
                value,
            )

        self._retry_on_stale(_do)

    def text(self, testid: str) -> str:
        return self._retry_on_stale(lambda: self.visible(testid).text)

    def all(self, testid: str) -> list[WebElement]:
        return self.driver.find_elements(*self.by_testid(testid))

    def exists(self, testid: str) -> bool:
        return len(self.all(testid)) > 0

    # ------------------------------------------------------------------
    # Messages flash (partagés par toutes les pages)
    # ------------------------------------------------------------------
    def flash_text(self, category: str = "success") -> str:
        return self.text(f"flash-{category}")

    def all_flash_text(self) -> str:
        """Concatène les messages flash visibles, même si le DOM se réaffiche.

        Chaque tentative relit la page : un message qui disparaît entre deux
        lectures n'est pas une erreur, un message resté affiché est renvoyé. En
        cas de disparition complète, la chaîne retournée est vide — l'assertion
        du test échoue alors normalement.
        """

        def _read() -> str:
            texts: list[str] = []
            for testid in FLASH_TESTIDS:
                for element in self.driver.find_elements(*self.by_testid(testid)):
                    texts.append(element.text)
            return " ".join(text for text in texts if text)

        return self._retry_on_stale(_read)

    def wait_url_contains(self, fragment: str) -> None:
        self.wait.until(EC.url_contains(fragment))

    def page_contains(self, text: str) -> bool:
        return text in self.driver.page_source
