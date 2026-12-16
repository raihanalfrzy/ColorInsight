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
from urllib.parse import quote

from flask import Flask, g, jsonify, render_template, request, send_file, session
from flask_cors import CORS
from werkzeug.exceptions import HTTPException

import config
from modules import celebrity_photos, guardrails, lighting, llm, pdf_generator, ratelimit
from modules.color_classifier import COLOR_DATA, classify_personal_color, extract_skin_color
from modules.face_analysis import (
    annotate_paper_box,
    decode_base64_image,
    detect_face_and_extract_skin,
    encode_thumbnail_b64,
)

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

# ── Pembatas laju per IP ───────────────────────────────────────────────────
# Dipasang sebagai hook global, bukan di dalam tiap view: satu tempat, dan
# endpoint baru otomatis ikut terdaftar lewat tabel PATH_SCOPES di ratelimit.
@app.before_request
def _enforce_rate_limit():
    scope = ratelimit.scope_for_path(request.path)
    if not scope:
        return None
    verdict = ratelimit.check(scope, ratelimit.client_ip(request.headers, request.remote_addr))
    g.rate_limit = verdict
    if verdict["allowed"]:
        return None
    response = jsonify({
        "error": (
            f"Terlalu banyak permintaan dari jaringan ini. "
            f"Coba lagi dalam {verdict['retry_after']} detik."
        ),
        "retry_after": verdict["retry_after"],
    })
    response.status_code = 429
    for key, value in ratelimit.headers_for(verdict).items():
        response.headers[key] = value
    logger.warning("Rate limit %s tercapai dari %s", scope, ratelimit.client_ip(
        request.headers, request.remote_addr))
    return response


@app.after_request
def _rate_limit_headers(response):
    verdict = g.get("rate_limit") if g else None
    if verdict and verdict.get("allowed"):
        for key, value in ratelimit.headers_for(verdict).items():
            response.headers.setdefault(key, value)
    return response


# ── Header keamanan ────────────────────────────────────────────────────────
# Dipasang di aplikasi, bukan hanya di reverse proxy: kalau suatu saat Caddy
# dilewati (akses langsung ke port, tunnel, uji lokal), proteksinya ikut.
# CSP mengizinkan Google Fonts dan skrip tema inline (satu-satunya inline di
# template); tidak ada sumber luar lain yang boleh dimuat.
CSP = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src 'self' https://fonts.gstatic.com data:; "
    "img-src 'self' data: blob:; "
    "media-src 'self' blob:; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "form-action 'self'; "
    "frame-ancestors 'none'"
)


@app.after_request
def _security_headers(response):
    response.headers.setdefault("Content-Security-Policy", CSP)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault(
        "Permissions-Policy", "camera=(self), microphone=(), geolocation=()"
    )
    response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    # Foto pengguna tidak boleh masuk cache proxy bersama.
    if request.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


# ── Server-side result store ───────────────────────────────────────────────
# Flask cookie session punya batas ~4KB — annotated_image (base64) jauh lebih
# besar. Solusi: simpan hasil lengkap di memory server (LRU terbatas, bukan
# dict yang tumbuh selamanya), cookie hanya menyimpan ID kecil.
_RESULT_STORE: "OrderedDict[str, dict]" = OrderedDict()


def _store_result(sid: str, result: dict, source_b64: str | None = None) -> None:
    # source_b64 = foto sumber versi kecil (640 px). Disimpan supaya endpoint AI
    # bisa memakai foto yang sudah ada di server, tanpa unggahan ulang dari
    # browser. 'bytes' adalah perkiraan kasar untuk membatasi total memori:
    # batas jumlah entri saja tidak cukup karena satu hasil bisa ratusan KB.
    size = len(source_b64 or "") + len(result.get("annotated_image") or "") + 2048
    _RESULT_STORE[sid] = {"at": time.time(), "data": result, "source": source_b64, "bytes": size}
    _RESULT_STORE.move_to_end(sid)

    limit_entries = max(10, config.RESULT_STORE_MAX)
    limit_bytes = max(16, config.RESULT_STORE_MAX_BYTES) * 1024 * 1024
    total = sum(entry["bytes"] for entry in _RESULT_STORE.values())
    while len(_RESULT_STORE) > limit_entries or (total > limit_bytes and len(_RESULT_STORE) > 1):
        _sid, dropped = _RESULT_STORE.popitem(last=False)
        total -= dropped["bytes"]


def _load_source(sid: str | None):
    """Foto sumber (thumbnail) milik sesi, atau None."""
    if not sid:
        return None
    entry = _RESULT_STORE.get(sid)
    if not entry or time.time() - entry["at"] > 7200:
        return None
    return entry.get("source")


def _load_result(sid: str):
    entry = _RESULT_STORE.get(sid)
    if not entry:
        return None
    # Hasil kedaluwarsa setelah 2 jam (mencegah memory numpuk saat hosting).
    if time.time() - entry["at"] > 7200:
        _RESULT_STORE.pop(sid, None)
        return None
    return entry["data"]


