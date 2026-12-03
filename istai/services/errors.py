"""Erreurs de la couche métier (indépendantes du fournisseur LLM).

Une erreur de base de données ne doit jamais être présentée comme une erreur
Gemini : elle a son propre type, son propre message et son propre conseil.
"""
from __future__ import annotations


class ServiceError(Exception):
    """Base des erreurs métier affichables dans l'interface."""

    default_message = "L'opération a échoué."
    default_hint = ""

    def __init__(
        self,
        message: str | None = None,
        *,
        hint: str | None = None,
        details: str | None = None,
    ) -> None:
        self.message = message or self.default_message
        self.hint = self.default_hint if hint is None else hint
        self.details = details
        super().__init__(self.message)

    def __str__(self) -> str:
        return self.message


class PersistenceError(ServiceError):
    """Échec d'écriture ou de lecture dans la base SQLite de la plateforme."""

    default_message = "L'enregistrement des cas de test a échoué (base SQLite)."
    default_hint = (
        "Vérifiez que data/platform.db existe, n'est pas verrouillé par une autre "
        "instance de la plateforme et que le dossier data/ est accessible en écriture."
    )


class GenerationIncompleteError(ServiceError):
    """La génération n'a produit aucun cas exploitable."""

    default_message = "Aucun cas de test exploitable n'a été généré."
    default_hint = "Relancez la génération ou choisissez un autre modèle dans .env."
