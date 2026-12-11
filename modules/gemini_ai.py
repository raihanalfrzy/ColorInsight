"""
ColorInsight — Modul Gemini AI

Memakai SDK resmi terbaru ``google-genai`` (pengganti google-generativeai yang
sudah deprecated sejak Desember 2025).

Model TIDAK di-hardcode: daftar model di-resolve sekali saat pertama dipakai
lewat ``client.models.list()``, lalu dicoba berurutan. Jadi aplikasi tetap
jalan ketika Google menutup/mengganti nama model (kasus gemini-2.0-flash).

Prompt ada di modules/ai_common.py supaya sama persis dengan penyedia lain.
"""

import logging
import random
import re
import time

from google import genai
from google.genai import types

import config
from modules.ai_common import (
    AIUnavailable,
    bgr_to_jpeg_bytes,
    celebrities_prompt,
    chat_system_prompt,
    makeup_prompt,
    outfit_prompt,
    parse_celebrities,
    style_prompt,
)

logger = logging.getLogger(__name__)

# Nama model yang muncul di models.list() tapi bukan untuk chat teks.
_NON_TEXT_HINTS = (
    "image", "imagen", "veo", "tts", "live", "transcribe",
    "embedding", "embed", "audio", "nano-banana", "omni", "robotics", "genie",
)

_client = None
_models: list = []       # urutan kandidat model (di-cache per proses)
_used_model = None       # model yang terakhir berhasil dipakai


# ── Client & resolusi model ────────────────────────────────────────────────
def reset_cache() -> None:
    """Lupakan client + daftar model (dipakai di test / setelah ganti API key)."""
    global _client, _models, _used_model
    _client, _models, _used_model = None, [], None


def current_model() -> str:
    """Nama model yang benar-benar dipakai (untuk /api/status)."""
    return _used_model or (config.GEMINI_MODEL or "belum dipakai")


def _get_client():
    global _client
    if _client is None:
        if not config.gemini_available():
            raise RuntimeError(
                "GEMINI_API_KEY belum diisi. Salin .env.example menjadi .env "
                "lalu isi kunci dari https://aistudio.google.com/apikey"
            )
        _client = genai.Client(api_key=config.GEMINI_API_KEY)
    return _client


def _is_text_model(name: str) -> bool:
    lowered = name.lower()
    return not any(hint in lowered for hint in _NON_TEXT_HINTS)


def available_models() -> list:
    """
    Urutan model yang akan dicoba:
      1. GEMINI_MODEL kalau diisi manual dan tersedia,
      2. GEMINI_MODEL_PREFERENCES yang tersedia,
      3. model flash/lite lain yang tersedia (terbaru dulu) sebagai jaring pengaman.

    Kalau API tidak bisa dihubungi, dipakai daftar preferensi apa adanya.
    """
    global _models
    if _models:
        return _models

    discovered = []
    try:
        for model in _get_client().models.list(config={"page_size": 200}):
            actions = model.supported_actions or []
            if "generateContent" not in actions:
                continue
            name = (model.name or "").replace("models/", "", 1)
            if name and _is_text_model(name):
                discovered.append(name)
    except Exception as exc:  # jaringan mati / key invalid → pakai preferensi
        logger.warning("Gagal membaca daftar model Gemini (%s); memakai daftar preferensi.", exc)
        _models = list(config.GEMINI_MODEL_PREFERENCES)
        return _models

    pinned = (config.GEMINI_MODEL or "").strip()
    ordered = []
    for candidate in ([pinned] if pinned else []) + list(config.GEMINI_MODEL_PREFERENCES):
        if candidate in discovered and candidate not in ordered:
            ordered.append(candidate)

    spare = [
        name for name in discovered
        if name not in ordered and any(tag in name for tag in ("flash", "hydrogen", "lite"))
    ]
    ordered.extend(sorted(spare, reverse=True)[:2])

    if not ordered:
        logger.warning("Tidak ada model teks yang cocok di akun ini; memakai daftar preferensi.")
        ordered = list(config.GEMINI_MODEL_PREFERENCES)

    logger.info("Model Gemini yang akan dipakai (urut): %s", ", ".join(ordered[:3]))
    _models = ordered[:3]
    return _models


# ── Helper respons & error ─────────────────────────────────────────────────
def _image_part(bgr_array):
    return types.Part.from_bytes(data=bgr_to_jpeg_bytes(bgr_array), mime_type="image/jpeg")


def _response_text(response) -> str:
    try:
        if response.text:
            return response.text.strip()
    except Exception:
        pass  # .text melempar kalau kandidat diblokir filter keamanan
    chunks = []
    for candidate in response.candidates or []:
        for part in (getattr(candidate.content, "parts", None) or []):
            if getattr(part, "text", None):
                chunks.append(part.text)
    return "\n".join(chunks).strip()


