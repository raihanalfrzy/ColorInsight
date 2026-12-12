"""
ColorInsight — Foto selebriti dari Wikipedia/Wikimedia

Daftar selebriti datang dari model bahasa sebagai nama; gambarnya diambil di
sini, bukan dari model (model tidak bisa memuat gambar, dan hotlink mentah ke
Wikipedia akan diblokir referrer serta membocorkan IP pengunjung ke pihak lain).

Alur: nama → cari halaman di Wikipedia Inggris → ambil gambar utama halaman
(prop=pageimages) → unduh berkas dari upload.wikimedia.org → simpan di cache
disk + memori. Nama yang tidak punya foto cukup mengembalikan None, dan UI
menampilkan monogram — bukan kartu rusak.

Keamanan: hanya host *.wikimedia.org yang boleh diunduh (cegah SSRF), ukuran
dibatasi, dan nama halaman di-escape sebelum masuk query.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import threading
import time
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen

import config

logger = logging.getLogger(__name__)

USER_AGENT = (
    "ColorInsight/2.0 (proyek akademik personal color; "
    "https://github.com/PSY222/Colorinsight) python-urllib"
)
API_URL = "https://en.wikipedia.org/w/api.php"
THUMB_WIDTH = 480
MAX_BYTES = 4 * 1024 * 1024
ALLOWED_HOSTS = ("upload.wikimedia.org", "wikimedia.org", "wikipedia.org")

_MEM: dict[str, tuple[float, dict | None]] = {}
_LOCK = threading.Lock()
_MEM_TTL = 7 * 24 * 3600
_MEM_MAX = 400


# ── Utilitas ───────────────────────────────────────────────────────────────
def normalize_name(raw: str | None) -> str:
    """Bersihkan nama selebriti dari model: satu baris, tanpa kendali, <= 60 char."""
    name = " ".join(str(raw or "").split())
    name = "".join(ch for ch in name if ch.isprintable())
    return name[:60]


def _cache_key(name: str) -> str:
    return hashlib.sha1(name.casefold().encode("utf-8")).hexdigest()


def _cache_paths(name: str) -> tuple[str, str]:
    key = _cache_key(name)
    base = config.CELEBRITY_CACHE_DIR
    return (
        os.path.join(base, key + ".bin"),
        os.path.join(base, key + ".json"),
    )


def _is_allowed_url(url: str) -> bool:
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    if parts.scheme != "https":
        return False
    host = (parts.hostname or "").lower()
    return any(host == h or host.endswith("." + h) for h in ALLOWED_HOSTS)


def _fetch(url: str, accept: str = "*/*") -> bytes:
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept})
    with urlopen(request, timeout=config.CELEBRITY_TIMEOUT) as response:
        length = response.headers.get("Content-Length")
        if length and int(length) > MAX_BYTES:
            raise ValueError("gambar terlalu besar")
        return response.read(MAX_BYTES + 1)


# ── Pencarian di Wikipedia ─────────────────────────────────────────────────
def _page_image_url(name: str) -> tuple[str | None, str | None]:
    """
    URL gambar utama halaman (dan judul halaman), atau (None, None).

    Dua percobaan: judul persis (dengan redirect), lalu pencarian. Pencarian
    bisa mengembalikan halaman yang salah, jadi hasilnya hanya dipakai kalau
    judulnya memuat nama yang dicari.
    """
    query = {
        "action": "query",
        "format": "json",
        "formatversion": "2",
        "prop": "pageimages",
        "piprop": "thumbnail|name",
        "pithumbsize": str(THUMB_WIDTH),
        "redirects": "1",
        "titles": name,
    }
    try:
        payload = json.loads(_fetch(API_URL + "?" + urlencode(query), "application/json"))
        pages = (payload.get("query") or {}).get("pages") or []
        if pages:
            page = pages[0]
            thumb = (page.get("thumbnail") or {}).get("source")
            if thumb:
                return thumb, page.get("title")
    except Exception as exc:  # noqa: BLE001 — jaringan/JSON, selalu boleh gagal
        logger.info("Pencarian gambar Wikipedia gagal untuk %r: %s", name, exc)

    search = {
        "action": "query",
        "format": "json",
        "formatversion": "2",
        "generator": "search",
        "gsrsearch": name,
        "gsrlimit": "1",
        "prop": "pageimages",
        "piprop": "thumbnail|name",
        "pithumbsize": str(THUMB_WIDTH),
    }
    try:
        payload = json.loads(_fetch(API_URL + "?" + urlencode(search), "application/json"))
        pages = (payload.get("query") or {}).get("pages") or []
        for page in pages:
            thumb = (page.get("thumbnail") or {}).get("source")
            title = page.get("title") or ""
            # Tolak hasil pencarian yang jelas bukan orang yang dimaksud.
            if thumb and name.split()[0].casefold() in title.casefold():
                return thumb, title
    except Exception as exc:  # noqa: BLE001
        logger.info("Pencarian cadangan gambar gagal untuk %r: %s", name, exc)
    return None, None


def _sniff_mime(data: bytes) -> str | None:
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def _read_disk(name: str) -> dict | None:
    bin_path, meta_path = _cache_paths(name)
    try:
        with open(meta_path, "r", encoding="utf-8") as handle:
            meta = json.load(handle)
        if time.time() - float(meta.get("saved_at", 0)) > config.CELEBRITY_CACHE_DAYS * 86400:
            return None
        with open(bin_path, "rb") as handle:
            data = handle.read()
    except (OSError, ValueError):
        return None
    if not data:
        return None
    return {"data": data, "mime": meta.get("mime") or "image/jpeg",
            "source": meta.get("source") or "", "page": meta.get("page") or ""}


def _write_disk(name: str, entry: dict) -> None:
    bin_path, meta_path = _cache_paths(name)
    try:
        os.makedirs(config.CELEBRITY_CACHE_DIR, exist_ok=True)
        tmp_bin, tmp_meta = bin_path + ".tmp", meta_path + ".tmp"
        with open(tmp_bin, "wb") as handle:
            handle.write(entry["data"])
        with open(tmp_meta, "w", encoding="utf-8") as handle:
            json.dump({
                "mime": entry["mime"],
                "source": entry["source"],
                "page": entry["page"],
                "saved_at": time.time(),
            }, handle)
        os.replace(tmp_bin, bin_path)
        os.replace(tmp_meta, meta_path)
    except OSError as exc:
        logger.info("Tidak bisa menulis cache foto selebriti: %s", exc)


def _remember(name: str, entry: dict | None) -> None:
    key = _cache_key(name)
    with _LOCK:
        _MEM[key] = (time.time(), entry)
        if len(_MEM) > _MEM_MAX:
            for stale_key, (saved_at, _) in list(_MEM.items()):
                if time.time() - saved_at > _MEM_TTL:
                    _MEM.pop(stale_key, None)
            while len(_MEM) > _MEM_MAX:
                _MEM.pop(next(iter(_MEM)), None)


# ── API publik ─────────────────────────────────────────────────────────────
def get_photo(raw_name: str) -> dict | None:
    """
    Foto potret untuk nama selebriti.

    Return dict {data, mime, source, page} atau None kalau tidak ada foto.
    Hasil negatif juga di-cache supaya nama tanpa foto tidak ditanyakan ulang
    ke Wikipedia pada setiap permintaan.
    """
    if not config.CELEBRITY_PHOTOS:
        return None
    name = normalize_name(raw_name)
    if not name:
        return None

    key = _cache_key(name)
    with _LOCK:
        cached = _MEM.get(key)
    if cached and time.time() - cached[0] < _MEM_TTL:
        return cached[1]

    entry = _read_disk(name)
    if entry is not None:
        _remember(name, entry)
        return entry

    entry = None
    thumb_url, page_title = _page_image_url(name)
    if thumb_url and _is_allowed_url(thumb_url):
        try:
            data = _fetch(thumb_url, "image/*")
        except Exception as exc:  # noqa: BLE001
            logger.info("Unduh foto %r gagal: %s", name, exc)
            data = b""
        mime = _sniff_mime(data) if data else None
        if mime and len(data) <= MAX_BYTES:
            entry = {
                "data": data,
                "mime": mime,
                "source": thumb_url,
                "page": page_title or name,
            }
            _write_disk(name, entry)

    _remember(name, entry)
    return entry


def stats() -> dict:
    """Ringkasan cache untuk /api/status (tanpa membocorkan isi)."""
    return {"memory_entries": len(_MEM), "dir": config.CELEBRITY_CACHE_DIR}
