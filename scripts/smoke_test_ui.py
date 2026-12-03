"""Vérification automatique du rendu des pages Streamlit, sans navigateur.

Démarre la plateforme sur un port libre, demande le rendu de chaque page via
l'API locale de Streamlit (``server.enableAgentApi``) et échoue si une page
renvoie une exception ou un statut d'erreur.

Usage : python scripts/smoke_test_ui.py
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PORT = 8765
BASE = f"http://127.0.0.1:{PORT}"


def _post(payload: dict, timeout: float = 120.0) -> dict:
    request = urllib.request.Request(
        f"{BASE}/_stcore/agent/interact",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _wait_server(timeout: float = 90.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{BASE}/healthz", timeout=2) as response:
                if response.status == 200:
                    return True
        except (urllib.error.URLError, ConnectionError, TimeoutError, OSError):
            time.sleep(0.5)
    return False


def _contains_exception(tree: dict) -> list[str]:
    problems: list[str] = []

    def walk(node: dict) -> None:
        if node.get("type") in {"exception", "alert"}:
            props = node.get("props", {})
            if node.get("type") == "exception" or props.get("format") == "error":
                problems.append(str(props.get("message", "erreur inconnue")))
        for child in node.get("children", []) or []:
            if isinstance(child, dict):
                walk(child)

    walk(tree)
    return problems


def main() -> int:
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            "app.py",
            "--server.headless",
            "true",
            "--server.port",
            str(PORT),
            "--server.address",
            "127.0.0.1",
        ],
        cwd=str(ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    failures = 0
    try:
        if not _wait_server():
            print("ÉCHEC : la plateforme n'a pas démarré.")
            return 1

        snapshot = _post({})
        pages = [(page["url_path"], page["title"]) for page in snapshot.get("pages", [])]
        print(f"{len(pages)} page(s) déclarée(s).")

        for url_path, title in pages:
            result = _post({"page": url_path} if url_path else {})
            status = result.get("status")
            problems = _contains_exception(result.get("tree", {}))
            ok = status == "ready" and not problems
            failures += 0 if ok else 1
            detail = "" if ok else f" — {problems or status}"
            print(f"[{'OK ' if ok else 'KO '}] {title}{detail}")
        return 1 if failures else 0
    finally:
        process.terminate()
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            process.kill()


if __name__ == "__main__":
    raise SystemExit(main())
