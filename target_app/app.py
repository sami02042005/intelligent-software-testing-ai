"""Application cible : To-Do List (Flask + SQLite).

Elle sert de système sous test à la plateforme intelligente.
Lancement : python -m target_app.app
"""
from __future__ import annotations

import secrets
import sqlite3
from functools import wraps
from pathlib import Path

from flask import (
    Flask,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from config.settings import TARGET_APP_HOST, TARGET_APP_PORT, TODO_DB_PATH
from target_app import repository
from target_app.database import connect, init_db
from target_app.validation import (
    normalize_email,
    validate_email,
    validate_registration,
    validate_task,
)


def create_app(db_path: str | Path | None = None, *, testing: bool = False) -> Flask:
    """Fabrique l'application Flask (facilite les tests et l'isolation)."""
    app = Flask(__name__)
    app.config.update(
        DATABASE=str(db_path or TODO_DB_PATH),
        SECRET_KEY=__import__("os").environ.get("TODO_SECRET_KEY", "dev-only-change-me"),
        CSRF_ENABLED=not testing,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
    )
    init_db(app.config["DATABASE"])

    def db() -> sqlite3.Connection:
        if "db" not in g:
            g.db = connect(app.config["DATABASE"])
        return g.db

    @app.teardown_appcontext
    def close_db(_exception: BaseException | None = None) -> None:
        connection = g.pop("db", None)
        if connection is not None:
            connection.close()

    def current_user() -> sqlite3.Row | None:
        user_id = session.get("user_id")
        if user_id is None:
            return None
        return repository.get_user_by_id(db(), int(user_id))

    def login_required(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if current_user() is None:
                session.clear()
                flash("Veuillez vous connecter pour accéder à vos tâches.", "error")
                return redirect(url_for("login"))
            return view(*args, **kwargs)

        return wrapped

    @app.context_processor
    def inject_globals() -> dict:
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_hex(32)
        return {
            "csrf_token": session["csrf_token"],
            "current_user": current_user(),
        }

    @app.before_request
    def csrf_protect() -> None:
        if request.method == "POST" and app.config["CSRF_ENABLED"]:
            expected = session.get("csrf_token")
            provided = request.form.get("csrf_token", "")
            if not expected or not secrets.compare_digest(expected, provided):
                abort(400, description="Jeton CSRF invalide ou expiré.")

    @app.get("/health")
    def health():
        return {"status": "ok", "application": "todo-list"}

    @app.get("/")
    def index():
        if current_user() is not None:
            return redirect(url_for("tasks"))
        return redirect(url_for("login"))

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if current_user() is not None:
            return redirect(url_for("tasks"))
        form = {"email": ""}
        if request.method == "POST":
            email = normalize_email(request.form.get("email", ""))
            password = request.form.get("password", "")
            confirmation = request.form.get("confirmation", "")
            form["email"] = email
            errors = validate_registration(email, password, confirmation)
            if not errors and repository.get_user_by_email(db(), email) is not None:
                errors["email"] = "Cette adresse e-mail est déjà utilisée."
            if errors:
                for message in errors.values():
                    flash(message, "error")
                return render_template("register.html", form=form), 200
            try:
                user_id = repository.create_user(db(), email, password)
                db().commit()
            except sqlite3.IntegrityError:
                db().rollback()
                flash("Cette adresse e-mail est déjà utilisée.", "error")
                return render_template("register.html", form=form), 200
            session.clear()
            session["user_id"] = user_id
            flash("Inscription réussie. Bienvenue !", "success")
            return redirect(url_for("tasks"))
        return render_template("register.html", form=form)

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if current_user() is not None:
            return redirect(url_for("tasks"))
        form = {"email": ""}
        if request.method == "POST":
            email = normalize_email(request.form.get("email", ""))
            password = request.form.get("password", "")
            form["email"] = email
            if not email or not password:
                flash("Veuillez saisir votre adresse e-mail et votre mot de passe.", "error")
                return render_template("login.html", form=form), 200
            user = repository.get_user_by_email(db(), email)
            if user is None or not repository.verify_password(user, password):
                flash("E-mail ou mot de passe incorrect.", "error")
                return render_template("login.html", form=form), 200
            session.clear()
            session["user_id"] = int(user["id"])
            flash("Connexion réussie.", "success")
            return redirect(url_for("tasks"))
        return render_template("login.html", form=form)

    @app.post("/logout")
    @login_required
    def logout():
        session.clear()
        flash("Vous avez été déconnecté.", "success")
        return redirect(url_for("login"))

    @app.get("/tasks")
    @login_required
    def tasks():
        user = current_user()
        search = request.args.get("q", "").strip()[:100]
        status = request.args.get("status", "all")
        if status not in {"all", "active", "completed"}:
            status = "all"
        items = repository.list_tasks(db(), int(user["id"]), search=search, status=status)
        counts = repository.count_tasks(db(), int(user["id"]))
        return render_template(
            "tasks.html",
            tasks=items,
            search=search,
            status=status,
            counts=counts,
        )

    @app.post("/tasks/add")
    @login_required
    def add_task():
        user = current_user()
        title = request.form.get("title", "")
        description = request.form.get("description", "")
        due_date = request.form.get("due_date", "").strip()
        priority = request.form.get("priority", "medium")
        errors = validate_task(title, description, due_date, priority)
        if errors:
            for message in errors.values():
                flash(message, "error")
            return redirect(url_for("tasks"))
        repository.create_task(
            db(), int(user["id"]), title, description, due_date or None, priority
        )
        db().commit()
        flash("Tâche ajoutée avec succès.", "success")
        return redirect(url_for("tasks"))

    @app.route("/tasks/<int:task_id>/edit", methods=["GET", "POST"])
    @login_required
    def edit_task(task_id: int):
        user = current_user()
        task = repository.get_task(db(), task_id, int(user["id"]))
        if task is None:
            abort(404)
        if request.method == "POST":
            title = request.form.get("title", "")
            description = request.form.get("description", "")
            due_date = request.form.get("due_date", "").strip()
            priority = request.form.get("priority", "medium")
            errors = validate_task(title, description, due_date, priority)
            if errors:
                for message in errors.values():
                    flash(message, "error")
                form = {
                    "title": title,
                    "description": description,
                    "due_date": due_date,
                    "priority": priority,
                }
                return render_template("edit_task.html", task=task, form=form), 200
            repository.update_task(
                db(), task_id, int(user["id"]), title, description, due_date or None, priority
            )
            db().commit()
            flash("Tâche modifiée avec succès.", "success")
            return redirect(url_for("tasks"))
        form = {
            "title": task["title"],
            "description": task["description"],
            "due_date": task["due_date"] or "",
            "priority": task["priority"],
        }
        return render_template("edit_task.html", task=task, form=form)

    @app.post("/tasks/<int:task_id>/delete")
    @login_required
    def delete_task(task_id: int):
        user = current_user()
        if not repository.delete_task(db(), task_id, int(user["id"])):
            abort(404)
        db().commit()
        flash("Tâche supprimée avec succès.", "success")
        return redirect(url_for("tasks"))

    @app.post("/tasks/<int:task_id>/toggle")
    @login_required
    def toggle_task(task_id: int):
        user = current_user()
        if not repository.toggle_task(db(), task_id, int(user["id"])):
            abort(404)
        db().commit()
        flash("État de la tâche mis à jour.", "success")
        return redirect(url_for("tasks"))

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("error.html", code=404, message="Ressource introuvable."), 404

    @app.errorhandler(400)
    def bad_request(error):
        return (
            render_template(
                "error.html", code=400, message=getattr(error, "description", "Requête invalide.")
            ),
            400,
        )

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host=TARGET_APP_HOST, port=TARGET_APP_PORT, debug=False)
