"""Résilience des Page Objects et périmètre réel d'exécution des suites.

Deux familles de régressions sont couvertes ici, sans navigateur :

1. **éléments périmés** (``StaleElementReferenceException``) : les interactions
   des Page Objects doivent relocaliser l'élément et rejouer l'action, tout en
   laissant un vrai échec fonctionnel échouer ;
2. **périmètre d'exécution** : ``run_suite`` doit exécuter *toute* la suite
   (30 tests fonctionnels), enregistrer chaque test du rapport JUnit — échecs
   compris — et signaler les nœuds manquants.
"""
from __future__ import annotations

import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from contextlib import contextmanager
from pathlib import Path

import pytest
from selenium.common.exceptions import StaleElementReferenceException

from istai.database import runs as run_repo
from istai.database import test_cases as test_repo
from istai.selenium_tests.pages import base_page
from istai.selenium_tests.pages.auth_pages import LoginPage, RegisterPage
from istai.selenium_tests.pages.base_page import BasePage
from istai.selenium_tests.pages.tasks_page import TasksPage
from istai.services import execution_service
from istai.services.execution_service import run_suite, suite_nodes

PROJECT_ROOT = Path(__file__).resolve().parents[1]


# ----------------------------------------------------------------------
# Faux navigateur : éléments qui deviennent périmés
# ----------------------------------------------------------------------
class FakeElement:
    def __init__(self, driver: "FakeDriver", testid: str, index: int = 0):
        self.driver = driver
        self.testid = testid
        self.index = index

    # API utilisée par les attentes explicites
    def is_displayed(self) -> bool:
        return True

    def is_enabled(self) -> bool:
        return True

    @property
    def text(self) -> str:
        value = self.driver.state["texts"].get(self.testid, "")
        if self.driver.take_stale(f"{self.testid}:text"):
            raise StaleElementReferenceException("élément remplacé pendant la lecture")
        return value

    def clear(self) -> None:
        if self.driver.take_stale(f"{self.testid}:clear"):
            raise StaleElementReferenceException("élément remplacé avant clear")

    def send_keys(self, value: str) -> None:
        if self.driver.take_stale(f"{self.testid}:send_keys"):
            raise StaleElementReferenceException("élément remplacé avant la saisie")
        self.driver.state["values"][self.testid] = value
        self.driver.state["typed"].append(value)

    def click(self) -> None:
        if self.driver.take_stale(f"{self.testid}:click"):
            raise StaleElementReferenceException("élément remplacé avant le clic")
        self.driver.state["clicked"].append(self.testid)


class FakeDriver:
    """Pilote minimal : ``stale_once`` liste les actions à rendre périmées une fois."""

    def __init__(self, *, texts=None, stale_once=(), existing=()):
        self.state = {"texts": dict(texts or {}), "values": {}, "typed": [], "clicked": []}
        self._stale_once = set(stale_once)
        self._existing = set(existing) or set(self.state["texts"])

    def take_stale(self, key: str) -> bool:
        if key in self._stale_once:
            self._stale_once.discard(key)
            return True
        return False

    def find_element(self, by, value):  # noqa: ANN001 - signature Selenium
        testid = re.search(r"data-testid='([^']+)'", value).group(1)
        return FakeElement(self, testid)

    def find_elements(self, by, value):  # noqa: ANN001
        testid = re.search(r"data-testid='([^']+)'", value).group(1)
        if testid not in self._existing and testid not in self.state["texts"]:
            return []
        count = 1
        if testid in self.state["texts"]:
            count = 1 if self.state["texts"][testid] else 0
        return [FakeElement(self, testid, index) for index in range(count)]

    def execute_script(self, *_args, **_kwargs):  # noqa: ANN002
        return None


@pytest.fixture(autouse=True)
def _fast_retries(monkeypatch):
    """Pas de pause entre deux relocalisations pendant les tests."""
    monkeypatch.setattr(base_page, "STALE_RETRY_DELAY", 0.0)


