"""Non-régression du hook pytest de capture d'écran Selenium.

Bug corrigé : ``pytest_runtest_makereport`` appelait ``report.failed()`` alors
que ``TestReport.failed`` est une **propriété** booléenne. L'appel levait
``TypeError: 'bool' object is not callable`` pour **tous** les tests atteignant
la phase d'appel, ce qui faisait échouer la session entière en ``INTERNALERROR``.

Ces tests vérifient :

1. la nature des attributs ``TestReport`` dans le pytest réellement installé ;
2. qu'aucun hook du dépôt n'appelle une propriété comme une méthode (analyse AST) ;
3. qu'un échec produit bien une capture d'écran et **pas** d'INTERNALERROR
   (session pytest réellement exécutée, pilote factice) ;
4. qu'un succès ne produit pas de capture ;
5. que la capture ne peut jamais faire échouer un test.
"""
from __future__ import annotations

import ast
import os
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
from _pytest.reports import TestReport

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFTEST = PROJECT_ROOT / "istai" / "selenium_tests" / "conftest.py"

#: Propriétés booléennes de TestReport : jamais appelables.
REPORT_PROPERTIES = ("failed", "passed", "skipped")


# ----------------------------------------------------------------------
# 1. Compatibilité de l'API TestReport avec le pytest installé
# ----------------------------------------------------------------------
@pytest.mark.unit
def test_report_status_attributes_are_properties_not_methods():
    for name in REPORT_PROPERTIES:
        attribute = getattr(TestReport, name, None)
        assert attribute is not None, f"TestReport.{name} introuvable : API pytest incompatible"
        assert isinstance(attribute, property), (
            f"TestReport.{name} n'est plus une propriété : revoir le hook "
            f"(pytest {pytest.__version__})"
        )
        # Un appel de la propriété lève TypeError, exactement comme en production.
        report = TestReport(
            nodeid="t::x", location=("t.py", 0, "x"), keywords={}, outcome="passed",
            longrepr=None, when="call", sections=[], duration=0.0,
        )
        assert isinstance(report.failed, bool)
        with pytest.raises(TypeError):
            report.failed()  # type: ignore[operator]


@pytest.mark.unit
def test_installed_pytest_matches_requirements():
    import re

    required = (PROJECT_ROOT / "requirements.txt").read_text(encoding="utf-8")
    match = re.search(r"^pytest==([\d.]+)$", required, flags=re.MULTILINE)
    assert match, "requirements.txt doit épingler pytest"
    assert pytest.__version__ == match.group(1), (
        f"pytest installé {pytest.__version__} != requirements {match.group(1)}"
    )


# ----------------------------------------------------------------------
# 2. Analyse statique : aucune propriété TestReport appelée
# ----------------------------------------------------------------------
def _hooks(path: Path) -> list[ast.FunctionDef]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name.startswith("pytest_")
    ]


@pytest.mark.unit
def test_no_hook_calls_a_testreport_property():
    conftest_files = [
        path
        for path in PROJECT_ROOT.rglob("conftest.py")
        if ".venv" not in path.parts and "node_modules" not in path.parts
    ]
    assert CONFTEST in conftest_files, "le conftest Selenium doit être analysé"

    offenders: list[str] = []
    for path in conftest_files:
        for hook in _hooks(path):
            for node in ast.walk(hook):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr in REPORT_PROPERTIES
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "report"
                ):
                    offenders.append(f"{path.name}:{node.lineno} report.{node.func.attr}()")
    assert not offenders, "propriété TestReport appelée comme une méthode : " + ", ".join(offenders)


@pytest.mark.unit
def test_makereport_hook_uses_the_property_and_is_guarded():
    source = CONFTEST.read_text(encoding="utf-8")
    hook = next(h for h in _hooks(CONFTEST) if h.name == "pytest_runtest_makereport")
    snippet = ast.get_source_segment(source, hook)
    assert "report.failed" in snippet
    assert "report.failed()" not in snippet
    # Le corps du hook est protégé : une capture ratée ne peut pas produire
    # d'INTERNALERROR.
    assert any(isinstance(node, ast.Try) for node in ast.walk(hook)), (
        "pytest_runtest_makereport doit être protégé par try/except"
    )


# ----------------------------------------------------------------------
# 3. Comportement réel du hook : session pytest exécutée
# ----------------------------------------------------------------------
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"capture-de-test"


def _run_session(tmp_path: Path, test_body: str, junit: bool = False) -> subprocess.CompletedProcess:
    """Exécute une vraie session pytest avec le conftest Selenium et un faux pilote."""
    work = tmp_path / "session"
    work.mkdir()
    shutil.copy(CONFTEST, work / "conftest.py")
    (work / "test_capture.py").write_text(
        textwrap.dedent(
            f"""
            import pytest

            class FakeDriver:
                def __init__(self):
                    self.saved = []

                def save_screenshot(self, path):
                    with open(path, "wb") as handle:
                        handle.write({PNG_BYTES!r})
                    self.saved.append(path)
                    return True

                def quit(self):
                    pass

            @pytest.fixture
            def driver():
                return FakeDriver()

            @pytest.fixture
            def base_url():
                return "http://127.0.0.1:1"

            def test_scenario(driver, base_url):
            {textwrap.indent(textwrap.dedent(test_body).strip(), "    ")}
            """
        ),
        encoding="utf-8",
    )
    env = {
        **os.environ,
        "PYTHONPATH": str(PROJECT_ROOT),
        "ISTAI_SCREENSHOT_DIR": str(tmp_path / "shots"),
        "TARGET_BASE_URL": "",
    }
    command = [
        sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
        "--rootdir", str(work),
    ]
    if junit:
        command.append(f"--junitxml={tmp_path / 'report.xml'}")
    return subprocess.run(
        [*command, "test_capture.py"],
        cwd=str(work), env=env, capture_output=True, text=True, timeout=180,
    )


