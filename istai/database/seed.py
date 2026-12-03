"""Données de démonstration stables.

Les User Stories ne sont insérées qu'une seule fois (marqueur meta).
Elles ne sont jamais recréées à chaque démarrage de l'application.
"""
from __future__ import annotations

import sqlite3
from typing import Any

from istai.database import test_cases as test_case_repo
from istai.database import user_stories as story_repo
from istai.database.connection import get_meta, set_meta
from istai.services.requirements import compute_requirements_hash

SEED_VERSION = "1.0"

USER_STORIES: list[dict[str, Any]] = [
    {
        "id": "US-01",
        "title": "Inscription",
        "description": (
            "En tant que visiteur, je veux créer un compte avec mon adresse e-mail "
            "et un mot de passe afin d'accéder à mon espace personnel de tâches."
        ),
        "priority": "high",
        "criteria": [
            ("AC-01", "Le formulaire demande une adresse e-mail, un mot de passe et sa confirmation."),
            ("AC-02", "Une inscription valide crée le compte, ouvre la session et affiche les tâches."),
            ("AC-03", "Le mot de passe contient au moins 8 caractères et la confirmation doit correspondre."),
            ("AC-04", "Un e-mail invalide ou déjà utilisé est refusé avec un message explicite."),
            ("AC-05", "Les champs obligatoires sont validés côté serveur."),
        ],
        "rules": [
            ("RG-01", "L'e-mail est normalisé en minuscules et son unicité est insensible à la casse."),
            ("RG-02", "Le mot de passe est haché ; il n'est jamais stocké en clair."),
            ("RG-03", "La session est ouverte automatiquement après l'inscription."),
        ],
    },
    {
        "id": "US-02",
        "title": "Connexion et déconnexion",
        "description": (
            "En tant qu'utilisateur inscrit, je veux me connecter et me déconnecter "
            "afin de protéger l'accès à mes tâches."
        ),
        "priority": "high",
        "criteria": [
            ("AC-01", "Des identifiants valides ouvrent la session et affichent la liste des tâches."),
            ("AC-02", "Un mot de passe erroné ou un e-mail inconnu affiche une erreur générique."),
            ("AC-03", "Les champs e-mail et mot de passe sont obligatoires."),
            ("AC-04", "La déconnexion ferme la session et les pages protégées redeviennent inaccessibles."),
        ],
        "rules": [
            ("RG-01", "Le message d'erreur ne révèle pas si l'adresse e-mail existe."),
            ("RG-02", "Le cookie de session est HttpOnly et SameSite=Lax."),
            ("RG-03", "Une page protégée redirige un visiteur non authentifié vers la connexion."),
        ],
    },
    {
        "id": "US-03",
        "title": "Ajout de tâches",
        "description": (
            "En tant qu'utilisateur connecté, je veux ajouter une tâche avec un titre, "
            "une description, une priorité et une échéance afin d'organiser mon travail."
        ),
        "priority": "high",
        "criteria": [
            ("AC-01", "Le titre est obligatoire et limité à 100 caractères."),
            ("AC-02", "La description est facultative et limitée à 500 caractères."),
            ("AC-03", "La priorité vaut basse, moyenne ou haute ; moyenne est la valeur par défaut."),
            ("AC-04", "L'échéance est facultative, au format AAAA-MM-JJ, et ne peut pas être passée."),
            ("AC-05", "La tâche créée appartient à l'utilisateur et apparaît dans sa liste et ses compteurs."),
        ],
        "rules": [
            ("RG-01", "Les espaces en début et fin de titre sont supprimés."),
            ("RG-02", "Les caractères HTML sont échappés à l'affichage pour empêcher l'injection de script."),
            ("RG-03", "La date de création et l'état initial « à faire » sont définis automatiquement."),
        ],
    },
    {
        "id": "US-04",
        "title": "Modification de tâches",
        "description": (
            "En tant qu'utilisateur connecté, je veux modifier une de mes tâches "
            "afin de corriger ou préciser les informations saisies."
        ),
        "priority": "medium",
        "criteria": [
            ("AC-01", "Seul le propriétaire de la tâche peut ouvrir le formulaire de modification."),
            ("AC-02", "Les mêmes règles de validation que l'ajout s'appliquent."),
            ("AC-03", "Enregistrer met à jour la tâche ; Annuler ne modifie aucune donnée."),
            ("AC-04", "La date de mise à jour est actualisée après une modification."),
        ],
        "rules": [
            ("RG-01", "Une tâche inconnue ou appartenant à un autre utilisateur renvoie une erreur 404."),
            ("RG-02", "Un titre de 100 caractères est accepté, 101 caractères sont refusés."),
            ("RG-03", "Un titre vide est refusé et les valeurs saisies sont conservées dans le formulaire."),
        ],
    },
    {
        "id": "US-05",
        "title": "Suppression de tâches",
        "description": (
            "En tant qu'utilisateur connecté, je veux supprimer une de mes tâches "
            "afin de retirer les éléments devenus inutiles."
        ),
        "priority": "medium",
        "criteria": [
            ("AC-01", "Seul le propriétaire peut supprimer une tâche."),
            ("AC-02", "La suppression utilise une requête POST et demande une confirmation dans l'interface."),
            ("AC-03", "La tâche supprimée disparaît de la liste et les compteurs sont mis à jour."),
            ("AC-04", "Une tâche inconnue ou appartenant à un autre utilisateur renvoie une erreur 404."),
        ],
        "rules": [
            ("RG-01", "La suppression est définitive dans la base de données."),
            ("RG-02", "Aucune suppression n'est possible par une simple requête GET."),
        ],
    },
    {
        "id": "US-06",
        "title": "Recherche et changement d'état",
        "description": (
            "En tant qu'utilisateur connecté, je veux rechercher mes tâches et les "
            "marquer terminées ou à faire afin de suivre mon avancement."
        ),
        "priority": "high",
        "criteria": [
            ("AC-01", "La recherche porte sur le titre et la description, sans tenir compte de la casse."),
            ("AC-02", "Le filtre d'état propose Toutes, À faire et Terminées."),
            ("AC-03", "Une recherche sans résultat affiche un message dédié."),
            ("AC-04", "Le bouton Terminer/Rouvrir inverse l'état de la tâche et actualise les compteurs."),
            ("AC-05", "La recherche et les changements d'état ne concernent que les tâches de l'utilisateur."),
        ],
        "rules": [
            ("RG-01", "Le terme de recherche est tronqué à 100 caractères et les espaces superflus sont retirés."),
            ("RG-02", "La transition d'état est réversible : à faire -> terminée -> à faire."),
            ("RG-03", "Les compteurs total, à faire et terminées restent cohérents après chaque action."),
        ],
    },
]


