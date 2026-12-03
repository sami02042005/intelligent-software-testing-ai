"""Fixtures pytest : application cible, navigateurs et isolation des données.

- En local (`pytest`), l'application Flask est démarrée automatiquement
  sur un port et une base temporaires.
- La plateforme de test démarre elle-même l'application et fournit
  TARGET_BASE_URL : aucune double instance n'est créée.
- Si un navigateur n'est pas installé, les tests sont marqués « skipped »
  avec un message explicite (exigence cross-browser « si installé »).
- En cas d'échec, une capture d'écran est enregistrée et son chemin est
  attaché au rapport (section + propriété JUnit ``screenshot``).

Compatibilité pytest : ``TestReport.failed``, ``passed`` et ``skipped`` sont
des **propriétés** booléennes (``report.failed``), jamais des méthodes. Le hook
ci-dessous est en outre protégé par un ``try/except`` : une erreur de capture ne
doit jamais transformer un résultat en ``INTERNALERROR`` pytest.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options as ChromeOptions
from selenium.webdriver.firefox.options import Options as FirefoxOptions

from config.settings import BROWSERS, SELENIUM_HEADLESS, VIEWPORTS
from istai.logging_config import get_logger

logger = get_logger("selenium.conftest")

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCREENSHOT_DIR = Path(
    os.getenv("ISTAI_SCREENSHOT_DIR") or (PROJECT_ROOT / "data" / "screenshots")
)


def _wait_health(url: str, timeout: float = 30.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{url}/health", timeout=2) as response:
                if response.status == 200:
                    return True
        except (urllib.error.URLError, ConnectionError, TimeoutError, OSError):
            time.sleep(0.3)
    return False


@pytest.fixture(scope="session")
def base_url():
    external = os.getenv("TARGET_BASE_URL", "").strip()
    if external:
        if not _wait_health(external, timeout=20):
            raise RuntimeError(f"L'application cible ne répond pas sur {external}/health")
        yield external
        return

    port = int(os.getenv("TEST_TARGET_PORT", "5055"))
    url = f"http://127.0.0.1:{port}"
    temp_dir = tempfile.mkdtemp(prefix="todo-tests-")
    env = os.environ.copy()
    env.update(
        {
            "TODO_DB_PATH": str(Path(temp_dir) / "todo.db"),
            "TODO_SECRET_KEY": "selenium-test-secret",
            "TARGET_APP_PORT": str(port),
            "TARGET_APP_HOST": "127.0.0.1",
        }
    )
    log_path = Path(temp_dir) / "target.log"
    with open(log_path, "w", encoding="utf-8") as log_file:
        process = subprocess.Popen(
            [sys.executable, "-m", "target_app.app"],
            cwd=str(PROJECT_ROOT),
            env=env,
            stdout=log_file,
            stderr=subprocess.STDOUT,
        )
        try:
            if not _wait_health(url, timeout=30):
                log_file.flush()
                raise RuntimeError(
                    "Démarrage de l'application cible impossible :\n"
                    + log_path.read_text(encoding="utf-8", errors="replace")
                )
            yield url
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()


@pytest.fixture
def browser_name(request) -> str:
    requested = getattr(request, "param", None) or os.getenv("SELENIUM_BROWSER", "chrome")
    requested = requested.lower()
    if requested not in BROWSERS:
        raise ValueError(f"Navigateur non supporté : {requested}")
    return requested


@pytest.fixture
def viewport(request) -> str | None:
    return getattr(request, "param", None)


def _create_driver(browser: str, headless: bool):
    if browser == "chrome":
        options = ChromeOptions()
        if headless:
            options.add_argument("--headless=new")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        options.add_argument("--window-size=1366,900")
        return webdriver.Chrome(options=options)
    options = FirefoxOptions()
    if headless:
        options.add_argument("-headless")
    return webdriver.Firefox(options=options)


@pytest.fixture
def driver(browser_name: str, viewport: str | None):
    try:
        instance = _create_driver(browser_name, SELENIUM_HEADLESS)
    except Exception as exc:  # navigateur ou driver absent
        pytest.skip(f"Navigateur {browser_name} indisponible : {type(exc).__name__}: {exc}")
    width, height = VIEWPORTS.get(viewport or "desktop", (1366, 768))
    instance.set_window_size(width, height)
    yield instance
    # La fermeture ne doit pas masquer le résultat du test.
    try:
        instance.quit()
    except Exception:  # pragma: no cover - navigateur déjà fermé
        logger.warning("Fermeture du navigateur impossible", exc_info=True)


def screenshot_path_for(nodeid: str) -> Path:
    """Chemin de capture stable et compatible Windows pour un nœud pytest."""
    safe_name = "".join(
        char if char.isalnum() or char in "-_. " else "_" for char in nodeid
    ).replace(" ", "_")
    return SCREENSHOT_DIR / f"{safe_name[:180]}.png"


def capture_screenshot(item, report) -> str | None:
    """Enregistre une capture d'écran et l'attache au rapport.

    Retourne le chemin écrit, ou ``None``. Ne lève jamais : une capture ratée ne
    doit pas changer le statut du test.
    """
    driver = getattr(item, "funcargs", {}).get("driver")
    if driver is None:
        return None
    try:
        SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
        path = screenshot_path_for(item.nodeid)
        driver.save_screenshot(str(path))
    except Exception:
        logger.warning("Capture d'écran impossible pour %s", item.nodeid, exc_info=True)
        return None
    report.sections.append(("capture d'écran", str(path)))
    # Propriété JUnit : le chemin est exploitable par la plateforme.
    try:
        item.user_properties.append(("screenshot", str(path)))
    except Exception:  # pragma: no cover - API interne modifiée
        logger.debug("Impossible d'ajouter la propriété screenshot", exc_info=True)
    return str(path)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Capture l'écran lorsqu'un test échoue pendant sa phase d'appel.

    ``report.failed`` est une **propriété** booléenne de ``TestReport`` : elle
    s'utilise sans parenthèses. Toute exception est absorbée ici pour ne jamais
    produire un ``INTERNALERROR`` pytest.
    """
    outcome = yield
    report = outcome.get_result()
    try:
        if report.when != "call" or not report.failed:
            return
        capture_screenshot(item, report)
    except Exception:  # pragma: no cover - défense en profondeur
        logger.exception("Erreur dans le hook de capture (test %s)", item.nodeid)