@pytest.mark.unit
def test_failed_test_is_recorded_as_a_normal_failure_without_internal_error(tmp_path):
    result = _run_session(
        tmp_path,
        """
        assert 1 == 2, "échec volontaire"
        """,
        junit=True,
    )
    output = result.stdout + result.stderr
    assert "INTERNALERROR" not in output, output
    assert "TypeError" not in output, output
    assert result.returncode == 1, output

    shots = list((tmp_path / "shots").glob("*.png"))
    assert len(shots) == 1, f"une capture attendue, trouvée : {shots}"
    assert shots[0].read_bytes().startswith(b"\x89PNG\r\n\x1a\n")

    xml = (tmp_path / "report.xml").read_text(encoding="utf-8")
    assert 'name="screenshot"' in xml
    assert shots[0].name in xml


@pytest.mark.unit
def test_passing_test_creates_no_screenshot(tmp_path):
    result = _run_session(
        tmp_path,
        """
        assert 1 == 1
        """,
    )
    assert "INTERNALERROR" not in (result.stdout + result.stderr)
    assert result.returncode == 0, result.stdout + result.stderr
    assert not list((tmp_path / "shots").glob("*.png"))


# ----------------------------------------------------------------------
# 4. Robustesse de la capture (jamais d'échec provoqué)
# ----------------------------------------------------------------------
@pytest.mark.unit
def test_capture_is_skipped_without_driver():
    from istai.selenium_tests import conftest

    class Item:
        nodeid = "test::sans_pilote"
        funcargs: dict = {}

    class Report:
        sections: list = []

    assert conftest.capture_screenshot(Item(), Report()) is None


@pytest.mark.unit
def test_capture_swallows_driver_errors(tmp_path, monkeypatch):
    from istai.selenium_tests import conftest

    monkeypatch.setattr(conftest, "SCREENSHOT_DIR", tmp_path / "shots")

    class BrokenDriver:
        def save_screenshot(self, path):
            raise RuntimeError("navigateur fermé")

    class Item:
        nodeid = "test::pilote_casse"
        funcargs = {"driver": BrokenDriver()}
        user_properties: list = []

    class Report:
        sections: list = []

    assert conftest.capture_screenshot(Item(), Report()) is None
    assert Report.sections == []


@pytest.mark.unit
def test_screenshot_name_is_filesystem_safe():
    from istai.selenium_tests.conftest import screenshot_path_for

    name = screenshot_path_for(
        "istai/selenium_tests/suites/responsive/test_responsive.py::test_x[mobile 375x667]"
    )
    assert name.suffix == ".png"
    assert "/" not in name.name and ":" not in name.name and "[" not in name.name
    assert len(name.name) <= 200


# ----------------------------------------------------------------------
# 5. La capture et l'échec remontent jusqu'à la plateforme (JUnit)
# ----------------------------------------------------------------------
JUNIT_WITH_SCREENSHOT = """<?xml version="1.0" encoding="utf-8"?>
<testsuites>
  <testsuite name="pytest" tests="2">
    <testcase classname="istai.selenium_tests.suites.functional.test_us01_registration"
              name="test_us01_register_valid" time="1.2">
      <properties>
        <property name="screenshot" value="/tmp/data/screenshots/echec.png" />
      </properties>
      <failure message="AssertionError: assert 'x' in ''">Traceback ...</failure>
    </testcase>
    <testcase classname="istai.selenium_tests.suites.functional.test_us01_registration"
              name="test_us01_invalid_email" time="0.8" />
  </testsuite>
</testsuites>
"""


@pytest.mark.unit
def test_junit_parser_exposes_the_screenshot_property(tmp_path):
    from istai.services.execution_service import _junit_cases

    xml = tmp_path / "junit.xml"
    xml.write_text(JUNIT_WITH_SCREENSHOT, encoding="utf-8")
    cases = _junit_cases(xml)

    assert cases[0]["status"] == "failed"  # échec normal, pas « error »
    assert cases[0]["screenshot"].endswith("echec.png")
    assert cases[1]["screenshot"] == ""


@pytest.mark.unit
def test_failure_without_screenshot_still_parsed(tmp_path):
    from istai.services.execution_service import _junit_cases

    xml = tmp_path / "junit.xml"
    xml.write_text(
        JUNIT_WITH_SCREENSHOT.replace('value="/tmp/data/screenshots/echec.png"', 'value=""'),
        encoding="utf-8",
    )
    assert _junit_cases(xml)[0]["screenshot"] == ""
