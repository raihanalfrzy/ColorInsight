"""
ColorInsight — End-to-End Tests
Menggunakan pytest + Flask test client (tanpa Selenium).

Jalankan dengan:
    cd "/Users/raihanalfarizy/Desktop/Program PI"
    python -m pytest tests/ -v --tb=short
"""
import json
import pytest


# ════════════════════════════════════════════════════════════
# GRUP 1: Halaman & Routes
# ════════════════════════════════════════════════════════════

class TestHomepage:
    def test_homepage_loads(self, client):
        """GET / harus mengembalikan 200 dan konten HTML yang benar."""
        resp = client.get("/")
        assert resp.status_code == 200
        body = resp.data.decode("utf-8")
        # Pastikan elemen kunci ada di HTML
        assert "ColorInsight" in body
        assert "page-landing" in body
        assert "page-analisis" in body
        assert "page-hasil" in body

    def test_homepage_contains_rail_and_controls(self, client):
        """Rel atas, tombol menu ponsel, dan tombol tema harus ada."""
        body = client.get("/").data.decode("utf-8")
        assert 'class="rail"' in body
        assert 'id="nav-toggle"' in body
        assert 'id="theme-toggle"' in body
        assert 'id="nav-hasil"' in body

    def test_homepage_contains_developing_state(self, client):
        """Keadaan 'sedang mencetak' harus ada di lembar hasil."""
        body = client.get("/").data.decode("utf-8")
        assert 'id="result-skeleton"' in body
        assert 'id="result-content"' in body
        assert "Mencetak lembar" in body

    def test_homepage_contains_mobile_nav(self, client):
        """Menu ponsel harus ada dan menunjuk lembar yang sama."""
        body = client.get("/").data.decode("utf-8")
        assert 'id="mobile-nav"' in body
        assert 'data-page="landing"' in body
        assert 'data-page="analisis"' in body
        assert 'data-page="hasil"' in body

    def test_homepage_ai_status_shown(self, client):
        """Status AI harus ditampilkan di rel atas."""
        body = client.get("/").data.decode("utf-8")
        assert "AI siap" in body or "AI nonaktif" in body

    def test_homepage_exposes_upload_limit(self, client):
        """Batas unggah dikirim ke JS supaya berkas ditolak sebelum diunggah."""
        body = client.get("/").data.decode("utf-8")
        assert "MAX_UPLOAD_MB" in body
        assert "MAX_IMAGE_SIZE" in body


# ════════════════════════════════════════════════════════════
# GRUP 2: API Status
# ════════════════════════════════════════════════════════════

class TestApiStatus:
    def test_api_status_returns_200(self, client):
        """GET /api/status harus mengembalikan 200."""
        resp = client.get("/api/status")
        assert resp.status_code == 200

    def test_api_status_returns_json(self, client):
        """GET /api/status harus mengembalikan JSON valid dengan field yang benar."""
        resp = client.get("/api/status")
        data = json.loads(resp.data)
        assert "ai_enabled" in data
        assert "model" in data
        assert "version" in data
        assert isinstance(data["ai_enabled"], bool)

    def test_api_status_version(self, client):
        """Versi API harus sesuai."""
        resp = client.get("/api/status")
        data = json.loads(resp.data)
        assert data["version"] == "2.1"


# ════════════════════════════════════════════════════════════
# GRUP 3: API Analyze — Validasi Input
# ════════════════════════════════════════════════════════════

