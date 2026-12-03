"""Exécution réelle des suites avec pytest + Selenium.

Le LLM n'est jamais appelé ici. Périmètre d'exécution :

- **sans sélection explicite** (``test_case_ids=None``) : tous les nœuds de la
  suite définis par le catalogue, soit exactement le contenu du dossier pytest
  correspondant. ``run_suite(conn, "functional")`` exécute donc bien 30 tests,
  comme ``pytest istai/selenium_tests/suites/functional`` ;
- **avec sélection explicite** : les nœuds des cas demandés ; les cas sans
  scénario automatisé sont enregistrés en « ignoré » avec un motif explicite.

Chaque test du rapport JUnit produit une ligne de résultat, y compris ceux qui
ne correspondent à aucun cas de test (``test_case_id`` NULL) : un échec réel
reste un échec, avec son message et sa capture d'écran. Un nœud demandé mais
absent du rapport (plantage pytest) est enregistré comme erreur.
"""
from __future__ import annotations

import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable

from config.settings import BASE_DIR, SUITES
from istai.database import runs as run_repo
from istai.database import test_cases as test_repo
from istai.logging_config import get_logger
from istai.selenium_tests.catalog import CATALOG, node_for

logger = get_logger("services.execution")

RUNS_DIR = BASE_DIR / "data" / "runs"
RUNS_DIR.mkdir(parents=True, exist_ok=True)


