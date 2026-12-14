"""
ColorInsight — Modul Analisis Warna
Klasifikasi personal color menggunakan HSL dari warna kulit
"""

import colorsys
import numpy as np


# ── Data Palet Warna per Musim ──────────────────────────────────────────────
COLOR_DATA = {
    "spring": {
        "name": "Spring",
        "name_id": "Musim Semi",
        "korean_name": "봄 웜톤",
        "emoji": "🌸",
        "type": "Hangat & Cerah",
        "description": (
            "Hangat dan terang. Warna kulitmu ada di sisi hangat dengan kontras yang "
            "cukup. Warna jernih seperti persik, koral, dan krem gading biasanya cocok; "
            "biru navy dan hitam pekat sering membuat wajah terlihat pucat."
        ),
        "keywords": ["Hangat", "Cerah", "Segar", "Bersinar", "Persik"],
        "accent_color": "#F4A29A",
        "best_colors": [
            {"hex": "#F4A29A", "name": "Merah Muda Peach"},
            {"hex": "#F7C17A", "name": "Madu Hangat"},
            {"hex": "#E8876A", "name": "Koral Senja"},
            {"hex": "#F5D5A0", "name": "Krem Gading"},
            {"hex": "#C8E8A0", "name": "Hijau Limau"},
            {"hex": "#F0A090", "name": "Pink Salmon"},
            {"hex": "#E8C88A", "name": "Camel Hangat"},
            {"hex": "#F8E0B0", "name": "Champagne"},
            {"hex": "#D4A070", "name": "Terakota Muda"},
            {"hex": "#A8D890", "name": "Hijau Semi"},
        ],
        "avoid_colors": [
            {"hex": "#1A1A2E", "name": "Hitam Pekat"},
            {"hex": "#4A3060", "name": "Ungu Gelap"},
            {"hex": "#2A4A6A", "name": "Biru Navy"},
            {"hex": "#808080", "name": "Abu-abu Dingin"},
        ],
        "makeup": {
            "foundation": "Beige hangat dengan dasar peach",
            "blush": "Peach, koral, salmon",
            "lipstick": [
                {"color": "#E8734A", "name": "Koral"},
                {"color": "#F0907A", "name": "Pink Hangat"},
                {"color": "#F4B896", "name": "Peach Nude"},
                {"color": "#E85540", "name": "Merah Jernih"},
            ],
            "eyeshadow": [
                {"color": "#C4875A", "name": "Coklat Hangat"},
                {"color": "#E8B070", "name": "Emas Peach"},
                {"color": "#98B878", "name": "Hijau Sage"},
            ],
            "eyeliner": "Coklat hangat, coklat keemasan",
        },

        "fashion": {
            "casual": ["Blus peach", "Trench coat camel hangat", "Rajutan gading", "Kaus koral"],
            "formal": ["Blazer beige hangat", "Dress koral", "Setelan champagne"],
            "accessories": ["Perhiasan emas", "Tas kulit camel", "Heels nude hangat"],
        },
    },

    "summer": {
        "name": "Summer",
        "name_id": "Musim Panas",
        "korean_name": "여름 쿨톤",
        "emoji": "🌊",
        "type": "Dingin & Lembut",
        "description": (
            "Dingin dan lembut. Undertone merah muda lebih cocok dengan warna yang tidak "
            "menyala: lavender, rose, biru powder, dan sage. Oranye dan emas pekat "
            "biasanya menarik perhatian dari wajah."
        ),
        "keywords": ["Dingin", "Lembut", "Kalem", "Elegan", "Mawar"],
        "accent_color": "#7FA8D4",
        "best_colors": [
            {"hex": "#B0C8E8", "name": "Biru Powder"},
            {"hex": "#D4B0D8", "name": "Lavender Lembut"},
            {"hex": "#E8B8CC", "name": "Mawar Dusty"},
            {"hex": "#C0D8D0", "name": "Mint Sage"},
            {"hex": "#D8C8E0", "name": "Mauve"},
            {"hex": "#B8D4C4", "name": "Sage Lembut"},
            {"hex": "#E0D0E8", "name": "Lilac"},
            {"hex": "#C4D4E4", "name": "Biru Langit"},
            {"hex": "#D8B8C4", "name": "Beige Mawar"},
            {"hex": "#B0C8B8", "name": "Mint Lembut"},
        ],
        "avoid_colors": [
            {"hex": "#FF6600", "name": "Oranye Terang"},
            {"hex": "#FFD700", "name": "Kuning Emas"},
            {"hex": "#8B4513", "name": "Coklat Hangat"},
            {"hex": "#FF0000", "name": "Merah Menyala"},
        ],
        "makeup": {
            "foundation": "Beige netral dingin dengan dasar pink",
            "blush": "Mawar, dusty pink, mauve",
            "lipstick": [
                {"color": "#D4708A", "name": "Pink Mawar"},
                {"color": "#B87890", "name": "Mauve"},
                {"color": "#9060A0", "name": "Berry"},
                {"color": "#C05060", "name": "Merah Lembut"},
            ],
            "eyeshadow": [
                {"color": "#9880A8", "name": "Ungu Dusty"},
                {"color": "#A09098", "name": "Taupe Dingin"},
                {"color": "#7890A8", "name": "Biru Slate"},
            ],
            "eyeliner": "Coklat gelap, hitam lembut, plum",
        },

        "fashion": {
            "casual": ["Kemeja biru powder", "Kardigan lavender", "Jeans abu lembut", "Kaus dusty rose"],
            "formal": ["Setelan dove grey", "Dress navy", "Blazer soft plum"],
            "accessories": ["Perhiasan perak", "Tas abu", "Heels nude dingin"],
        },
    },

    "autumn": {
        "name": "Autumn",
        "name_id": "Musim Gugur",
        "korean_name": "가을 웜톤",
        "emoji": "🍂",
        "type": "Hangat & Dalam",
        "description": (
            "Hangat dan dalam. Warna yang punya kedalaman cocok di sini: karat, hijau "
            "hutan, camel, dan terakota. Pink menyala dan cyan terang umumnya terlalu "
            "keras untuk wajahmu."
        ),
        "keywords": ["Hangat", "Dalam", "Kalem", "Membumi", "Kaya"],
        "accent_color": "#C4855A",
        "best_colors": [
            {"hex": "#C4855A", "name": "Terakota"},
            {"hex": "#8B6040", "name": "Karamel"},
            {"hex": "#6A8040", "name": "Hijau Olive"},
            {"hex": "#B87040", "name": "Oranye Bakar"},
            {"hex": "#7A5840", "name": "Coklat Hangat"},
            {"hex": "#C8A070", "name": "Tan Hangat"},
            {"hex": "#9A6850", "name": "Karat"},
            {"hex": "#588060", "name": "Hijau Hutan"},
            {"hex": "#D4A060", "name": "Amber Emas"},
            {"hex": "#806048", "name": "Coklat Gelap"},
        ],
        "avoid_colors": [
            {"hex": "#FF69B4", "name": "Pink Menyala"},
            {"hex": "#00FFFF", "name": "Biru Cyan"},
            {"hex": "#EE82EE", "name": "Violet Terang"},
            {"hex": "#F5F5F5", "name": "Putih Murni"},
        ],
        "makeup": {
            "foundation": "Beige keemasan dan tan hangat",
            "blush": "Terakota, tembaga hangat, brick",
            "lipstick": [
                {"color": "#C47050", "name": "Terakota"},
                {"color": "#B85038", "name": "Karat"},
                {"color": "#C09070", "name": "Nude Hangat"},
                {"color": "#903020", "name": "Auburn Gelap"},
            ],
            "eyeshadow": [
                {"color": "#9A6040", "name": "Coklat Hangat"},
                {"color": "#808040", "name": "Olive"},
                {"color": "#B07040", "name": "Tembaga"},
            ],
            "eyeliner": "Coklat gelap, hijau hutan, burgundy",
        },

        "fashion": {
            "casual": ["Sweater karat", "Jaket hijau olive", "Mantel camel", "Jeans coklat hangat"],
            "formal": ["Dress oranye bakar", "Blazer coklat", "Setelan hijau hutan"],
            "accessories": ["Perhiasan emas", "Tas kulit camel", "Boots coklat hangat"],
        },
    },

    "winter": {
        "name": "Winter",
        "name_id": "Musim Dingin",
        "korean_name": "겨울 쿨톤",
        "emoji": "❄️",
        "type": "Dingin & Berani",
        "description": (
            "Dingin dan berani. Kontras tinggi adalah kuncinya: merah sejati, biru royal, "
            "putih bersih, dan hitam. Warna pastel dan hangat biasanya membuat wajah "
            "terlihat kusam."
        ),
        "keywords": ["Dingin", "Berani", "Tegas", "Kontras", "Mencolok"],
        "accent_color": "#5C7A9E",
        "best_colors": [
            {"hex": "#1A2A4A", "name": "Biru Navy"},
            {"hex": "#C02030", "name": "Merah Sejati"},
            {"hex": "#F5F5F5", "name": "Putih Bersih"},
            {"hex": "#1A1A1A", "name": "Hitam Murni"},
            {"hex": "#4060A0", "name": "Biru Royal"},
            {"hex": "#800080", "name": "Ungu"},
            {"hex": "#008080", "name": "Teal"},
            {"hex": "#C8205A", "name": "Fuchsia"},
            {"hex": "#203060", "name": "Biru Tengah Malam"},
            {"hex": "#507060", "name": "Zamrud"},
        ],
        "avoid_colors": [
            {"hex": "#F4A29A", "name": "Peach"},
            {"hex": "#C4855A", "name": "Terakota"},
            {"hex": "#F7C17A", "name": "Kuning Hangat"},
            {"hex": "#C8A070", "name": "Camel"},
        ],
        "makeup": {
            "foundation": "Netral dingin, pink-beige, porcelain",
            "blush": "Mawar dalam, berry, pink dingin",
            "lipstick": [
                {"color": "#C01828", "name": "Merah Sejati"},
                {"color": "#903060", "name": "Berry"},
                {"color": "#C02070", "name": "Fuchsia"},
                {"color": "#801030", "name": "Wine"},
            ],
            "eyeshadow": [
                {"color": "#505060", "name": "Charcoal Dingin"},
                {"color": "#909098", "name": "Abu Perak"},
                {"color": "#8090B0", "name": "Biru Es"},
            ],
            "eyeliner": "Hitam pekat, navy gelap, plum",
        },

        "fashion": {
            "casual": ["Kemeja putih crisp", "Jeans hitam", "Peacoat navy", "Kaus biru royal"],
            "formal": ["Dress merah sejati", "Setelan hitam tailored", "Gaun midnight navy"],
            "accessories": ["Perhiasan perak", "Tas kulit hitam", "Sepatu pantofel hitam"],
        },
    },
}