class TestApiAnalyze:
    def test_analyze_no_body_returns_400(self, client):
        """POST /api/analyze tanpa body harus mengembalikan 400."""
        resp = client.post(
            "/api/analyze",
            content_type="application/json",
            data=json.dumps({})
        )
        assert resp.status_code == 400
        data = json.loads(resp.data)
        assert "error" in data

    def test_analyze_missing_image_field_returns_400(self, client):
        """POST /api/analyze dengan body tapi tanpa field 'image' → 400."""
        resp = client.post(
            "/api/analyze",
            content_type="application/json",
            data=json.dumps({"wrong_field": "value"})
        )
        assert resp.status_code == 400

    def test_analyze_invalid_base64_returns_error(self, client):
        """POST /api/analyze dengan base64 tidak valid harus return error (400 atau 500)."""
        resp = client.post(
            "/api/analyze",
            content_type="application/json",
            data=json.dumps({"image": "data:image/jpeg;base64,INVALID_BASE64!!!"})
        )
        # Harus mengembalikan error (bukan 200 sukses)
        assert resp.status_code in (400, 500)
        data = json.loads(resp.data)
        assert "error" in data

    def test_analyze_with_tiny_image_is_rejected(self, client, dummy_1px_b64):
        """
        POST /api/analyze dengan gambar 1x1 piksel: tidak ada wajah, jadi 422.
        """
        resp = client.post(
            "/api/analyze",
            content_type="application/json",
            data=json.dumps({"image": dummy_1px_b64})
        )
        assert resp.status_code == 422
        assert json.loads(resp.data).get("code") == "no_face"

    def test_analyze_without_detected_face_is_rejected(self, client, dummy_face_b64):
        """Tanpa wajah, analisis harus ditolak — bukan menebak dari area tengah."""
        resp = client.post(
            "/api/analyze",
            content_type="application/json",
            data=json.dumps({"image": dummy_face_b64})
        )
        assert resp.status_code == 422
        data = json.loads(resp.data)
        assert data.get("code") == "no_face"
        assert "tidak terdeteksi" in data.get("error", "")

    def test_analyze_with_skin_colored_image(self, client, dummy_face_b64, fake_face):
        """
        POST /api/analyze dengan wajah terdeteksi (deteksi dipalsukan).
        Harus berhasil dengan season output yang valid.
        """
        resp = client.post(
            "/api/analyze",
            content_type="application/json",
            data=json.dumps({"image": dummy_face_b64})
        )
        assert resp.status_code == 200
        data = json.loads(resp.data)
        if resp.status_code == 200 and data.get("success"):
            season = data.get("season", {})
            assert season.get("key") in ("spring", "summer", "autumn", "winter")
            assert "name_id" in season
            assert "emoji" in season
            assert "best_colors" in season
            assert "avoid_colors" in season

            skin = data.get("skin_color", {})
            assert "hex" in skin
            assert "hsl" in skin

            classification = data.get("classification", {})
            assert "winner" in classification
            assert "scores" in classification
            scores = classification["scores"]
            for k in ("spring", "summer", "autumn", "winter"):
                assert k in scores


# ════════════════════════════════════════════════════════════
# GRUP 4: API Chat
# ════════════════════════════════════════════════════════════

class TestApiChat:
    def test_chat_without_message_returns_400(self, client):
        """POST /api/ai/chat dengan pesan kosong harus 400."""
        resp = client.post(
            "/api/ai/chat",
            content_type="application/json",
            data=json.dumps({"message": "", "history": []})
        )
        assert resp.status_code == 400

    def test_chat_with_message_returns_reply(self, client):
        """
        POST /api/ai/chat dengan pesan valid harus mengembalikan reply.
        Jika AI tidak aktif, reply berisi pesan ramah (bukan error crash).
        """
        resp = client.post(
            "/api/ai/chat",
            content_type="application/json",
            data=json.dumps({
                "message": "Halo, apa itu personal color?",
                "history": []
            })
        )
        assert resp.status_code == 200
        data = json.loads(resp.data)
        assert data.get("success") is True
        assert "reply" in data
        assert isinstance(data["reply"], str)
        assert len(data["reply"]) > 0

    def test_chat_history_accepted(self, client):
        """POST /api/ai/chat harus menerima riwayat chat tanpa error."""
        history = [
            {"role": "user", "content": "Saya tipe Spring"},
            {"role": "model", "content": "Wah keren! Spring sangat cerah."},
        ]
        resp = client.post(
            "/api/ai/chat",
            content_type="application/json",
            data=json.dumps({
                "message": "Warna apa yang cocok untuk saya?",
                "history": history
            })
        )
        assert resp.status_code == 200
        data = json.loads(resp.data)
        assert "reply" in data


# ════════════════════════════════════════════════════════════
# GRUP 5: API Export PDF
# ════════════════════════════════════════════════════════════

