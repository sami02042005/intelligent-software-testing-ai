"""Tests d'intégration HTTP de l'application cible via le client Flask."""
from __future__ import annotations

import pytest

from target_app.app import create_app

CREDENTIALS = {"email": "utilisateur@example.com", "password": "Secret123"}


@pytest.fixture()
def client(tmp_path):
    app = create_app(tmp_path / "todo.db", testing=True)
    app.config.update(TESTING=True)
    with app.test_client() as test_client:
        yield test_client


def register(client, email: str = CREDENTIALS["email"], password: str = CREDENTIALS["password"]):
    return client.post(
        "/register",
        data={"email": email, "password": password, "confirmation": password},
        follow_redirects=True,
    )


def login(client, email: str = CREDENTIALS["email"], password: str = CREDENTIALS["password"]):
    return client.post(
        "/login", data={"email": email, "password": password}, follow_redirects=True
    )


@pytest.mark.unit
def test_health_endpoint(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json()["status"] == "ok"


@pytest.mark.unit
def test_registration_creates_session_and_redirects_to_tasks(client):
    response = register(client)
    assert response.status_code == 200
    assert "Mes tâches" in response.get_data(as_text=True)


@pytest.mark.unit
def test_registration_rejects_invalid_email(client):
    response = register(client, email="adresse-invalide")
    assert "invalide" in response.get_data(as_text=True)


@pytest.mark.unit
def test_registration_rejects_duplicate_email(client):
    register(client)
    client.post("/logout")
    response = register(client)
    assert "déjà utilisée" in response.get_data(as_text=True)


@pytest.mark.unit
def test_login_rejects_wrong_password(client):
    register(client)
    client.post("/logout")
    response = login(client, password="MauvaisMotDePasse")
    assert "incorrect" in response.get_data(as_text=True)


@pytest.mark.unit
def test_protected_page_redirects_anonymous_user(client):
    response = client.get("/tasks")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


@pytest.mark.unit
def test_add_search_toggle_and_delete_task(client):
    register(client)
    client.post(
        "/tasks/add",
        data={"title": "Acheter du lait", "description": "2 litres", "priority": "high"},
        follow_redirects=True,
    )
    html = client.get("/tasks").get_data(as_text=True)
    assert "Acheter du lait" in html

    assert "Acheter du lait" in client.get("/tasks?q=lait").get_data(as_text=True)
    assert "Aucune tâche" in client.get("/tasks?q=zzzz-aucun").get_data(as_text=True)

    client.post("/tasks/1/toggle", follow_redirects=True)
    assert "Acheter du lait" in client.get("/tasks?status=completed").get_data(as_text=True)

    client.post("/tasks/1/delete", follow_redirects=True)
    assert "Acheter du lait" not in client.get("/tasks").get_data(as_text=True)


@pytest.mark.unit
def test_task_validation_is_enforced_server_side(client):
    register(client)
    response = client.post(
        "/tasks/add", data={"title": "   ", "priority": "medium"}, follow_redirects=True
    )
    assert "obligatoire" in response.get_data(as_text=True)
    assert "Mes tâches" in response.get_data(as_text=True)


@pytest.mark.unit
def test_users_cannot_access_each_others_tasks(client):
    register(client, email="a@example.com")
    client.post("/tasks/add", data={"title": "Tâche privée A", "priority": "medium"})
    client.post("/logout")
    register(client, email="b@example.com")
    assert client.get("/tasks/1/edit").status_code == 404
    assert client.post("/tasks/1/delete").status_code == 404


@pytest.mark.unit
def test_html_is_escaped_in_task_display(client):
    register(client)
    client.post(
        "/tasks/add",
        data={"title": "<script>alert(1)</script>", "priority": "medium"},
        follow_redirects=True,
    )
    html = client.get("/tasks").get_data(as_text=True)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html