def rgb_to_hsl(r: int, g: int, b: int) -> tuple[float, float, float]:
    """Konversi RGB (0-255) ke HSL (H: 0-360, S: 0-100, L: 0-100)."""
    r_n, g_n, b_n = r / 255.0, g / 255.0, b / 255.0
    h, l, s = colorsys.rgb_to_hls(r_n, g_n, b_n)
    return round(h * 360, 1), round(s * 100, 1), round(l * 100, 1)


def skin_mask(image_array: np.ndarray) -> np.ndarray:
    """
    Masker piksel kulit (BGR) berbasis warna.

    Satu definisi dipakai dua tempat: ekstraksi warna dan pencarian batas atas
    wajah. Kalau ambangnya berubah, keduanya ikut berubah — versi lama punya
    salinan rumus di masing-masing modul dan bisa menyimpang.
    """
    rgb = image_array[:, :, ::-1].astype(np.float32)
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    return (
        (r > 80) & (g > 50) & (b > 30) &
        (r > g) & (r > b) &
        ((r - g) < 120) & ((r - b) < 130) &
        (np.abs(g - b) < 80)
    )


def extract_skin_color(image_array: np.ndarray) -> dict:
    """
    Ekstrak warna kulit dominan dari array gambar (BGR format dari OpenCV).
    Returns dict dengan rgb, hex, dan hsl.
    """
    mask = skin_mask(image_array)
    rgb_arr = image_array[:, :, ::-1].reshape(-1, 3).astype(np.float32)
    skin_pixels = int(mask.sum())
    # Fallback jujur: kalau masker kulit hampir tidak menemukan piksel, angkanya
    # adalah rata-rata seluruh area — itu harus terlihat di UI, bukan disembunyikan.
    used_fallback = skin_pixels < 100
    if used_fallback:
        mean_rgb = rgb_arr.mean(axis=0)
    else:
        mean_rgb = rgb_arr[mask.reshape(-1)].mean(axis=0)

    r_val = int(np.clip(mean_rgb[0], 0, 255))
    g_val = int(np.clip(mean_rgb[1], 0, 255))
    b_val = int(np.clip(mean_rgb[2], 0, 255))

    hex_color = f"#{r_val:02x}{g_val:02x}{b_val:02x}"
    h, s, l = rgb_to_hsl(r_val, g_val, b_val)

    return {
        "rgb": {"r": r_val, "g": g_val, "b": b_val},
        "hex": hex_color,
        "hsl": {"h": h, "s": s, "l": l},
        # Bukti pengukuran untuk UI: berapa piksel yang benar-benar dihitung,
        # dan apakah masker kulit gagal (fallback ke seluruh area).
        "pixels": skin_pixels if not used_fallback else int(rgb_arr.shape[0]),
        "fallback": used_fallback,
    }


