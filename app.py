"""
ColorInsight — Aplikasi Flask Utama
Server Python yang menangani semua logika: deteksi wajah, klasifikasi warna, AI
"""

import hashlib
import io
import logging
import os
import secrets
import time
from collections import OrderedDict
from datetime import datetime

from flask import Flask, jsonify, render_template, request, send_file, session
from flask_cors import CORS
from werkzeug.exceptions import HTTPException

import config
from modules import guardrails, llm, pdf_generator
from modules.color_classifier import COLOR_DATA, classify_personal_color, extract_skin_color
from modules.face_analysis import decode_base64_image, detect_face_and_extract_skin

# ── Setup logging ──────────────────────────────────────────────────────────
# basicConfig() tidak cukup di bawah gunicorn: worker mewarisi konfigurasi logger
# gunicorn, sehingga log aplikasi (termasuk penolakan guard rail) tidak pernah
# sampai ke error-logfile. Handler dipasang eksplisit di logger modul ini.
LOG_FORMAT = "%(levelname)s %(name)s: %(message)s"
logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
logger = logging.getLogger(__name__)

# Di bawah gunicorn, stderr worker TIDAK diarahkan ke --error-logfile; hanya
# handler milik logger "gunicorn.error" yang menulis ke file itu. Jadi kalau
# logger gunicorn ada, pakai handler-nya; kalau tidak (dev server), pakai stderr.
_gunicorn_logger = logging.getLogger("gunicorn.error")
if _gunicorn_logger.handlers:
    logger.handlers = list(_gunicorn_logger.handlers)
    logger.setLevel(_gunicorn_logger.level or logging.INFO)
else:
    _stream = logging.StreamHandler()
    _stream.setFormatter(logging.Formatter(LOG_FORMAT))
    logger.addHandler(_stream)
    logger.setLevel(logging.INFO)
logger.propagate = False

# ── Flask App ──────────────────────────────────────────────────────────────
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = config.MAX_CONTENT_LENGTH_MB * 1024 * 1024

if config.SECRET_KEY:
    app.secret_key = config.SECRET_KEY
else:
    # Tanpa SECRET_KEY tetap, semua session (dan hasil analisis) hilang setiap
    # restart / setiap worker gunicorn punya key sendiri. Isi di .env.
    app.secret_key = secrets.token_urlsafe(32)
    logger.warning("FLASK_SECRET_KEY kosong — memakai key acak per proses. "
                   "Isi FLASK_SECRET_KEY di .env untuk hasil yang stabil.")

# CORS: default hanya same-origin. Isi CORS_ORIGINS kalau frontend dipisah.
if config.CORS_ORIGINS:
    CORS(app, origins=config.CORS_ORIGINS)
    logger.info("CORS diizinkan untuk: %s", ", ".join(config.CORS_ORIGINS))

# ── Server-side result store ───────────────────────────────────────────────
# Flask cookie session punya batas ~4KB — annotated_image (base64) jauh lebih
# besar. Solusi: simpan hasil lengkap di memory server (LRU terbatas, bukan
# dict yang tumbuh selamanya), cookie hanya menyimpan ID kecil.
_RESULT_STORE: "OrderedDict[str, dict]" = OrderedDict()


def _store_result(sid: str, result: dict) -> None:
    _RESULT_STORE[sid] = {"at": time.time(), "data": result}
    _RESULT_STORE.move_to_end(sid)
    while len(_RESULT_STORE) > max(10, config.RESULT_STORE_MAX):
        _RESULT_STORE.popitem(last=False)


def _load_result(sid: str):
    entry = _RESULT_STORE.get(sid)
    if not entry:
        return None
    # Hasil kedaluwarsa setelah 2 jam (mencegah memory numpuk saat hosting).
    if time.time() - entry["at"] > 7200:
        _RESULT_STORE.pop(sid, None)
        return None
    return entry["data"]


# ────────────────────────────────────────────────────────────────────────────
# Halaman Utama
# ────────────────────────────────────────────────────────────────────────────
@app.route("/")
def index():
    return render_template(
        "index.html",
        ai_enabled=llm.available(),
        ai_provider_label=llm.label(),
        realtime_interval_ms=config.REALTIME_INTERVAL * 1000,
    )


