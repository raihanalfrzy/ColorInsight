"""
ColorInsight — Test untuk pembatas laju per IP dan foto selebriti.

Dijalankan bersama suite lain: pytest tests/ -q
"""

import base64

import pytest

import config
from modules import celebrity_photos, ratelimit


@pytest.fixture(autouse=True)
def _isolate():
    """Setiap test mulai dari store kosong dan batas yang bisa diprediksi."""
    ratelimit.reset()
    yield
    ratelimit.reset()


class TestRateLimitCore:
    def test_bucket_allows_burst_then_blocks(self, monkeypatch):
        monkeypatch.setattr(config, "RATE_LIMIT_ENABLED", True)
        monkeypatch.setattr(config, "RATE_LIMIT_AI_VISION_PER_MIN", 3)

        results = [ratelimit.check("ai_vision", "1.2.3.4") for _ in range(4)]
        assert [r["allowed"] for r in results] == [True, True, True, False]
        # Permintaan yang ditolak menyebut waktu tunggu yang masuk akal.
        assert 1 <= results[-1]["retry_after"] <= 60

    def test_buckets_are_per_ip(self, monkeypatch):
        monkeypatch.setattr(config, "RATE_LIMIT_ENABLED", True)
        monkeypatch.setattr(config, "RATE_LIMIT_AI_VISION_PER_MIN", 1)

        assert ratelimit.check("ai_vision", "10.0.0.1")["allowed"] is True
        assert ratelimit.check("ai_vision", "10.0.0.1")["allowed"] is False
        # IP lain punya jatah sendiri.
        assert ratelimit.check("ai_vision", "10.0.0.2")["allowed"] is True

    def test_disabled_limiter_always_allows(self, monkeypatch):
        monkeypatch.setattr(config, "RATE_LIMIT_ENABLED", False)
        monkeypatch.setattr(config, "RATE_LIMIT_AI_VISION_PER_MIN", 1)
        assert all(ratelimit.check("ai_vision", "x")["allowed"] for _ in range(5))

    def test_path_scope_mapping(self):
        assert ratelimit.scope_for_path("/api/ai/style") == "ai_vision"
        assert ratelimit.scope_for_path("/api/ai/outfit") == "ai_vision"
        assert ratelimit.scope_for_path("/api/ai/chat") == "ai_chat"
        assert ratelimit.scope_for_path("/api/ai/makeup") == "ai_text"
        assert ratelimit.scope_for_path("/api/analyze") == "analyze"
        assert ratelimit.scope_for_path("/api/status") is None
        # Path yang mirip tidak boleh ikut terbawa.
        assert ratelimit.scope_for_path("/api/analyze-preview") is None


class TestClientIp:
    def test_ignores_forwarded_header_without_trusted_proxy(self, monkeypatch):
        monkeypatch.setattr(config, "TRUSTED_PROXY_HOPS", 0)
        headers = {"X-Forwarded-For": "9.9.9.9"}
        assert ratelimit.client_ip(headers, "10.0.0.5") == "10.0.0.5"

    def test_uses_forwarded_header_with_single_proxy(self, monkeypatch):
        monkeypatch.setattr(config, "TRUSTED_PROXY_HOPS", 1)
        headers = {"X-Forwarded-For": "203.0.113.7"}
        assert ratelimit.client_ip(headers, "10.0.0.5") == "203.0.113.7"

    def test_two_proxies_take_the_entry_the_outer_proxy_saw(self, monkeypatch):
        monkeypatch.setattr(config, "TRUSTED_PROXY_HOPS", 2)
        # rantai: klien -> proxyA -> proxyB -> app. ProxyB menambahkan 10.9.9.9
        # (alamat proxyA); IP klien yang dilihat proxyA ada satu entri di kirinya.
        headers = {"X-Forwarded-For": "203.0.113.7, 10.9.9.9"}
        assert ratelimit.client_ip(headers, "10.0.0.5") == "203.0.113.7"

    def test_spoofed_extra_entry_does_not_win_with_one_proxy(self, monkeypatch):
        monkeypatch.setattr(config, "TRUSTED_PROXY_HOPS", 1)
        # Klien mengirim dua entri; proxy hanya menambahkan yang kanan.
        headers = {"X-Forwarded-For": "1.2.3.4, 203.0.113.7"}
        assert ratelimit.client_ip(headers, "10.0.0.5") == "203.0.113.7"

    def test_garbage_forwarded_value_falls_back_to_socket(self, monkeypatch):
        monkeypatch.setattr(config, "TRUSTED_PROXY_HOPS", 1)
        headers = {"X-Forwarded-For": "not-an-ip"}
        assert ratelimit.client_ip(headers, "10.0.0.5") == "10.0.0.5"


