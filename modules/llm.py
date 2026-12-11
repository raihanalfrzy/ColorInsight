"""
ColorInsight — Pemilih penyedia AI

Satu-satunya modul yang dipakai app.py. Meneruskan panggilan ke penyedia yang
aktif sesuai AI_PROVIDER di .env:

    AI_PROVIDER=gemini   → modules/gemini_ai.py   (SDK google-genai)
    AI_PROVIDER=openai   → modules/openai_provider.py (endpoint OpenAI-compatible)

Semua penyedia wajib punya fungsi yang sama, jadi menambah penyedia baru cukup
menambah satu modul + satu entri di PROVIDERS.
"""

import logging

import config
from modules import gemini_ai, guardrails, openai_provider

logger = logging.getLogger(__name__)

PROVIDERS = {
    "gemini": gemini_ai,
    "openai": openai_provider,
}

PROVIDER_LABELS = {
    "gemini": "Gemini AI",
    "openai": "OpenAI-compatible",
}


def provider_name() -> str:
    name = (config.AI_PROVIDER or "gemini").strip().lower()
    return name if name in PROVIDERS else "gemini"


def active():
    """Modul penyedia yang aktif."""
    name = provider_name()
    if name != (config.AI_PROVIDER or "").strip().lower():
        logger.warning("AI_PROVIDER=%r tidak dikenal, memakai gemini", config.AI_PROVIDER)
    return PROVIDERS[name]


def label() -> str:
    """Label untuk ditampilkan di UI."""
    return PROVIDER_LABELS[provider_name()]


def available() -> bool:
    return config.ai_available()


def current_model() -> str:
    return active().current_model()


def available_models() -> list:
    return active().available_models()


def reset_cache() -> None:
    for module in PROVIDERS.values():
        reset = getattr(module, "reset_cache", None)
        if reset:
            reset()


# ── Fungsi yang dipakai app.py ────────────────────────────────────────────
def analyze_personal_style(image_array, season: dict) -> str:
    return active().analyze_personal_style(image_array, season)


def score_outfit(outfit_array, season: dict) -> str:
    return active().score_outfit(outfit_array, season)


def get_makeup_recommendations(season: dict) -> str:
    return active().get_makeup_recommendations(season)


def chat_with_ai(message: str, history: list, season) -> str:
    """
    Pesan pengguna dibingkai sebagai data (bukan instruksi) sebelum dikirim, dan
    jawaban disaring dari kebocoran instruksi sistem. Berlaku untuk semua penyedia,
    jadi tidak ada penyedia baru yang bisa lupa memasangnya.
    """
    reply = active().chat_with_ai(guardrails.wrap_untrusted(message), history, season)
    return guardrails.scrub_output(reply)


def generate_asian_celebrities(season: dict) -> list:
    # Penyedia sudah memvalidasi bentuk JSON; di sini hanya jaring terakhir
    # supaya data aneh dari model tidak pernah masuk ke UI.
    return [
        item for item in active().generate_asian_celebrities(season)
        if isinstance(item, dict) and item.get("name") and len(item["name"]) <= 60
    ]