def _tc(
    number: str,
    story: str,
    objective: str,
    preconditions: str,
    test_data: dict,
    steps: list[str],
    expected: str,
    test_type: str,
    technique: str,
    criterion: str,
    automation_id: str,
    suites: list[str],
    status: str = "validated",
    comment: str = "",
) -> dict[str, Any]:
    return {
        "id": f"TC-{story.replace('-', '')}-{number}",
        "user_story_id": story,
        "objective": objective,
        "preconditions": preconditions,
        "test_data": test_data,
        "steps": steps,
        "expected_result": expected,
        "test_type": test_type,
        "technique": technique,
        "acceptance_criterion": criterion,
        "automation_id": automation_id,
        "suites": suites,
        "status": status,
        "validation_comment": comment,
    }


TEST_CASES: list[dict[str, Any]] = [
    # US-01 — Inscription
    _tc("001", "US-01", "Vérifier qu'une inscription avec des données valides crée le compte.",
        "Aucun compte n'existe avec l'adresse utilisée ; le navigateur est sur /register.",
        {"email": "nouveau@example.com", "password": "Secret123", "confirmation": "Secret123"},
        ["Saisir l'adresse e-mail", "Saisir le mot de passe et sa confirmation", "Cliquer sur S'inscrire"],
        "Le compte est créé, la session est ouverte et la page Mes tâches s'affiche.",
        "positive", "Classes d'équivalence", "AC-02", "US01_REGISTER_VALID",
        ["functional", "cross_browser", "responsive"]),
    _tc("002", "US-01", "Vérifier le rejet d'une adresse e-mail au format invalide.",
        "Le navigateur est sur /register.",
        {"email": "adresse-invalide", "password": "Secret123", "confirmation": "Secret123"},
        ["Saisir une adresse sans @", "Saisir un mot de passe valide", "Soumettre le formulaire"],
        "Un message « format de l'adresse e-mail est invalide » s'affiche et aucun compte n'est créé.",
        "negative", "Classes d'équivalence", "AC-04", "US01_INVALID_EMAIL", ["functional"]),
    _tc("003", "US-01", "Vérifier la limite basse de 8 caractères du mot de passe.",
        "Le navigateur est sur /register.",
        {"email": "limite@example.com", "password": "Aa1", "confirmation": "Aa1"},
        ["Saisir un e-mail valide", "Saisir un mot de passe de 7 caractères ou moins", "Soumettre"],
        "Le message « au moins 8 caractères » s'affiche et le compte n'est pas créé.",
        "negative", "Valeurs limites", "AC-03", "US01_SHORT_PASSWORD", ["functional"]),
    _tc("004", "US-01", "Vérifier le refus d'une adresse e-mail déjà inscrite.",
        "Un compte existe déjà avec duplicate@example.com.",
        {"email": "duplicate@example.com", "password": "Secret123", "confirmation": "Secret123"},
        ["Ouvrir /register", "Saisir l'e-mail déjà utilisé et un mot de passe valide", "Soumettre"],
        "Le message « déjà utilisée » s'affiche et aucun second compte n'est créé.",
        "negative", "Règle métier / unicité", "AC-04", "US01_DUPLICATE_EMAIL", ["functional"]),
    _tc("005", "US-01", "Vérifier la validation serveur des champs obligatoires à l'inscription.",
        "Le navigateur est sur /register.",
        {"email": "", "password": "", "confirmation": ""},
        ["Soumettre le formulaire sans renseigner les champs"],
        "Des messages d'erreur indiquent que l'e-mail et le mot de passe sont obligatoires.",
        "negative", "Classes d'équivalence", "AC-05", "US01_EMPTY_FIELDS", ["functional"]),
    # US-02 — Connexion
    _tc("001", "US-02", "Vérifier la connexion avec des identifiants valides.",
        "Un compte existe ; l'utilisateur est déconnecté.",
        {"email": "compte.test@example.com", "password": "Secret123"},
        ["Ouvrir /login", "Saisir l'e-mail et le mot de passe", "Cliquer sur Se connecter"],
        "La session est ouverte et la page Mes tâches s'affiche.",
        "positive", "Transition d'états", "AC-01", "US02_LOGIN_VALID",
        ["functional", "cross_browser", "responsive", "performance"]),
    _tc("002", "US-02", "Vérifier le refus d'un mot de passe erroné.",
        "Un compte existe ; l'utilisateur est déconnecté.",
        {"email": "compte.test@example.com", "password": "MauvaisMotDePasse"},
        ["Ouvrir /login", "Saisir l'e-mail valide et un mauvais mot de passe", "Soumettre"],
        "Le message générique « E-mail ou mot de passe incorrect » s'affiche et la session reste fermée.",
        "negative", "Classes d'équivalence", "AC-02", "US02_WRONG_PASSWORD", ["functional"]),
    _tc("003", "US-02", "Vérifier le refus d'un e-mail inconnu sans révéler son existence.",
        "Aucun compte n'existe avec cette adresse.",
        {"email": "inconnu@example.com", "password": "Secret123"},
        ["Ouvrir /login", "Saisir un e-mail inconnu et un mot de passe", "Soumettre"],
        "Le même message générique que pour un mauvais mot de passe s'affiche.",
        "negative", "Règle métier / sécurité", "AC-02", "US02_UNKNOWN_USER", ["functional"],
        status="rejected", comment="Scénario déjà couvert par TC-US02-002 ; conservé pour la démonstration du refus."),
    _tc("004", "US-02", "Vérifier la validation des identifiants vides.",
        "L'utilisateur est déconnecté.",
        {"email": "", "password": ""},
        ["Ouvrir /login", "Soumettre le formulaire vide"],
        "Un message d'erreur s'affiche et l'accès aux tâches reste impossible.",
        "negative", "Classes d'équivalence", "AC-03", "US02_EMPTY_FIELDS", ["functional"]),
    _tc("005", "US-02", "Vérifier la déconnexion et la protection des pages.",
        "L'utilisateur est connecté.",
        {},
        ["Cliquer sur Déconnexion", "Tenter d'ouvrir /tasks directement"],
        "La session est fermée et l'accès direct à /tasks redirige vers /login.",
        "positive", "Transition d'états", "AC-04", "US02_LOGOUT", ["functional"]),
    # US-03 — Ajout
    _tc("001", "US-03", "Vérifier l'ajout d'une tâche valide avec toutes ses données.",
        "L'utilisateur est connecté et se trouve sur /tasks.",
        {"title": "Préparer le rapport", "description": "Version finale", "priority": "high", "due_date": "2027-01-15"},
        ["Saisir le titre, la description, la priorité et l'échéance", "Cliquer sur Ajouter la tâche"],
        "La tâche apparaît dans la liste avec l'état À faire et les compteurs sont incrémentés.",
        "positive", "Classes d'équivalence", "AC-05", "US03_ADD_VALID",
        ["functional", "cross_browser", "responsive", "performance"]),
    _tc("002", "US-03", "Vérifier le refus d'une tâche sans titre.",
        "L'utilisateur est connecté.",
        {"title": "   ", "description": "Sans titre", "priority": "medium"},
        ["Saisir uniquement des espaces dans le titre", "Soumettre le formulaire"],
        "Le message « titre de la tâche est obligatoire » s'affiche et aucune tâche n'est créée.",
        "negative", "Classes d'équivalence", "AC-01", "US03_EMPTY_TITLE", ["functional"]),
    _tc("003", "US-03", "Vérifier la limite de 100 caractères du titre.",
        "L'utilisateur est connecté.",
        {"title": "101 caractères", "priority": "medium"},
        ["Saisir un titre de 101 caractères", "Soumettre le formulaire"],
        "Le message « ne doit pas dépasser 100 caractères » s'affiche et la tâche n'est pas créée.",
        "negative", "Valeurs limites", "AC-01", "US03_TITLE_TOO_LONG", ["functional"]),
    _tc("004", "US-03", "Vérifier le refus d'une échéance dans le passé.",
        "L'utilisateur est connecté.",
        {"title": "Tâche en retard", "due_date": "2020-01-01"},
        ["Saisir un titre valide", "Saisir une date passée", "Soumettre"],
        "Le message « ne peut pas être dans le passé » s'affiche et la tâche n'est pas créée.",
        "negative", "Règle métier / valeurs limites", "AC-04", "US03_PAST_DUE_DATE", ["functional"]),
    _tc("005", "US-03", "Vérifier l'échappement des caractères HTML dans une tâche.",
        "L'utilisateur est connecté.",
        {"title": "<script>alert('xss')</script>", "description": "<b>test</b>"},
        ["Saisir un titre contenant du HTML", "Ajouter la tâche", "Observer le rendu"],
        "Le texte est affiché littéralement, aucune balise script n'est exécutée et la tâche est créée.",
        "positive", "Robustesse / sécurité", "AC-01", "US03_SPECIAL_CHARS", ["functional"],
        status="generated", comment="En attente de validation humaine."),
    # US-04 — Modification
    _tc("001", "US-04", "Vérifier la modification du titre d'une tâche existante.",
        "L'utilisateur est connecté et possède une tâche « Ancien titre ».",
        {"title": "Nouveau titre"},
        ["Cliquer sur Modifier", "Remplacer le titre", "Cliquer sur Enregistrer"],
        "Le nouveau titre apparaît dans la liste et un message de succès s'affiche.",
        "positive", "Classes d'équivalence", "AC-03", "US04_EDIT_TITLE", ["functional", "performance"]),
    _tc("002", "US-04", "Vérifier le refus d'un titre vide lors de la modification.",
        "L'utilisateur est connecté et possède une tâche.",
        {"title": ""},
        ["Ouvrir la modification", "Effacer le titre", "Enregistrer"],
        "Le message « titre de la tâche est obligatoire » s'affiche et la tâche reste inchangée.",
        "negative", "Classes d'équivalence", "AC-02", "US04_EDIT_EMPTY_TITLE", ["functional"]),
    _tc("003", "US-04", "Vérifier que le bouton Annuler ne modifie pas la tâche.",
        "L'utilisateur est connecté et possède une tâche.",
        {"title": "Titre modifié puis annulé"},
        ["Ouvrir la modification", "Changer le titre", "Cliquer sur Annuler"],
        "La liste affiche toujours le titre initial.",
        "positive", "Transition d'états", "AC-03", "US04_EDIT_CANCEL", ["functional"]),
    _tc("004", "US-04", "Vérifier l'interdiction de modifier la tâche d'un autre utilisateur.",
        "Deux comptes existent ; l'utilisateur A est connecté ; une tâche appartient à B.",
        {"task_id": "tâche de B"},
        ["Envoyer une requête GET /tasks/<id_de_B>/edit en étant connecté comme A"],
        "Le serveur répond 404 et aucune donnée de B n'est exposée.",
        "negative", "Règle métier / autorisation", "AC-01", "US04_EDIT_OTHER_USER", ["functional"]),
    _tc("005", "US-04", "Vérifier l'acceptation d'un titre de exactement 100 caractères.",
        "L'utilisateur est connecté et possède une tâche.",
        {"title": "100 caractères"},
        ["Ouvrir la modification", "Saisir un titre de 100 caractères", "Enregistrer"],
        "La modification est acceptée et le titre complet est visible dans la liste.",
        "positive", "Valeurs limites", "AC-02", "US04_EDIT_TITLE_LIMIT", ["functional"],
        status="rejected", comment="Doublon de la couverture limites ; à remplacer par un cas plus prioritaire."),
    # US-05 — Suppression
    _tc("001", "US-05", "Vérifier la suppression d'une tâche après confirmation.",
        "L'utilisateur est connecté et possède une tâche.",
        {},
        ["Cliquer sur Supprimer", "Accepter la confirmation"],
        "La tâche disparaît de la liste et les compteurs sont décrémentés.",
        "positive", "Scénario nominal", "AC-03", "US05_DELETE_TASK", ["functional", "cross_browser"]),
    _tc("002", "US-05", "Vérifier que l'annulation de la confirmation conserve la tâche.",
        "L'utilisateur est connecté et possède une tâche.",
        {},
        ["Cliquer sur Supprimer", "Refuser la confirmation"],
        "La tâche reste présente dans la liste.",
        "positive", "Transition d'états", "AC-02", "US05_DELETE_CANCEL", ["functional"]),
    _tc("003", "US-05", "Vérifier l'interdiction de supprimer la tâche d'un autre utilisateur.",
        "Deux comptes existent ; une tâche appartient à B ; A est connecté.",
        {},
        ["Envoyer une requête POST /tasks/<id_de_B>/delete en tant que A"],
        "Le serveur répond 404 et la tâche de B existe toujours.",
        "negative", "Règle métier / autorisation", "AC-01", "US05_DELETE_OTHER_USER", ["functional"]),
    _tc("004", "US-05", "Vérifier la persistance de la suppression après actualisation.",
        "L'utilisateur est connecté et possède une tâche.",
        {},
        ["Supprimer la tâche", "Accepter la confirmation", "Actualiser la page"],
        "La tâche ne réapparaît pas après actualisation.",
        "positive", "Persistance des données", "AC-03", "US05_DELETE_PERSISTENCE", ["functional"]),
    _tc("005", "US-05", "Vérifier la réponse 404 lors de la suppression d'un identifiant inconnu.",
        "L'utilisateur est connecté.",
        {"task_id": 999999},
        ["Envoyer une requête POST /tasks/999999/delete"],
        "Le serveur répond 404 sans erreur serveur.",
        "negative", "Robustesse", "AC-04", "US05_DELETE_UNKNOWN_ID", ["functional"],
        status="generated", comment="En attente de validation humaine."),
    # US-06 — Recherche et état
    _tc("001", "US-06", "Vérifier une recherche exacte sur le titre.",
        "L'utilisateur est connecté et possède une tâche « Acheter du lait ».",
        {"q": "Acheter du lait"},
        ["Saisir le titre complet dans la recherche", "Cliquer sur Rechercher"],
        "Seule la tâche correspondante est affichée.",
        "positive", "Classes d'équivalence", "AC-01", "US06_SEARCH_EXACT",
        ["functional", "cross_browser", "responsive", "performance"]),
    _tc("002", "US-06", "Vérifier une recherche partielle insensible à la casse.",
        "L'utilisateur possède des tâches dont « Préparer la soutenance ».",
        {"q": "souten"},
        ["Saisir un fragment en minuscules", "Lancer la recherche"],
        "Les tâches contenant ce fragment dans le titre ou la description sont affichées.",
        "positive", "Classes d'équivalence", "AC-01", "US06_SEARCH_PARTIAL", ["functional"]),
    _tc("003", "US-06", "Vérifier l'affichage d'un message quand aucun résultat ne correspond.",
        "L'utilisateur est connecté et possède au moins une tâche.",
        {"q": "zzz-aucun-resultat"},
        ["Saisir un terme sans correspondance", "Lancer la recherche"],
        "Le message « Aucune tâche ne correspond à votre recherche » s'affiche.",
        "negative", "Classes d'équivalence", "AC-03", "US06_SEARCH_NO_RESULT", ["functional"]),
    _tc("004", "US-06", "Vérifier la transition À faire -> Terminée.",
        "L'utilisateur possède une tâche à faire.",
        {},
        ["Cliquer sur Terminer", "Observer l'état et les compteurs"],
        "La tâche passe à Terminée, le compteur Terminées augmente et À faire diminue.",
        "positive", "Transition d'états", "AC-04", "US06_TOGGLE_COMPLETE", ["functional", "cross_browser", "responsive"]),
    _tc("005", "US-06", "Vérifier la transition Terminée -> À faire.",
        "L'utilisateur possède une tâche terminée.",
        {},
        ["Cliquer sur Rouvrir", "Observer l'état et les compteurs"],
        "La tâche redevient À faire et les compteurs sont cohérents.",
        "positive", "Transition d'états", "AC-04", "US06_TOGGLE_REOPEN", ["functional"]),
]