# ────────────────────────────────────────────────────────────────────────────
# API: Analisis Gambar (Endpoint Utama)
# POST /api/analyze
# Body: { "image": "<base64>" }
# ────────────────────────────────────────────────────────────────────────────
@app.route("/api/analyze", methods=["POST"])
def analyze():
    try:
        data = request.get_json(force=True, silent=True) or {}
        image_b64 = data.get("image")
        if not image_b64:
            return jsonify({"error": "Data gambar tidak ditemukan"}), 400
        if not isinstance(image_b64, str):
            return jsonify({"error": "Format gambar tidak valid"}), 400

        # 1. Decode base64 → numpy BGR array (dibatasi MAX_IMAGE_SIZE)
        bgr_image = decode_base64_image(image_b64)

        # 2. Deteksi wajah dengan OpenCV + ekstrak region kulit
        face_result = detect_face_and_extract_skin(bgr_image)
        skin_region = face_result["skin_region"]

        # 3. Ekstrak warna kulit dominan dari region yang terdeteksi
        skin_color = extract_skin_color(skin_region)

        # 4. Klasifikasi personal color dari HSL (deterministik)
        hsl = skin_color["hsl"]
        classification = classify_personal_color(hsl["h"], hsl["s"], hsl["l"])
        winner = classification["winner"]
        season = COLOR_DATA[winner]

        # Selebriti Asia: dibuat sekali per musim, hanya di-cache kalau berhasil
        # (dulu hasil gagal ikut tersimpan sehingga tab selebriti kosong permanen).
        if "celebrities" not in season:
            if llm.available():
                celebrities = llm.generate_asian_celebrities(season)
                if celebrities:
                    season["celebrities"] = celebrities
                else:
                    logger.warning("Selebriti AI untuk %s kosong, tidak di-cache", winner)
            else:
                celebrities = []
        season_celebrities = season.get("celebrities", [])

        session["current_season"] = winner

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
                "celebrities": season_celebrities,
                "fashion": season["fashion"],
            },
        }

        sid = session.get("sid") or secrets.token_hex(8)
        session["sid"] = sid
        _store_result(sid, result)
        return jsonify(result)

    except HTTPException:
        # 413/400 dari Werkzeug harus diteruskan apa adanya, bukan jadi 500
        raise
    except ValueError as e:
        # Gambar tidak bisa dibaca / decoding gagal → kesalahan pengguna
        logger.warning("Input gambar ditolak: %s", e)
        return jsonify({"error": f"Gambar tidak bisa dibaca: {e}"}), 400
    except Exception as e:
        logger.exception("Kesalahan saat menganalisis gambar")
        return jsonify({"error": str(e)}), 500


# ────────────────────────────────────────────────────────────────────────────
# API: AI Style Advisor / Outfit / Makeup / Chat
# ────────────────────────────────────────────────────────────────────────────
def _require_ai():
    """Return response error kalau AI belum siap, else None."""
    if not llm.available():
        return jsonify({"error": f"Penyedia AI ({llm.label()}) belum dikonfigurasi di .env"}), 403
    return None


def _current_season() -> dict:
    return COLOR_DATA[session.get("current_season", "spring")]


@app.route("/api/ai/style", methods=["POST"])
def ai_style():
    blocked = _require_ai()
    if blocked:
        return blocked
    try:
        data = request.get_json(force=True, silent=True) or {}
        image_b64 = data.get("image")
        if not image_b64:
            return jsonify({"error": "Foto tidak ditemukan"}), 400
        bgr_image = decode_base64_image(image_b64)
        result = llm.analyze_personal_style(bgr_image, _current_season())
        return jsonify({"success": True, "result": result, "model": llm.current_model()})
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Kesalahan AI Style Advisor")
        return jsonify({"error": _friendly_error(e)}), 502


@app.route("/api/ai/outfit", methods=["POST"])
def ai_outfit():
    blocked = _require_ai()
    if blocked:
        return blocked
    try:
        data = request.get_json(force=True, silent=True) or {}
        image_b64 = data.get("image")
        if not image_b64:
            return jsonify({"error": "Foto outfit tidak ditemukan"}), 400
        bgr_image = decode_base64_image(image_b64)
        result = llm.score_outfit(bgr_image, _current_season())
        return jsonify({"success": True, "result": result, "model": llm.current_model()})
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Kesalahan AI Outfit Scorer")
        return jsonify({"error": _friendly_error(e)}), 502


