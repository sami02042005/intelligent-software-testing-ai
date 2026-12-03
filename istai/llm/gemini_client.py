"""Client Gemini basé sur le SDK officiel Google Gen AI.

La clé est lue uniquement côté serveur depuis GEMINI_API_KEY.
"""
from __future__ import annotations

from typing import Any

from config.settings import GEMINI_API_KEY, GEMINI_MODEL
from istai.llm.errors import (
    InvalidAPIKeyError,
    InvalidResponseError,
    LLMConnectionError,
    LLMError,
    MissingAPIKeyError,
    QuotaExceededError,
)


class GeminiClient:
    def __init__(self, api_key: str | None = None, model: str | None = None):
        self.api_key = (api_key if api_key is not None else GEMINI_API_KEY).strip()
        self.model = (model or GEMINI_MODEL).strip()
        self._client: Any | None = None

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def masked_key(self) -> str:
        if not self.api_key:
            return ""
        return f"••••••••{self.api_key[-4:]}" if len(self.api_key) >= 4 else "••••"

    def _get_client(self):
        if not self.configured:
            raise MissingAPIKeyError(
                "Aucune clé Gemini n'est configurée. Ajoutez GEMINI_API_KEY dans le fichier .env "
                "puis redémarrez la plateforme."
            )
        if self._client is None:
            try:
                from google import genai
            except ImportError as exc:
                raise LLMError(
                    "Le SDK google-genai n'est pas installé. Exécutez : pip install -r requirements.txt"
                ) from exc
            self._client = genai.Client(api_key=self.api_key)
        return self._client

    def generate_json(self, prompt: str) -> str:
        """Envoie le prompt et retourne le texte brut de la réponse."""
        client = self._get_client()
        try:
            from google.genai import types

            response = client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.3,
                    response_mime_type="application/json",
                ),
            )
        except Exception as exc:
            raise self._map_exception(exc) from exc
        text = getattr(response, "text", None)
        if not text or not str(text).strip():
            raise InvalidResponseError("Le modèle a renvoyé une réponse vide.")
        return str(text)

    def test_connection(self) -> str:
        """Effectue un appel minimal réel pour vérifier la clé et le modèle."""
        text = self.generate_json('Réponds uniquement avec le tableau JSON [{"statut": "ok"}].')
        return text[:200]

    def _map_exception(self, exc: Exception) -> LLMError:
        message = str(exc)
        lowered = message.lower()
        if any(token in lowered for token in ("api key not valid", "api_key_invalid", "invalid api key")):
            return InvalidAPIKeyError("La clé Gemini est invalide ou refusée par Google.")
        if "permission_denied" in lowered or "401" in lowered or "403" in lowered:
            return InvalidAPIKeyError("La clé Gemini ne donne pas accès à ce modèle.")
        if "resource_exhausted" in lowered or "quota" in lowered or "429" in lowered:
            return QuotaExceededError(
                "Le quota Gemini est dépassé ou la limite de débit est atteinte. Réessayez plus tard."
            )
        if any(
            token in lowered
            for token in ("connection", "timeout", "timed out", "unavailable", "dns", "network")
        ):
            return LLMConnectionError(
                "Impossible de joindre le service Gemini. Vérifiez votre connexion Internet."
            )
        return LLMError(f"Erreur du service Gemini : {message}")
