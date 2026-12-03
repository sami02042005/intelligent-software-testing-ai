"""Faux endpoint Gemini pour les tests hors ligne.

Le VRAI SDK ``google-genai`` est utilisé : il envoie de vraies requêtes HTTP à
ce serveur local (via ``HttpOptions.base_url``), reçoit de vraies réponses HTTP
et lève ses propres exceptions (``APIError``, ``httpx.ReadTimeout``…).

Aucune requête n'atteint Google et aucun appel au modèle réel n'est simulé
côté métier : ce sont de véritables erreurs HTTP/transport qui remontent.
"""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable

HTTP_ERRORS = {
    400: ("INVALID_ARGUMENT", "Invalid JSON payload received. Unknown name 'response_mime_type'"),
    401: ("UNAUTHENTICATED", "API key not valid. Please pass a valid API key."),
    403: ("PERMISSION_DENIED", "Permission denied: model is not available in your region"),
    404: ("NOT_FOUND", "models/gemini-3.5-flash-lite is not found for API version v1beta"),
    429: ("RESOURCE_EXHAUSTED", "You exceeded your current quota."),
    500: ("INTERNAL", "Internal error encountered."),
    502: ("BAD_GATEWAY", "Bad gateway."),
    503: ("UNAVAILABLE", "The model is overloaded. Please try again later."),
    504: ("DEADLINE_EXCEEDED", "Deadline expired before operation could complete."),
}


@dataclass
class FakeGeminiServer:
    """Serveur HTTP local configurable, pilotable depuis les tests."""

    mode: str = "ok"
    text: str = '[]'
    #: Réponse calculée depuis le corps de la requête (prioritaire sur ``text``).
    text_factory: Callable[[str], str] | None = None
    finish_reason: str = "STOP"
    delay: float = 0.0
    sequence: list[str] = field(default_factory=list)
    requests: list[dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        handler = self._build_handler()
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    # ------------------------------------------------------------------
    @property
    def base_url(self) -> str:
        host, port = self._server.server_address
        return f"http://{host}:{port}"

    def start(self) -> "FakeGeminiServer":
        self._thread.start()
        return self

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()

    def next_mode(self) -> str:
        """Mode courant ; ``sequence`` permet de varier d'une requête à l'autre."""
        if self.sequence:
            return self.sequence.pop(0)
        return self.mode

    def request_count(self) -> int:
        return len(self.requests)

    # ------------------------------------------------------------------
    def _payload_ok(self, body: str = "") -> dict[str, Any]:
        text = self.text_factory(body) if self.text_factory is not None else self.text
        return {
            "candidates": [
                {
                    "content": {"parts": [{"text": text}], "role": "model"},
                    "finishReason": self.finish_reason,
                }
            ],
            "usageMetadata": {
                "promptTokenCount": 120,
                "candidatesTokenCount": 80,
                "thoughtsTokenCount": 0,
                "totalTokenCount": 200,
            },
        }

    def _build_handler(self):
        server = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):  # silence
                pass

            def do_POST(self):
                length = int(self.headers.get("Content-Length", 0))
                body = self.rfile.read(length).decode("utf-8", errors="replace")
                server.requests.append({"path": self.path, "body": body})
                if server.delay:
                    time.sleep(server.delay)

                mode = server.next_mode()
                if mode == "ok":
                    return self._send(200, server._payload_ok(body))
                if mode == "max_tokens":
                    return self._send(
                        200,
                        {
                            "candidates": [
                                {
                                    "content": {
                                        "parts": [{"text": '[{"user_story_id": "US-01", "objec'}],
                                        "role": "model",
                                    },
                                    "finishReason": "MAX_TOKENS",
                                }
                            ]
                        },
                    )
                if mode == "safety":
                    return self._send(
                        200,
                        {
                            "candidates": [{"finishReason": "SAFETY", "content": {"parts": []}}],
                            "promptFeedback": {"blockReason": "SAFETY"},
                        },
                    )
                if mode == "empty":
                    return self._send(200, {"candidates": []})
                if mode == "schema_rejected":
                    return self._send(
                        400,
                        {
                            "error": {
                                "code": 400,
                                "status": "INVALID_ARGUMENT",
                                "message": (
                                    "Invalid JSON payload received. Unknown name "
                                    "\"response_schema\" at 'generation_config': Cannot find field."
                                ),
                            }
                        },
                    )
                if mode == "invalid_json":
                    return self._send_raw(200, b"{ceci n'est pas du json")
                if mode.startswith("http:"):
                    code = int(mode.split(":", 1)[1])
                    status, message = HTTP_ERRORS.get(code, ("UNKNOWN", "unknown error"))
                    return self._send(
                        code,
                        {"error": {"code": code, "message": message, "status": status}},
                    )
                return self._send(500, {"error": {"code": 500, "status": "INTERNAL"}})

            def _send(self, code: int, payload: dict[str, Any]) -> None:
                self._send_raw(code, json.dumps(payload).encode("utf-8"))

            def _send_raw(self, code: int, data: bytes) -> None:
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        return Handler
