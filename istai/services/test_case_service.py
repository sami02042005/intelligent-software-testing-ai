"""Validation humaine, édition et export des cas de test."""
from __future__ import annotations

import csv
import io
import json
import sqlite3
from typing import Any, Iterable

from istai.database import test_cases as repo
from istai.selenium_tests.catalog import CATALOG


class TestCaseValidationError(ValueError):
    pass


EXPORT_FIELDS = [
    "id",
    "user_story_id",
    "objective",
    "preconditions",
    "test_data",
    "steps",
    "expected_result",
    "test_type",
    "technique",
    "acceptance_criterion",
    "automation_id",
    "status",
    "source",
    "suites",
    "created_at",
    "updated_at",
]


def list_cases(conn: sqlite3.Connection, **filters) -> list[dict[str, Any]]:
    return repo.list_test_cases(conn, **filters)


def get_case(conn: sqlite3.Connection, test_case_id: str) -> dict[str, Any] | None:
    return repo.get_test_case(conn, test_case_id)


def validate_payload(data: dict[str, Any]) -> None:
    if not str(data.get("objective", "")).strip():
        raise TestCaseValidationError("L'objectif du test est obligatoire.")
    if not str(data.get("expected_result", "")).strip():
        raise TestCaseValidationError("Le résultat attendu est obligatoire.")
    if data.get("test_type") not in {"positive", "negative"}:
        raise TestCaseValidationError("Le type de test doit être positive ou negative.")
    if not isinstance(data.get("steps"), list) or not data["steps"]:
        raise TestCaseValidationError("Ajoutez au moins une étape d'exécution.")
    if not isinstance(data.get("test_data"), dict):
        raise TestCaseValidationError("Les données de test doivent être un objet JSON.")
    automation_id = data.get("automation_id") or None
    if automation_id and automation_id not in CATALOG:
        raise TestCaseValidationError(f"automation_id inconnu : {automation_id}")


def update_case(conn: sqlite3.Connection, test_case_id: str, data: dict[str, Any]) -> None:
    if repo.get_test_case(conn, test_case_id) is None:
        raise TestCaseValidationError("Cas de test introuvable.")
    validate_payload(data)
    repo.update_test_case(conn, test_case_id, data)


def set_status(
    conn: sqlite3.Connection, test_case_id: str, status: str, comment: str = ""
) -> None:
    if status not in {"generated", "validated", "rejected", "obsolete"}:
        raise TestCaseValidationError("Statut invalide.")
    if repo.get_test_case(conn, test_case_id) is None:
        raise TestCaseValidationError("Cas de test introuvable.")
    repo.set_status(conn, test_case_id, status, comment)


def export_rows(conn: sqlite3.Connection, **filters) -> list[dict[str, Any]]:
    rows = []
    for case in repo.list_test_cases(conn, **filters):
        rows.append({field: case.get(field) for field in EXPORT_FIELDS})
    return rows


def export_json(conn: sqlite3.Connection, **filters) -> str:
    return json.dumps(export_rows(conn, **filters), ensure_ascii=False, indent=2)


def export_csv(conn: sqlite3.Connection, **filters) -> str:
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=EXPORT_FIELDS, extrasaction="ignore")
    writer.writeheader()
    for row in export_rows(conn, **filters):
        serialized = dict(row)
        serialized["test_data"] = json.dumps(row["test_data"], ensure_ascii=False)
        serialized["steps"] = json.dumps(row["steps"], ensure_ascii=False)
        serialized["suites"] = ",".join(row["suites"] or [])
        writer.writerow(serialized)
    return output.getvalue()
