"""Historique des exécutions, résultats et anomalies détectées."""
from __future__ import annotations

import sqlite3
from typing import Any


def create_run(conn: sqlite3.Connection, suite: str, browser: str, triggered_by: str) -> int:
    cursor = conn.execute(
        "INSERT INTO test_runs (suite, browser, triggered_by) VALUES (?, ?, ?)",
        (suite, browser, triggered_by),
    )
    return int(cursor.lastrowid)


def finish_run(
    conn: sqlite3.Connection,
    run_id: int,
    *,
    status: str,
    total: int,
    passed: int,
    failed: int,
    skipped: int,
    errors: int,
    duration: float,
) -> None:
    conn.execute(
        """
        UPDATE test_runs
        SET status = ?, total = ?, passed = ?, failed = ?, skipped = ?,
            errors = ?, duration = ?, finished_at = datetime('now')
        WHERE id = ?
        """,
        (status, total, passed, failed, skipped, errors, duration, run_id),
    )


def add_result(conn: sqlite3.Connection, data: dict[str, Any]) -> None:
    conn.execute(
        """
        INSERT INTO test_results (
            run_id, test_case_id, suite, node_id, status, duration,
            message, browser, viewport
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            data["run_id"],
            data.get("test_case_id"),
            data["suite"],
            data["node_id"],
            data["status"],
            data.get("duration", 0.0),
            data.get("message", ""),
            data.get("browser", ""),
            data.get("viewport", ""),
        ),
    )


def add_anomaly(conn: sqlite3.Connection, data: dict[str, Any]) -> None:
    conn.execute(
        """
        INSERT INTO anomalies (run_id, test_case_id, severity, title, description)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            data.get("run_id"),
            data.get("test_case_id"),
            data.get("severity", "major"),
            data["title"],
            data.get("description", ""),
        ),
    )


def list_runs(conn: sqlite3.Connection, limit: int = 50) -> list[sqlite3.Row]:
    return list(
        conn.execute(
            "SELECT * FROM test_runs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    )


def get_run(conn: sqlite3.Connection, run_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM test_runs WHERE id = ?", (run_id,)).fetchone()


def list_results(conn: sqlite3.Connection, run_id: int) -> list[sqlite3.Row]:
    return list(
        conn.execute(
            "SELECT * FROM test_results WHERE run_id = ? ORDER BY id", (run_id,)
        ).fetchall()
    )


def list_anomalies(
    conn: sqlite3.Connection, *, only_open: bool = False, limit: int = 100
) -> list[sqlite3.Row]:
    sql = "SELECT * FROM anomalies"
    if only_open:
        sql += " WHERE resolved = 0"
    sql += " ORDER BY id DESC LIMIT ?"
    return list(conn.execute(sql, (limit,)).fetchall())


def resolve_anomaly(conn: sqlite3.Connection, anomaly_id: int) -> None:
    conn.execute("UPDATE anomalies SET resolved = 1 WHERE id = ?", (anomaly_id,))


def global_stats(conn: sqlite3.Connection) -> dict[str, int]:
    row = conn.execute(
        """
        SELECT COUNT(*) AS runs,
               COALESCE(SUM(passed), 0) AS passed,
               COALESCE(SUM(failed), 0) AS failed,
               COALESCE(SUM(skipped), 0) AS skipped
        FROM test_runs
        """
    ).fetchone()
    return {key: int(row[key]) for key in row.keys()}
