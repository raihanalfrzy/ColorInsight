"""
ColorInsight — Konfigurasi Aplikasi

Semua nilai sensitif dibaca dari environment (.env), TIDAK di-hardcode.
Setup: salin .env.example menjadi .env, lalu isi kunci API Gemini.
"""

import os

from dotenv import load_dotenv

# Root project (dipakai untuk path cache yang bisa ditulis saat runtime).
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# .env di root project (tidak ikut ter-commit — lihat .gitignore)
load_dotenv(os.path.join(BASE_DIR, ".env"))

# Nilai placeholder lama, dipakai untuk mendeteksi config yang belum diisi.
PLACEHOLDER_API_KEY = "MASUKKAN_API_KEY_ANDA_DISINI"


def _env_str(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_list(name: str, default: list[str]) -> list[str]:
    raw = os.environ.get(name)
    if not raw:
        return list(default)
    return [item.strip() for item in raw.split(",") if item.strip()]


# ── Penyedia AI ────────────────────────────────────────────
# "gemini"  = Google Gemini lewat SDK resmi google-genai (default)
# "openai"  = endpoint apa pun yang OpenAI-compatible: OpenAI, OpenRouter,
#             9router, Ollama, LM Studio, llama.cpp server, vLLM.
AI_PROVIDER = _env_str("AI_PROVIDER", "gemini").lower()

# ── Endpoint OpenAI-compatible (dipakai kalau AI_PROVIDER=openai) ──
# Contoh lokal:   OPENAI_BASE_URL=http://127.0.0.1:20128/v1   (9router)
#                 OPENAI_BASE_URL=http://127.0.0.1:11434/v1   (Ollama)
# Contoh cloud:   OPENAI_BASE_URL=https://openrouter.ai/api/v1
OPENAI_BASE_URL = _env_str("OPENAI_BASE_URL", "")
OPENAI_API_KEY = _env_str("OPENAI_API_KEY", "").strip()
OPENAI_MODEL = _env_str("OPENAI_MODEL", "")
OPENAI_MAX_RETRIES = _env_int("OPENAI_MAX_RETRIES", 2)
OPENAI_TIMEOUT = _env_int("OPENAI_TIMEOUT", 60)
# Endpoint lokal (loopback / IP privat) boleh tanpa API key.
OPENAI_ALLOW_NO_KEY = _env_bool("OPENAI_ALLOW_NO_KEY", False)

# ── Gemini AI ──────────────────────────────────────────────
# Dapatkan API key gratis di: https://aistudio.google.com/apikey
# PERHATIAN: jangan pernah menulis API key langsung di file ini — sudah pernah
# terjadi, dan key-nya otomatis dicabut Google karena terdeteksi bocor di GitHub.
GEMINI_API_KEY = _env_str("GEMINI_API_KEY", "")

# Urutan preferensi model. Model pertama yang BENAR-BENAR tersedia di akun
# kamu (dicek lewat client.models.list()) yang dipakai — jadi daftar ini tidak
# "basi" saat Google menutup model lama.
GEMINI_MODEL_PREFERENCES = _env_list(
    "GEMINI_MODEL_PREFERENCES",
    [
        "gemini-4-hydrogen",      # free tier, model default terbaru
        "gemini-3.8-flash",       # free tier, generasi sebelumnya
        "gemini-3.5-flash-lite",  # paling murah / cepat
        "gemini-3.1-flash-lite",
        "gemini-2.5-flash-lite",  # legacy, masih disajikan
    ],
)

# Opsional: paksa satu model tertentu (kosongkan untuk auto-resolve).
GEMINI_MODEL = _env_str("GEMINI_MODEL", GEMINI_MODEL_PREFERENCES[0])

GEMINI_MAX_RETRIES = _env_int("GEMINI_MAX_RETRIES", 2)

# ── Server ─────────────────────────────────────────────────
HOST = _env_str("HOST", "0.0.0.0")
PORT = _env_int("PORT", 5051)

# Debug TIDAK boleh aktif saat hosting: membocorkan source dan mematikan
# proteksi. Nyalakan manual saat development dengan DEBUG=1.
DEBUG = _env_bool("DEBUG", False)

# Secret key Flask. Kalau kosong, dipakai key acak per proses (session hilang
# setiap restart). Saat hosting isi dengan string acak panjang yang tetap.
SECRET_KEY = _env_str("FLASK_SECRET_KEY", "")

# Origin yang diizinkan untuk CORS, dipisah koma. Default: hanya same-origin.
CORS_ORIGINS = _env_list("CORS_ORIGINS", [])

# Batas ukuran body request (base64 foto). 8 MB cukup untuk foto 1024px.
MAX_CONTENT_LENGTH_MB = _env_int("MAX_CONTENT_LENGTH_MB", 8)

# Jalankan dev server dengan HTTPS adhoc (butuh pyOpenSSL). Hanya untuk uji
# kamera dari HP di jaringan lokal. Saat hosting, TLS diurus reverse proxy.
SSL_ADHOC = _env_bool("SSL_ADHOC", False)

# ── Guard rails AI ─────────────────────────────────────────
# Batas panjang pesan chat (kendali biaya + cegah prompt stuffing).
CHAT_MAX_CHARS = _env_int("CHAT_MAX_CHARS", 800)
# Matikan hanya kalau benar-benar perlu (mis. debugging prompt).
GUARDRAILS_ENABLED = _env_bool("GUARDRAILS_ENABLED", True)

# Jumlah maksimum hasil analisis yang disimpan di memory server.
RESULT_STORE_MAX = _env_int("RESULT_STORE_MAX", 200)
# Batas total memori store (MB). Hasil menyimpan gambar anotasi + foto sumber
# kecil, jadi batas jumlah entri saja bisa berarti ratusan MB.
RESULT_STORE_MAX_BYTES = _env_int("RESULT_STORE_MAX_BYTES", 96)

# ── Analisis Warna ─────────────────────────────────────────
# Interval real-time (detik) — dikirim ke frontend lewat template.
REALTIME_INTERVAL = _env_int("REALTIME_INTERVAL", 3)

# Ukuran maksimum gambar yang diproses (px)
MAX_IMAGE_SIZE = _env_int("MAX_IMAGE_SIZE", 1024)


def _host_is_local(url: str) -> bool:
    """True kalau URL menunjuk ke localhost / IP privat."""
    import ipaddress
    from urllib.parse import urlsplit

    try:
        host = (urlsplit(url).hostname or "").lower()
    except ValueError:
        return False
    if not host:
        return False
    # Nama host yang hanya bermakna di dalam host/container ini.
    local_names = {
        "localhost", "127.0.0.1", "::1", "0.0.0.0",
        "host.docker.internal", "gateway.docker.internal", "host.containers.internal",
    }
    if host in local_names or host.endswith((".local", ".internal", ".localhost")):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False  # nama domain publik (api.openai.com, openrouter.ai) → wajib API key
    return ip.is_loopback or ip.is_private or ip.is_link_local


def gemini_available() -> bool:
    """True jika API key Gemini sudah diisi dengan nilai yang wajar."""
    api_key = GEMINI_API_KEY
    return bool(api_key) and api_key != PLACEHOLDER_API_KEY and len(api_key) > 20


def openai_available() -> bool:
    """True jika endpoint OpenAI-compatible sudah dikonfigurasi."""
    if not OPENAI_BASE_URL or not OPENAI_MODEL:
        return False
    if OPENAI_API_KEY:
        return True
    return OPENAI_ALLOW_NO_KEY or _host_is_local(OPENAI_BASE_URL)


def ai_available() -> bool:
    """True jika penyedia AI yang aktif siap dipakai."""
    return openai_available() if AI_PROVIDER == "openai" else gemini_available()

# ── Pembatas laju per IP ───────────────────────────────────
# Kuota penyedia AI dihitung per kunci/proyek, bukan per pengunjung — tanpa
# pembatas, satu orang yang menekan tombol berulang menghabiskan jatah semua
# orang. Nilai = permintaan per menit, sekaligus kapasitas burst.
# /api/analyze lebih longgar karena mode real-time mengirim frame tiap 3 detik.
RATE_LIMIT_ENABLED = _env_bool("RATE_LIMIT_ENABLED", True)
RATE_LIMIT_ANALYZE_PER_MIN = _env_int("RATE_LIMIT_ANALYZE_PER_MIN", 40)
RATE_LIMIT_AI_VISION_PER_MIN = _env_int("RATE_LIMIT_AI_VISION_PER_MIN", 6)
RATE_LIMIT_AI_TEXT_PER_MIN = _env_int("RATE_LIMIT_AI_TEXT_PER_MIN", 10)
RATE_LIMIT_AI_CHAT_PER_MIN = _env_int("RATE_LIMIT_AI_CHAT_PER_MIN", 20)
RATE_LIMIT_CELEBRITY_PER_MIN = _env_int("RATE_LIMIT_CELEBRITY_PER_MIN", 60)

# Jumlah proxy tepercaya di depan aplikasi (Caddy lokal = 1). 0 = jangan
# percaya X-Forwarded-For sama sekali, karena klien bisa memalsukannya.
TRUSTED_PROXY_HOPS = _env_int("TRUSTED_PROXY_HOPS", 1)

# Batas ukuran file yang diterima UI, dalam MB. Dipakai frontend untuk menolak
# file SEBELUM diunggah, jadi angkanya harus <= MAX_CONTENT_LENGTH_MB
# (base64 membengkak ~33%, dan body request dihitung setelah pembengkakan itu).
MAX_UPLOAD_MB = _env_int("MAX_UPLOAD_MB", 5)

# ── Foto selebriti ────────────────────────────────────────
# Foto diambil dari Wikipedia/Wikimedia (lisensi bebas) saat runtime, lalu
# disimpan di cache supaya tidak memanggil Wikipedia tiap kali halaman dibuka.
CELEBRITY_PHOTOS = _env_bool("CELEBRITY_PHOTOS", True)
CELEBRITY_CACHE_DIR = _env_str("CELEBRITY_CACHE_DIR", os.path.join(BASE_DIR, "var", "celebrity-cache"))
CELEBRITY_CACHE_DAYS = _env_int("CELEBRITY_CACHE_DAYS", 30)
# Batas waktu satu permintaan ke Wikipedia (detik) — jangan sampai halaman
# menggantung karena Wikipedia lambat.
CELEBRITY_TIMEOUT = _env_int("CELEBRITY_TIMEOUT", 6)
