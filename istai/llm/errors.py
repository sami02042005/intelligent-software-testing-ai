"""Erreurs typées de l'intégration Gemini.

Chaque erreur porte quatre informations exploitables :

- ``message`` : texte français affichable tel quel dans Streamlit ;
- ``hint`` : action concrète proposée à l'utilisateur ;
- ``details`` : représentation technique de l'exception d'origine (journalisée
  et affichée dans un panneau replié pour le diagnostic) ;
- ``retryable`` : indique si une nouvelle tentative a un sens.

Règle de conception : **une erreur de transport, de modèle, de quota, de
contenu ou de persistance ne doit jamais être confondue avec une autre**.
En particulier, une surcharge du service (HTTP 503) ou un dépassement de délai
ne sont pas des pannes de connexion Internet.
"""
from __future__ import annotations

from typing import Any


class LLMError(Exception):
    """Erreur générique de la génération assistée par LLM."""

    default_message = "La génération IA a échoué."
    default_hint = ""
    retryable = False

    def __init__(
        self,
        message: str | None = None,
        *,
        hint: str | None = None,
        details: str | None = None,
        retryable: bool | None = None,
    ) -> None:
        self.message = message or self.default_message
        self.hint = self.default_hint if hint is None else hint
        self.details = details
        if retryable is not None:
            self.retryable = retryable
        super().__init__(self.message)

    def __str__(self) -> str:  # message utilisateur, jamais la pile technique
        return self.message

    def as_dict(self) -> dict[str, Any]:
        """Représentation sérialisable (journalisation, exports, tests)."""
        return {
            "type": type(self).__name__,
            "message": self.message,
            "hint": self.hint,
            "details": self.details,
            "retryable": self.retryable,
        }


class MissingAPIKeyError(LLMError):
    """Aucune clé GEMINI_API_KEY n'est configurée côté serveur."""

    default_message = "Aucune clé API Gemini n'est configurée."
    default_hint = (
        "Copiez .env.example vers .env, renseignez GEMINI_API_KEY puis redémarrez Streamlit."
    )


class InvalidAPIKeyError(LLMError):
    """La clé est absente côté Google, expirée ou révoquée (HTTP 401)."""

    default_message = "La clé API Gemini est invalide ou refusée par Google."
    default_hint = "Vérifiez GEMINI_API_KEY dans le fichier .env puis redémarrez Streamlit."


class LLMAccessError(LLMError):
    """La clé est valide mais n'a pas le droit d'utiliser ce modèle (HTTP 403)."""

    default_message = "L'accès au modèle Gemini demandé est refusé (HTTP 403)."
    default_hint = (
        "Le modèle existe peut-être mais n'est pas accessible avec cette clé "
        "(région, offre gratuite, API non activée sur le projet). Essaie un autre "
        "GEMINI_MODEL dans .env."
    )


class LLMModelError(LLMError):
    """Modèle inconnu ou paramètres de génération refusés (HTTP 400 / 404)."""

    default_message = "La requête Gemini a été refusée : modèle ou paramètres invalides."
    default_hint = (
        "Vérifiez GEMINI_MODEL dans .env (le modèle doit exister et être accessible) "
        "et la validité des paramètres de génération."
    )


class QuotaExceededError(LLMError):
    """Quota ou limite de débit atteinte (HTTP 429)."""

    default_message = "Le quota Gemini est dépassé ou la limite de débit est atteinte."
    default_hint = (
        "Attendez le renouvellement du quota (souvent une minute) ou changez de modèle "
        "dans .env. Chaque User Story est envoyée séparément pour économiser le quota."
    )


class LLMUnavailableError(LLMError):
    """Service Gemini temporairement indisponible ou surchargé (HTTP 500/502/503)."""

    default_message = "Le service Gemini est temporairement indisponible (surcharge ou maintenance)."
    default_hint = (
        "La connexion Internet n'est pas en cause. Réessayez dans quelques instants ; "
        "les tentatives sont déjà rejouées automatiquement."
    )
    retryable = True


class LLMTimeoutError(LLMError):
    """Aucune réponse dans le délai imparti (HTTP 408/504 ou délai client)."""

    default_message = "Gemini n'a pas répondu dans le délai imparti."
    default_hint = (
        "Réessayez : la génération est découpée par User Story et les tentatives sont "
        "rejouées automatiquement. Vous pouvez augmenter GEMINI_TIMEOUT_SECONDS dans .env."
    )
    retryable = True


class LLMConnectionError(LLMError):
    """Échec réseau réel : DNS, proxy, pare-feu, hôte injoignable."""

    default_message = "Impossible de joindre le service Gemini."
    default_hint = (
        "Vérifiez la connexion Internet, un proxy ou un pare-feu d'entreprise, "
        "puis réessayez."
    )
    retryable = True


class LLMBlockedError(LLMError):
    """Réponse bloquée par un filtre de sécurité ou de contenu."""

    default_message = "La réponse de Gemini a été bloquée (filtre de sécurité ou de contenu)."
    default_hint = (
        "Reformulez les exigences concernées. Les données de démonstration ne devraient "
        "pas déclencher de filtre : vérifiez les textes saisis."
    )


class LLMResponseTruncatedError(LLMError):
    """Réponse coupée par la limite de tokens de sortie."""

    default_message = "La réponse de Gemini est incomplète (limite de tokens atteinte)."
    default_hint = (
        "Réduisez le nombre de cas par User Story ou augmentez GEMINI_MAX_OUTPUT_TOKENS "
        "dans .env, puis relancez la génération."
    )


class InvalidResponseError(LLMError):
    """La réponse est exploitable techniquement mais pas comme JSON de cas de test.

    ``reason`` précise la cause exacte, sans jamais la déguiser :

    - ``empty`` : réponse vide ;
    - ``no_json`` : aucun document JSON (réponse en prose) ;
    - ``truncated`` : document commencé mais non refermé (réponse coupée) ;
    - ``syntax`` : document complet mais mal formé ;
    - ``shape`` : JSON valide mais forme inattendue ;
    - ``field`` : champ obligatoire absent ;
    - ``value`` : champ présent mais inexploitable.
    """

    default_message = "La réponse de Gemini n'est pas un JSON de cas de test exploitable."
    default_hint = (
        "Relancez la génération. Si le problème persiste, changez de modèle dans .env : "
        "certains modèles respectent mal la sortie JSON imposée."
    )

    REASONS = ("empty", "no_json", "truncated", "syntax", "shape", "field", "value")

    def __init__(
        self,
        message: str | None = None,
        *,
        hint: str | None = None,
        details: str | None = None,
        retryable: bool | None = None,
        reason: str | None = None,
    ) -> None:
        super().__init__(message, hint=hint, details=details, retryable=retryable)
        self.reason = reason

    def as_dict(self) -> dict[str, Any]:
        payload = super().as_dict()
        payload["reason"] = self.reason
        return payload
