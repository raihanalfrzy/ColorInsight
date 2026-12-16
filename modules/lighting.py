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

import cv2
import numpy as np

P = 6.0
# Batas koreksi: lebih jauh dari ini bukan white balance lagi, tapi menebak.
GAIN_MIN, GAIN_MAX = 0.7, 1.45
# Kertas putih di bawah cahaya bisa sedikit berwarna; benda berwarna tidak boleh
# ikut jadi acuan, dan piksel yang mentok (clipped) dibuang karena merusak rasio R:G:B.
REF_MIN_VALUE = 0.55
REF_MAX_VALUE = 0.98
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
    return (hi >= REF_MIN_VALUE) & (hi <= REF_MAX_VALUE) & (sat <= REF_MAX_SAT)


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


def _compute_gains_from_pixels(pixels_rgb01: np.ndarray, ref_frac: float) -> dict:
    """Hitung gain white balance dan CCT dari piksel acuan RGB (0–1)."""
    ch = np.power(np.clip(pixels_rgb01, 1e-3, 1.0), P)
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
    paper_rgb = {
        "r": round(float(e[0]) * 255),
        "g": round(float(e[1]) * 255),
        "b": round(float(e[2]) * 255),
    }
    return {
        "gain": {
            "r": round(float(gain[0]), 4),
            "g": round(float(gain[1]), 4),
            "b": round(float(gain[2]), 4),
        },
        "cct": _cct_mccamy(x, y),
        "paper": paper_rgb,
        "ref_frac": round(float(ref_frac), 3),
        "measured": dict(paper_rgb),
    }


def _resolve_box(box: dict, width: int, height: int) -> tuple[int, int, int, int] | None:
    """Konversi kotak {x, y, w, h} (ternormalisasi 0–1 atau piksel) ke koordinat piksel valid."""
    if not isinstance(box, dict):
        return None
    try:
        bx = float(box["x"])
        by = float(box["y"])
        bw = float(box["w"])
        bh = float(box["h"])
    except (KeyError, TypeError, ValueError):
        return None
    if bw <= 0 or bh <= 0:
        return None
    if 0.0 <= bx <= 1.0 and 0.0 <= by <= 1.0 and bw <= 1.0 and bh <= 1.0:
        x1 = int(round(bx * width))
        y1 = int(round(by * height))
        x2 = int(round((bx + bw) * width))
        y2 = int(round((by + bh) * height))
    else:
        x1 = int(round(bx))
        y1 = int(round(by))
        x2 = int(round(bx + bw))
        y2 = int(round(by + bh))
    x1 = max(0, min(width - 1, x1))
    y1 = max(0, min(height - 1, y1))
    x2 = max(x1 + 1, min(width, x2))
    y2 = max(y1 + 1, min(height, y2))
    if x2 - x1 < 4 or y2 - y1 < 4:
        return None
    return x1, y1, x2, y2


def _largest_paper_patch(
    mask_slice: np.ndarray, offset_x: int, offset_y: int, min_pixels: int
) -> tuple[np.ndarray, dict] | None:
    """Cari komponen piksel kertas terhubung terbesar pada satu sisi wajah."""
    if mask_slice.size == 0 or int(mask_slice.sum()) < min_pixels:
        return None
    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(
        mask_slice.astype(np.uint8), connectivity=8
    )
    if num_labels <= 1:
        return None
    # Label 0 adalah latar belakang; pilih komponen non-latar dengan area terbesar.
    areas = stats[1:, cv2.CC_STAT_AREA]
    best_idx = int(np.argmax(areas)) + 1
    area = int(stats[best_idx, cv2.CC_STAT_AREA])
    if area < min_pixels:
        return None
    lx = int(stats[best_idx, cv2.CC_STAT_LEFT]) + offset_x
    ly = int(stats[best_idx, cv2.CC_STAT_TOP]) + offset_y
    lw = int(stats[best_idx, cv2.CC_STAT_WIDTH])
    lh = int(stats[best_idx, cv2.CC_STAT_HEIGHT])
    return (labels == best_idx), {"x": lx, "y": ly, "w": lw, "h": lh, "area": area}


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
    return _compute_gains_from_pixels(rgb[mask], frac)


