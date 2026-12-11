"""
ColorInsight — Aplikasi Flask Utama
Server Python yang menangani semua logika: deteksi wajah, klasifikasi warna, AI
"""

import io
import os
import logging
from datetime import datetime
from flask import Flask, render_template, request, jsonify, session, send_file
from flask_cors import CORS

import config
from modules.color_classifier import COLOR_DATA, extract_skin_color, classify_personal_color
from modules.face_analysis import decode_base64_image, detect_face_and_extract_skin
from modules import gemini_ai
from modules import pdf_generator

# ── Setup logging ──────────────────────────────────────────────────────────
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

# ── Flask App ──────────────────────────────────────────────────────────────
app = Flask(__name__)
app.secret_key = os.urandom(24)
CORS(app)

# ── Server-side result store ────────────────────────────────────────────────
# Flask cookie session punya batas ~4KB — annotated_image (base64) jauh lebih besar.
# Solusi: simpan hasil lengkap di memory server, cookie hanya menyimpan ID kecil.
_RESULT_STORE: dict = {}  # { session_id: result_dict }


# ────────────────────────────────────────────────────────────────────────────
# Halaman Utama
# ────────────────────────────────────────────────────────────────────────────
@app.route("/")
def index():
    ai_enabled = bool(
        config.GEMINI_API_KEY and
        config.GEMINI_API_KEY != "MASUKKAN_API_KEY_ANDA_DISINI"
    )
    return render_template("index.html", ai_enabled=ai_enabled)


# ────────────────────────────────────────────────────────────────────────────
# API: Analisis Gambar (Endpoint Utama)
# POST /api/analyze
# Body: { "image": "<base64>" }
# ────────────────────────────────────────────────────────────────────────────
@app.route("/api/analyze", methods=["POST"])
def analyze():
    try:
        data = request.get_json(force=True)
        if not data or "image" not in data:
            return jsonify({"error": "Data gambar tidak ditemukan"}), 400

        # 1. Decode base64 → numpy BGR array
        bgr_image = decode_base64_image(data["image"])

        # 2. Deteksi wajah dengan OpenCV + ekstrak region kulit
        face_result = detect_face_and_extract_skin(bgr_image)
        skin_region = face_result["skin_region"]

        # 3. Ekstrak warna kulit dominan dari region yang terdeteksi
        skin_color = extract_skin_color(skin_region)

        # 4. Klasifikasi personal color dari HSL
        hsl = skin_color["hsl"]
        classification = classify_personal_color(hsl["h"], hsl["s"], hsl["l"])
        winner = classification["winner"]
        season = COLOR_DATA[winner]

        # Dinamis: Generate Selebriti versi Asia dari AI jika belum ada di database
        if "celebrities" not in season:
            if config.GEMINI_API_KEY and config.GEMINI_API_KEY != "MASUKKAN_API_KEY_ANDA_DISINI":
                from modules.gemini_ai import generate_asian_celebrities
                season["celebrities"] = generate_asian_celebrities(season)
            else:
                season["celebrities"] = []

        # Simpan ke session untuk fitur AI selanjutnya
        session["current_season"] = winner
        session["skin_color"] = skin_color

        result = {
            "success": True,
            "face_detected": face_result["detected"],
            "face_box": face_result["face_box"],
            "annotated_image": f"data:image/jpeg;base64,{face_result['annotated_b64']}",
            "face_crop_b64": face_result.get("face_crop_b64"),  # circular crop untuk PDF
            "skin_color": skin_color,
            "classification": classification,
            "season": {
                "key": winner,
                "name": season["name"],
                "name_id": season["name_id"],
                "korean_name": season["korean_name"],
                "emoji": season["emoji"],
                "type": season["type"],
                "description": season["description"],
                "keywords": season["keywords"],
                "accent_color": season["accent_color"],
                "best_colors": season["best_colors"],
                "avoid_colors": season["avoid_colors"],
                "makeup": season["makeup"],
                "celebrities": season["celebrities"],
                "fashion": season["fashion"],
            },
        }
        # Simpan di server-side store (bukan session cookie — terlalu besar)
        sid = session.get("sid") or os.urandom(8).hex()
        session["sid"] = sid
        _RESULT_STORE[sid] = result
        return jsonify(result)

    except Exception as e:
        logger.exception("Kesalahan saat menganalisis gambar")
        return jsonify({"error": str(e)}), 500


# ────────────────────────────────────────────────────────────────────────────
# API: AI Style Advisor
# POST /api/ai/style
# Body: { "image": "<base64>" }
# ────────────────────────────────────────────────────────────────────────────
@app.route("/api/ai/style", methods=["POST"])
def ai_style():
    if not _ai_available():
        return jsonify({"error": "API Key Gemini belum dikonfigurasi"}), 403
    try:
        data = request.get_json(force=True)
        bgr_image = decode_base64_image(data["image"])
        season_key = session.get("current_season", "spring")
        season = COLOR_DATA[season_key]
        result = gemini_ai.analyze_personal_style(bgr_image, season)
        return jsonify({"success": True, "result": result})
    except Exception as e:
        logger.exception("Kesalahan AI Style Advisor")
        return jsonify({"error": _friendly_error(e)}), 500


