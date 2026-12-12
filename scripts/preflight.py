#!/usr/bin/env python3
"""
ColorInsight — preflight sebelum dibuka ke internet.

Memeriksa hal-hal yang kalau salah baru ketahuan setelah situs publik: secret
key kosong (semua sesi hilang tiap restart), DEBUG menyala (source & stack
trace terbuka), CORS wildcard, rate limit mati, `.env` ikut ter-commit, atau
kunci API tertulis di file yang dilacak git.

    python scripts/preflight.py
    python scripts/preflight.py --strict   # WARN juga menggagalkan

Kode keluar: 0 = boleh lanjut, 1 = ada FAIL (atau WARN pada --strict).
"""

from __future__ import annotations

import argparse
import os
import re
import stat
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

PASS, WARN, FAIL = "PASS", "WARN", "FAIL"
results: list[tuple[str, str, str]] = []


def add(level: str, name: str, detail: str = "") -> None:
    results.append((level, name, detail))


# ── Pemeriksaan konfigurasi ────────────────────────────────────────────────
def check_config() -> None:
    import config

    secret = config.SECRET_KEY or ""
    if not secret:
        add(FAIL, "FLASK_SECRET_KEY kosong",
            "session (dan hasil analisis) hilang setiap restart; setiap worker "
            "punya kunci sendiri sehingga PDF export bisa gagal.")
    elif len(secret) < 32:
        add(WARN, "FLASK_SECRET_KEY pendek",
            f"{len(secret)} karakter; gunakan >= 32 (token_urlsafe(48)).")
    else:
        add(PASS, "FLASK_SECRET_KEY terisi")

    if config.DEBUG:
        add(FAIL, "DEBUG menyala", "membocorkan source dan stack trace ke pengunjung.")
    else:
        add(PASS, "DEBUG mati")

    if config.SSL_ADHOC:
        add(WARN, "SSL_ADHOC menyala",
            "sertifikat self-signed; hanya untuk uji lokal, bukan untuk publik.")

    if any(origin.strip() == "*" for origin in config.CORS_ORIGINS):
        add(FAIL, "CORS wildcard", "batasi ke origin yang benar-benar dipakai.")
    else:
        add(PASS, "CORS terbatas" if config.CORS_ORIGINS else "CORS same-origin")

    if not config.RATE_LIMIT_ENABLED:
        add(FAIL, "Rate limit mati", "kuota penyedia AI bisa dihabiskan satu pengunjung.")
    else:
        add(PASS, "Rate limit aktif")

    if not config.ai_available():
        add(WARN, "Penyedia AI belum dikonfigurasi",
            "analisis tetap jalan; fitur AI nonaktif. Fitur ini bagian dari demo.")
    else:
        add(PASS, "Penyedia AI siap")

    if not 1 <= config.MAX_CONTENT_LENGTH_MB <= 16:
        add(WARN, "MAX_CONTENT_LENGTH_MB tidak wajar",
            f"{config.MAX_CONTENT_LENGTH_MB} MB; 4–8 MB cukup untuk foto 1024 px.")
    if config.MAX_UPLOAD_MB > config.MAX_CONTENT_LENGTH_MB:
        add(FAIL, "MAX_UPLOAD_MB > MAX_CONTENT_LENGTH_MB",
            "frontend akan mengizinkan berkas yang pasti ditolak server.")
    else:
        add(PASS, "Batas unggah konsisten dengan batas body")

    if config.TRUSTED_PROXY_HOPS <= 0:
        add(WARN, "TRUSTED_PROXY_HOPS = 0",
            "di belakang Caddy/nginx semua klien tampak satu IP → rate limit "
            "menjadi global. Set 1 kalau ada satu reverse proxy.")
    else:
        add(PASS, f"Proxy tepercaya: {config.TRUSTED_PROXY_HOPS} hop")


