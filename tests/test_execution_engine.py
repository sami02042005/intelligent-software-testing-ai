"""Tests du moteur d'exécution : catalogue, parsing JUnit et démarrage de la cible."""
from __future__ import annotations

import subprocess
import sys
import urllib.request
from pathlib import Path

import pytest

from config.settings import BASE_DIR, SUITES
from istai.selenium_tests.catalog import CATALOG, automations_for_suite, node_for
from istai.services.execution_service import (
    _junit_cases,
    _resolve_case,
    detect_browsers,
    target_application,
)

JUNIT_SAMPLE = """<?xml version="1.0" encoding="utf-8"?>
<testsuites>
  <testsuite name="pytest" tests="3">
    <testcase classname="istai.selenium_tests.suites.functional.test_us01_registration"
              name="test_us01_register_valid" time="2.5" />
    <testcase classname="istai.selenium_tests.suites.functional.test_us01_registration"
              name="test_us01_invalid_email" time="1.5">
      <failure message="assert 'x' in ''">Traceback ...</failure>
    </testcase>
    <testcase classname="istai.selenium_tests.suites.cross_browser.test_cross_browser"
              name="test_cross_us02_login[firefox]" time="0.2">
      <skipped message="Navigateur firefox indisponible" />
    </testcase>
  </testsuite>
</testsuites>
"""


@pytest.mark.unit
def test_junit_parser_reads_statuses_and_durations(tmp_path: Path):
    xml = tmp_path / "junit.xml"
    xml.write_text(JUNIT_SAMPLE, encoding="utf-8")
    cases = _junit_cases(xml)
    assert [case["status"] for case in cases] == ["passed", "failed", "skipped"]
    assert cases[0]["duration"] == pytest.approx(2.5)
    assert "assert" in cases[1]["message"]


@pytest.mark.unit
def test_junit_parser_returns_empty_list_for_missing_file(tmp_path: Path):
    assert _junit_cases(tmp_path / "absent.xml") == []


@pytest.mark.unit
def test_result_is_mapped_back_to_test_case_and_handles_parametrization():
    node_to_case = {
        "istai/selenium_tests/suites/cross_browser/test_cross_browser.py::test_cross_us02_login":
            "TC-US02-001"
    }
    function_to_case = {"test_cross_us02_login": "TC-US02-001"}
    case_id, full = _resolve_case(
        "istai.selenium_tests.suites.cross_browser.test_cross_browser",
        "test_cross_us02_login[firefox]",
        node_to_case,
        function_to_case,
    )
    assert case_id == "TC-US02-001"
    assert full.endswith("test_cross_us02_login[firefox]")


@pytest.mark.unit
def test_result_is_ignored_when_not_in_catalog():
    case_id, _ = _resolve_case("inconnu.module", "test_inconnu", {}, {})
    assert case_id is None


@pytest.mark.unit
def test_catalog_only_references_declared_suites():
    for automation_id, mapping in CATALOG.items():
        assert mapping, f"{automation_id} sans scénario"
        for suite in mapping:
            assert suite in SUITES, f"suite inconnue {suite} pour {automation_id}"


@pytest.mark.unit
def test_node_for_returns_none_for_manual_case():
    assert node_for(None, "functional") is None
    assert node_for("US01_REGISTER_VALID", "performance") is None


@pytest.mark.unit
def test_each_of_the_four_suites_has_real_scenarios():
    counts = {suite: len(automations_for_suite(suite)) for suite in SUITES}
    assert counts["functional"] >= 20, counts
    assert counts["cross_browser"] >= 2, counts
    assert counts["responsive"] >= 2, counts
    assert counts["performance"] >= 2, counts


@pytest.mark.unit
def test_catalog_nodes_exist_as_real_pytest_tests():
    """Chaque nœud du catalogue est collecté par pytest : aucun scénario fantôme."""
    nodes = sorted({node for mapping in CATALOG.values() for node in mapping.values()})
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", *nodes],
        cwd=str(BASE_DIR),
        capture_output=True,
        text=True,
        timeout=300,
    )
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    for node in nodes:
        function = node.split("::")[-1]
        assert function in output, f"{node} n'a pas été collecté"


@pytest.mark.unit
def test_browser_detection_returns_both_browsers():
    detected = detect_browsers()
    assert set(detected) == {"chrome", "firefox"}


@pytest.mark.unit
def test_target_application_starts_and_answers_health_check():
    """L'application cible démarre réellement pour une exécution de suite."""
    with target_application() as base_url:
        with urllib.request.urlopen(f"{base_url}/health", timeout=10) as response:
            assert response.status == 200
            assert b"todo-list" in response.read()
