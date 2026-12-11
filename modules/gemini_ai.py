"""
ColorInsight — Modul Gemini AI (Python SDK)
Semua fitur AI menggunakan google-generativeai Python library.
Mendukung retry otomatis dan fallback model jika kena rate limit (429).
"""

import base64
import logging
import time
import numpy as np
from io import BytesIO
from PIL import Image

import config

logger = logging.getLogger(__name__)

LANG_INSTRUCTION = (
    "PENTING: Selalu jawab dalam Bahasa Indonesia yang sopan, hangat, dan mudah dipahami. "
    "Gunakan istilah kecantikan/mode Indonesia yang umum."
)


# ── Helper: konversi numpy BGR ke PIL ─────────────────────────────────────
def _bgr_to_pil(bgr_array: np.ndarray) -> Image.Image:
    rgb = bgr_array[:, :, ::-1]
    return Image.fromarray(rgb.astype(np.uint8))


def _array_to_b64_jpeg(bgr_array: np.ndarray, quality: int = 85) -> str:
    pil_img = _bgr_to_pil(bgr_array)
    buf = BytesIO()
    pil_img.save(buf, format="JPEG", quality=quality)
    return base64.b64encode(buf.getvalue()).decode("utf-8")


# ── Helper: dapatkan model dengan fallback ─────────────────────────────────
def _get_model_with_fallback(preferred: str = None):
    """
    Coba model secara berurutan dari GEMINI_MODELS.
    Kembalikan (model_instance, model_name).
    """
    import google.generativeai as genai
    genai.configure(api_key=config.GEMINI_API_KEY)

    models_to_try = list(config.GEMINI_MODELS)
    if preferred and preferred not in models_to_try:
        models_to_try.insert(0, preferred)

    for model_name in models_to_try:
        try:
            model = genai.GenerativeModel(model_name)
            return model, model_name
        except Exception as e:
            logger.warning(f"Model {model_name} tidak bisa dimuat: {e}")

    raise RuntimeError("Tidak ada model Gemini yang tersedia.")


# ── Helper: generate dengan retry + fallback ──────────────────────────────
def _generate_with_retry(prompt_parts, generation_config=None, max_retries: int = 2):
    """
    Panggil Gemini generate_content dengan retry otomatis.
    Jika 429 (rate limit), coba model berikutnya dari daftar fallback.
    """
    import google.generativeai as genai
    genai.configure(api_key=config.GEMINI_API_KEY)

    gen_cfg = generation_config or {"temperature": 0.75, "max_output_tokens": 1024}

    for model_name in config.GEMINI_MODELS:
        for attempt in range(max_retries + 1):
            try:
                model = genai.GenerativeModel(model_name)
                response = model.generate_content(
                    prompt_parts,
                    generation_config=gen_cfg,
                )
                logger.info(f"✅ Berhasil dengan model: {model_name}")
                return response.text

            except Exception as e:
                err_str = str(e)
                is_rate_limit = "429" in err_str or "quota" in err_str.lower() or "rate" in err_str.lower()

                if is_rate_limit:
                    if attempt < max_retries:
                        wait = (attempt + 1) * 5  # 5s, 10s
                        logger.warning(f"Rate limit pada {model_name}, tunggu {wait}s (attempt {attempt+1})...")
                        time.sleep(wait)
                    else:
                        logger.warning(f"Rate limit pada {model_name}, coba model berikutnya...")
                        break  # coba model berikutnya
                else:
                    # Error lain — langsung raise
                    raise

    raise RuntimeError(
        "Semua model Gemini mencapai batas kuota. "
        "Kuota free tier adalah 15 request/menit dan 1.500/hari per model. "
        "Coba lagi beberapa menit atau hari berikutnya."
    )


# ── Helper: buat image Part untuk Gemini ─────────────────────────────────
def _make_image_part(bgr_array: np.ndarray):
    import google.generativeai as genai
    b64_data = _array_to_b64_jpeg(bgr_array)
    return genai.protos.Part(
        inline_data=genai.protos.Blob(
            mime_type="image/jpeg",
            data=base64.b64decode(b64_data),
        )
    )


# ── AI: Style Advisor ──────────────────────────────────────────────────────
def analyze_personal_style(image_array: np.ndarray, season: dict) -> str:
    prompt = (
        f"{LANG_INSTRUCTION}\n\n"
        f"Kamu adalah konsultan personal color profesional dan stylist fashion yang ahli "
        f"dalam teori personal color Korea (퍼스널컬러).\n\n"
        f"Analisis penampilan orang dalam foto ini. Tipe personal color mereka terdeteksi "
        f"sebagai: **{season['name_id']} ({season['korean_name']})**.\n\n"
        f"Berikan analisis dalam format berikut:\n\n"
        f"**1. Analisis Kulit**\n"
        f"(2-3 kalimat) Deskripsikan undertone kulit dan kaitannya dengan tipe {season['name_id']}.\n\n"
        f"**2. Mengapa {season['name_id']}**\n"
        f"(2-3 kalimat) Jelaskan mengapa musim ini cocok untuk mereka.\n\n"
        f"**3. Tips Gaya Hari Ini**\n"
        f"(1-2 kalimat) Satu rekomendasi fashion spesifik yang bisa langsung dipraktikkan.\n\n"
        f"**4. Warna yang Harus Dicoba**\n"
        f"Sebutkan satu warna spesifik beserta kode hex-nya yang akan terlihat luar biasa.\n\n"
        f"Gunakan nada hangat, menyemangati, dan profesional. Jawaban singkat dan padat."
    )

    return _generate_with_retry(
        [prompt, _make_image_part(image_array)],
        generation_config={"temperature": 0.75, "max_output_tokens": 800},
    )


