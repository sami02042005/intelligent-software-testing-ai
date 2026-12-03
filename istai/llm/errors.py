"""Erreurs métier de l'intégration Gemini, présentables dans l'interface."""


class LLMError(Exception):
    """Erreur générique du service de génération."""


class MissingAPIKeyError(LLMError):
    """Aucune clé GEMINI_API_KEY n'est configurée."""


class InvalidAPIKeyError(LLMError):
    """La clé API est refusée par Google."""


class QuotaExceededError(LLMError):
    """Le quota ou la limite de débit est dépassé."""


class LLMConnectionError(LLMError):
    """Le service Google est injoignable."""


class InvalidResponseError(LLMError):
    """La réponse du modèle n'est pas un JSON de cas de test exploitable."""