# ----------------------------------------------------------------------
# 1. all_flash_text partagé par toutes les pages
# ----------------------------------------------------------------------
@pytest.mark.unit
@pytest.mark.parametrize("page_class", [BasePage, RegisterPage, LoginPage, TasksPage])
def test_every_page_exposes_all_flash_text(page_class):
    assert callable(getattr(page_class, "all_flash_text", None))
    assert callable(getattr(page_class, "flash_text", None))


@pytest.mark.unit
def test_register_page_reads_flash_messages():
    driver = FakeDriver(texts={"flash-error": "Le titre est obligatoire"})
    page = RegisterPage(driver, "http://127.0.0.1:1")
    assert "obligatoire" in page.all_flash_text()


@pytest.mark.unit
def test_all_flash_text_survives_a_stale_element():
    driver = FakeDriver(
        texts={"flash-error": "Titre trop long"}, stale_once={"flash-error:text"}
    )
    page = TasksPage(driver, "http://127.0.0.1:1")
    assert page.all_flash_text() == "Titre trop long"


@pytest.mark.unit
def test_all_flash_text_returns_empty_when_message_disappeared():
    driver = FakeDriver(texts={"flash-error": ""})
    page = TasksPage(driver, "http://127.0.0.1:1")
    assert page.all_flash_text() == ""


# ----------------------------------------------------------------------
# 2. Interactions résilientes
# ----------------------------------------------------------------------
@pytest.mark.unit
def test_type_relocates_after_stale_on_clear():
    driver = FakeDriver(stale_once={"search-input:clear"})
    page = TasksPage(driver, "http://127.0.0.1:1")
    page.type("search-input", "Acheter du lait")
    assert driver.state["values"]["search-input"] == "Acheter du lait"


@pytest.mark.unit
def test_type_relocates_after_stale_on_send_keys():
    driver = FakeDriver(stale_once={"register-email:send_keys"})
    page = RegisterPage(driver, "http://127.0.0.1:1")
    page.type("register-email", "a@b.com")
    assert driver.state["values"]["register-email"] == "a@b.com"
    assert driver.state["typed"] == ["a@b.com"]  # saisie effectuée une seule fois


@pytest.mark.unit
def test_click_relocates_after_stale():
    driver = FakeDriver(stale_once={"add-task-submit:click"})
    page = TasksPage(driver, "http://127.0.0.1:1")
    page.click("add-task-submit")
    assert driver.state["clicked"] == ["add-task-submit"]


@pytest.mark.unit
def test_text_relocates_after_stale():
    driver = FakeDriver(texts={"current-user": "a@b.com"}, stale_once={"current-user:text"})
    page = TasksPage(driver, "http://127.0.0.1:1")
    assert page.text("current-user") == "a@b.com"


@pytest.mark.unit
def test_retry_is_bounded_and_real_failure_is_not_hidden(monkeypatch):
    """Au-delà des tentatives, l'exception remonte : un vrai échec reste un échec."""
    monkeypatch.setattr(base_page, "STALE_ATTEMPTS", 2)

    class AlwaysStale(FakeElement):
        def clear(self):
            raise StaleElementReferenceException("toujours périmé")

    class Driver(FakeDriver):
        def find_element(self, by, value):  # noqa: ANN001
            return AlwaysStale(self, "search-input")

    page = TasksPage(Driver(), "http://127.0.0.1:1")
    with pytest.raises(StaleElementReferenceException):
        page.type("search-input", "x")


