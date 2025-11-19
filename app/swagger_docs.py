from typing import Any, List

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi


def _websocket_catalog() -> List[dict[str, Any]]:
    """Return manual documentation for WebSocket channels."""

    return [
        {
            "path": "/ws/live/{session_id}",
            "summary": "Real-time recitation channel (legacy)",
            "description": "Accepts binary PCM16 or JSON audio chunks and emits partial transcripts, word alignments, and heartbeat acknowledgements.",
            "usage": "1) Call POST /live/start/... to obtain sessionId. 2) Connect to ws://<host>/ws/live/{session_id}?token=<jwt>. 3) Send a `connect` message once, then stream `audio_chunk` messages or raw PCM bytes. 4) Listen for `partial_transcript` and `transcript_result` updates.",
            "messages": {
                "ingress": [
                    {"type": "connect", "payload": {"session_id": "string"}},
                    {
                        "type": "audio_chunk",
                        "payload": {
                            "audio_data": "base64-encoded PCM16",
                            "surah": "optional int",
                            "ayah": "optional int",
                        },
                    },
                    {"type": "heartbeat", "payload": {}},
                ],
                "egress": [
                    {"type": "partial_transcript", "payload": {"transcript": "string"}},
                    {"type": "transcript_result", "payload": {"results": "word[]"}},
                    {"type": "heartbeat_ack", "payload": {"timestamp": "float"}},
                ],
            },
            "examples": {
                "connect": {"type": "connect", "payload": {"session_id": "session_170000"}},
                "audio_chunk": {
                    "type": "audio_chunk",
                    "payload": {
                        "audio_data": "UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0YQAAAA==",
                        "surah": 36,
                        "ayah": 5,
                    },
                },
                "partial_transcript": {
                    "type": "partial_transcript",
                    "transcript": "يسٓ",
                },
            },
        },
        {
            "path": "/ws/recite",
            "summary": "Production recitation channel",
            "description": "Streams 1.5s PCM chunks, performs audio-quality checks, Whisper ASR, tartib tracking, and per-word scoring.",
            "usage": "1) POST /live/start to create a session. 2) Connect to ws://<host>/ws/recite?token=<jwt>. 3) Send a `start` message identifying the surah/ayah, then push `audio` messages (base64 PCM16) every ~1.5s. 4) Consume `word_feedback`, `progress`, and `completed` events for UI.",
            "messages": {
                "ingress": [
                    {"type": "start", "payload": {"surah": "int", "ayah": "int"}},
                    {"type": "audio", "payload": {"chunk": "base64 PCM16", "sequence": "int"}},
                    {"type": "heartbeat", "payload": {}},
                ],
                "egress": [
                    {"type": "word_feedback", "payload": {"ayah": "int", "word_index": "int", "status": "matched|mismatched|close"}},
                    {"type": "progress", "payload": {"verse_status_map": "object"}},
                    {"type": "completed", "payload": {"message": "string"}},
                ],
            },
            "examples": {
                "start": {"type": "start", "payload": {"surah": 1, "ayah": 1}},
                "audio": {
                    "type": "audio",
                    "payload": {
                        "chunk": "UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0YQAAAA==",
                        "sequence": 12,
                    },
                },
                "word_feedback": {
                    "type": "word_feedback",
                    "payload": {
                        "ayah": 1,
                        "word_index": 0,
                        "expected_word": "الحمد",
                        "transcribed_word": "الحمد",
                        "status": "matched",
                        "similarity": 0.94,
                    },
                },
            },
        },
        {
            "path": "/ws/mushaf",
            "summary": "Mushaf sliding pages channel",
            "description": "Provides Tarteel-style swipe navigation with word verification per mushaf page.",
            "usage": "1) Connect to ws://<host>/ws/mushaf. 2) Send `load_page` to retrieve a specific Mushaf page. 3) For each highlighted word, send `verify_word` with recorded audio to receive immediate correctness feedback.",
            "messages": {
                "ingress": [
                    {"type": "load_page", "payload": {"page": "int"}},
                    {"type": "verify_word", "payload": {"word_id": "int", "audio": "base64"}},
                ],
                "egress": [
                    {"type": "page_payload", "payload": {"lines": "line[]"}},
                    {"type": "word_status", "payload": {"word_id": "int", "status": "correct|incorrect"}},
                ],
            },
            "examples": {
                "load_page": {"type": "load_page", "payload": {"page": 12}},
                "page_payload": {
                    "type": "page_payload",
                    "payload": {"lines": "<see /api/mushaf/page>"},
                },
                "word_status": {
                    "type": "word_status",
                    "payload": {"word_id": 1001, "status": "correct"},
                },
            },
        },
    ]


def get_websocket_catalog() -> List[dict[str, Any]]:
    """Expose the WebSocket catalog for reuse in REST responses."""

    return _websocket_catalog()


def setup_custom_openapi(app: FastAPI) -> None:
    """Attach a custom OpenAPI generator with richer metadata and tags."""

    def custom_openapi() -> dict[str, Any]:
        if app.openapi_schema:
            return app.openapi_schema

        openapi_schema = get_openapi(
            title="Qurani Recitation Platform API",
            version="1.0.0",
            description=(
                "Endpoints for managing live Qur'an recitation sessions, audio streaming, "
                "and Mushaf navigation. WebSocket channels are documented under the "
                "`x-websocket-catalog` extension."
            ),
            routes=app.routes,
        )

        openapi_schema["tags"] = [
            {"name": "Health", "description": "Service readiness and runtime metadata"},
            {"name": "Sessions", "description": "Session lifecycle management"},
            {"name": "Streaming", "description": "Legacy REST helpers for streaming clients"},
            {"name": "Mushaf", "description": "Mushaf page retrieval and navigation"},
        ]

        openapi_schema.setdefault("info", {}).update(
            {
                "contact": {
                    "name": "Qurani Engineering",
                    "email": "backend@qurani.local",
                },
                "license": {"name": "Proprietary"},
            }
        )

        openapi_schema["x-websocket-catalog"] = get_websocket_catalog()

        app.openapi_schema = openapi_schema
        return app.openapi_schema

    app.openapi = custom_openapi