def detect_browsers() -> dict[str, str | None]:
    """Détecte les navigateurs sur le PATH (information pour l'interface)."""
    candidates = {
        "chrome": ["google-chrome", "google-chrome-stable", "chrome", "chromium", "chromium-browser"],
        "firefox": ["firefox", "firefox-esr"],
    }
    detected: dict[str, str | None] = {}
    for browser, names in candidates.items():
        detected[browser] = next((name for name in names if shutil.which(name)), None)
    return detected


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_health(url: str, timeout: float = 30.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{url}/health", timeout=2) as response:
                if response.status == 200:
                    return True
        except (urllib.error.URLError, ConnectionError, TimeoutError, OSError):
            time.sleep(0.25)
    return False


@contextmanager
def target_application():
    """Démarre une instance isolée de la To-Do List pour une exécution."""
    port = _free_port()
    url = f"http://127.0.0.1:{port}"
    work_dir = Path(tempfile.mkdtemp(prefix="istai-target-"))
    env = os.environ.copy()
    env.update(
        {
            "TODO_DB_PATH": str(work_dir / "todo.db"),
            "TODO_SECRET_KEY": "execution-secret-key",
            "TARGET_APP_HOST": "127.0.0.1",
            "TARGET_APP_PORT": str(port),
        }
    )
    log_path = work_dir / "target.log"
    with open(log_path, "w", encoding="utf-8") as log_file:
        process = subprocess.Popen(
            [sys.executable, "-m", "target_app.app"],
            cwd=str(BASE_DIR),
            env=env,
            stdout=log_file,
            stderr=subprocess.STDOUT,
        )
        try:
            if not _wait_health(url):
                log_file.flush()
                raise RuntimeError(
                    "L'application cible n'a pas démarré :\n"
                    + log_path.read_text(encoding="utf-8", errors="replace")
                )
            yield url
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()


def _junit_cases(xml_path: Path) -> list[dict[str, Any]]:
    if not xml_path.exists():
        return []
    root = ET.parse(xml_path).getroot()
    cases = []
    for case in root.iter("testcase"):
        classname = case.get("classname", "")
        name = case.get("name", "")
        status = "passed"
        message = ""
        screenshot = ""
        for prop in case.iter("property"):
            if prop.get("name") == "screenshot":
                screenshot = (prop.get("value") or "").strip()
        for child in case:
            if child.tag == "failure":
                status = "failed"
                message = child.get("message", "") or (child.text or "")
                break
            if child.tag == "error":
                status = "error"
                message = child.get("message", "") or (child.text or "")
                break
            if child.tag == "skipped":
                status = "skipped"
                message = child.get("message", "") or (child.text or "")
                break
        cases.append(
            {
                "classname": classname,
                "name": name,
                "status": status,
                "duration": float(case.get("time", 0) or 0),
                "message": message.strip()[:4000],
                "screenshot": screenshot,
            }
        )
    return cases


def _resolve_case(
    classname: str,
    name: str,
    node_to_case: dict[str, str],
    function_to_case: dict[str, str],
) -> tuple[str | None, str]:
    path = classname.replace(".", "/") + ".py"
    full = f"{path}::{name}"
    base = re.sub(r"\[[^\]]*\]$", "", full)
    if base in node_to_case:
        return node_to_case[base], full
    function = name.split("[")[0]
    if function in function_to_case:
        return function_to_case[function], full
    return None, full


def suite_nodes(suite: str) -> list[str]:
    """Nœuds pytest d'une suite, dans l'ordre du catalogue.

    Le catalogue est la définition de la suite : il contient exactement les
    scénarios automatisés du dossier pytest correspondant. Une exécution de
    suite porte donc sur **tous** ces nœuds, et pas seulement sur ceux reliés à
    un cas de test déjà validé en base.
    """
    nodes: list[str] = []
    for mapping in CATALOG.values():
        node = mapping.get(suite)
        if node and node not in nodes:
            nodes.append(node)
    return nodes


def _record_cases_without_node(conn, run_id: int, suite: str, browser: str, case_ids: list[str]) -> int:
    """Enregistre les cas sélectionnés sans scénario automatisé (jamais perdus)."""
    for case_id in sorted(set(case_ids)):
        run_repo.add_result(
            conn,
            {
                "run_id": run_id,
                "test_case_id": case_id,
                "suite": suite,
                "node_id": f"(aucun scénario automatisé)::{case_id}",
                "status": "skipped",
                "duration": 0.0,
                "message": (
                    "Cas validé sans scénario automatisé : automation_id absent ou "
                    "inconnu du catalogue pour cette suite."
                ),
                "browser": browser,
                "viewport": "",
            },
        )
    return len(set(case_ids))


def run_suite(
    conn,
    suite: str,
    *,
    browser: str = "chrome",
    test_case_ids: Iterable[str] | None = None,
    triggered_by: str = "ui",
) -> int:
    """Exécute une suite et retourne l'identifiant de l'exécution."""
    if suite not in SUITES:
        raise ValueError(f"Suite inconnue : {suite}")

    cases = list(test_repo.list_test_cases(conn, suite=suite, status="validated"))

    # Cas sélectionnés explicitement (interface « Run Tests ») ou non.
    if test_case_ids is not None:
        allowed = set(test_case_ids)
        cases = [case for case in cases if case["id"] in allowed]

    node_to_case: dict[str, str] = {}
    cases_without_node: list[str] = []
    for case in cases:
        node = node_for(case.get("automation_id"), suite)
        if node:
            # Un cas par nœud : les doublons éventuels sont signalés, pas perdus.
            node_to_case.setdefault(node, case["id"])
        else:
            cases_without_node.append(case["id"])

    if test_case_ids is not None:
        # Sélection explicite : on exécute les scénarios des cas demandés.
        nodes = list(node_to_case)
    else:
        # Exécution de la suite entière : même périmètre que
        # ``pytest istai/selenium_tests/suites/<suite>``.
        nodes = suite_nodes(suite)

    if cases_without_node and test_case_ids is not None:
        logger.warning(
            "Suite %s : %d cas validés sans scénario automatisé (automation_id absent "
            "du catalogue) : %s",
            suite,
            len(cases_without_node),
            ", ".join(sorted(cases_without_node)),
        )

    function_to_case = {node.split("::")[1]: case_id for node, case_id in node_to_case.items()}

    run_id = run_repo.create_run(conn, suite, browser, triggered_by)
    conn.commit()
    started = time.perf_counter()

    if not nodes:
        skipped_rows = 0
        if test_case_ids is not None:
            skipped_rows = _record_cases_without_node(
                conn, run_id, suite, browser, cases_without_node
            )
        run_repo.finish_run(
            conn,
            run_id,
            status="skipped" if skipped_rows else "empty",
            total=skipped_rows,
            passed=0,
            failed=0,
            skipped=skipped_rows,
            errors=0,
            duration=0.0,
        )
        conn.commit()
        logger.info(
            "Exécution %s : suite=%s, aucun nœud à exécuter (%d cas sans scénario)",
            run_id,
            suite,
            skipped_rows,
        )
        return run_id

    xml_path = RUNS_DIR / f"run_{run_id}.xml"
    log_path = RUNS_DIR / f"run_{run_id}.log"
    try:
        with target_application() as base_url:
            env = os.environ.copy()
            env.update(
                {
                    "TARGET_BASE_URL": base_url,
                    "SELENIUM_BROWSER": browser,
                    "PYTHONUNBUFFERED": "1",
                }
            )
            command = [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "--tb=short",
                f"--junitxml={xml_path}",
                *nodes,
            ]
            with open(log_path, "w", encoding="utf-8") as log_file:
                completed = subprocess.run(
                    command,
                    cwd=str(BASE_DIR),
                    env=env,
                    stdout=log_file,
                    stderr=subprocess.STDOUT,
                    timeout=1800,
                )
            return_code = completed.returncode
    except subprocess.TimeoutExpired:
        return_code = -1
        with open(log_path, "a", encoding="utf-8") as log_file:
            log_file.write("\n[ERREUR] Délai d'exécution dépassé (1800 s).\n")
    except Exception as exc:
        return_code = -2
        with open(log_path, "a", encoding="utf-8") as log_file:
            log_file.write(f"\n[ERREUR] {type(exc).__name__}: {exc}\n")

    results = _junit_cases(xml_path)
    counts = {"passed": 0, "failed": 0, "skipped": 0, "error": 0}
    executed: set[str] = set()
    for result in results:
        case_id, full_node = _resolve_case(
            result["classname"], result["name"], node_to_case, function_to_case
        )
        status = result["status"]
        counts[status] = counts.get(status, 0) + 1
        executed.add(full_node)
        executed.add(re.sub(r"\[[^\]]*\]$", "", full_node))
        param = ""
        match = re.search(r"\[([^\]]+)\]$", result["name"])
        if match:
            param = match.group(1)
        result_browser = param if suite == "cross_browser" and param else browser
        viewport = param if suite == "responsive" else ""
        message = result["message"]
        if result.get("screenshot"):
            # Capture produite par le hook conftest : on garde la trace du chemin
            # dans le compte rendu pour que l'échec reste diagnosticable.
            message = f"{message}\n[capture d'écran] {result['screenshot']}".strip()
        run_repo.add_result(
            conn,
            {
                "run_id": run_id,
                "test_case_id": case_id,
                "suite": suite,
                "node_id": full_node,
                "status": status,
                "duration": result["duration"],
                "message": message,
                "browser": result_browser,
                "viewport": viewport,
            },
        )
        if status in {"failed", "error"}:
            run_repo.add_anomaly(
                conn,
                {
                    "run_id": run_id,
                    "test_case_id": case_id,
                    "severity": "critical" if status == "error" else "major",
                    "title": f"Échec du cas {case_id or result['name']}",
                    "description": result["message"][:2000],
                },
            )

    # Cas sélectionnés sans scénario automatisé : visibles, comptés, jamais perdus.
    if test_case_ids is not None and cases_without_node:
        counts["skipped"] += _record_cases_without_node(
            conn, run_id, suite, browser, cases_without_node
        )

    # Nœuds demandés mais absents du rapport JUnit (interruption, plantage) :
    # ils doivent apparaître comme erreurs, jamais disparaître du total.
    missing_nodes = [
        node for node in nodes if node not in executed and re.sub(r"\[[^\]]*\]$", "", node) not in executed
    ]
    for node in missing_nodes:
        case_id = node_to_case.get(node)
        run_repo.add_result(
            conn,
            {
                "run_id": run_id,
                "test_case_id": case_id,
                "suite": suite,
                "node_id": node,
                "status": "error",
                "duration": 0.0,
                "message": "Nœud absent du rapport JUnit : exécution interrompue ou plantage pytest.",
                "browser": browser,
                "viewport": "",
            },
        )
        run_repo.add_anomaly(
            conn,
            {
                "run_id": run_id,
                "test_case_id": case_id,
                "severity": "critical",
                "title": f"Test non exécuté : {node.split('::')[-1]}",
                "description": "Aucun résultat produit par pytest pour ce nœud.",
            },
        )
        counts["error"] += 1

    duration = time.perf_counter() - started
    total = sum(counts.values())
    failed = counts.get("failed", 0)
    errors = counts.get("error", 0)
    skipped = counts.get("skipped", 0)
    if return_code in (-1, -2) or (return_code not in (0, 1, 5) and total == 0):
        final_status = "error"
    elif total == 0:
        final_status = "empty"
    elif failed or errors:
        final_status = "failed"
    elif skipped == total:
        final_status = "skipped"
    else:
        final_status = "passed"
    logger.info(
        "Exécution %s | suite=%s | navigateur=%s | nœuds demandés=%d | résultats=%d | "
        "réussis=%d | échecs=%d | erreurs=%d | ignorés=%d | statut=%s",
        run_id,
        suite,
        browser,
        len(nodes),
        total,
        counts.get("passed", 0),
        failed,
        errors,
        skipped,
        final_status,
    )
    run_repo.finish_run(
        conn,
        run_id,
        status=final_status,
        total=total,
        passed=counts.get("passed", 0),
        failed=failed,
        skipped=skipped,
        errors=errors,
        duration=duration,
    )
    conn.commit()
    return run_id


def run_summary(conn, run_id: int) -> dict[str, Any]:
    run = run_repo.get_run(conn, run_id)
    if run is None:
        return {}
    return {
        "run": dict(run),
        "results": [dict(row) for row in run_repo.list_results(conn, run_id)],
    }
