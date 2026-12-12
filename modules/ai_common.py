"""
ColorInsight — Bagian AI yang dipakai bersama semua penyedia

Berisi prompt (satu sumber kebenaran untuk Gemini maupun endpoint
OpenAI-compatible) dan helper konversi gambar.
"""

import base64
from io import BytesIO

import numpy as np
from PIL import Image

from modules.guardrails import SAFETY_INSTRUCTION

LANG_INSTRUCTION = (
    "PENTING: Selalu jawab dalam Bahasa Indonesia yang sopan, hangat, dan mudah dipahami. "
    "Gunakan istilah kecantikan/mode Indonesia yang umum."
)


class AIUnavailable(RuntimeError):
    """Semua model/penyedia gagal — pesannya sudah ramah untuk ditampilkan ke pengguna."""


# ── Konversi gambar (input dari OpenCV selalu BGR) ─────────────────────────
def bgr_to_pil(bgr_array: np.ndarray) -> Image.Image:
    rgb = bgr_array[:, :, ::-1]
    return Image.fromarray(rgb.astype(np.uint8))


def bgr_to_jpeg_bytes(bgr_array: np.ndarray, quality: int = 85) -> bytes:
    buffer = BytesIO()
    bgr_to_pil(bgr_array).save(buffer, format="JPEG", quality=quality)
    return buffer.getvalue()


def bgr_to_data_url(bgr_array: np.ndarray, quality: int = 85) -> str:
    """Data URL yang dipakai format pesan vision OpenAI."""
    encoded = base64.b64encode(bgr_to_jpeg_bytes(bgr_array, quality)).decode("ascii")
    return f"data:image/jpeg;base64,{encoded}"


# ── Prompt ────────────────────────────────────────────────────────────────
def style_prompt(season: dict) -> str:
    return (
        f"{LANG_INSTRUCTION}\n\n{SAFETY_INSTRUCTION}\n\n"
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


def outfit_prompt(season: dict) -> str:
    best_colors = ", ".join(c["name"] for c in season["best_colors"][:5])
    avoid_colors = ", ".join(c["name"] for c in season["avoid_colors"])
    return (
        f"{LANG_INSTRUCTION}\n\n{SAFETY_INSTRUCTION}\n\n"
        f"Kamu adalah konsultan personal color profesional. "
        f"Tipe personal color pengguna adalah **{season['name_id']} ({season['korean_name']})**.\n\n"
        f"Profil: tipe {season['type']}, warna terbaik: {best_colors}, "
        f"hindari: {avoid_colors}.\n\n"
        f"Analisis outfit dalam foto dan berikan:\n\n"
        f"**Skor Kompatibilitas:** Nilai 0-100 dan grade (A+/A/B+/B/C/D)\n\n"
        f"**Yang Sudah Bagus** (2-3 poin singkat)\n\n"
        f"**Yang Perlu Diperbaiki** (1-2 poin)\n\n"
        f"**Rekomendasi Alternatif** — satu warna/item spesifik.\n\n"
        f"Gunakan bahasa ramah dan membangun."
    )


def makeup_prompt(season: dict) -> str:
    return (
        f"{LANG_INSTRUCTION}\n\n{SAFETY_INSTRUCTION}\n\n"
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


def chat_system_prompt(season) -> str:
    season_info = (
        f"{season['name_id']} ({season['korean_name']}), {season['type']}"
        if season else "belum terdeteksi"
    )
    return (
        f"{LANG_INSTRUCTION}\n\n{SAFETY_INSTRUCTION}\n\n"
        f"Kamu adalah ColorAI, konsultan personal color untuk ColorInsight. "
        f"Tipe personal color pengguna: {season_info}.\n\n"
        f"Jawab singkat (2-3 kalimat), ramah, gunakan emoji sesekali."
    )


def celebrities_prompt(season: dict) -> str:
    return (
        f"{SAFETY_INSTRUCTION}\n\n"
        f"Berikan daftar 4 selebriti Asia (hanya dari Korea Selatan, Indonesia, Jepang, atau Thailand) "
        f"yang memiliki tipe personal color {season['name_id']} ({season['korean_name']}).\n"
        f"Keluarkan HANYA JSON valid berupa array of objects, tanpa markdown.\n"
        f"Setiap object HARUS memiliki 3 kunci:\n"
        f"1. 'name' (nama selebriti)\n"
        f"2. 'origin' (misal 'Korea' atau 'Indonesia', tanpa bendera)\n"
        f"3. 'emoji' (satu emoji wajah, misal '👩' atau '🧑').\n"
        f"Jawab maksimal 4 baris JSON, tanpa penjelasan, tanpa teks lain."
    )


def parse_celebrities(raw: str) -> list:
    """
    Parse jawaban JSON dari model menjadi list bersih (maks 4 item).
    Toleran terhadap pagar markdown dan bentuk {"celebrities": [...]}.
    """
    import json
    import re

    if not raw:
        return []
    cleaned = re.sub(r"^\s*```(?:json)?|```\s*$", "", raw.strip(), flags=re.IGNORECASE).strip()
    try:
        data = json.loads(cleaned)
    except Exception:
        # Ambil blok array pertama kalau model menambahkan teks lain
        match = re.search(r"\[.*\]", cleaned, re.DOTALL)
        if not match:
            return []
        try:
            data = json.loads(match.group(0))
        except Exception:
            return []

    if isinstance(data, dict):
        data = data.get("celebrities") or data.get("data") or []
    if not isinstance(data, list):
        return []

    cleaned_items = []
    for item in data:
        if isinstance(item, dict) and item.get("name"):
            cleaned_items.append({
                "name": str(item["name"])[:60],
                "origin": str(item.get("origin") or "")[:40],
                "emoji": str(item.get("emoji") or "🧑")[:8],
            })
    return cleaned_items[:4]