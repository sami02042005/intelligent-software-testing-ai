"""Fixtures pytest : application cible, navigateurs et isolation des données.

- En local (`pytest`), l'application Flask est démarrée automatiquement
  sur un port et une base temporaires.
- La plateforme de test démarre elle-même l'application et fournit
  TARGET_BASE_URL : aucune double instance n'est créée.
- Si un navigateur n'est pas installé, les tests sont marqués « skipped »
  avec un message explicite (exigence cross-browser « si installé »).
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

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCREENSHOT_DIR = PROJECT_ROOT / "data" / "screenshots"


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
    instance.quit()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if report.when == "call" and report.failed():
        driver = item.funcargs.get("driver")
        if driver is not None:
            SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
            safe_name = item.nodeid.replace("/", "_").replace(":", "_")
            path = SCREENSHOT_DIR / f"{safe_name}.png"
            try:
                driver.save_screenshot(str(path))
                report.sections.append(("screenshot", str(path)))
            except Exception:
                pass
