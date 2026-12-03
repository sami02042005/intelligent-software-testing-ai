"""Client Gemini basé sur le SDK officiel Google Gen AI.

Points clés :

- la clé est lue uniquement côté serveur (``GEMINI_API_KEY``) ;
- un délai d'attente et des tentatives de reprise explicites sont configurés
  (le SDK n'en applique aucun par défaut : ``retry_options=None`` ⇒ 1 tentative) ;
- les erreurs sont classées sur les **attributs structurés** de l'API
  (``APIError.code`` / ``APIError.status``) et non sur une recherche de mots
  dans le message, afin qu'une surcharge (HTTP 503) ou un délai dépassé ne
  soient jamais présentés comme une panne de connexion Internet ;
- une réponse tronquée (``finish_reason=MAX_TOKENS``) ou bloquée est détectée
  avant toute tentative de lecture du JSON ;
- l'exception d'origine est conservée (``raise ... from exc``) et journalisée.
"""
from __future__ import annotations

import json
import time
from typing import Any

from config.settings import (
    GEMINI_API_KEY,
    GEMINI_MAX_ATTEMPTS,
    GEMINI_MAX_OUTPUT_TOKENS,
    GEMINI_MODEL,
    GEMINI_RESPONSE_SCHEMA,
    GEMINI_TIMEOUT_SECONDS,
)
from istai.llm.errors import (
    InvalidAPIKeyError,
    InvalidResponseError,
    LLMAccessError,
    LLMBlockedError,
    LLMConnectionError,
    LLMError,
    LLMModelError,
    LLMResponseTruncatedError,
    LLMTimeoutError,
    LLMUnavailableError,
    MissingAPIKeyError,
    QuotaExceededError,
)
from istai.logging_config import get_logger

logger = get_logger("llm.gemini")

#: Budget de sortie appliqué quand ``GEMINI_MAX_OUTPUT_TOKENS`` vaut 0.
#: Six cas de test complets tiennent largement dans 4096 tokens ; un budget
#: explicite évite qu'un défaut de modèle trop bas ne coupe le JSON.
DEFAULT_MAX_OUTPUT_TOKENS = 4096

#: Plafond utilisé par la reprise après troncature.
MAX_OUTPUT_TOKENS_CEILING = 16384

#: Raisons d'arrêt qui signalent un contenu filtré.
BLOCKED_FINISH_REASONS = ("SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII")

#: Jetons textuels utilisés seulement lorsque l'API ne fournit aucun code HTTP.
_TEXT_FALLBACKS: tuple[tuple[tuple[str, ...], type[LLMError]], ...] = (
    (("resource_exhausted", "resource exhausted", "quota", "rate limit", "too many requests"),
     QuotaExceededError),
    (("unauthenticated", "api key not valid", "api_key_invalid", "invalid api key"),
     InvalidAPIKeyError),
    (("permission_denied", "permission denied"), LLMAccessError),
    (("deadline_exceeded", "deadline expired", "timed out", "timeout"), LLMTimeoutError),
    (("unavailable", "overloaded", "service unavailable"), LLMUnavailableError),
    (("not found", "invalid argument", "unsupported", "is not found"), LLMModelError),
    (("connection refused", "connection reset", "name or service not known",
      "getaddrinfo", "network is unreachable", "no route to host", "proxy"), LLMConnectionError),
)


