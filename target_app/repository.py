"""Opérations métier persistées pour les utilisateurs et les tâches."""
from __future__ import annotations

import sqlite3
from typing import Any

from werkzeug.security import check_password_hash, generate_password_hash


def create_user(conn: sqlite3.Connection, email: str, password: str) -> int:
    cursor = conn.execute(
        "INSERT INTO users (email, password_hash) VALUES (?, ?)",
        (email, generate_password_hash(password)),
    )
    return int(cursor.lastrowid)


def get_user_by_email(conn: sqlite3.Connection, email: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()


def get_user_by_id(conn: sqlite3.Connection, user_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def verify_password(user: sqlite3.Row, password: str) -> bool:
    return check_password_hash(user["password_hash"], password)


def create_task(
    conn: sqlite3.Connection,
    user_id: int,
    title: str,
    description: str,
    due_date: str | None,
    priority: str,
) -> int:
    cursor = conn.execute(
        """
        INSERT INTO tasks (user_id, title, description, due_date, priority)
        VALUES (?, ?, ?, ?, ?)
        """,
        (user_id, title.strip(), description.strip(), due_date or None, priority),
    )
    return int(cursor.lastrowid)


def get_task(conn: sqlite3.Connection, task_id: int, user_id: int) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM tasks WHERE id = ? AND user_id = ?", (task_id, user_id)
    ).fetchone()


def list_tasks(
    conn: sqlite3.Connection,
    user_id: int,
    search: str = "",
    status: str = "all",
) -> list[sqlite3.Row]:
    sql = "SELECT * FROM tasks WHERE user_id = ?"
    params: list[Any] = [user_id]
    if search:
        sql += " AND (title LIKE ? OR description LIKE ?)"
        pattern = f"%{search}%"
        params.extend([pattern, pattern])
    if status == "active":
        sql += " AND completed = 0"
    elif status == "completed":
        sql += " AND completed = 1"
    sql += " ORDER BY completed ASC, created_at DESC, id DESC"
    return list(conn.execute(sql, params).fetchall())


def update_task(
    conn: sqlite3.Connection,
    task_id: int,
    user_id: int,
    title: str,
    description: str,
    due_date: str | None,
    priority: str,
) -> bool:
    cursor = conn.execute(
        """
        UPDATE tasks
        SET title = ?, description = ?, due_date = ?, priority = ?,
            updated_at = datetime('now')
        WHERE id = ? AND user_id = ?
        """,
        (title.strip(), description.strip(), due_date or None, priority, task_id, user_id),
    )
    return cursor.rowcount > 0


def delete_task(conn: sqlite3.Connection, task_id: int, user_id: int) -> bool:
    cursor = conn.execute(
        "DELETE FROM tasks WHERE id = ? AND user_id = ?", (task_id, user_id)
    )
    return cursor.rowcount > 0


def toggle_task(conn: sqlite3.Connection, task_id: int, user_id: int) -> bool:
    cursor = conn.execute(
        """
        UPDATE tasks
        SET completed = CASE completed WHEN 1 THEN 0 ELSE 1 END,
            updated_at = datetime('now')
        WHERE id = ? AND user_id = ?
        """,
        (task_id, user_id),
    )
    return cursor.rowcount > 0


def count_tasks(conn: sqlite3.Connection, user_id: int) -> dict[str, int]:
    row = conn.execute(
        """
        SELECT COUNT(*) AS total,
               COALESCE(SUM(CASE WHEN completed = 1 THEN 1 ELSE 0 END), 0) AS done
        FROM tasks WHERE user_id = ?
        """,
        (user_id,),
    ).fetchone()
    total = int(row["total"])
    done = int(row["done"])
    return {"total": total, "done": done, "active": total - done}
