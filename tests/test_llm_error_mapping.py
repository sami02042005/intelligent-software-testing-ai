"""Classification des erreurs Gemini : régression du bug « pas de connexion ».

Ces tests utilisent le VRAI SDK ``google-genai`` face à un serveur HTTP local
(``tests/gemini_fake_server.py``) : les exceptions proviennent réellement du
SDK, pas d'un objet fabriqué à la main.
"""
from __future__ import annotations

import pytest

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
    QuotaExceededError,
)
from istai.llm.gemini_client import GeminiClient

CONNECTION_PHRASES = ("connexion internet", "impossible de joindre")


def make_client(server, **kwargs) -> GeminiClient:
    options = {
        "api_key": "cle-de-test",
        "model": "gemini-3.5-flash-lite",
        "base_url": server.base_url,
        "max_attempts": 1,
        "timeout_seconds": 30,
    }
    options.update(kwargs)
    return GeminiClient(**options)


@pytest.mark.unit
def test_success_path_returns_model_text(fake_gemini):
    fake_gemini.mode = "ok"
    fake_gemini.text = '[{"user_story_id": "US-01"}]'
    client = make_client(fake_gemini)
    assert client.generate_json("prompt de test") == '[{"user_story_id": "US-01"}]'
    assert fake_gemini.request_count() == 1


@pytest.mark.unit
@pytest.mark.parametrize(
    "status,expected",
    [
        (400, LLMModelError),
        (401, InvalidAPIKeyError),
        (403, LLMAccessError),
        (404, LLMModelError),
        (429, QuotaExceededError),
        (500, LLMUnavailableError),
        (502, LLMUnavailableError),
        (503, LLMUnavailableError),
        (504, LLMTimeoutError),
    ],
)
def test_http_status_is_mapped_to_the_right_error(fake_gemini, status, expected):
    fake_gemini.mode = f"http:{status}"
    client = make_client(fake_gemini)
    with pytest.raises(expected) as excinfo:
        client.generate_json("prompt de test")
    error = excinfo.value

    # Régression : une surcharge ou un délai ne doit jamais être vendu
    # comme une panne de connexion Internet.
    if status not in (408,):
        assert not isinstance(error, LLMConnectionError)
        assert "connexion internet" not in str(error).lower()
    assert f"{status}" in (error.details or "")
    assert error.details and "Error:" in error.details


@pytest.mark.unit
def test_http_503_message_is_not_a_connection_error(fake_gemini):
    """Reproduction exacte du bug signalé : HTTP 503 UNAVAILABLE."""
    fake_gemini.mode = "http:503"
    client = make_client(fake_gemini)
    with pytest.raises(LLMUnavailableError) as excinfo:
        client.generate_json("prompt de test")

    message = str(excinfo.value).lower()
    assert "impossible de joindre" not in message
    assert "connexion" not in message
    assert excinfo.value.retryable is True
    assert "surcharge" in message or "indisponible" in message


@pytest.mark.unit
def test_timeout_is_reported_as_timeout_not_as_connection(fake_gemini):
    fake_gemini.mode = "ok"
    fake_gemini.text = "[]"
    fake_gemini.delay = 1.5
    client = make_client(fake_gemini, timeout_seconds=10)  # minimum accepté = 10 s
    client.timeout_seconds = 0.3  # délai volontairement très court pour le test
    with pytest.raises(LLMTimeoutError) as excinfo:
        client.generate_json("prompt de test")
    assert "connexion internet" not in str(excinfo.value).lower()
    assert excinfo.value.retryable is True


@pytest.mark.unit
def test_truncated_answer_is_detected_before_parsing(fake_gemini):
    fake_gemini.mode = "max_tokens"
    client = make_client(fake_gemini)
    with pytest.raises(LLMResponseTruncatedError) as excinfo:
        client.generate_json("prompt de test")
    assert "MAX_TOKENS" in (excinfo.value.details or "")
    assert "incomplète" in str(excinfo.value)


@pytest.mark.unit
def test_safety_block_is_explicit(fake_gemini):
    fake_gemini.mode = "safety"
    client = make_client(fake_gemini)
    with pytest.raises(LLMBlockedError) as excinfo:
        client.generate_json("prompt de test")
    assert "bloquée" in str(excinfo.value)


@pytest.mark.unit
def test_empty_answer_is_an_invalid_response(fake_gemini):
    fake_gemini.mode = "empty"
    client = make_client(fake_gemini)
    with pytest.raises(InvalidResponseError):
        client.generate_json("prompt de test")


@pytest.mark.unit
def test_unreadable_body_is_an_invalid_response(fake_gemini):
    fake_gemini.mode = "invalid_json"
    client = make_client(fake_gemini)
    with pytest.raises(LLMError) as excinfo:
        client.generate_json("prompt de test")
    assert isinstance(excinfo.value, InvalidResponseError)
    assert not isinstance(excinfo.value, LLMConnectionError)


@pytest.mark.unit
def test_transient_error_is_retried_when_attempts_are_configured(fake_gemini):
    fake_gemini.sequence = ["http:503", "ok"]
    fake_gemini.text = '[{"statut": "ok"}]'
    client = make_client(fake_gemini, max_attempts=2)
    assert client.generate_json("prompt de test") == '[{"statut": "ok"}]'
    assert fake_gemini.request_count() == 2


@pytest.mark.unit
def test_missing_key_raises_before_any_network_call(fake_gemini):
    client = GeminiClient(api_key="", base_url=fake_gemini.base_url)
    from istai.llm.errors import MissingAPIKeyError

    with pytest.raises(MissingAPIKeyError):
        client.generate_json("prompt")
    assert fake_gemini.request_count() == 0


@pytest.mark.unit
def test_real_connection_failure_is_still_reported_as_connection(monkeypatch):
    """Un vrai échec DNS/proxy doit, lui, rester une erreur de connexion."""
    try:
        import httpx2 as http_module
    except ImportError:  # pragma: no cover - selon la version du SDK
        import httpx as http_module

    client = GeminiClient(api_key="cle-de-test")
    error = client._map_exception(http_module.ConnectError("getaddrinfo failed"))
    assert isinstance(error, LLMConnectionError)
    assert "connexion" in error.hint.lower()


@pytest.mark.unit
def test_already_typed_error_is_not_wrapped_twice():
    client = GeminiClient(api_key="cle-de-test")
    original = QuotaExceededError()
    assert client._map_exception(original) is original