def classify_personal_color(h: float, s: float, l: float) -> dict:
    """
    Klasifikasi personal color berdasarkan nilai HSL kulit.

    Aturan ambang tetap sama dengan versi Penulisan Ilmiah, hanya dibuat
    DETERMINISTIK dan saling eksklusif:

    - Versi lama memakai random.randint(-4, 4) sebagai "variasi", sehingga satu
      foto yang sama bisa menghasilkan tipe berbeda setiap kali dianalisis
      (sangat terasa di mode real-time).
    - Versi lama membolehkan is_warm dan is_cool bernilai True bersamaan
      (mis. h=10 dengan s>30), sehingga dua musim dapat skor +40 sekaligus.

    Returns dict: { winner, scores: {spring, summer, autumn, winter} }
    Scores selalu berjumlah tepat 100 dan bisa direproduksi.
    """
    # ── Sumbu undertone: hangat (kuning-keemasan) vs dingin (pink/kebiruan).
    is_warm = 10 <= h <= 45
    is_cool = not is_warm

    # ── Sumbu kedalaman (value) dan kejernihan (chroma).
    # Dibuat mutually exclusive supaya tidak ada foto yang "lolos" semua aturan.
    is_light = l >= 58
    is_deep = not is_light
    is_soft = s < 42
    is_vivid = not is_soft

    scores = {"spring": 0, "summer": 0, "autumn": 0, "winter": 0}

    if is_warm and is_light:   scores["spring"] += 40
    if is_warm and is_deep:    scores["autumn"] += 40
    if is_cool and is_light:   scores["summer"] += 40
    if is_cool and is_deep:    scores["winter"] += 40

    if is_warm and is_vivid and is_light:  scores["spring"] += 15
    if is_warm and is_soft and is_deep:    scores["autumn"] += 15
    if is_cool and is_soft and is_light:   scores["summer"] += 15
    if is_cool and is_vivid and is_deep:   scores["winter"] += 15

    if 18 <= h <= 35 and s >= 30 and l >= 60: scores["spring"] += 20
    if 0 <= h <= 20 and s >= 20 and l >= 55:  scores["summer"] += 20
    if 28 <= h <= 45 and s >= 25 and l <= 60: scores["autumn"] += 20
    if (h >= 335 or h <= 12) and s >= 15 and l <= 58: scores["winter"] += 20

    # Normalisasi ke 100% dengan metode sisa terbesar (largest remainder) agar
    # totalnya tetap 100 dan tidak bergantung pada urutan pembulatan.
    total = sum(scores.values()) or 1
    exact = {key: value / total * 100 for key, value in scores.items()}
    normalized = {key: int(value) for key, value in exact.items()}
    remainder = 100 - sum(normalized.values())
    for key in sorted(exact, key=lambda k: exact[k] - normalized[k], reverse=True)[:remainder]:
        normalized[key] += 1

    # Tie-break stabil mengikuti urutan musim (bukan urutan dict acak).
    winner = max(("spring", "summer", "autumn", "winter"), key=lambda k: (normalized[k], -("spring", "summer", "autumn", "winter").index(k)))
    return {
        "winner": winner,
        "scores": normalized,
        # Aturan yang benar-benar dievaluasi, supaya UI bisa menampilkan dasar
        # keputusan alih-alih meminta pengguna percaya begitu saja.
        "rule": {
            "warm": bool(is_warm),
            "light": bool(is_light),
            "soft": bool(is_soft),
            "warm_range": "10–45°",
            "light_threshold": 58,
            "hue": round(float(h), 1),
            "lightness": round(float(l), 1),
            "saturation": round(float(s), 1),
        },
    }