# ────────────────────────────────────────────────────────────────────────────
# API: Outfit Scorer
# POST /api/ai/outfit
# Body: { "image": "<base64>" }
# ────────────────────────────────────────────────────────────────────────────
@app.route("/api/ai/outfit", methods=["POST"])
def ai_outfit():
    if not _ai_available():
        return jsonify({"error": "API Key Gemini belum dikonfigurasi"}), 403
    try:
        data = request.get_json(force=True)
        bgr_image = decode_base64_image(data["image"])
        season_key = session.get("current_season", "spring")
        season = COLOR_DATA[season_key]
        result = gemini_ai.score_outfit(bgr_image, season)
        return jsonify({"success": True, "result": result})
    except Exception as e:
        logger.exception("Kesalahan AI Outfit Scorer")
        return jsonify({"error": _friendly_error(e)}), 500


# ────────────────────────────────────────────────────────────────────────────
# API: Rekomendasi Makeup AI
# POST /api/ai/makeup
# ────────────────────────────────────────────────────────────────────────────
@app.route("/api/ai/makeup", methods=["POST"])
def ai_makeup():
    if not _ai_available():
        return jsonify({"error": "API Key Gemini belum dikonfigurasi"}), 403
    try:
        season_key = session.get("current_season", "spring")
        season = COLOR_DATA[season_key]
        result = gemini_ai.get_makeup_recommendations(season)
        return jsonify({"success": True, "result": result})
    except Exception as e:
        logger.exception("Kesalahan AI Makeup")
        return jsonify({"error": _friendly_error(e)}), 500


# ────────────────────────────────────────────────────────────────────────────
# API: Chat AI
# POST /api/ai/chat
# Body: { "message": "...", "history": [...] }
# ────────────────────────────────────────────────────────────────────────────
@app.route("/api/ai/chat", methods=["POST"])
def ai_chat():
    if not _ai_available():
        return jsonify({
            "success": True,
            "reply": "Maaf, fitur chat AI belum dikonfigurasi. 🔑"
        })
    try:
        data = request.get_json(force=True)
        message = data.get("message", "").strip()
        history = data.get("history", [])
        if not message:
            return jsonify({"error": "Pesan kosong"}), 400

        season_key = session.get("current_season")
        season = COLOR_DATA.get(season_key) if season_key else None

        reply = gemini_ai.chat_with_ai(message, history, season)
        return jsonify({"success": True, "reply": reply})
    except Exception as e:
        logger.exception("Kesalahan AI Chat")
        return jsonify({"success": True, "reply": _friendly_error(e)})

# ────────────────────────────────────────────────────────────────────────────
# API: Export Hasil sebagai PDF
# GET /api/export/pdf
# ────────────────────────────────────────────────────────────────────────────
@app.route("/api/export/pdf")
def export_pdf():
    sid = session.get("sid")
    result_data = _RESULT_STORE.get(sid) if sid else None
    if not result_data:
        return jsonify({"error": "Belum ada hasil analisis. Lakukan analisis kamera terlebih dahulu, lalu coba unduh PDF lagi."}), 400
    try:
        pdf_bytes = pdf_generator.generate_result_pdf(result_data)
        season_name = result_data.get("season", {}).get("name_id", "hasil")
        filename = f"ColorInsight_{season_name}_{datetime.now().strftime('%Y%m%d')}.pdf"
        return send_file(
            io.BytesIO(pdf_bytes),
            mimetype="application/pdf",
            as_attachment=True,
            download_name=filename,
        )
    except Exception as e:
        logger.exception("Kesalahan export PDF")
        return jsonify({"error": str(e)}), 500

# GET /api/status
# ────────────────────────────────────────────────────────────────────────────
@app.route("/api/status")
def api_status():
    return jsonify({
        "ai_enabled": _ai_available(),
        "model": config.GEMINI_MODEL,
        "version": "2.0",
    })


# ── Helper ─────────────────────────────────────────────────────────────────
def _ai_available() -> bool:
    return bool(
        config.GEMINI_API_KEY and
        config.GEMINI_API_KEY != "MASUKKAN_API_KEY_ANDA_DISINI"
    )


def _friendly_error(e: Exception) -> str:
    """Konversi error teknis ke pesan yang ramah pengguna."""
    err = str(e)
    if "429" in err or "quota" in err.lower() or "rate" in err.lower():
        return (
            "⏳ Batas penggunaan AI gratis tercapai. "
            "Kuota free tier: 15 request/menit & 1.500/hari. "
            "Tunggu beberapa menit lalu coba lagi ya! 😊"
        )
    if "API_KEY" in err or "api key" in err.lower():
        return "🔑 API Key tidak valid. Periksa konfigurasi di config.py."
    return f"Terjadi kesalahan: {err[:200]}"


# ── Jalankan Server ────────────────────────────────────────────────────────
if __name__ == "__main__":
    logger.info("🎨 ColorInsight Python Flask Server")
    logger.info(f"   Buka: https://{config.HOST}:{config.PORT}")
    logger.info(f"   AI Aktif: {_ai_available()}")
    # Menggunakan ssl_context='adhoc' agar Kamera aktif via HTTPS di HP
    app.run(host=config.HOST, port=config.PORT, debug=config.DEBUG, ssl_context='adhoc')