# ── Kebersihan repo ────────────────────────────────────────────────────────
def git(*args: str) -> str:
    try:
        return subprocess.run(
            ["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=20,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def check_repo() -> None:
    if not os.path.isdir(os.path.join(ROOT, ".git")):
        add(WARN, "Bukan repo git", "pemeriksaan kebersihan repo dilewati.")
        return

    ignored = git("check-ignore", ".env").strip()
    if ignored:
        add(PASS, ".env diabaikan git")
    elif os.path.exists(os.path.join(ROOT, ".env")):
        add(FAIL, ".env TIDAK diabaikan git", "tambahkan .env ke .gitignore sekarang.")

    tracked = [line for line in git("ls-files").splitlines() if line.strip()]
    risky = [
        p for p in tracked
        if re.search(r"(^|/)\.env($|\.(?!example))|\.pem$|\.key$|id_rsa|credentials\.json$", p)
    ]
    if risky:
        add(FAIL, "File sensitif terlacak git", ", ".join(risky[:5]))
    else:
        add(PASS, "Tidak ada berkas sensitif terlacak")

    patterns = [
        (re.compile(r"AIza[0-9A-Za-z_\-]{30,}"), "kunci Google API"),
        (re.compile(r"sk-[A-Za-z0-9]{24,}"), "kunci bergaya OpenAI"),
        (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "private key"),
    ]
    hits: list[str] = []
    for path in tracked:
        if not path.endswith((".py", ".js", ".html", ".css", ".md", ".yml", ".yaml", ".json", ".example")):
            continue
        if path.endswith(".env.example"):
            continue
        try:
            with open(os.path.join(ROOT, path), "r", encoding="utf-8", errors="ignore") as handle:
                text = handle.read()
        except OSError:
            continue
        for pattern, label in patterns:
            if pattern.search(text):
                hits.append(f"{path} ({label})")
    if hits:
        add(FAIL, "Kemungkinan kunci API tertulis di file terlacak", ", ".join(hits[:5]))
    else:
        add(PASS, "Tidak ada pola kunci API di file terlacak")

    for path in (".env",):
        full = os.path.join(ROOT, path)
        if os.path.exists(full):
            mode = os.stat(full).st_mode
            if mode & (stat.S_IRGRP | stat.S_IROTH):
                add(WARN, f"{path} terbaca grup/others", "jalankan: chmod 600 .env")


# ── Pemeriksaan runtime ────────────────────────────────────────────────────
def check_runtime() -> None:
    import app as app_module

    client = app_module.app.test_client()
    response = client.get("/api/status")
    if response.status_code != 200:
        add(FAIL, "/api/status tidak menjawab 200", f"status {response.status_code}")
    else:
        add(PASS, "/api/status sehat")

    headers = response.headers
    required = {
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": None,
        "X-Frame-Options": None,
        "Content-Security-Policy": None,
    }
    missing = [name for name in required if name not in headers]
    if missing:
        add(FAIL, "Header keamanan belum lengkap", ", ".join(missing))
    else:
        add(PASS, "Header keamanan terpasang")

    page = client.get("/")
    if page.status_code == 200 and "ColorInsight" in page.data.decode("utf-8", "ignore"):
        add(PASS, "Halaman utama merender")
    else:
        add(FAIL, "Halaman utama gagal dirender", f"status {page.status_code}")

    # Pesan kosong: rate limit tetap dihitung (hook jalan sebelum validasi),
    # jadi header bisa diperiksa tanpa memanggil model dan membakar kuota.
    limits = client.post("/api/ai/chat", json={"message": ""})
    if "X-RateLimit-Limit" in limits.headers:
        add(PASS, "Rate limit melaporkan kuota")
    else:
        add(WARN, "Header X-RateLimit-* tidak muncul", "cek ratelimit.scope_for_path.")

    try:
        os.makedirs(app_module.config.CELEBRITY_CACHE_DIR, exist_ok=True)
        probe = os.path.join(app_module.config.CELEBRITY_CACHE_DIR, ".preflight")
        with open(probe, "w", encoding="utf-8") as handle:
            handle.write("ok")
        os.remove(probe)
        add(PASS, "Cache foto selebriti bisa ditulis")
    except OSError as exc:
        add(WARN, "Cache foto selebriti tidak bisa ditulis", str(exc))


def check_deploy_files() -> None:
    compose = os.path.join(ROOT, "docker-compose.yml")
    dockerfile = os.path.join(ROOT, "Dockerfile")
    if os.path.exists(compose):
        text = open(compose, encoding="utf-8").read()
        if "mem_limit" in text:
            add(PASS, "docker-compose membatasi memori")
        else:
            add(WARN, "docker-compose tanpa mem_limit", "container bisa memakan seluruh RAM host.")
        if "ports:" in text and "127.0.0.1" not in text:
            add(WARN, "Port dipublikasikan ke semua antarmuka",
                "bind ke 127.0.0.1 lalu biarkan Caddy meneruskan, atau pastikan firewall.")
    else:
        add(WARN, "docker-compose.yml tidak ada")

    if os.path.exists(dockerfile):
        text = open(dockerfile, encoding="utf-8").read()
        if re.search(r"--workers\",\s*\"1\"", text):
            add(PASS, "Satu worker gunicorn (store hasil in-memory)")
        else:
            add(WARN, "Worker gunicorn > 1",
                "result store in-memory: PDF export bisa mendarat di worker lain.")
        if "USER " in text:
            add(PASS, "Container berjalan sebagai non-root")
        else:
            add(WARN, "Container berjalan sebagai root")

    add(WARN, "TLS dan HSTS di reverse proxy",
        "pastikan Caddy/nginx menangani HTTPS + header Strict-Transport-Security "
        "dan blokir akses langsung ke port aplikasi.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Preflight ColorInsight")
    parser.add_argument("--strict", action="store_true", help="WARN juga menggagalkan")
    args = parser.parse_args()

    check_config()
    check_repo()
    check_runtime()
    check_deploy_files()

    width = max(len(name) for _, name, _ in results)
    for level, name, detail in results:
        print(f"{level:4}  {name.ljust(width)}  {detail}")

    fails = sum(1 for level, _, _ in results if level == FAIL)
    warns = sum(1 for level, _, _ in results if level == WARN)
    print(f"\n{len(results)} pemeriksaan · {fails} gagal · {warns} peringatan")
    if fails:
        print("JANGAN buka ke internet sebelum FAIL di atas dibereskan.")
        return 1
    if warns and args.strict:
        print("Peringatan dianggap gagal karena --strict.")
        return 1
    print("Tidak ada penghalang. Periksa peringatan di atas sebelum publik.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