# ----------------------------------------------------------------------
# 3. Périmètre d'exécution : même suite que pytest
# ----------------------------------------------------------------------
@pytest.mark.unit
@pytest.mark.parametrize(
    ("suite", "path"),
    [
        ("functional", "istai/selenium_tests/suites/functional"),
        ("cross_browser", "istai/selenium_tests/suites/cross_browser"),
        ("responsive", "istai/selenium_tests/suites/responsive"),
        ("performance", "istai/selenium_tests/suites/performance"),
    ],
)
def test_suite_nodes_cover_the_whole_pytest_suite(suite, path):
    """Le catalogue couvre exactement les tests du dossier : aucun oubli."""
    nodes = suite_nodes(suite)
    assert nodes, f"aucun nœud pour {suite}"

    result = subprocess.run(
        [sys.executable, "-m", "pytest", path, "--collect-only", "-q", "-p", "no:cacheprovider"],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        timeout=180,
    )
    output = result.stdout + result.stderr
    collected = {
        re.sub(r"\[[^\]]*\]$", "", line.strip())
        for line in output.splitlines()
        if "::" in line and ".py::" in line
    }
    assert collected, output
    # Chaque nœud du catalogue est collecté…
    for node in nodes:
        assert node in collected, f"{node} absent de la collecte"
    # …et la collecte ne contient aucun test hors catalogue (paramétrage inclus).
    assert collected == set(nodes), (
        f"{suite} : collecte {sorted(collected)} != catalogue {sorted(nodes)}"
    )


# ----------------------------------------------------------------------
# 4. Enregistrement complet des résultats
# ----------------------------------------------------------------------
def _junit(cases: list[dict]) -> str:
    body = []
    for case in cases:
        if case["status"] == "failed":
            body.append(
                f'<testcase classname="{case["classname"]}" name="{case["name"]}" time="0.1">'
                f'<failure message="{case["message"]}">trace</failure></testcase>'
            )
        elif case["status"] == "skipped":
            body.append(
                f'<testcase classname="{case["classname"]}" name="{case["name"]}" time="0.0">'
                f'<skipped message="Navigateur indisponible" /></testcase>'
            )
        else:
            body.append(
                f'<testcase classname="{case["classname"]}" name="{case["name"]}" time="0.2" />'
            )
    return (
        '<?xml version="1.0" encoding="utf-8"?><testsuites><testsuite name="pytest">'
        + "".join(body)
        + "</testsuite></testsuites>"
    )


def _classname(node: str) -> tuple[str, str]:
    path, name = node.split("::")
    return path.replace("/", ".").removesuffix(".py"), name


@pytest.fixture()
def fake_pytest_run(monkeypatch, tmp_path):
    """Remplace le lancement de pytest par un rapport JUnit contrôlé."""

    monkeypatch.setattr(execution_service, "RUNS_DIR", tmp_path)

    @contextmanager
    def _target():
        yield "http://127.0.0.1:1"

    monkeypatch.setattr(execution_service, "target_application", _target)
    state: dict = {"xml": "", "returncode": 1, "write": True}

    def _fake_run(command, **kwargs):  # noqa: ANN001
        xml_path = next(arg.split("=", 1)[1] for arg in command if arg.startswith("--junitxml="))
        log_file = kwargs.get("stdout")
        if log_file is not None:
            log_file.write("rapport simulé\n")
        if state["write"]:
            Path(xml_path).write_text(state["xml"], encoding="utf-8")

        class Completed:
            returncode = state["returncode"]

        return Completed()

    monkeypatch.setattr(execution_service.subprocess, "run", _fake_run)
    return state


@pytest.mark.unit
def test_run_suite_executes_and_records_all_tests(platform_db, fake_pytest_run):
    nodes = suite_nodes("functional")
    assert len(nodes) == 30

    cases = []
    for index, node in enumerate(nodes):
        classname, name = _classname(node)
        if index < 4:  # 4 échecs réels, comme sur le poste Windows
            cases.append(
                {"classname": classname, "name": name, "status": "failed",
                 "message": "StaleElementReferenceException: element is not attached"}
            )
        elif index == 4:
            cases.append({"classname": classname, "name": name, "status": "skipped", "message": ""})
        else:
            cases.append({"classname": classname, "name": name, "status": "passed", "message": ""})
    fake_pytest_run["xml"] = _junit(cases)

    run_id = run_suite(platform_db, "functional", browser="chrome", triggered_by="test")
    run = run_repo.get_run(platform_db, run_id)

    assert run["total"] == 30
    assert run["passed"] == 25
    assert run["failed"] == 4
    assert run["skipped"] == 1
    assert run["status"] == "failed", "un échec réel ne doit jamais devenir « passed »"

    results = run_repo.list_results(platform_db, run_id)
    assert len(results) == 30
    assert {row["test_case_id"] for row in results if row["test_case_id"]}  # mapping conservé
    failures = [row for row in results if row["status"] == "failed"]
    assert all("StaleElementReferenceException" in row["message"] for row in failures)

    anomalies = [a for a in run_repo.list_anomalies(platform_db) if a["run_id"] == run_id]
    assert len(anomalies) == 4


