"""Tests unitaires des règles de validation de l'application cible."""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from target_app.validation import (
    normalize_email,
    validate_email,
    validate_password,
    validate_registration,
    validate_task,
)


@pytest.mark.unit
@pytest.mark.parametrize(
    "raw,expected",
    [
        ("  Test.User@Example.COM  ", "test.user@example.com"),
        ("", ""),
        (None, ""),
    ],
)
def test_normalize_email(raw, expected):
    assert normalize_email(raw) == expected


@pytest.mark.unit
@pytest.mark.parametrize(
    "email",
    ["utilisateur@example.com", "a.b+c@example.co.uk", "x@y.io"],
)
def test_validate_email_accepts_valid_addresses(email):
    assert validate_email(email) is None


@pytest.mark.unit
@pytest.mark.parametrize("email", ["", "sans-arobase", "a@b", "a b@example.com", "a@example."])
def test_validate_email_rejects_invalid_addresses(email):
    assert validate_email(email) is not None


@pytest.mark.unit
def test_password_boundaries():
    assert validate_password("Aa1") is not None, "moins de 8 caractères doit être refusé"
    assert validate_password("Aa1" + "b" * 5) is None, "exactement 8 caractères doit être accepté"
    assert validate_password("a" * 129) is not None, "plus de 128 caractères doit être refusé"


@pytest.mark.unit
def test_registration_requires_matching_confirmation():
    errors = validate_registration("user@example.com", "Secret123", "Secret124")
    assert "confirmation" in errors
    assert validate_registration("user@example.com", "Secret123", "Secret123") == {}


@pytest.mark.unit
def test_task_title_is_required_and_trimmed():
    assert "title" in validate_task("   ", "", "", "medium")
    assert validate_task("Titre valide", "", "", "medium") == {}


@pytest.mark.unit
def test_task_title_boundary_at_100_characters():
    assert validate_task("a" * 100, "", "", "medium") == {}
    assert "title" in validate_task("a" * 101, "", "", "medium")


@pytest.mark.unit
def test_task_description_boundary_at_500_characters():
    assert validate_task("Titre", "d" * 500, "", "medium") == {}
    assert "description" in validate_task("Titre", "d" * 501, "", "medium")


@pytest.mark.unit
def test_task_priority_must_be_known():
    assert "priority" in validate_task("Titre", "", "", "urgente")
    assert validate_task("Titre", "", "", "low") == {}


@pytest.mark.unit
def test_task_due_date_rejects_past_and_bad_format():
    past = (date.today() - timedelta(days=1)).isoformat()
    future = (date.today() + timedelta(days=1)).isoformat()
    assert "due_date" in validate_task("Titre", "", past, "medium")
    assert "due_date" in validate_task("Titre", "", "15/01/2027", "medium")
    assert validate_task("Titre", "", future, "medium") == {}