# ── AI: Outfit Scorer ──────────────────────────────────────────────────────
def score_outfit(outfit_array: np.ndarray, season: dict) -> str:
    best_colors_str  = ", ".join(c["name"] for c in season["best_colors"][:5])
    avoid_colors_str = ", ".join(c["name"] for c in season["avoid_colors"])

    prompt = (
        f"{LANG_INSTRUCTION}\n\n"
        f"Kamu adalah konsultan personal color profesional. "
        f"Tipe personal color pengguna adalah **{season['name_id']} ({season['korean_name']})**.\n\n"
        f"Profil: tipe {season['type']}, warna terbaik: {best_colors_str}, "
        f"hindari: {avoid_colors_str}.\n\n"
        f"Analisis outfit dalam foto dan berikan:\n\n"
        f"**Skor Kompatibilitas:** Nilai 0-100 dan grade (A+/A/B+/B/C/D)\n\n"
        f"**Yang Sudah Bagus** (2-3 poin singkat)\n\n"
        f"**Yang Perlu Diperbaiki** (1-2 poin)\n\n"
        f"**Rekomendasi Alternatif** — satu warna/item spesifik.\n\n"
        f"Gunakan bahasa ramah dan membangun."
    )

    return _generate_with_retry(
        [prompt, _make_image_part(outfit_array)],
        generation_config={"temperature": 0.7, "max_output_tokens": 700},
    )


# ── AI: Rekomendasi Makeup ─────────────────────────────────────────────────
def get_makeup_recommendations(season: dict) -> str:
    prompt = (
        f"{LANG_INSTRUCTION}\n\n"
        f"Sebagai makeup artist profesional yang ahli dalam teori personal color, "
        f"berikan rekomendasi makeup untuk tipe {season['name_id']} ({season['korean_name']}).\n\n"
        f"Karakteristik: {', '.join(season['keywords'])}, undertone {season['type']}.\n\n"
        f"Rekomendasikan (singkat dan spesifik):\n\n"
        f"**1. Foundation** — undertone ideal\n\n"
        f"**2. Blush** — 2 warna dengan nama\n\n"
        f"**3. Lipstik** — 3 pilihan dengan alasan singkat\n\n"
        f"**4. Eyeshadow** — palette untuk sehari-hari\n\n"
        f"**5. Tips Utama** — satu prinsip kunci"
    )

    return _generate_with_retry(
        prompt,
        generation_config={"temperature": 0.8, "max_output_tokens": 700},
    )


# ── AI: Chat ──────────────────────────────────────────────────────────────
def chat_with_ai(message: str, history: list, season: dict | None) -> str:
    import google.generativeai as genai
    genai.configure(api_key=config.GEMINI_API_KEY)

    season_info = (
        f"{season['name_id']} ({season['korean_name']}), {season['type']}"
        if season else "belum terdeteksi"
    )

    system_prompt = (
        f"{LANG_INSTRUCTION}\n\n"
        f"Kamu adalah ColorAI, konsultan personal color untuk ColorInsight. "
        f"Tipe personal color pengguna: {season_info}.\n\n"
        f"Jawab singkat (2-3 kalimat), ramah, gunakan emoji sesekali."
    )

    # Coba satu model saja untuk chat (lebih ringan)
    for model_name in config.GEMINI_MODELS:
        for attempt in range(2):
            try:
                model = genai.GenerativeModel(model_name)
                chat_history = [
                    {"role": h["role"], "parts": [h["content"]]}
                    for h in history
                ]
                chat = model.start_chat(history=chat_history)
                response = chat.send_message(
                    f"{system_prompt}\n\nPengguna: {message}",
                    generation_config={"temperature": 0.9, "max_output_tokens": 300},
                )
                return response.text

            except Exception as e:
                err_str = str(e)
                if "429" in err_str or "quota" in err_str.lower():
                    if attempt == 0:
                        time.sleep(3)
                    else:
                        break
                else:
                    raise

    return (
        "Maaf, layanan AI sedang mencapai batas penggunaan gratis. "
        "Coba lagi beberapa menit ya! 😊 "
        "Kuota gratis Gemini: 15 permintaan/menit, 1.500/hari."
    )


# ── AI: Selebriti Asia Dinamis ─────────────────────────────────────────────
def generate_asian_celebrities(season: dict) -> list:
    import json
    prompt = (
        f"Berikan daftar 4 selebriti Asia (hanya dari Korea Selatan, Indonesia, Jepang, atau Thailand) "
        f"yang memiliki tipe personal color {season['name_id']} ({season['korean_name']}).\n"
        f"Keluarkan HANYA dalam format JSON valid (tanpa markdown ```json), berupa list/array of objects. "
        f"Setiap object HARUS memiliki 3 kunci:\n"
        f"1. 'name' (nama selebriti)\n"
        f"2. 'origin' (misal '🇰🇷 Korea' atau '🇮🇩 Indonesia')\n"
        f"3. 'emoji' (emoji wajah yang relevan misal '👩' atau '🧑').\n"
        f"Jangan tambahkan teks apapun selain JSON murni."
    )
    
    try:
        response_text = _generate_with_retry(
            [prompt],
            generation_config={"temperature": 0.5, "max_output_tokens": 300},
        )
        # Clean potential markdown
        cleaned = response_text.replace("```json", "").replace("```", "").strip()
        data = json.loads(cleaned)
        if isinstance(data, list) and len(data) > 0:
            return data
    except Exception as e:
        logger.error(f"Gagal generate selebriti dinamis: {e}")
    
    # Fallback jika error/rate limit
    return [
        {"name": "AI Error", "origin": "⚠️", "emoji": "🤖"},
        {"name": "Mencapai batas kuota", "origin": "Coba lagi", "emoji": "⏳"}
    ]
