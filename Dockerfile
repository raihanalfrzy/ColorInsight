# ── ColorInsight ───────────────────────────────────────────────────────────
# Satu worker + thread: result store masih in-memory (lihat catatan di app.py).
# Kalau nanti pakai --workers >1, hasil analisis & PDF export bisa mendarat di
# worker berbeda. Naikkan worker HANYA setelah store dipindah ke Redis/disk.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# cv2 (opencv-python, non-headless) butuh libGL + libglib di image slim.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Dependency dulu supaya layer cache awet saat kode berubah.
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py config.py ./
COPY modules ./modules
COPY templates ./templates
COPY static ./static

# Jangan jalan sebagai root.
RUN useradd --create-home --uid 10001 app \
    && chown -R app:app /app
USER app

EXPOSE 8000

# Konfigurasi sensitif TIDAK dibundel ke image — diberikan saat runtime:
#   docker run --env-file .env ...   (atau lewat docker compose)
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/status', timeout=4).status == 200 else 1)"

CMD ["gunicorn", \
     "--workers", "1", \
     "--threads", "4", \
     "--timeout", "180", \
     "--access-logfile", "-", \
     "--error-logfile", "-", \
     "--bind", "0.0.0.0:8000", \
     "app:app"]
