"""
ColorInsight — Kalibrasi Cahaya

Angka kulit bergeser kalau lampu ruangan berwarna: di bawah lampu tungsten foto
jadi terlalu hangat, di bawah neon jadi terlalu dingin, dan aturan ambang hue
10–45° ikut bergeser. Musim jadi ditentukan oleh lampu, bukan kulit.

Solusi yang dipakai di sini: satu foto kertas putih sebagai acuan (metode
kalibrasi warna standar). Gain per kanal dihitung dari kertas itu, lalu
diterapkan ke frame analisis. Ini bukan tebakan: acuannya benar-benar putih,
jadi hasilnya bisa dipertanggungjawabkan di depan panel.

Menaksir cahaya dari frame wajah sendiri sengaja TIDAK dilakukan. Kulit selalu
hangat; acuan dari kulit akan menghapus warna kulit itu sendiri dan mengarang
musim yang rapi tapi salah.
"""

import numpy as np

P = 6.0
# Batas koreksi: lebih jauh dari ini bukan white balance lagi, tapi menebak.
GAIN_MIN, GAIN_MAX = 0.7, 1.45
# Kertas putih di bawah cahaya bisa sedikit berwarna; benda berwarna tidak boleh
# ikut jadi acuan.
REF_MIN_VALUE = 0.55
REF_MAX_SAT = 0.35
REF_MIN_FRAC = 0.02

# Laporan kondisi cahaya (bukan penolakan analisis): UI menyarankan foto ulang.
CLIP_FRAC_WARN = 0.02
LUMA_DARK, LUMA_BRIGHT = 45.0, 215.0


def _rgb01(bgr_image: np.ndarray) -> np.ndarray:
    return bgr_image[:, :, ::-1].astype(np.float32) / 255.0


def _paper_mask(rgb: np.ndarray) -> np.ndarray:
    hi = rgb.max(axis=2)
    lo = rgb.min(axis=2)
    sat = np.where(hi > 1e-6, (hi - lo) / np.maximum(hi, 1e-6), 0.0)
    return (hi >= REF_MIN_VALUE) & (sat <= REF_MAX_SAT)


def _rgb_to_xy(rgb01: np.ndarray) -> tuple[float, float]:
    """RGB 0–1 → chromaticity xy lewat linear sRGB → XYZ (D65)."""
    lin = np.power(np.clip(rgb01, 0, 1), 2.2) * 255.0
    r, g, b = lin
    x = 0.4124 * r + 0.3576 * g + 0.1805 * b
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = 0.0193 * r + 0.1192 * g + 0.9505 * b
    total = x + y + z
    if total <= 1e-6:
        return 0.3127, 0.3290  # D65
    return float(x / total), float(y / total)


def _cct_mccamy(x: float, y: float) -> int | None:
    """Suhu warna korelasi (McCamy 1992). Akurat ±~100 K di dekat blackbody."""
    if y <= 0.1858:
        return None
    n = (x - 0.3320) / (0.1858 - y)
    cct = 437.0 * n**3 + 3601.0 * n**2 + 6861.0 * n + 5517.0
    if not (1500.0 <= cct <= 15000.0):
        return None
    return int(round(cct / 50.0) * 50)


def gains_from_reference(bgr_image: np.ndarray) -> dict:
    """
    Hitung gain white balance dari foto kertas putih.

    Melempar ValueError kalau tidak ada area putih yang cukup — pemanggil
    membalas 400 dengan pesan yang bisa ditindaklanjuti.
    """
    rgb = _rgb01(bgr_image)
    mask = _paper_mask(rgb)
    frac = float(mask.mean())
    if frac < REF_MIN_FRAC:
        raise ValueError(
            "Kertas putih tidak terlihat. Isi sebagian besar bingkai dengan kertas putih, "
            "lalu coba lagi."
        )

    ch = np.power(np.clip(rgb[mask], 1e-3, 1.0), P)
    e = np.power(ch.mean(axis=0), 1.0 / P)  # warna illuminant 0–1
    gain = 1.0 / (e / e.mean())
    gain = np.clip(gain / gain.mean(), GAIN_MIN, GAIN_MAX)

    # Koreksi warna tidak boleh mengubah kecerahan: gain diskalakan supaya
    # luminance kertas acuan tetap. Tanpa ini lightness kulit ikut naik/turun
    # dan aturan ambang L 58% bisa membalik terang/gelap.
    luma_w = np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    lum_before = float(e @ luma_w)
    lum_after = float(np.clip(e * gain, 0.0, 1.0) @ luma_w)
    if lum_before > 1e-6 and lum_after > 1e-6:
        gain = np.clip(gain * (lum_before / lum_after), GAIN_MIN, GAIN_MAX)

    x, y = _rgb_to_xy(e)
    return {
        "gain": {
            "r": round(float(gain[0]), 4),
            "g": round(float(gain[1]), 4),
            "b": round(float(gain[2]), 4),
        },
        "cct": _cct_mccamy(x, y),
        "paper": {
            "r": round(float(e[0]) * 255),
            "g": round(float(e[1]) * 255),
            "b": round(float(e[2]) * 255),
        },
        "ref_frac": round(frac, 3),
        "measured": {
            "r": round(float(e[0]) * 255),
            "g": round(float(e[1]) * 255),
            "b": round(float(e[2]) * 255),
        },
    }


def apply_gains(bgr_image: np.ndarray, gain: dict) -> np.ndarray:
    """Terapkan gain kalibrasi (idempoten: gain 1,1,1 mengembalikan frame asli)."""
    g = np.array(
        [gain.get("r", 1.0), gain.get("g", 1.0), gain.get("b", 1.0)], dtype=np.float32
    )
    if np.allclose(g, 1.0, atol=1e-4):
        return bgr_image
    rgb = bgr_image[:, :, ::-1].astype(np.float32) * g[None, None, :]
    return np.clip(rgb, 0, 255)[:, :, ::-1].round().astype(np.uint8)


def assess(bgr_image: np.ndarray) -> dict:
    """Kondisi cahaya frame (clip, luma, saran) — diukur pada frame yang dinilai."""
    rgb = bgr_image.astype(np.float32)
    clip = float(np.mean(rgb.max(axis=2) >= 250.0))
    # BGR: bobot luma pada urutan kanal B, G, R
    luma = float(np.median(rgb @ np.array([0.114, 0.587, 0.299], dtype=np.float32)))
    warning = None
    if clip > CLIP_FRAC_WARN:
        warning = "terang"  # sorotan memotong kanal: warna kulit jenuh
    elif luma < LUMA_DARK:
        warning = "gelap"
    elif luma > LUMA_BRIGHT:
        warning = "terang"
    return {"clip": round(clip, 4), "luma": round(luma, 1), "warning": warning}