def seed_demo_data(conn: sqlite3.Connection, *, force: bool = False) -> bool:
    """Insère les données de démonstration une seule fois.

    Retourne True si l'insertion a eu lieu, False sinon.
    """
    if not force and get_meta(conn, "seed_version") is not None:
        return False
    if force:
        conn.execute("DELETE FROM test_results")
        conn.execute("DELETE FROM anomalies")
        conn.execute("DELETE FROM test_runs")
        conn.execute("DELETE FROM test_case_suites")
        conn.execute("DELETE FROM test_cases")
        conn.execute("DELETE FROM generations")
        conn.execute("DELETE FROM acceptance_criteria")
        conn.execute("DELETE FROM business_rules")
        conn.execute("DELETE FROM user_stories")

    for story in USER_STORIES:
        criteria = [
            {"code": code, "description": description}
            for code, description in story["criteria"]
        ]
        rules = [
            {"code": code, "description": description}
            for code, description in story["rules"]
        ]
        requirements_hash = compute_requirements_hash(story, criteria, rules)
        story_repo.create_user_story(
            conn,
            story["id"],
            story["title"],
            story["description"],
            story["priority"],
            requirements_hash,
        )
        story_repo.replace_criteria(conn, story["id"], criteria)
        story_repo.replace_rules(conn, story["id"], rules)

    for case in TEST_CASES:
        data = dict(case)
        story = next(item for item in USER_STORIES if item["id"] == case["user_story_id"])
        criteria = [
            {"code": code, "description": description}
            for code, description in story["criteria"]
        ]
        rules = [
            {"code": code, "description": description}
            for code, description in story["rules"]
        ]
        data["requirements_hash"] = compute_requirements_hash(story, criteria, rules)
        data["source"] = "seed"
        test_case_repo.create_test_case(conn, data)
        if case.get("validation_comment"):
            test_case_repo.set_status(
                conn, case["id"], case["status"], case["validation_comment"]
            )

    set_meta(conn, "seed_version", SEED_VERSION)
    return True


def ensure_seeded(conn: sqlite3.Connection) -> None:
    """Initialise les données si la base est neuve, sans écraser les modifications."""
    seed_demo_data(conn, force=False)