class GeminiClient:
    """Client de génération JSON pour Gemini (Gemini API, SDK ``google-genai``)."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        *,
        timeout_seconds: float | None = None,
        max_attempts: int | None = None,
        max_output_tokens: int | None = None,
        base_url: str | None = None,
    ) -> None:
        self.api_key = (api_key if api_key is not None else GEMINI_API_KEY).strip()
        self.model = (model or GEMINI_MODEL).strip()
        self.timeout_seconds = float(
            GEMINI_TIMEOUT_SECONDS if timeout_seconds is None else timeout_seconds
        )
        self.max_attempts = int(GEMINI_MAX_ATTEMPTS if max_attempts is None else max_attempts)
        self.max_output_tokens = (
            GEMINI_MAX_OUTPUT_TOKENS if max_output_tokens is None else max_output_tokens
        )
        #: Surcharge utile pour les tests hors ligne ou un proxy d'entreprise.
        self.base_url = base_url
        self._client: Any | None = None
        #: ``auto``/``on``/``off`` — ``auto`` désactive le schéma si l'API le refuse.
        self.response_schema_mode = GEMINI_RESPONSE_SCHEMA or "auto"
        self.schema_enabled = self.response_schema_mode != "off"
        #: Dernier état observé, exposé pour le diagnostic et les tests.
        self.last_finish_reason = ""
        self.last_usage: dict[str, Any] = {}
        self.last_text_length = 0

    # ------------------------------------------------------------------
    # Configuration
    # ------------------------------------------------------------------
    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def masked_key(self) -> str:
        if not self.api_key:
            return ""
        return f"••••••••{self.api_key[-4:]}" if len(self.api_key) >= 4 else "••••"

    def _http_options(self):
        """Délai et reprises explicites (millisecondes pour ``timeout``)."""
        from google.genai import types

        options: dict[str, Any] = {"timeout": int(self.timeout_seconds * 1000)}
        if self.max_attempts and self.max_attempts > 1:
            options["retry_options"] = types.HttpRetryOptions(
                attempts=self.max_attempts,
                initial_delay=2.0,
                max_delay=20.0,
                http_status_codes=[408, 429, 500, 502, 503, 504],
            )
        if self.base_url:
            options["base_url"] = self.base_url
        return types.HttpOptions(**options)

    def _get_client(self):
        if not self.configured:
            raise MissingAPIKeyError()
        if self._client is None:
            try:
                from google import genai
            except ImportError as exc:
                raise LLMError(
                    "Le SDK google-genai n'est pas installé.",
                    hint="Exécutez : pip install -r requirements.txt",
                    details=f"{type(exc).__name__}: {exc}",
                ) from exc
            try:
                self._client = genai.Client(
                    api_key=self.api_key, http_options=self._http_options()
                )
            except Exception as exc:  # configuration SDK invalide
                raise LLMError(
                    "Impossible d'initialiser le client Gemini.",
                    hint="Vérifiez GEMINI_MODEL et les variables GEMINI_* du fichier .env.",
                    details=f"{type(exc).__name__}: {exc}",
                ) from exc
        return self._client

    # ------------------------------------------------------------------
    # Génération
    # ------------------------------------------------------------------
    def _build_config(
        self,
        *,
        response_schema: dict[str, Any] | None,
        temperature: float | None,
        max_output_tokens: int | None,
    ):
        """Construit la configuration de génération (sortie JSON, schéma, budget)."""
        from google.genai import types

        budget = max_output_tokens if max_output_tokens is not None else self.max_output_tokens
        if not budget:
            budget = DEFAULT_MAX_OUTPUT_TOKENS

        config = types.GenerateContentConfig(
            temperature=0.2 if temperature is None else temperature,
            response_mime_type="application/json",
            max_output_tokens=int(budget),
        )
        if response_schema is not None and self.schema_enabled:
            # Contrainte de décodage : le modèle ne peut produire qu'un JSON
            # conforme au schéma (donc syntaxiquement valide et complet).
            config.response_schema = response_schema
        return config

    def generate_json(
        self,
        prompt: str,
        *,
        response_schema: dict[str, Any] | None = None,
        temperature: float | None = None,
        max_output_tokens: int | None = None,
    ) -> str:
        """Envoie ``prompt`` et retourne le texte brut de la réponse.

        ``response_schema`` active la sortie structurée. Si le modèle ou l'API
        refuse le schéma (HTTP 400), il est désactivé pour la session et
        l'appel est rejoué immédiatement **une seule fois** sans schéma : la
        génération ne dépend donc pas de cette fonctionnalité.
        """
        client = self._get_client()

        sent_schema = response_schema is not None and self.schema_enabled
        started = time.perf_counter()
        try:
            response = client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=self._build_config(
                    response_schema=response_schema,
                    temperature=temperature,
                    max_output_tokens=max_output_tokens,
                ),
            )
        except LLMError:
            raise
        except Exception as exc:
            if sent_schema and self.response_schema_mode == "auto" and _is_schema_rejection(exc):
                self.schema_enabled = False
                logger.warning(
                    "Le schéma de réponse est refusé par l'API (%s) : sortie structurée "
                    "désactivée pour cette session, nouvel appel sans schéma.",
                    getattr(exc, "code", "-"),
                )
                return self.generate_json(
                    prompt,
                    response_schema=None,
                    temperature=temperature,
                    max_output_tokens=max_output_tokens,
                )
            error = self._map_exception(exc)
            logger.error(
                "Appel Gemini en échec | modèle=%s | prompt=%d caractères | schéma=%s | "
                "exception=%s | code=%s | statut=%s | classé=%s | détails=%s",
                self.model,
                len(prompt),
                sent_schema,
                type(exc).__name__,
                getattr(exc, "code", "-"),
                getattr(exc, "status", "-"),
                type(error).__name__,
                exc,
                exc_info=not isinstance(error, (QuotaExceededError,)),
            )
            raise error from exc

        elapsed = time.perf_counter() - started
        text = self._extract_text(response, elapsed)
        logger.info(
            "Génération Gemini réussie | modèle=%s | durée=%.2fs | réponse=%d caractères "
            "| finish_reason=%s | tokens=%s | schéma=%s",
            self.model,
            elapsed,
            len(text),
            self.last_finish_reason or "absent",
            self.last_usage or "absent",
            sent_schema,
        )
        return text

    def _extract_text(self, response: Any, elapsed: float) -> str:
        """Valide la réponse et retourne le texte, ou lève une erreur explicite."""
        feedback = getattr(response, "prompt_feedback", None)
        block_reason = getattr(feedback, "block_reason", None) if feedback is not None else None
        if block_reason:
            raise LLMBlockedError(
                details=f"prompt_feedback.block_reason={block_reason} (modèle={self.model})"
            )

        candidates = list(getattr(response, "candidates", None) or [])
        finish_reason = ""
        finish_message = ""
        if candidates:
            raw_reason = getattr(candidates[0], "finish_reason", None)
            finish_reason = str(getattr(raw_reason, "value", raw_reason) or "").upper()
            finish_message = str(getattr(candidates[0], "finish_message", "") or "")

        usage = getattr(response, "usage_metadata", None)
        self.last_usage = (
            {
                "prompt": getattr(usage, "prompt_token_count", None),
                "candidates": getattr(usage, "candidates_token_count", None),
                "thoughts": getattr(usage, "thoughts_token_count", None),
                "total": getattr(usage, "total_token_count", None),
            }
            if usage is not None
            else {}
        )
        self.last_finish_reason = finish_reason

        if "MAX_TOKENS" in finish_reason:
            raise LLMResponseTruncatedError(
                details=(
                    f"finish_reason={finish_reason}, durée={elapsed:.2f}s, "
                    f"modèle={self.model}, max_output_tokens={self.max_output_tokens}, "
                    f"tokens={self.last_usage or 'inconnus'}"
                )
            )
        blocked = [reason for reason in BLOCKED_FINISH_REASONS if reason in finish_reason]
        if blocked:
            raise LLMBlockedError(
                details=f"finish_reason={finish_reason}, modèle={self.model}"
            )

        text = getattr(response, "text", None)
        if not text or not str(text).strip():
            raise InvalidResponseError(
                "Gemini a renvoyé une réponse vide.",
                details=(
                    f"finish_reason={finish_reason or 'absent'}, "
                    f"candidats={len(candidates)}, modèle={self.model}"
                ),
            )
        return str(text)

    def test_connection(self) -> str:
        """Appel minimal réel pour vérifier la clé, le modèle et la configuration."""
        text = self.generate_json('Réponds uniquement avec le tableau JSON [{"statut": "ok"}].')
        return text[:200]

    # ------------------------------------------------------------------
    # Classification des erreurs
    # ------------------------------------------------------------------
    def _map_exception(self, exc: Exception) -> LLMError:
        """Traduit une exception en erreur typée, sans jamais perdre le détail."""
        if isinstance(exc, LLMError):
            return exc

        details = f"{type(exc).__name__}: {exc}"

        # 1) Erreurs de transport : distinguer délai et connexion.
        if _is_timeout_exception(exc):
            return LLMTimeoutError(details=details)
        if _is_connection_exception(exc):
            return LLMConnectionError(details=details)

        # 2) Réponse HTTP illisible renvoyée par le SDK (corps non JSON).
        if type(exc).__name__ == "UnknownApiResponseError" or isinstance(
            exc, json.JSONDecodeError
        ):
            return InvalidResponseError(
                "Gemini a renvoyé une réponse illisible (JSON invalide).", details=details
            )

        # 3) Erreurs structurées de l'API : on utilise le code et le statut.
        code = getattr(exc, "code", None)
        status = str(getattr(exc, "status", "") or "").upper()
        if isinstance(code, int):
            mapped = _map_http_status(code, status)
            if mapped is not None:
                return mapped(details=details)
        mapped_status = _map_status_token(status)
        if mapped_status is not None:
            return mapped_status(details=details)

        # 4) Dernier recours : jetons textuels, uniquement sans code HTTP.
        lowered = str(exc).lower()
        for tokens, error_cls in _TEXT_FALLBACKS:
            if any(token in lowered for token in tokens):
                return error_cls(details=details)

        return LLMError("Erreur inattendue du service Gemini.", details=details)


def _is_schema_rejection(exc: Exception) -> bool:
    """Vrai si l'API refuse le schéma de réponse (HTTP 400 lié au schéma)."""
    code = getattr(exc, "code", None)
    if code != 400:
        return False
    lowered = str(exc).lower()
    tokens = ("response_schema", "responseschema", "response schema", "invalid schema", "schema")
    return any(token in lowered for token in tokens)