def _with_photos(celebrities) -> list:
    """
    Tambahkan URL foto untuk tiap selebriti.

    Fotonya tidak diunduh di sini (bisa 4 nama x ratusan KB, memblokir respons);
    URL-nya menunjuk proxy /api/celebrity/photo yang mengambil + meng-cache saat
    <img> meminta. credit_url menunjuk artikel Wikipedia, tempat lisensi gambar
    dicatat — atribusi yang jujur tanpa klaim tambahan.
    """
    enriched = []
    for item in celebrities or []:
        if not isinstance(item, dict) or not item.get("name"):
            continue
        name = str(item["name"])
        entry = dict(item)
        entry["photo_url"] = f"/api/celebrity/photo?name={quote(name)}"
        entry["credit_url"] = f"https://en.wikipedia.org/wiki/{quote(name.replace(' ', '_'))}"
        enriched.append(entry)
    return enriched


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
        max_upload_mb=config.MAX_UPLOAD_MB,
        max_image_size=config.MAX_IMAGE_SIZE,
    )


# ────────────────────────────────────────────────────────────────────────────
# API: Kalibrasi Cahaya (kertas putih)
# POST   /api/light  { "image": "<base64 foto kertas putih>" }
# GET    /api/light  → kalibrasi yang sedang aktif, kalau ada
# DELETE /api/light  → kembali ke kamera apa adanya
#
# Lampu ruangan menggeser hue kulit; kertas putih memberi acuan yang benar-benar
# putih sehingga koreksinya bisa dipertanggungjawabkan (lihat modules/lighting.py).
# ────────────────────────────────────────────────────────────────────────────
@app.route("/api/light", methods=["GET", "POST", "DELETE"])
def light_calibration():
    if request.method == "DELETE":
        session.pop("light", None)
        return jsonify({"ok": True, "calibrated": False})

    if request.method == "GET":
        cal = session.get("light")
        return jsonify({"ok": True, "calibrated": bool(cal), **(cal or {})})

    try:
        data = request.get_json(force=True, silent=True) or {}
        bgr_image = decode_base64_image(data.get("image"))
        info = lighting.gains_from_reference(bgr_image)
    except ValueError as e:
        # Termasuk "kertas putih tidak terlihat" — kesalahan pengguna, bukan 500.
        return jsonify({"error": str(e)}), 400

    # Disimpan di session (cookie bertanda tangan): kalibrasi ikut pengguna, bukan
    # state global, jadi dua orang di satu server tidak saling menimpa.
    session["light"] = {"gain": info["gain"], "cct": info["cct"]}
    logger.info("Kalibrasi cahaya: gain=%s cct=%s", info["gain"], info["cct"])
    return jsonify({"ok": True, "calibrated": True, **info})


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

        # 1b. Cahaya: kondisi diukur pada frame asli. Jika mode in-frame aktif,
        # kertas putih diukur dari foto yang sama (di samping wajah) supaya AWB
        # kamera identik antara kertas acuan dan kulit wajah.
        light_info = lighting.assess(bgr_image)
        in_frame = bool(data.get("in_frame"))
        if in_frame:
            face_probe = detect_face_and_extract_skin(bgr_image)
            if not face_probe.get("detected") or not face_probe.get("face_box"):
                logger.info("Analisis ditolak: wajah tidak terdeteksi")
                return jsonify({
                    "error": (
                        "Wajah tidak terdeteksi. Pastikan wajah terlihat jelas, menghadap kamera, "
                        "dan pencahayaan cukup — lalu coba lagi."
                    ),
                    "code": "no_face",
                }), 422
            try:
                in_frame_info = lighting.gains_from_in_frame(
                    bgr_image,
                    face_box=face_probe["face_box"],
                    paper_box=data.get("paper_box"),
                )
            except ValueError as e:
                logger.info("Analisis ditolak: kertas putih in-frame tidak ditemukan")
                return jsonify({"error": str(e), "code": "no_paper"}), 400
            bgr_image = lighting.apply_gains(bgr_image, in_frame_info["gain"])
            light_info["calibrated"] = True
            light_info["mode"] = "in_frame"
            light_info["gain"] = in_frame_info["gain"]
            light_info["cct"] = in_frame_info["cct"]
            light_info["paper_box"] = in_frame_info["paper_box"]
        else:
            calib = session.get("light")
            light_info["calibrated"] = bool(calib)
            if calib:
                bgr_image = lighting.apply_gains(bgr_image, calib["gain"])
                light_info["gain"] = calib["gain"]
                light_info["cct"] = calib.get("cct")

        # 2. Deteksi wajah dengan OpenCV + ekstrak region kulit.
        # Tanpa wajah tidak ada yang bisa diukur: menebak warna kulit dari
        # area tengah menghasilkan angka yang salah tapi terlihat sah, dan itu
        # justru merusak satu-satunya klaim produk ini. Jadi: tolak, jangan tebak.
        face_result = detect_face_and_extract_skin(bgr_image)
        if not face_result.get("detected") or not face_result.get("face_box"):
            logger.info("Analisis ditolak: wajah tidak terdeteksi")
            return jsonify({
                "error": (
                    "Wajah tidak terdeteksi. Pastikan wajah terlihat jelas, menghadap kamera, "
                    "dan pencahayaan cukup — lalu coba lagi."
                ),
                "code": "no_face",
            }), 422
        if in_frame and light_info.get("paper_box"):
            face_result["annotated_b64"] = annotate_paper_box(
                face_result["annotated_b64"], light_info["paper_box"]
            )
        skin_region = face_result["skin_region"]

        # 3. Ekstrak warna kulit dominan dari region yang terdeteksi
        skin_color = extract_skin_color(skin_region)

        # 4. Klasifikasi personal color dari HSL (deterministik)
        hsl = skin_color["hsl"]
        classification = classify_personal_color(hsl["h"], hsl["s"], hsl["l"])
        winner = classification["winner"]
        season = COLOR_DATA[winner]

        # Selebriti Asia TIDAK dibuat di sini. Panggilan model bisa puluhan detik
        # (terukur 69 detik pada provider lambat) dan dulu memblokir respons
        # analisis — di depan panel itu terasa seperti aplikasi hang. Kalau daftar
        # belum ada di cache, UI mengambilnya lewat /api/ai/celebrities sambil
        # menampilkan skeleton di tab Selebriti.
        season_celebrities = _with_photos(season.get("celebrities") or [])
        celebrities_pending = bool(
            llm.available()
            and not season_celebrities
            and "celebrities" not in season
        )

        session["current_season"] = winner

        result = {
            "success": True,
            "face_detected": face_result["detected"],
            "face_box": face_result["face_box"],
            "annotated_image": f"data:image/jpeg;base64,{face_result['annotated_b64']}",
            "face_crop_b64": face_result.get("face_crop_b64"),  # circular crop untuk PDF
            "skin_color": skin_color,
            "lighting": light_info,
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
                "celebrities_pending": celebrities_pending,
                "fashion": season["fashion"],
            },
        }

        sid = session.get("sid") or secrets.token_hex(8)
        session["sid"] = sid
        # Thumbnail foto sumber ikut disimpan untuk endpoint AI. Diencode dari
        # gambar yang sudah di-decode, jadi tidak ada unggahan kedua dari browser.
        try:
            source_b64 = encode_thumbnail_b64(bgr_image)
        except ValueError:
            source_b64 = None
        _store_result(sid, result, source_b64)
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
        if image_b64:
            bgr_image = decode_base64_image(image_b64)
        else:
            # Foto sudah ada di server sejak /api/analyze. Memakai yang tersimpan
            # menghindari unggahan ulang ~1 MB setiap kali AI dijalankan.
            stored = _load_source(session.get("sid"))
            if not stored:
                return jsonify({
                    "error": "Foto tidak ditemukan. Lakukan analisis dulu, lalu coba lagi."
                }), 400
            bgr_image = decode_base64_image(stored)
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


