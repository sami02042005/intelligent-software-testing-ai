"""Règles de validation de l'application cible.

Les règles sont appliquées côté serveur, indépendamment du navigateur.
"""
from __future__ import annotations

import re
from datetime import date, datetime

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 128
TITLE_MAX_LENGTH = 100
DESCRIPTION_MAX_LENGTH = 500
PRIORITIES = ("low", "medium", "high")


def normalize_email(raw: str) -> str:
    return (raw or "").strip().lower()


def validate_email(raw: str) -> str | None:
    email = normalize_email(raw)
    if not email:
        return "L'adresse e-mail est obligatoire."
    if len(email) > 254 or not EMAIL_RE.match(email):
        return "Le format de l'adresse e-mail est invalide."
    return None


def validate_password(raw: str) -> str | None:
    if not raw:
        return "Le mot de passe est obligatoire."
    if len(raw) < PASSWORD_MIN_LENGTH:
        return f"Le mot de passe doit contenir au moins {PASSWORD_MIN_LENGTH} caractères."
    if len(raw) > PASSWORD_MAX_LENGTH:
        return f"Le mot de passe ne doit pas dépasser {PASSWORD_MAX_LENGTH} caractères."
    return None


def validate_registration(email: str, password: str, confirmation: str) -> dict[str, str]:
    errors: dict[str, str] = {}
    email_error = validate_email(email)
    if email_error:
        errors["email"] = email_error
    password_error = validate_password(password)
    if password_error:
        errors["password"] = password_error
    if password != confirmation:
        errors["confirmation"] = "La confirmation du mot de passe ne correspond pas."
    return errors


def validate_task(title: str, description: str, due_date: str, priority: str) -> dict[str, str]:
    errors: dict[str, str] = {}
    clean_title = (title or "").strip()
    if not clean_title:
        errors["title"] = "Le titre de la tâche est obligatoire."
    elif len(clean_title) > TITLE_MAX_LENGTH:
        errors["title"] = f"Le titre ne doit pas dépasser {TITLE_MAX_LENGTH} caractères."

    if len(description or "") > DESCRIPTION_MAX_LENGTH:
        errors["description"] = (
            f"La description ne doit pas dépasser {DESCRIPTION_MAX_LENGTH} caractères."
        )

    if priority not in PRIORITIES:
        errors["priority"] = "La priorité sélectionnée est invalide."

    if due_date:
        try:
            parsed = datetime.strptime(due_date, "%Y-%m-%d").date()
        except ValueError:
            errors["due_date"] = "La date d'échéance doit être au format AAAA-MM-JJ."
        else:
            if parsed < date.today():
                errors["due_date"] = "La date d'échéance ne peut pas être dans le passé."
    return errors