@app.route("/api/ai/makeup", methods=["POST"])
def ai_makeup():
    blocked = _require_ai()
    if blocked:
        return blocked
    try:
        result = llm.get_makeup_recommendations(_current_season())
        return jsonify({"success": True, "result": result, "model": llm.current_model()})
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Kesalahan AI Makeup")
        return jsonify({"error": _friendly_error(e)}), 502


@app.route("/api/ai/chat", methods=["POST"])
def ai_chat():
    try:
        data = request.get_json(force=True, silent=True) or {}
        raw_message = str(data.get("message", ""))
        history = data.get("history", [])
        # Validasi input lebih dulu, baru cek kesiapan AI — supaya pesan kosong
        # selalu 400, tidak berubah jadi balasan ramah saat AI belum aktif.
        if not guardrails.normalize(raw_message):
            return jsonify({"error": "Pesan kosong"}), 400
        if not isinstance(history, list):
            history = []

        verdict = guardrails.inspect(raw_message)
        if not verdict:
            # Log tanpa isi pesan penuh: cukup alasan + sidik jari untuk investigasi.
            logger.warning(
                "Chat ditolak guard rail (%s) dari %s, panjang=%d, sidik=%s",
                verdict.reason, request.remote_addr, len(raw_message),
                hashlib.sha256(raw_message.encode("utf-8", "ignore")).hexdigest()[:12],
            )
            return jsonify({"error": guardrails.rejection_message(verdict)}), 400
        message = verdict.text
        history = guardrails.sanitize_history(history)

        # Chat sengaja tidak mengembalikan error status: UI menampilkan balasan biasa.
        if not llm.available():
            return jsonify({
                "success": True,
                "reply": "Maaf, fitur chat AI belum dikonfigurasi. 🔑",
            })

        season_key = session.get("current_season")
        season = COLOR_DATA.get(season_key) if season_key else None

        reply = llm.chat_with_ai(message, history, season)
        return jsonify({"success": True, "reply": reply})
    except HTTPException:
        raise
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
    result_data = _load_result(sid) if sid else None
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
@app.route("/api/status")
def api_status():
    return jsonify({
        "ai_enabled": llm.available(),
        "provider": llm.provider_name(),
        "provider_label": llm.label(),
        "model": llm.current_model(),
        "version": "2.1",
    })


# ── Helper ─────────────────────────────────────────────────────────────────
def _friendly_error(e: Exception) -> str:
    """Konversi error teknis ke pesan yang ramah pengguna."""
    err = str(e)
    low = err.lower()
    if "leaked" in low or "reported as leaked" in low:
        return ("🔑 Kunci API diblokir penyedia karena pernah bocor di repo publik. "
                "Buat kunci baru lalu simpan di .env (jangan di config.py).")
    if "api key" in low or "api_key" in low or "permission_denied" in low or "401" in err or "403" in err:
        return (f"🔑 Kunci API penyedia AI ({llm.label()}) tidak valid. "
                f"Periksa GEMINI_API_KEY / OPENAI_API_KEY di .env.")
    if "429" in err or "quota" in low or "rate" in low or "resource_exhausted" in low:
        return ("⏳ Batas penggunaan AI tercapai. Kuota gratis dihitung per menit dan per hari; "
                "tunggu sebentar lalu coba lagi ya! 😊")
    return f"Terjadi kesalahan: {err[:200]}"


# ── Handler error global ───────────────────────────────────────────────────
@app.errorhandler(413)
def too_large(_e):
    return jsonify({
        "error": f"Ukuran gambar terlalu besar (maks {config.MAX_CONTENT_LENGTH_MB} MB). "
                 f"Coba foto dengan resolusi lebih kecil."
    }), 413


# ── Jalankan Server ────────────────────────────────────────────────────────
if __name__ == "__main__":
    logger.info("🎨 ColorInsight Python Flask Server")
    scheme = "https" if config.SSL_ADHOC else "http"
    logger.info("   Buka: %s://%s:%s", scheme, config.HOST, config.PORT)
    logger.info("   AI Aktif: %s", llm.available())
    logger.info("   Debug: %s", config.DEBUG)

    ssl_context = None
    if config.SSL_ADHOC:
        try:
            import OpenSSL  # noqa: F401  (butuh pyOpenSSL)
            ssl_context = "adhoc"
        except ImportError:
            logger.warning("SSL_ADHOC=1 tapi pyOpenSSL tidak terpasang — jalan tanpa HTTPS.")

    app.run(host=config.HOST, port=config.PORT, debug=config.DEBUG, ssl_context=ssl_context)