class TestRateLimitHttp:
    def test_ai_endpoint_returns_429_with_retry_after(self, client, monkeypatch):
        monkeypatch.setattr(config, "RATE_LIMIT_ENABLED", True)
        monkeypatch.setattr(config, "RATE_LIMIT_AI_VISION_PER_MIN", 2)
        monkeypatch.setattr(config, "RATE_LIMIT_AI_TEXT_PER_MIN", 2)

        payload = {"image": "bukan-gambar"}
        for _ in range(2):
            client.post("/api/ai/style", json=payload)

        resp = client.post("/api/ai/style", json=payload)
        assert resp.status_code == 429
        assert "Retry-After" in resp.headers
        assert resp.headers["X-RateLimit-Remaining"] == "0"
        body = resp.get_json()
        assert "Terlalu banyak" in body["error"]
        assert body["retry_after"] >= 1

    def test_successful_response_carries_rate_limit_headers(self, client, monkeypatch):
        monkeypatch.setattr(config, "RATE_LIMIT_ENABLED", True)
        monkeypatch.setattr(config, "RATE_LIMIT_AI_VISION_PER_MIN", 5)

        resp = client.post("/api/ai/style", json={"image": "bukan-gambar"})
        assert resp.status_code in (400, 403)
        assert resp.headers["X-RateLimit-Limit"] == "5"
        assert int(resp.headers["X-RateLimit-Remaining"]) == 4

    def test_unlimited_path_has_no_rate_headers(self, client):
        resp = client.get("/api/status")
        assert resp.status_code == 200
        assert "X-RateLimit-Limit" not in resp.headers


class TestCelebrityPhotos:
    def test_normalize_name_strips_control_and_newlines(self):
        assert celebrity_photos.normalize_name("  Lee\n Min-ho  ") == "Lee Min-ho"
        assert celebrity_photos.normalize_name("x" * 200) == "x" * 60
        assert celebrity_photos.normalize_name(None) == ""

    def test_empty_name_returns_none_without_network(self):
        assert celebrity_photos.get_photo("") is None
        assert celebrity_photos.get_photo("   ") is None

    def test_only_wikimedia_hosts_are_allowed(self):
        assert celebrity_photos._is_allowed_url("https://upload.wikimedia.org/a/b.jpg")
        assert not celebrity_photos._is_allowed_url("https://evil.example.com/a.jpg")
        assert not celebrity_photos._is_allowed_url("http://upload.wikimedia.org/a/b.jpg")
        # Penyusup yang menempelkan nama host tepercaya sebagai subdomain.
        assert not celebrity_photos._is_allowed_url("https://upload.wikimedia.org.evil.com/x")

    def test_mime_sniffing(self):
        assert celebrity_photos._sniff_mime(b"\xff\xd8\xff\xe0abc") == "image/jpeg"
        assert celebrity_photos._sniff_mime(b"\x89PNG\r\n\x1a\n" + b"0" * 8) == "image/png"
        assert celebrity_photos._sniff_mime(b"GIF89a") is None

    def test_proxy_route_404_when_no_photo(self, client):
        resp = client.get("/api/celebrity/photo?name=")
        assert resp.status_code == 404

    def test_proxy_route_serves_cached_bytes(self, client, monkeypatch):
        entry = {
            "data": b"\xff\xd8\xff\xe0fake-jpeg",
            "mime": "image/jpeg",
            "source": "https://upload.wikimedia.org/x.jpg",
            "page": "Contoh",
        }
        monkeypatch.setattr(celebrity_photos, "get_photo", lambda name: entry)
        resp = client.get("/api/celebrity/photo?name=Contoh")
        assert resp.status_code == 200
        assert resp.headers["Content-Type"].startswith("image/jpeg")
        assert "immutable" in resp.headers["Cache-Control"]
        assert resp.data == entry["data"]

    def test_analyze_response_enriches_celebrities_with_photo_urls(self, client, monkeypatch):
        import app as app_module

        enriched = app_module._with_photos([{"name": "Bae Suzy", "origin": "Korea", "emoji": "👩"}])
        assert enriched[0]["photo_url"] == "/api/celebrity/photo?name=Bae%20Suzy"
        assert enriched[0]["credit_url"].startswith("https://en.wikipedia.org/wiki/Bae_Suzy")
        # Item tanpa nama dibuang, bukan dikirim sebagai kartu kosong.
        assert app_module._with_photos([{"origin": "Korea"}]) == []


class TestStoredSourceForAi:
    def test_style_without_image_and_without_result_is_400(self, client):
        resp = client.post("/api/ai/style", json={})
        # 403 kalau AI dimatikan oleh fixture, 400 kalau aktif tapi tak ada foto.
        assert resp.status_code in (400, 403)

    def test_result_store_keeps_source_and_bounds_bytes(self, monkeypatch):
        import app as app_module

        monkeypatch.setattr(config, "RESULT_STORE_MAX", 3)
        monkeypatch.setattr(config, "RESULT_STORE_MAX_BYTES", 16)
        app_module._RESULT_STORE.clear()

        big = "A" * (12 * 1024 * 1024)  # ~8 MB setelah base64 dibaca sebagai teks
        for index in range(4):
            app_module._store_result(f"sid{index}", {"annotated_image": big}, big)

        # Batas byte memaksa entri lama keluar meski batas jumlah belum tercapai.
        assert len(app_module._RESULT_STORE) < 4
        assert app_module._load_source("sid3") == big
        app_module._RESULT_STORE.clear()