class TestApiExportPdf:
    def test_export_pdf_without_session_returns_400(self, app):
        """
        GET /api/export/pdf tanpa sesi analisis sebelumnya harus 400.
        Gunakan fresh client yang tidak memiliki sesi dari test sebelumnya.
        """
        # Gunakan client baru yang TIDAK berbagi sesi dengan test lain
        with app.test_client() as fresh_client:
            resp = fresh_client.get("/api/export/pdf")
            # Mungkin 400 (tanpa sesi) atau 200 (jika somehow ada sesi)
            # Tetapi kita tahu ini client baru jadi harus 400
            assert resp.status_code == 400
            data = json.loads(resp.data)
            assert "error" in data
            # Pesan error harus ramah dan informatif
            assert len(data["error"]) > 0

    def test_export_pdf_error_message_is_helpful(self, app):
        """Pesan error export PDF harus memberikan panduan kepada pengguna."""
        with app.test_client() as fresh_client:
            resp = fresh_client.get("/api/export/pdf")
            assert resp.status_code == 400
            data = json.loads(resp.data)
            # Pastikan pesan error mengandung kata panduan
            error_msg = data.get("error", "").lower()
            assert any(keyword in error_msg for keyword in [
                "analisis", "hasil", "session", "lakukan", "terlebih"
            ])


# ════════════════════════════════════════════════════════════
# GRUP 6: API AI Endpoints — Auth Guard
# ════════════════════════════════════════════════════════════

class TestApiAiGuard:
    """
    Test bahwa endpoint AI mengembalikan 403 yang tepat
    jika API key tidak dikonfigurasi.
    """

    def test_ai_style_without_api_key(self, client, dummy_face_b64):
        """POST /api/ai/style harus mengembalikan 403 jika AI tidak aktif."""
        import config
        original_key = config.GEMINI_API_KEY

        # Paksa AI nonaktif sementara
        config.GEMINI_API_KEY = "MASUKKAN_API_KEY_ANDA_DISINI"
        try:
            resp = client.post(
                "/api/ai/style",
                content_type="application/json",
                data=json.dumps({"image": dummy_face_b64})
            )
            assert resp.status_code == 403
            data = json.loads(resp.data)
            assert "error" in data
        finally:
            config.GEMINI_API_KEY = original_key

    def test_ai_outfit_without_api_key(self, client, dummy_face_b64):
        """POST /api/ai/outfit harus mengembalikan 403 jika AI tidak aktif."""
        import config
        original_key = config.GEMINI_API_KEY

        config.GEMINI_API_KEY = "MASUKKAN_API_KEY_ANDA_DISINI"
        try:
            resp = client.post(
                "/api/ai/outfit",
                content_type="application/json",
                data=json.dumps({"image": dummy_face_b64})
            )
            assert resp.status_code == 403
        finally:
            config.GEMINI_API_KEY = original_key

    def test_ai_makeup_without_api_key(self, client):
        """POST /api/ai/makeup harus mengembalikan 403 jika AI tidak aktif."""
        import config
        original_key = config.GEMINI_API_KEY

        config.GEMINI_API_KEY = "MASUKKAN_API_KEY_ANDA_DISINI"
        try:
            resp = client.post(
                "/api/ai/makeup",
                content_type="application/json",
                data=json.dumps({})
            )
            assert resp.status_code == 403
        finally:
            config.GEMINI_API_KEY = original_key


# ════════════════════════════════════════════════════════════
# GRUP 7: Response Headers & Content-Type
# ════════════════════════════════════════════════════════════

class TestResponseHeaders:
    def test_homepage_content_type_is_html(self, client):
        """Homepage harus mengembalikan Content-Type text/html."""
        resp = client.get("/")
        assert "text/html" in resp.content_type

    def test_api_status_content_type_is_json(self, client):
        """API status harus mengembalikan Content-Type application/json."""
        resp = client.get("/api/status")
        assert "application/json" in resp.content_type

    def test_analyze_response_content_type_is_json(self, client):
        """API analyze harus mengembalikan JSON bahkan saat error."""
        resp = client.post(
            "/api/analyze",
            content_type="application/json",
            data=json.dumps({})
        )
        assert "application/json" in resp.content_type
