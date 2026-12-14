"""
ColorInsight — Pembatas laju per IP

Endpoint AI memakai kuota penyedia (Gemini free tier dihitung per proyek), jadi
satu pengunjung yang menekan tombol berulang kali bisa menghabiskan jatah untuk
semua orang. Pembatas ini adalah token bucket per (cakupan, IP):

- Kapasitas burst = batas per menit, isi ulang merata sepanjang 60 detik.
  Permintaan pertama tetap dilayani; setelah burst habis klien harus menunggu.
- Semua state di memori proses. Dengan gunicorn --workers 1 (konfigurasi
  proyek) ini satu-satunya sumber kebenaran; kalau nanti worker ditambah,
  batas efektif menjadi workers x nilai di bawah, atau pindahkan _BUCKETS
  ke Redis.
- IP diambil dari request.remote_addr, kecuali TRUSTED_PROXY_HOPS > 0
  (berjalan di belakang Caddy/nginx). Tanpa nilai itu, header
  X-Forwarded-For diabaikan sehingga klien tidak bisa memalsukan IP-nya.
"""

from __future__ import annotations

import ipaddress
import threading
import time
from dataclasses import dataclass, field

import config

# Cakupan → nama atribut config. Dibaca saat dipakai (bukan saat import) supaya
# test dan operator bisa mengubah batas tanpa me-restart proses.
SCOPE_SETTINGS = {
    "analyze": "RATE_LIMIT_ANALYZE_PER_MIN",
    "ai_vision": "RATE_LIMIT_AI_VISION_PER_MIN",
    "ai_text": "RATE_LIMIT_AI_TEXT_PER_MIN",
    "ai_chat": "RATE_LIMIT_AI_CHAT_PER_MIN",
    "celebrity": "RATE_LIMIT_CELEBRITY_PER_MIN",
}

# Urutan penting: awalan terpanjang diperiksa lebih dulu.
PATH_SCOPES = (
    ("/api/ai/style", "ai_vision"),
    ("/api/ai/outfit", "ai_vision"),
    ("/api/ai/makeup", "ai_text"),
    ("/api/ai/celebrities", "ai_text"),
    ("/api/ai/chat", "ai_chat"),
    ("/api/celebrity/photo", "celebrity"),
    ("/api/light", "analyze"),
    ("/api/analyze", "analyze"),
)

WINDOW_SECONDS = 60.0


def scope_for_path(path: str) -> str | None:
    """Nama cakupan untuk sebuah path, atau None kalau tidak dibatasi."""
    for prefix, scope in PATH_SCOPES:
        if path == prefix or path.startswith(prefix + "/"):
            return scope
    return None


def client_ip(headers, remote_addr: str | None) -> str:
    """
    IP klien sebenarnya.

    Hanya percaya X-Forwarded-For kalau TRUSTED_PROXY_HOPS > 0, dan ambil entri
    ke-N dari kanan: entri paling kiri ditulis klien sendiri, jadi bisa dipalsukan.
    """
    hops = max(0, config.TRUSTED_PROXY_HOPS)
    if hops and headers:
        forwarded = headers.get("X-Forwarded-For", "")
        parts = [p.strip() for p in forwarded.split(",") if p.strip()]
        if len(parts) >= hops:
            candidate = parts[-hops]
            try:
                ipaddress.ip_address(candidate)
            except ValueError:
                pass
            else:
                return candidate
    return remote_addr or "unknown"


@dataclass
class _Bucket:
    tokens: float
    updated: float = field(default_factory=time.monotonic)


_BUCKETS: dict[tuple[str, str], _Bucket] = {}
_LOCK = threading.Lock()
_MAX_KEYS = 4096


def _prune_locked(now: float) -> None:
    """Buang bucket yang sudah penuh kembali; jaga ukuran store tetap kecil."""
    if len(_BUCKETS) <= _MAX_KEYS:
        return
    stale = [key for key, b in _BUCKETS.items() if now - b.updated > 600]
    for key in stale:
        _BUCKETS.pop(key, None)


def check(scope: str, identity: str) -> dict:
    """
    Konsumsi satu token untuk (scope, identity).

    Return dict: allowed, limit, remaining, retry_after (detik, 0 kalau boleh).
    """
    limit = int(getattr(config, SCOPE_SETTINGS.get(scope, ""), 0) or 0)
    if not config.RATE_LIMIT_ENABLED or limit <= 0:
        return {"allowed": True, "limit": limit, "remaining": limit, "retry_after": 0}

    now = time.monotonic()
    refill_per_sec = limit / WINDOW_SECONDS
    key = (scope, identity)

    with _LOCK:
        bucket = _BUCKETS.get(key)
        if bucket is None:
            bucket = _Bucket(tokens=float(limit))
            _BUCKETS[key] = bucket
        else:
            elapsed = max(0.0, now - bucket.updated)
            bucket.tokens = min(float(limit), bucket.tokens + elapsed * refill_per_sec)
            bucket.updated = now

        if bucket.tokens >= 1.0:
            bucket.tokens -= 1.0
            result = {
                "allowed": True,
                "limit": limit,
                "remaining": int(bucket.tokens),
                "retry_after": 0,
            }
        else:
            missing = 1.0 - bucket.tokens
            result = {
                "allowed": False,
                "limit": limit,
                "remaining": 0,
                "retry_after": max(1, int(missing / refill_per_sec + 0.999)),
            }
        _prune_locked(now)
        return result


def headers_for(result: dict) -> dict:
    """Header X-RateLimit-* standar untuk respons sukses maupun 429."""
    out = {
        "X-RateLimit-Limit": str(result["limit"]),
        "X-RateLimit-Remaining": str(max(0, result["remaining"])),
    }
    if result["retry_after"]:
        out["Retry-After"] = str(result["retry_after"])
    return out


def reset() -> None:
    """Kosongkan semua bucket (dipakai test)."""
    with _LOCK:
        _BUCKETS.clear()
