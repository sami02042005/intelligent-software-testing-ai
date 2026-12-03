"""Persistance des cas de test, de leurs suites et des générations IA."""
from __future__ import annotations

import json
import re
import sqlite3
from typing import Any, Iterable


def _loads(value: str, fallback: Any) -> Any:
    try:
        return json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return fallback


def row_to_dict(row: sqlite3.Row, suites: Iterable[str] | None = None) -> dict[str, Any]:
    data = dict(row)
    data["test_data"] = _loads(data.get("test_data", "{}"), {})
    data["steps"] = _loads(data.get("steps", "[]"), [])
    if suites is not None:
        data["suites"] = list(suites)
    return data


def get_suites(conn: sqlite3.Connection, test_case_id: str) -> list[str]:
    rows = conn.execute(
        "SELECT suite FROM test_case_suites WHERE test_case_id = ? ORDER BY suite",
        (test_case_id,),
    ).fetchall()
    return [str(row["suite"]) for row in rows]


def get_test_case(conn: sqlite3.Connection, test_case_id: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM test_cases WHERE id = ?", (test_case_id,)).fetchone()
    if row is None:
        return None
    return row_to_dict(row, get_suites(conn, test_case_id))


def list_test_cases(
    conn: sqlite3.Connection,
    *,
    story_id: str | None = None,
    status: str | None = None,
    suite: str | None = None,
    search: str | None = None,
    include_obsolete: bool = False,
) -> list[dict[str, Any]]:
    sql = "SELECT DISTINCT tc.* FROM test_cases tc"
    params: list[Any] = []
    if suite:
        sql += " JOIN test_case_suites tcs ON tcs.test_case_id = tc.id AND tcs.suite = ?"
        params.append(suite)
    sql += " WHERE 1=1"
    if not include_obsolete:
        sql += " AND tc.status != 'obsolete'"
    if story_id:
        sql += " AND tc.user_story_id = ?"
        params.append(story_id)
    if status:
        sql += " AND tc.status = ?"
        params.append(status)
    if search:
        sql += " AND (tc.id LIKE ? OR tc.objective LIKE ?)"
        params.extend([f"%{search}%", f"%{search}%"])
    sql += " ORDER BY tc.id"
    rows = conn.execute(sql, params).fetchall()
    return [row_to_dict(row, get_suites(conn, row["id"])) for row in rows]


def next_test_number(conn: sqlite3.Connection, story_id: str) -> int:
    prefix = f"TC-{story_id.replace('-', '')}-"
    rows = conn.execute(
        "SELECT id FROM test_cases WHERE user_story_id = ?", (story_id,)
    ).fetchall()
    highest = 0
    for row in rows:
        match = re.match(re.escape(prefix) + r"(\d+)$", row["id"])
        if match:
            highest = max(highest, int(match.group(1)))
    return highest + 1


def create_test_case(conn: sqlite3.Connection, data: dict[str, Any]) -> None:
    conn.execute(
        """
        INSERT INTO test_cases (
            id, user_story_id, objective, preconditions, test_data, steps,
            expected_result, test_type, technique, acceptance_criterion,
            automation_id, status, source, generation_id, requirements_hash
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            data["id"],
            data["user_story_id"],
            data["objective"],
            data.get("preconditions", ""),
            json.dumps(data.get("test_data", {}), ensure_ascii=False),
            json.dumps(data.get("steps", []), ensure_ascii=False),
            data["expected_result"],
            data.get("test_type", "positive"),
            data.get("technique", ""),
            data.get("acceptance_criterion", ""),
            data.get("automation_id"),
            data.get("status", "generated"),
            data.get("source", "manual"),
            data.get("generation_id"),
            data.get("requirements_hash", ""),
        ),
    )
    set_suites(conn, data["id"], data.get("suites", ["functional"]))


def set_suites(conn: sqlite3.Connection, test_case_id: str, suites: Iterable[str]) -> None:
    conn.execute("DELETE FROM test_case_suites WHERE test_case_id = ?", (test_case_id,))
    for suite in dict.fromkeys(suites):
        conn.execute(
            "INSERT INTO test_case_suites (test_case_id, suite) VALUES (?, ?)",
            (test_case_id, suite),
        )


def update_test_case(conn: sqlite3.Connection, test_case_id: str, data: dict[str, Any]) -> None:
    conn.execute(
        """
        UPDATE test_cases
        SET objective = ?, preconditions = ?, test_data = ?, steps = ?,
            expected_result = ?, test_type = ?, technique = ?,
            acceptance_criterion = ?, automation_id = ?,
            updated_at = datetime('now')
        WHERE id = ?
        """,
        (
            data["objective"],
            data.get("preconditions", ""),
            json.dumps(data.get("test_data", {}), ensure_ascii=False),
            json.dumps(data.get("steps", []), ensure_ascii=False),
            data["expected_result"],
            data.get("test_type", "positive"),
            data.get("technique", ""),
            data.get("acceptance_criterion", ""),
            data.get("automation_id") or None,
            test_case_id,
        ),
    )
    if "suites" in data:
        set_suites(conn, test_case_id, data["suites"])


def set_status(
    conn: sqlite3.Connection, test_case_id: str, status: str, comment: str = ""
) -> None:
    """Met à jour le statut ; la date de validation n'existe que pour un cas validé."""
    validated_at_sql = "datetime('now')" if status == "validated" else "NULL"
    conn.execute(
        f"""
        UPDATE test_cases
        SET status = ?, validation_comment = ?, validated_at = {validated_at_sql},
            updated_at = datetime('now')
        WHERE id = ?
        """,
        (status, comment, test_case_id),
    )


def mark_obsolete_for_story(conn: sqlite3.Connection, story_id: str) -> int:
    cursor = conn.execute(
        """
        UPDATE test_cases SET status = 'obsolete', updated_at = datetime('now')
        WHERE user_story_id = ? AND status != 'obsolete'
        """,
        (story_id,),
    )
    return cursor.rowcount


def count_by_status(conn: sqlite3.Connection) -> dict[str, int]:
    rows = conn.execute(
        "SELECT status, COUNT(*) AS n FROM test_cases GROUP BY status"
    ).fetchall()
    return {str(row["status"]): int(row["n"]) for row in rows}


def create_generation(
    conn: sqlite3.Connection,
    generation_id: str,
    story_ids: list[str],
    model: str,
    status: str,
    test_count: int,
    error: str | None = None,
) -> None:
    conn.execute(
        """
        INSERT INTO generations (id, user_story_ids, model, status, test_count, error)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (generation_id, ",".join(story_ids), model, status, test_count, error),
    )


def update_generation(
    conn: sqlite3.Connection,
    generation_id: str,
    *,
    status: str,
    test_count: int,
    error: str | None = None,
) -> None:
    """Finalise une génération déjà créée (statut, nombre de cas, erreur)."""
    conn.execute(
        """
        UPDATE generations SET status = ?, test_count = ?, error = ?
        WHERE id = ?
        """,
        (status, test_count, error, generation_id),
    )


def list_generations(conn: sqlite3.Connection, limit: int = 20) -> list[sqlite3.Row]:
    return list(
        conn.execute(
            "SELECT * FROM generations ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
    )