def gains_from_in_frame(
    bgr_image: np.ndarray,
    face_box: dict | None = None,
    paper_box: dict | None = None,
) -> dict:
    """
    Hitung gain white balance dari kertas putih di dalam frame yang sama dengan wajah.

    Jika `paper_box` diberikan (mis. kotak panduan kamera), hanya area itu yang diukur.
    Jika tidak (mode unggah berkas), sistem mencari bidang kertas putih terbesar di sisi
    kiri atau kanan wajah (di luar `face_box`) agar tidak tertukar dengan warna kulit.
    """
    h_img, w_img = bgr_image.shape[:2]
    rgb = _rgb01(bgr_image)
    full_mask = _paper_mask(rgb)

    if face_box:
        f_rect = _resolve_box(face_box, w_img, h_img)
        if f_rect is not None:
            fx1, fy1, fx2, fy2 = f_rect
            full_mask[fy1:fy2, fx1:fx2] = False

    roi_rect = _resolve_box(paper_box, w_img, h_img) if paper_box else None
    if roi_rect is not None:
        rx1, ry1, rx2, ry2 = roi_rect
        roi_mask = full_mask[ry1:ry2, rx1:rx2]
        roi_area = max(1, (rx2 - rx1) * (ry2 - ry1))
        min_px = max(120, int(0.08 * roi_area))
        count = int(roi_mask.sum())
        if count < min_px:
            raise ValueError(
                "Kertas putih tidak terlihat di kotak panduan. Pegang kertas putih di kotak "
                "samping wajah, lalu coba lagi."
            )
        info = _compute_gains_from_pixels(rgb[ry1:ry2, rx1:rx2][roi_mask], count / (h_img * w_img))
        info["mode"] = "in_frame"
        info["paper_box"] = {"x": rx1, "y": ry1, "w": rx2 - rx1, "h": ry2 - ry1}
        return info

    # Mode otomatis (unggah berkas): cari di sisi kiri & kanan sejajar wajah.
    if face_box and (f_rect := _resolve_box(face_box, w_img, h_img)) is not None:
        fx1, fy1, fx2, fy2 = f_rect
        fw = fx2 - fx1
        fh = fy2 - fy1
        pad = max(4, int(0.05 * fw))
        band_y1 = max(0, fy1 - int(0.15 * fh))
        band_y2 = min(h_img, fy2 + int(0.15 * fh))
        bands = [
            (0, band_y1, max(0, fx1 - pad), band_y2),
            (min(w_img, fx2 + pad), band_y1, w_img, band_y2),
        ]
    else:
        side_w = max(1, int(w_img * 0.35))
        bands = [(0, 0, side_w, h_img), (w_img - side_w, 0, w_img, h_img)]

    best_pixels = None
    best_meta = None
    for bx1, by1, bx2, by2 in bands:
        if bx2 - bx1 < 12 or by2 - by1 < 12:
            continue
        band_area = (bx2 - bx1) * (by2 - by1)
        min_px = max(150, min(int(0.008 * h_img * w_img), int(0.06 * band_area)))
        found = _largest_paper_patch(full_mask[by1:by2, bx1:bx2], bx1, by1, min_px)
        if found is None:
            continue
        comp_mask, meta = found
        if best_meta is None or meta["area"] > best_meta["area"]:
            best_pixels = rgb[by1:by2, bx1:bx2][comp_mask]
            best_meta = meta

    if best_pixels is None or best_meta is None:
        raise ValueError(
            "Kertas putih tidak terlihat di samping wajah. Pegang kertas putih di sebelah kiri "
            "atau kanan wajah dalam foto yang sama, lalu coba lagi."
        )

    info = _compute_gains_from_pixels(best_pixels, best_meta["area"] / (h_img * w_img))
    info["mode"] = "in_frame"
    info["paper_box"] = {k: best_meta[k] for k in ("x", "y", "w", "h")}
    return info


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