def _map_http_status(code: int, status: str) -> type[LLMError] | None:
    """Association code HTTP → classe d'erreur métier."""
    if code == 400:
        return LLMModelError
    if code == 401:
        return InvalidAPIKeyError
    if code == 403:
        return LLMAccessError
    if code == 404:
        return LLMModelError
    if code == 408:
        return LLMTimeoutError
    if code == 429:
        return QuotaExceededError
    if code == 504:
        return LLMTimeoutError
    if 500 <= code < 600:
        return LLMUnavailableError
    if status:
        return _map_status_token(status)
    return None


def _map_status_token(status: str) -> type[LLMError] | None:
    table = {
        "UNAUTHENTICATED": InvalidAPIKeyError,
        "PERMISSION_DENIED": LLMAccessError,
        "RESOURCE_EXHAUSTED": QuotaExceededError,
        "NOT_FOUND": LLMModelError,
        "INVALID_ARGUMENT": LLMModelError,
        "FAILED_PRECONDITION": LLMModelError,
        "DEADLINE_EXCEEDED": LLMTimeoutError,
        "UNAVAILABLE": LLMUnavailableError,
        "INTERNAL": LLMUnavailableError,
    }
    for token, error_cls in table.items():
        if token in status:
            return error_cls
    return None


def _transport_exceptions(*names: str) -> tuple[type[BaseException], ...]:
    """Récupère les classes de transport du SDK (``httpx`` et/ou ``httpx2``).

    ``google-genai`` s'appuie sur ``httpx2`` (ou ``httpx`` selon les versions) ;
    les deux sont donc interrogés sans dépendance obligatoire.
    """
    found: list[type[BaseException]] = []
    for module_name in ("httpx", "httpx2"):
        try:
            module = __import__(module_name)
        except ImportError:
            continue
        for name in names:
            cls = getattr(module, name, None)
            if isinstance(cls, type) and issubclass(cls, BaseException):
                found.append(cls)
    return tuple(found)


def _is_timeout_exception(exc: Exception) -> bool:
    timeout_types = _transport_exceptions(
        "TimeoutException",
        "ConnectTimeout",
        "ReadTimeout",
        "WriteTimeout",
        "PoolTimeout",
    )
    if timeout_types and isinstance(exc, timeout_types):
        return True
    name = type(exc).__name__.lower()
    return "timeout" in name or "timedout" in name


def _is_connection_exception(exc: Exception) -> bool:
    connection_types = _transport_exceptions(
        "ConnectError",
        "ProxyError",
        "UnsupportedProtocol",
        "NetworkError",
        "ReadError",
        "WriteError",
        "RemoteProtocolError",
        "ConnectionError",
    )
    if connection_types and isinstance(exc, connection_types):
        return True
    name = type(exc).__name__.lower()
    return any(token in name for token in ("connecterror", "proxyerror", "connectionerror"))
