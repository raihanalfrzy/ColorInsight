"""
ColorInsight — Modul Analisis Wajah dengan OpenCV
Deteksi wajah server-side menggunakan Haar Cascade
"""

import base64
import binascii
import logging
from io import BytesIO

import cv2
import numpy as np
from PIL import Image, UnidentifiedImageError

import config

logger = logging.getLogger(__name__)

# Load Haar Cascade untuk deteksi wajah
_face_cascade = None

def _get_cascade() -> cv2.CascadeClassifier:
    global _face_cascade
    if _face_cascade is None:
        # OpenCV sudah include haarcascade secara built-in
        cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        _face_cascade = cv2.CascadeClassifier(cascade_path)
        if _face_cascade.empty():
            raise RuntimeError("Gagal memuat Haar Cascade. Pastikan opencv-python terinstall.")
        logger.info("Haar Cascade berhasil dimuat.")
    return _face_cascade


def decode_base64_image(base64_str: str) -> np.ndarray:
    """
    Konversi gambar base64 (dari browser) ke numpy array (BGR, format OpenCV).

    Melempar ValueError kalau datanya bukan gambar — pemanggil membedakan
    kesalahan input pengguna (400) dari kesalahan server (500).
    """
    # Hapus prefix data URL jika ada (e.g., "data:image/jpeg;base64,")
    if not isinstance(base64_str, str) or not base64_str:
        raise ValueError("data gambar kosong")

    if "," in base64_str:
        base64_str = base64_str.split(",", 1)[1]

    # Buang spasi/baris baru (sebagian klien mengirim base64 terpotong per baris)
    base64_str = "".join(base64_str.split())

    try:
        img_bytes = base64.b64decode(base64_str, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("encoding base64 tidak valid") from exc

    try:
        pil_img = Image.open(BytesIO(img_bytes)).convert("RGB")
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("format file tidak dikenali (pakai JPG/PNG/WEBP)") from exc

    # Resize jika terlalu besar (optimasi performa) — batas dari config
    max_size = config.MAX_IMAGE_SIZE
    w, h = pil_img.size
    if max(w, h) > max_size:
        ratio = max_size / max(w, h)
        pil_img = pil_img.resize((max(1, int(w * ratio)), max(1, int(h * ratio))), Image.LANCZOS)

    # PIL (RGB) → NumPy → OpenCV (BGR)
    img_array = np.array(pil_img)
    bgr_array = img_array[:, :, ::-1].copy()
    return bgr_array


def detect_face_and_extract_skin(bgr_image: np.ndarray) -> dict:
    """
    Deteksi wajah dalam gambar dan ekstrak sampel warna kulit.

    Returns:
        dict dengan:
            - detected (bool): apakah wajah terdeteksi
            - face_box (dict|None): koordinat bounding box wajah {x, y, w, h}
            - skin_region (np.ndarray): region gambar untuk analisis warna kulit
            - annotated_b64 (str): gambar anotasi dalam base64 PNG
    """
    cascade = _get_cascade()
    gray = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2GRAY)
    h_img, w_img = bgr_image.shape[:2]

    # Deteksi wajah
    faces = cascade.detectMultiScale(
        gray,
        scaleFactor=1.1,
        minNeighbors=4,
        minSize=(60, 60),
        flags=cv2.CASCADE_SCALE_IMAGE,
    )

    annotated = bgr_image.copy()
    face_box = None
    skin_region = None

    if len(faces) > 0:
        # Ambil wajah terbesar
        face = max(faces, key=lambda f: f[2] * f[3])
        x, y, w, h = face
        face_box = {"x": int(x), "y": int(y), "w": int(w), "h": int(h)}

        # Gambar bounding box.
        # PENTING: OpenCV memakai urutan BGR, bukan RGB. Nilai di sini adalah
        # RGB(204, 69, 41) yang dibalik menjadi (41, 69, 204) — versi lama
        # menulis (201,125,110) sehingga kotaknya tampil biru, bukan merah.
        box_color = (41, 69, 204)
        cv2.rectangle(annotated, (x, y), (x + w, y + h), box_color, 3)

        # Sudut dekoratif
        corner_len = 20
        corner_color = (255, 255, 255)
        corner_thick = 3
        pts = [
            ((x, y), (x + corner_len, y), (x, y + corner_len)),
            ((x + w, y), (x + w - corner_len, y), (x + w, y + corner_len)),
            ((x, y + h), (x + corner_len, y + h), (x, y + h - corner_len)),
            ((x + w, y + h), (x + w - corner_len, y + h), (x + w, y + h - corner_len)),
        ]
        for (ox, oy), (ax, ay), (bx, by) in pts:
            cv2.line(annotated, (ox, oy), (ax, ay), corner_color, corner_thick)
            cv2.line(annotated, (ox, oy), (bx, by), corner_color, corner_thick)

        # Sampel kulit dari DUA PIPI, bukan dahi+alis.
        # Versi lama mengambil 10–50% tinggi kotak, yang pada banyak foto justru
        # menutupi poni, alis, dan mata — piksel gelap itu menarik rata-rata ke
        # arah merah/gelap dan menggeser hue. Pipi (55–82% tinggi kotak) hampir
        # selalu kulit bersih dan tidak tertutup rambut.
        cheek_y1 = max(0, y + int(h * 0.55))
        cheek_y2 = min(h_img, y + int(h * 0.82))
        left_x1 = max(0, x + int(w * 0.12))
        left_x2 = min(w_img, x + int(w * 0.38))
        right_x1 = max(0, x + int(w * 0.62))
        right_x2 = min(w_img, x + int(w * 0.88))

        left_cheek = bgr_image[cheek_y1:cheek_y2, left_x1:left_x2]
        right_cheek = bgr_image[cheek_y1:cheek_y2, right_x1:right_x2]
        # Ditumpuk vertikal (bukan diratakan) supaya bentuknya tetap gambar
        # H×W×3 seperti yang diharapkan extract_skin_color.
        if left_cheek.size and right_cheek.size:
            skin_region = np.concatenate([left_cheek, right_cheek], axis=0)
        else:
            skin_region = bgr_image[cheek_y1:cheek_y2, left_x1:right_x2]

        # Tandai kedua pipi yang benar-benar dirata-ratakan, memakai warna
        # kotak yang sama (box_color didefinisikan di atas, urutan BGR).
        cv2.rectangle(annotated, (left_x1, cheek_y1), (left_x2, cheek_y2), box_color, 1)
        cv2.rectangle(annotated, (right_x1, cheek_y1), (right_x2, cheek_y2), box_color, 1)



    else:
        # Tidak ada wajah — sampel area tengah gambar
        cx, cy = w_img // 4, h_img // 8
        cw, ch = w_img // 2, h_img // 2
        skin_region = bgr_image[cy:cy + ch, cx:cx + cw]

        # Gambar garis panduan
        cv2.putText(
            annotated,
            "Wajah tidak terdeteksi",
            (20, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.9,
            (80, 80, 220),
            2,
        )

    # Encode annotated image ke base64 PNG
    _, buffer = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, 88])
    annotated_b64 = base64.b64encode(buffer).decode("utf-8")

    # ── Buat crop wajah lingkaran untuk PDF ───────────────────────────────
    face_crop_b64 = None
    if face_box is not None:
        fx, fy, fw, fh = face_box["x"], face_box["y"], face_box["w"], face_box["h"]
        # Padding 35% agar wajah tidak terlalu mepet tepi
        pad_x = int(fw * 0.35)
        pad_y = int(fh * 0.35)
        x1 = max(0, fx - pad_x)
        y1 = max(0, fy - pad_y)
        x2 = min(bgr_image.shape[1], fx + fw + pad_x)
        y2 = min(bgr_image.shape[0], fy + fh + pad_y)

        # Crop & jadikan persegi (ambil sisi terpendek, tengahkan)
        crop_rgb = bgr_image[y1:y2, x1:x2, ::-1].copy()
        crop_h, crop_w = crop_rgb.shape[:2]
        side = min(crop_w, crop_h)
        off_x = (crop_w - side) // 2
        off_y = (crop_h - side) // 2
        crop_sq = crop_rgb[off_y:off_y + side, off_x:off_x + side]

        # Resize ke 256×256 untuk konsistensi
        pil_crop = Image.fromarray(crop_sq).resize((256, 256), Image.LANCZOS)

        # Buat mask lingkaran
        mask = Image.new("L", (256, 256), 0)
        from PIL import ImageDraw as _IDraw
        draw = _IDraw.Draw(mask)
        draw.ellipse((0, 0, 256, 256), fill=255)

        # Terapkan mask (RGBA)
        pil_rgba = pil_crop.convert("RGBA")
        pil_rgba.putalpha(mask)

        # Encode ke PNG base64
        buf_png = BytesIO()
        pil_rgba.save(buf_png, format="PNG", optimize=True)
        face_crop_b64 = "data:image/png;base64," + base64.b64encode(buf_png.getvalue()).decode()

    return {
        "detected":    len(faces) > 0,
        "face_box":    face_box,
        "skin_region": skin_region if skin_region is not None and skin_region.size > 0 else bgr_image,
        "annotated_b64": annotated_b64,
        "face_crop_b64": face_crop_b64,   # circular crop untuk PDF
    }


def encode_thumbnail_b64(bgr_image: np.ndarray, max_side: int = 640, quality: int = 82) -> str:
    """
    Versi kecil dari gambar sumber, untuk disimpan di server.

    Dipakai endpoint AI yang butuh foto lagi (analisis gaya) tanpa membuat
    browser mengunggah ulang foto 1 MB. 640 px cukup untuk model multimodal
    dan menjaga store tetap ringan (puluhan KB per hasil, bukan ratusan).
    """
    h, w = bgr_image.shape[:2]
    scale = min(1.0, max_side / max(h, w))
    if scale < 1.0:
        bgr_image = cv2.resize(
            bgr_image, (max(1, int(w * scale)), max(1, int(h * scale))),
            interpolation=cv2.INTER_AREA,
        )
    ok, buffer = cv2.imencode(".jpg", bgr_image, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise ValueError("gagal mengemas gambar thumbnail")
    return base64.b64encode(buffer.tobytes()).decode("ascii")
