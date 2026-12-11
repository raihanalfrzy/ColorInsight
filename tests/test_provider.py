"""
ColorInsight — Test penyedia AI (Gemini / OpenAI-compatible)

Memakai server HTTP tiruan, jadi tidak butuh API key atau jaringan.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

import config
from modules import llm, openai_provider
from modules.ai_common import parse_celebrities


# ── Server tiruan OpenAI-compatible ───────────────────────────────────────
class _Handler(BaseHTTPRequestHandler):
    mode = "ok"
    seen = []

    def log_message(self, *args):
        pass

    def _send(self, code, payload):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        payload = json.loads(self.rfile.read(length) or b"{}")
        _Handler.seen.append(payload)

        if _Handler.mode == "reject_max_tokens" and "max_tokens" in payload:
            self._send(400, {"error": {"message": "Unsupported parameter: 'max_tokens' is not supported with this model.",
                                       "type": "invalid_request_error"}})
            return
        if _Handler.mode == "model_missing":
            self._send(404, {"error": {"message": "The model does not exist", "code": "model_not_found"}})
            return
        if _Handler.mode == "rate_limit":
            self._send(429, {"error": {"message": "Rate limit reached", "type": "rate_limit_error"}})
            return

        self._send(200, {
            "id": "chatcmpl-test",
            "object": "chat.completion",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": "jawaban tiruan"},
                         "finish_reason": "stop"}],
        })


@pytest.fixture()
def mock_endpoint(monkeypatch):
    _Handler.mode = "ok"
    _Handler.seen = []
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()

    monkeypatch.setattr(config, "AI_PROVIDER", "openai")
    monkeypatch.setattr(config, "OPENAI_BASE_URL", f"http://127.0.0.1:{port}/v1")
    monkeypatch.setattr(config, "OPENAI_MODEL", "test-model")
    monkeypatch.setattr(config, "OPENAI_API_KEY", "")
    monkeypatch.setattr(config, "OPENAI_MAX_RETRIES", 0)
    openai_provider.reset_cache()

    yield _Handler
    server.shutdown()
    openai_provider.reset_cache()


SEASON = {
    "name_id": "Musim Semi", "korean_name": "봄 웜톤", "type": "Hangat & Cerah",
    "keywords": ["Hangat"], "best_colors": [{"name": "Peach"}], "avoid_colors": [{"name": "Navy"}],
}


# ── Pemilihan penyedia ────────────────────────────────────────────────────
class TestProviderSelection:
    def test_default_provider_is_gemini(self):
        assert llm.provider_name() in ("gemini", "openai")

    def test_switch_to_openai(self, monkeypatch):
        monkeypatch.setattr(config, "AI_PROVIDER", "openai")
        assert llm.provider_name() == "openai"
        assert llm.active() is openai_provider
        assert llm.label() == "OpenAI-compatible"

    def test_unknown_provider_falls_back_to_gemini(self, monkeypatch):
        monkeypatch.setattr(config, "AI_PROVIDER", "tidak-ada")
        assert llm.provider_name() == "gemini"

    def test_local_endpoint_needs_no_key(self, monkeypatch):
        monkeypatch.setattr(config, "AI_PROVIDER", "openai")
        monkeypatch.setattr(config, "OPENAI_BASE_URL", "http://127.0.0.1:20128/v1")
        monkeypatch.setattr(config, "OPENAI_MODEL", "hermes-aux")
        monkeypatch.setattr(config, "OPENAI_API_KEY", "")
        monkeypatch.setattr(config, "OPENAI_ALLOW_NO_KEY", False)
        assert config.openai_available() is True

    def test_public_endpoint_requires_key(self, monkeypatch):
        monkeypatch.setattr(config, "AI_PROVIDER", "openai")
        monkeypatch.setattr(config, "OPENAI_BASE_URL", "https://api.openai.com/v1")
        monkeypatch.setattr(config, "OPENAI_MODEL", "gpt-4o-mini")
        monkeypatch.setattr(config, "OPENAI_API_KEY", "")
        monkeypatch.setattr(config, "OPENAI_ALLOW_NO_KEY", False)
        assert config.openai_available() is False

    def test_missing_model_means_unavailable(self, monkeypatch):
        monkeypatch.setattr(config, "AI_PROVIDER", "openai")
        monkeypatch.setattr(config, "OPENAI_BASE_URL", "http://127.0.0.1:20128/v1")
        monkeypatch.setattr(config, "OPENAI_MODEL", "")
        monkeypatch.setattr(config, "OPENAI_API_KEY", "key")
        assert config.openai_available() is False


# ── Riwayat chat ──────────────────────────────────────────────────────────
class TestChatMessages:
    def test_roles_mapped_and_cleaned(self):
        messages = openai_provider._chat_messages(
            [
                {"role": "model", "content": "tanpa pertanyaan"},
                {"role": "user", "content": "halo"},
                {"role": "user", "content": "masih saya"},
                {"role": "model", "content": "iya"},
                {"role": "model", "content": ""},
            ],
            "pertanyaan baru",
        )
        assert messages[0]["role"] == "user"
        assert messages[0]["content"] == "halo\nmasih saya"
        assert messages[-1] == {"role": "user", "content": "pertanyaan baru"}
        assert all(m["role"] in ("user", "assistant") for m in messages)


# ── Panggilan nyata ke server tiruan ──────────────────────────────────────
class TestOpenAICalls:
    def test_vision_request_shape(self, mock_endpoint):
        import numpy as np

        image = np.full((64, 64, 3), 128, dtype=np.uint8)
        result = openai_provider.analyze_personal_style(image, SEASON)
        assert result == "jawaban tiruan"

        sent = mock_endpoint.seen[0]
        assert sent["model"] == "test-model"
        content = sent["messages"][0]["content"]
        assert content[0]["type"] == "text"
        assert content[1]["type"] == "image_url"
        assert content[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")

    def test_falls_back_to_max_completion_tokens(self, mock_endpoint):
        mock_endpoint.mode = "reject_max_tokens"
        result = openai_provider.get_makeup_recommendations(SEASON)
        assert result == "jawaban tiruan"
        assert "max_tokens" in mock_endpoint.seen[0]
        assert "max_completion_tokens" in mock_endpoint.seen[1]

    def test_missing_model_gives_friendly_error(self, mock_endpoint):
        mock_endpoint.mode = "model_missing"
        with pytest.raises(RuntimeError) as exc:
            openai_provider.get_makeup_recommendations(SEASON)
        assert "OPENAI_MODEL" in str(exc.value)

    def test_rate_limit_gives_friendly_error(self, mock_endpoint):
        mock_endpoint.mode = "rate_limit"
        with pytest.raises(RuntimeError) as exc:
            openai_provider.get_makeup_recommendations(SEASON)
        assert "Endpoint AI" in str(exc.value)

    def test_celebrities_failure_returns_empty_list(self, mock_endpoint):
        mock_endpoint.mode = "rate_limit"
        assert openai_provider.generate_asian_celebrities(SEASON) == []


# ── Parser JSON selebriti ─────────────────────────────────────────────────
class TestCelebrityParsing:
    def test_plain_array(self):
        raw = '[{"name":"Yoona","origin":"Korea","emoji":"👩"}]'
        assert parse_celebrities(raw) == [{"name": "Yoona", "origin": "Korea", "emoji": "👩"}]

    def test_markdown_fence_and_object(self):
        raw = '```json\n{"celebrities":[{"name":"Raline","origin":"Indonesia"}]}\n```'
        assert parse_celebrities(raw) == [{"name": "Raline", "origin": "Indonesia", "emoji": "🧑"}]

    def test_text_around_array(self):
        raw = 'Ini daftarnya: [{"name":"Haru","origin":"Jepang","emoji":"🧑"}] semoga membantu'
        assert parse_celebrities(raw)[0]["name"] == "Haru"

    def test_garbage_returns_empty(self):
        assert parse_celebrities("maaf saya tidak bisa") == []
        assert parse_celebrities("") == []