@app.route("/api/ai/celebrities", methods=["POST"])
def ai_celebrities():
    """
    Daftar selebriti untuk musim yang sedang aktif.

    Dipanggil setelah halaman hasil tampil, bukan saat analisis, supaya respons
    /api/analyze tetap di bawah satu detik. Hasil sukses di-cache di COLOR_DATA
    per musim; kegagalan tidak di-cache agar bisa dicoba lagi.
    """
    blocked = _require_ai()
    if blocked:
        return blocked
    try:
        season = _current_season()
        if not season.get("celebrities"):
            found = llm.generate_asian_celebrities(season)
            if found:
                season["celebrities"] = found
            else:
                logger.warning("Selebriti AI kosong untuk %s (tidak di-cache)", season["name_id"])
        return jsonify({
            "success": True,
            "celebrities": _with_photos(season.get("celebrities") or []),
            "model": llm.current_model(),
        })
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Kesalahan AI Selebriti")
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


# ────────────────────────────────────────────────────────────────────────────
# API: Foto selebriti (proxy + cache)
# GET /api/celebrity/photo?name=<nama>
# ────────────────────────────────────────────────────────────────────────────
@app.route("/api/celebrity/photo")
def celebrity_photo():
    name = request.args.get("name", "")
    entry = celebrity_photos.get_photo(name)
    if not entry:
        # 404 (bukan 500): foto absen adalah keadaan normal, UI memakai monogram.
        return jsonify({"error": "Foto tidak tersedia"}), 404
    response = send_file(
        io.BytesIO(entry["data"]),
        mimetype=entry["mime"],
        max_age=7 * 24 * 3600,
        download_name="selebriti",
    )
    # Cache di browser juga: foto ini tidak berubah.
    response.headers["Cache-Control"] = "public, max-age=604800, immutable"
    return response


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