def _error_code(exc) -> int:
    code = getattr(exc, "code", None)
    if isinstance(code, int):
        return code
    match = re.search(r"\b(4\d\d|5\d\d)\b", str(exc))
    return int(match.group(1)) if match else 0


def _is_rate_limit(exc) -> bool:
    text = str(exc).lower()
    return _error_code(exc) == 429 or "quota" in text or "resource_exhausted" in text


def _is_model_problem(exc) -> bool:
    """Model ditutup / tidak dikenal / argumen ditolak → pindah ke model lain."""
    return _error_code(exc) in (400, 404)


def _generate(contents, gen_config_kwargs=None, max_retries=None) -> str:
    """Panggil Gemini dengan fallback model + backoff. Mengembalikan teks jawaban."""
    kwargs = gen_config_kwargs or {"temperature": 0.75, "max_output_tokens": 1024}
    run_config = types.GenerateContentConfig(**kwargs)
    retries = config.GEMINI_MAX_RETRIES if max_retries is None else max_retries
    last_error = None

    for model_name in available_models():
        for attempt in range(retries + 1):
            try:
                response = _get_client().models.generate_content(
                    model=model_name, contents=contents, config=run_config,
                )
                text = _response_text(response)
                if not text:
                    raise ValueError("Model mengembalikan jawaban kosong (mungkin terblokir filter keamanan).")
                global _used_model
                _used_model = model_name
                logger.info("Gemini menjawab memakai model %s", model_name)
                return text
            except Exception as exc:
                last_error = exc
                if _is_rate_limit(exc):
                    if attempt < retries:
                        wait = min(2 ** attempt * 2, 20) + random.uniform(0, 1)
                        logger.warning("Rate limit %s, tunggu %.1fs (percobaan %d)", model_name, wait, attempt + 1)
                        time.sleep(wait)
                        continue
                    logger.warning("Kuota %s habis, coba model berikutnya", model_name)
                    break
                if _is_model_problem(exc):
                    logger.warning("Model %s tidak bisa dipakai (%s), coba model berikutnya", model_name, exc)
                    break
                raise

    raise AIUnavailable(
        "Layanan AI sedang tidak bisa dipakai saat ini. "
        "Kalau ini berulang, periksa GEMINI_API_KEY di .env "
        "(key bisa dicabut otomatis kalau pernah ter-commit ke repo publik)."
    ) from last_error


# ── API publik (dipakai modules/llm.py) ───────────────────────────────────
def analyze_personal_style(image_array, season: dict) -> str:
    return _generate(
        [style_prompt(season), _image_part(image_array)],
        {"temperature": 0.75, "max_output_tokens": 800},
    )


def score_outfit(outfit_array, season: dict) -> str:
    return _generate(
        [outfit_prompt(season), _image_part(outfit_array)],
        {"temperature": 0.7, "max_output_tokens": 700},
    )


def get_makeup_recommendations(season: dict) -> str:
    return _generate(makeup_prompt(season), {"temperature": 0.8, "max_output_tokens": 700})


def _chat_contents(history, message: str) -> list:
    """
    Susun riwayat chat menjadi contents yang valid untuk Gemini:
    hanya role user/model, tanpa teks kosong, diawali user, maksimal 10 giliran.
    """
    contents = []
    for item in (history or [])[-10:]:
        if not isinstance(item, dict):
            continue
        role = "user" if item.get("role") == "user" else "model"
        text = str(item.get("content") or "").strip()
        if not text:
            continue
        if contents and contents[-1].role == role:  # gabung giliran yang sama
            contents[-1].parts[0].text += "\n" + text
            continue
        contents.append(types.Content(role=role, parts=[types.Part(text=text)]))
    while contents and contents[0].role != "user":
        contents.pop(0)
    contents.append(types.Content(role="user", parts=[types.Part(text=message)]))
    return contents


def chat_with_ai(message: str, history: list, season) -> str:
    return _generate(
        _chat_contents(history, message),
        {
            "system_instruction": chat_system_prompt(season),
            "temperature": 0.9,
            "max_output_tokens": 400,
        },
        max_retries=1,
    )


def generate_asian_celebrities(season: dict) -> list:
    """
    4 selebriti Asia dengan tipe personal color yang sama.
    Mengembalikan [] kalau AI gagal — UI menampilkan keadaan kosong yang wajar.
    """
    try:
        raw = _generate(
            celebrities_prompt(season),
            {"temperature": 0.6, "max_output_tokens": 500, "response_mime_type": "application/json"},
        )
        return parse_celebrities(raw)
    except Exception as exc:
        logger.error("Gagal generate selebriti dinamis: %s", exc)
        return []