@pytest.mark.unit
def test_results_without_matching_case_are_still_recorded(platform_db, fake_pytest_run):
    """Un test exécuté mais absent du catalogue reste visible : rien n'est perdu."""
    fake_pytest_run["xml"] = _junit(
        [
            {
                "classname": "istai.selenium_tests.suites.functional.test_inconnu",
                "name": "test_hors_catalogue",
                "status": "failed",
                "message": "boom",
            }
        ]
    )
    run_id = run_suite(platform_db, "functional", browser="chrome")
    results = run_repo.list_results(platform_db, run_id)
    hors_catalogue = [row for row in results if row["node_id"].endswith("test_hors_catalogue")]

    assert hors_catalogue, "le résultat hors catalogue doit être enregistré"
    assert hors_catalogue[0]["test_case_id"] is None
    assert hors_catalogue[0]["status"] == "failed"


@pytest.mark.unit
def test_missing_node_in_report_is_recorded_as_error(platform_db, fake_pytest_run):
    nodes = suite_nodes("functional")
    # Le rapport ne contient qu'un test sur 30 (plantage pytest).
    classname, name = _classname(nodes[0])
    fake_pytest_run["xml"] = _junit(
        [{"classname": classname, "name": name, "status": "passed", "message": ""}]
    )
    run_id = run_suite(platform_db, "functional", browser="chrome")
    run = run_repo.get_run(platform_db, run_id)

    assert run["passed"] == 1
    assert run["errors"] == 29
    assert run["total"] == 30
    assert run["status"] == "failed"


@pytest.mark.unit
def test_selected_case_without_scenario_is_reported(platform_db, fake_pytest_run):
    """Un cas validé sans automation_id n'est plus silencieusement ignoré."""
    case = test_repo.list_test_cases(platform_db, suite="functional", status="validated")[0]
    platform_db.execute("UPDATE test_cases SET automation_id = NULL WHERE id = ?", (case["id"],))
    platform_db.commit()

    run_id = run_suite(platform_db, "functional", browser="chrome", test_case_ids=[case["id"]])
    run = run_repo.get_run(platform_db, run_id)
    results = run_repo.list_results(platform_db, run_id)

    assert len(results) == 1
    assert results[0]["test_case_id"] == case["id"]
    assert results[0]["status"] == "skipped"
    assert "sans scénario automatisé" in results[0]["message"]
    assert run["total"] == 1 and run["skipped"] == 1
    assert run["status"] == "skipped"


@pytest.mark.unit
def test_screenshot_path_is_kept_in_result_message(platform_db, fake_pytest_run):
    node = suite_nodes("functional")[0]
    classname, name = _classname(node)
    fake_pytest_run["xml"] = (
        '<?xml version="1.0" encoding="utf-8"?><testsuites><testsuite name="pytest">'
        f'<testcase classname="{classname}" name="{name}" time="0.1">'
        "<properties><property name=\"screenshot\" value=\"C:/shots/echec.png\" /></properties>"
        '<failure message="assert False">trace</failure></testcase></testsuite></testsuites>'
    )
    run_id = run_suite(platform_db, "functional", browser="chrome")
    failed = [row for row in run_repo.list_results(platform_db, run_id) if row["status"] == "failed"]
    assert failed and "C:/shots/echec.png" in failed[0]["message"]
