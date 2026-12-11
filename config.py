"""
ColorInsight — Konfigurasi Aplikasi Python
"""

# ── Gemini AI ──────────────────────────────────────────────
# Dapatkan API key gratis di: https://aistudio.google.com/apikey
GEMINI_API_KEY = "AIzaSyB3gcLBMyOMxJWRCNAfVAoO83qvkXx1QZI"

# Model utama — gemini-1.5-flash memiliki kuota free tier lebih besar:
# Free tier: 15 req/menit, 1.500 req/hari, 1 juta token/menit
# Daftar fallback (dicoba berurutan jika model sebelumnya kena rate limit):
GEMINI_MODEL  = "gemini-1.5-flash"
GEMINI_MODELS = ["gemini-1.5-flash", "gemini-2.0-flash-lite", "gemini-1.5-flash-8b"]

# ── Server ─────────────────────────────────────────────────
HOST  = "0.0.0.0"
PORT  = 5051
DEBUG = True

# ── Analisis Warna ─────────────────────────────────────────
# Interval real-time (detik)
REALTIME_INTERVAL = 3

# Ukuran maksimum gambar yang diproses (px)
MAX_IMAGE_SIZE = 1024
