"""
ColorInsight — Test Regresi

Mengunci perbaikan yang dilakukan saat audit kode:
  - klasifikasi personal color deterministik (dulu pakai random)
  - tidak ada model Gemini usang yang di-hardcode (gemini-1.5 / gemini-2.0)
  - input gambar tidak valid ditolak 400, bukan 500
  - payload kebesaran ditolak 413
  - konfigurasi frontend ikut dari config.py
  - export PDF tetap jalan setelah analisis
"""

import base64
import json
from io import BytesIO

import pytest
from PIL import Image

import config
from modules import gemini_ai
from modules.color_classifier import classify_personal_color
from modules.face_analysis import decode_base64_image


# ── Klasifikasi ────────────────────────────────────────────────────────────
class TestClassifierDeterministic:
    def test_same_input_same_output(self):
        """Input identik harus selalu memberi hasil identik (dulu bisa berubah)."""
        results = [classify_personal_color(22.5, 35.0, 62.0) for _ in range(25)]
        first = results[0]
        assert all(r == first for r in results), "klasifikasi masih non-deterministik"

    @pytest.mark.parametrize("h,s,l", [
        (0, 10, 30), (5, 80, 85), (12, 30, 60), (20, 45, 70),
        (30, 25, 50), (38, 60, 40), (45, 15, 65), (52, 70, 75), (340, 40, 45),
    ])
    def test_scores_always_sum_to_100(self, h, s, l):
        result = classify_personal_color(h, s, l)
        assert result["winner"] in ("spring", "summer", "autumn", "winter")
        assert sum(result["scores"].values()) == 100
        assert all(v >= 0 for v in result["scores"].values())

    def test_warm_and_cool_are_exclusive(self):
        """
        Hue 10-45° dianggap hangat. Sebelumnya hue 10-12° bisa masuk dua-duanya
        sehingga Spring dan Winter sama-sama dapat skor dasar.
        """
        for hue in (10, 11, 12, 13, 14, 15):
            scores = classify_personal_color(hue, 60, 40)["scores"]
            base = [k for k, v in scores.items() if v >= 40]
            assert len(base) == 1, f"hue {hue} memberi skor dasar ke {base}"


# ── Konfigurasi model Gemini ───────────────────────────────────────────────
class TestGeminiConfig:
    def test_no_deprecated_model_names(self):
        """Model yang sudah ditutup Google tidak boleh jadi default lagi."""
        joined = " ".join(config.GEMINI_MODEL_PREFERENCES).lower()
        for dead in ("gemini-1.5", "gemini-2.0", "gemini-pro-vision"):
            assert dead not in joined

    def test_available_models_falls_back_without_client(self):
        """Tanpa API key, resolve model tetap mengembalikan daftar preferensi."""
        gemini_ai.reset_cache()
        models = gemini_ai.available_models()
        assert models, "daftar model kosong"
        assert models[0] in config.GEMINI_MODEL_PREFERENCES

    def test_response_text_handles_blocked_candidate(self):
        """Respons tanpa teks (diblokir filter) tidak boleh melempar exception."""
        class FakeResponse:
            text = None
            candidates = []

        assert gemini_ai._response_text(FakeResponse()) == ""

    def test_chat_history_is_sanitized(self):
        """Riwayat chat dibersihkan: kosong dibuang, diawali user, digabung."""
        contents = gemini_ai._chat_contents(
            [
                {"role": "model", "content": "tanpa pertanyaan"},
                {"role": "user", "content": "halo"},
                {"role": "user", "content": "masih saya"},
                {"role": "model", "content": "iya"},
                {"role": "model", "content": ""},
            ],
            "pertanyaan baru",
        )
        roles = [c.role for c in contents]
        assert roles[0] == "user"
        assert roles[-1] == "user"
        assert all(role in ("user", "model") for role in roles)
        assert contents[0].parts[0].text == "halo\nmasih saya"


# ── API ────────────────────────────────────────────────────────────────────
class TestApiGuards:
    def test_invalid_base64_returns_400(self, client):
        resp = client.post(
            "/api/analyze",
            content_type="application/json",
            data=json.dumps({"image": "bukan-gambar-sama-sekali"}),
        )
        assert resp.status_code == 400
        assert "error" in json.loads(resp.data)

    def test_non_string_image_returns_400(self, client):
        resp = client.post(
            "/api/analyze",
            content_type="application/json",
            data=json.dumps({"image": {"bukan": "string"}}),
        )
        assert resp.status_code == 400

    def test_oversized_payload_returns_413(self, client):
        huge = "A" * (config.MAX_CONTENT_LENGTH_MB * 1024 * 1024 + 1024)
        resp = client.post(
            "/api/analyze",
            content_type="application/json",
            data=json.dumps({"image": huge}),
        )
        assert resp.status_code == 413
        assert "error" in json.loads(resp.data)

    def test_status_reports_model_name(self, client):
        data = json.loads(client.get("/api/status").data)
        assert isinstance(data["model"], str) and data["model"]


# ── Frontend config wiring ─────────────────────────────────────────────────
class TestFrontendConfig:
    def test_realtime_interval_injected(self, client):
        body = client.get("/").data.decode("utf-8")
        assert f"window.REALTIME_INTERVAL_MS = {config.REALTIME_INTERVAL * 1000}" in body

    def test_ai_flag_injected(self, client):
        body = client.get("/").data.decode("utf-8")
        assert "window.AI_ENABLED" in body


# ── Export PDF ─────────────────────────────────────────────────────────────
class TestExportPdfAfterAnalyze:
    def test_pdf_download_after_analysis(self, client, dummy_face_b64, fake_face):
        analyze = client.post(
            "/api/analyze",
            content_type="application/json",
            data=json.dumps({"image": dummy_face_b64}),
        )
        assert analyze.status_code == 200

        resp = client.get("/api/export/pdf")
        assert resp.status_code == 200
        assert resp.headers["Content-Type"] == "application/pdf"
        assert resp.data[:4] == b"%PDF"

# ── Dekode gambar ──────────────────────────────────────────────────────────
class TestImageDecoding:
    def test_exif_orientation_is_applied(self):
        """Foto ponsel portrait menyimpan rotasi di EXIF, bukan di piksel.

        Tanpa exif_transpose, Haar menerima wajah dalam posisi miring dan tidak
        mendeteksi apa pun — padahal foto di layar terlihat tegak.
        """
        src = Image.new("RGB", (60, 40), (200, 170, 140))
        exif = src.getexif()
        exif[274] = 6  # Orientation: putar 90°
        buf = BytesIO()
        src.save(buf, "JPEG", exif=exif)

        bgr = decode_base64_image(
            "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
        )
        assert bgr.shape[:2] == (60, 40)  # tinggi 60, lebar 40: sudah diputar
