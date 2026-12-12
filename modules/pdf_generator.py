"""
ColorInsight — PDF Generator (reportlab)
Menghasilkan laporan analisis personal color yang rapi dalam format A4.

CATATAN: Reportlab built-in fonts (Helvetica) tidak support emoji Unicode.
Solusi: daftarkan Arial Unicode (tersedia di macOS) untuk semua teks.
Emoji diganti dengan elemen vektor; teks non-ASCII (Korea, dll) pakai ArialUnicode.
"""

import io
import os
import base64
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    HRFlowable, KeepTogether, PageBreak, Image,
)
from reportlab.pdfgen import canvas as pdfcanvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.graphics.shapes import Drawing, Rect, String, Circle, Line
from reportlab.graphics import renderPDF
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.utils import ImageReader

# ── Daftarkan Arial Unicode (mendukung karakter non-ASCII) ──────────────────
_FONT_REGISTERED = False

def _register_fonts():
    global _FONT_REGISTERED
    if _FONT_REGISTERED:
        return
    candidates = [
        "/Library/Fonts/Arial Unicode.ttf",
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                pdfmetrics.registerFont(TTFont("ArialUnicode", path))
                pdfmetrics.registerFont(TTFont("ArialUnicodeBold", path))  # bold fallback pakai sama
                _FONT_REGISTERED = True
                return
            except Exception:
                continue
    # Fallback ke Helvetica jika tidak ditemukan
    _FONT_REGISTERED = True


def _font_name(text: str = "", bold: bool = False) -> str:
    """
    Pilih font yang tepat:
    - Teks dengan karakter non-ASCII (Korea, CJK, dll) → ArialUnicode
    - Teks ASCII biasa → Helvetica / Helvetica-Bold
    """
    has_non_ascii = any(ord(c) > 127 for c in str(text))
    if has_non_ascii:
        try:
            pdfmetrics.getFont("ArialUnicode")
            return "ArialUnicode"   # ArialUnicode tidak punya varian bold
        except Exception:
            pass
    return "Helvetica-Bold" if bold else "Helvetica"


# ── Helper: embed foto wajah lingkaran ────────────────────────────────────
from reportlab.platypus import Flowable as _BaseFlowable


class _FaceCircleFlowable(_BaseFlowable):
    """
    Platypus Flowable yang menggambar foto wajah berbentuk lingkaran
    dengan border ring warna aksen musim.
    Harus mewarisi _BaseFlowable agar bisa dipakai dalam Table cell.
    """

    def __init__(self, face_crop_b64: str | None, accent_hex: str,
                 size: float = 140):
        _BaseFlowable.__init__(self)
        self._accent    = accent_hex
        self._size      = size
        self.width      = size   # diperlukan oleh Table untuk layout
        self.height     = size
        self._img_bytes = None
        if face_crop_b64:
            try:
                raw = (face_crop_b64.split(",", 1)[1]
                       if "," in face_crop_b64 else face_crop_b64)
                self._img_bytes = base64.b64decode(raw)
            except Exception:
                pass

    # ── Platypus protocol ──────────────────────────────────────────────
    def wrap(self, aW, aH):
        return self._size, self._size

    def draw(self):
        """
        draw() dipanggil oleh reportlab dengan self.canv sudah di-set.
        Koordinat dimulai dari (0, 0) — pojok kiri bawah Drawing.
        """
        c = self.canv
        s = self._size
        r = s / 2

        # ① Border ring berwarna aksen
        c.saveState()
        c.setFillColor(_hc(self._accent))
        c.circle(r, r, r - 1, fill=1, stroke=0)
        c.restoreState()

        # ② Foto wajah dengan circular clip
        if self._img_bytes:
            try:
                c.saveState()
                pad   = s * 0.055
                inner = s - pad * 2

                # Clipping lingkaran
                p = c.beginPath()
                p.circle(r, r, r - pad)
                c.clipPath(p, stroke=0)

                reader = ImageReader(io.BytesIO(self._img_bytes))
                c.drawImage(reader, pad, pad, inner, inner, mask="auto")
                c.restoreState()
            except Exception:
                c.restoreState()


def _embed_face_circle(face_crop_b64: str | None, accent_hex: str,
                       size: float = 140) -> _FaceCircleFlowable:
    """Kembalikan Flowable lingkaran wajah siap embed di Table."""
    return _FaceCircleFlowable(face_crop_b64, accent_hex, size)


# ── Warna Tema ─────────────────────────────────────────────────────────────
C_LIGHT_BG = colors.HexColor("#f8f6ff")

SEASON_COLORS = {
    "spring": {"bg": "#f5d0c5", "text": "#7c3a2a", "accent": "#e8856f"},
    "summer": {"bg": "#c8d8ee", "text": "#2a4a6e", "accent": "#7aabda"},
    "autumn": {"bg": "#e8d5b0", "text": "#6b3d0a", "accent": "#c8892a"},
    "winter": {"bg": "#c5c8e8", "text": "#1a1e5e", "accent": "#4a4fcc"},
}

# Label musim tanpa emoji
SEASON_LABELS = {
    "spring": "Musim Semi",
    "summer": "Musim Panas",
    "autumn": "Musim Gugur",
    "winter": "Musim Dingin",
}

# Warna indikator per musim
SEASON_DOT_COLORS = {
    "spring": "#e8856f",
    "summer": "#7aabda",
    "autumn": "#c8892a",
    "winter": "#6670cc",
}

PAGE_W, PAGE_H = A4
MARGIN = 20 * mm


# ── Helper: hex → reportlab color ─────────────────────────────────────────
def _hc(hex_str: str) -> colors.Color:
    h = hex_str.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return colors.Color(r / 255, g / 255, b / 255)


# ── Helper: lingkaran titik dekoratif (pengganti emoji) ────────────────────
def _dot_icon(color_hex: str, size: float = 14) -> Drawing:
    d = Drawing(size, size)
    r = size / 2
    d.add(Circle(r, r, r - 1, fillColor=_hc(color_hex),
                 strokeColor=colors.white, strokeWidth=0.5))
    return d


# ── Helper: inisial dalam lingkaran (untuk kartu selebriti) ───────────────
def _initials_circle(name: str, color_hex: str, size: float = 40) -> Drawing:
    """Gambar lingkaran berwarna dengan inisial nama di tengah."""
    d = Drawing(size, size)
    r = size / 2
    fill = _hc(color_hex)
    # Lingkaran latar
    d.add(Circle(r, r, r - 1, fillColor=fill,
                 strokeColor=colors.white, strokeWidth=1))
    # Inisial (maks 2 huruf)
    parts = name.strip().split()
    initials = (parts[0][0] + (parts[1][0] if len(parts) > 1 else "")).upper()
    d.add(String(r, r - 4, initials,
                 fontSize=size * 0.32,
                 fillColor=colors.white,
                 fontName="Helvetica-Bold",
                 textAnchor="middle"))
    return d


# ── Helper: score bar (tanpa emoji) ───────────────────────────────────────
def _score_bar(label: str, score: int, bar_color: str, width: float = 380) -> Drawing:
    h = 26
    d = Drawing(width, h)
    d.add(Rect(0, 3, width, 20, rx=10, ry=10,
               fillColor=colors.HexColor("#e8e4f0"), strokeColor=None))
    fill_w = max(14, (score / 100) * width)
    d.add(Rect(0, 3, fill_w, 20, rx=10, ry=10,
               fillColor=_hc(bar_color), strokeColor=None))
    d.add(String(8, 9, label, fontSize=8.5,
                 fillColor=colors.white, fontName="Helvetica-Bold"))
    d.add(String(width - 34, 9, f"{score}%", fontSize=8.5,
                 fillColor=colors.HexColor("#444444"), fontName="Helvetica-Bold"))
    return d


# ── Canvas: Header & Footer setiap halaman ────────────────────────────────
class ColorInsightPage:
    def __init__(self, result_data: dict):
        season_key = result_data.get("season", {}).get("key", "spring")
        self.sc = SEASON_COLORS.get(season_key, SEASON_COLORS["spring"])
        self.season_label = SEASON_LABELS.get(season_key, "Personal Color")

    def draw_page(self, c: pdfcanvas.Canvas, doc):
        W, H = PAGE_W, PAGE_H
        c.saveState()

        # Background
        c.setFillColor(C_LIGHT_BG)
        c.rect(0, 0, W, H, fill=1, stroke=0)

        # Strip aksen kiri
        c.setFillColor(_hc(self.sc["accent"]))
        c.rect(0, 0, 5, H, fill=1, stroke=0)

        # Header background
        c.setFillColor(_hc(self.sc["bg"]))
        c.rect(0, H - 52, W, 52, fill=1, stroke=0)

        # Teks header — gunakan Helvetica (ASCII only, aman)
        c.setFont("Helvetica-Bold", 13)
        c.setFillColor(_hc(self.sc["text"]))
        c.drawString(MARGIN + 10, H - 30, "ColorInsight")

        c.setFont("Helvetica", 8.5)
        c.setFillColor(colors.HexColor("#666666"))
        date_str = datetime.now().strftime("%d %B %Y")
        c.drawRightString(W - MARGIN, H - 30, f"Laporan Personal Color  |  {date_str}")

        # Garis pembatas header
        c.setStrokeColor(_hc(self.sc["accent"]))
        c.setLineWidth(0.8)
        c.line(MARGIN + 10, H - 43, W - MARGIN, H - 43)

        c.setFont("Helvetica", 8)
        c.setFillColor(colors.HexColor("#888888"))
        c.drawString(MARGIN + 10, H - 51,
                     "Analisis Warna Personal — Python OpenCV + Google Gemini")

        # Footer
        c.setFillColor(colors.HexColor("#eeebf5"))
        c.rect(0, 0, W, 22, fill=1, stroke=0)
        c.setFont("Helvetica", 7.5)
        c.setFillColor(colors.HexColor("#888888"))
        c.drawString(MARGIN + 10, 7,
                     "ColorInsight | Analisis ini bersifat referensi, bukan diagnosis medis.")
        c.drawRightString(W - MARGIN, 7, f"Hal. {doc.page}")

        c.restoreState()


# ── Main Generator ────────────────────────────────────────────────────────
def generate_result_pdf(result_data: dict) -> bytes:
    _register_fonts()

    buf = io.BytesIO()
    page_cb = ColorInsightPage(result_data)

    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=MARGIN + 10, rightMargin=MARGIN,
        topMargin=58, bottomMargin=28,
        title="Laporan Personal Color — ColorInsight",
        author="ColorInsight",
        subject="Analisis Personal Color",
    )

    story = []
    season  = result_data.get("season", {})
    skin    = result_data.get("skin_color", {})
    classif = result_data.get("classification", {})
    scores  = classif.get("scores", {})
    s_key   = season.get("key", "spring")
    sc      = SEASON_COLORS.get(s_key, SEASON_COLORS["spring"])
    W_inner = PAGE_W - MARGIN * 2 - 10

    # ── Ambil circular face crop untuk PDF ──
    face_crop_b64 = result_data.get("face_crop_b64")

    # ════════════════════════════════════════════════════
    # HALAMAN 1 — Identitas & Analisis Warna
    # ════════════════════════════════════════════════════

    story.append(Spacer(1, 4))
    story.append(_heading("LAPORAN ANALISIS PERSONAL COLOR", 13, sc["accent"], TA_CENTER))
    story.append(Spacer(1, 8))

    # ── Hero Card — [ Lingkaran musim | Teks info | Foto wajah circular ] ──
    season_circle = Drawing(56, 56)
    season_circle.add(Circle(28, 28, 26,
                             fillColor=_hc(sc["accent"]),
                             strokeColor=_hc(sc["bg"]), strokeWidth=2))
    season_circle.add(String(28, 22, SEASON_LABELS.get(s_key, s_key)[:2].upper(),
                             fontSize=14, fillColor=colors.white,
                             fontName="Helvetica-Bold", textAnchor="middle"))

    korean_name = season.get("korean_name", "")

    # ── Hitung lebar kolom hero card ─────────────────────────────────────
    # Reportlab Table: padding INSIDE colWidth (mengurangi content area).
    # Rumus BENAR: sum(colWidths) = W_inner  → table penuh selebar halaman.
    # Content area per kolom = colWidth - leftPad - rightPad (12+12=24).
    #
    # Kolom:
    #   CIRCLE_COL = 80  → content = 56pt (Drawing lingkaran musim)
    #   FACE_COL   = 130 → content = 106pt (Drawing lingkaran wajah)
    #   info_w     = W_inner - 80 - 130 = sisa lebar
    CELL_PAD   = 12    # satu sisi padding
    CIRCLE_COL = 80    # lebar kolom lingkaran musim  (content=56)
    FACE_COL   = 130   # lebar kolom foto wajah       (content=106)
    FACE_DRAW  = FACE_COL - CELL_PAD * 2   # = 106pt, ukuran Drawing

    if face_crop_b64:
        info_w    = W_inner - CIRCLE_COL - FACE_COL
        hero_cols = [CIRCLE_COL, info_w, FACE_COL]
    else:
        info_w    = W_inner - CIRCLE_COL
        hero_cols = [CIRCLE_COL, info_w]

    info_table = Table([
        [_para(f'Tipe {season.get("name_id", "")}', 15, sc["text"], bold=True)],
        [_para(korean_name, 10, sc["text"])],
        [Spacer(1, 4)],
        [_badge(season.get("type", ""), sc["accent"])],
        [Spacer(1, 4)],
        [_para(season.get("description", ""), 9, sc["text"], leading=13)],
    ], colWidths=[info_w],
        style=TableStyle([("LEFTPADDING",  (0, 0), (-1, -1), 0),
                          ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                          ("BOTTOMPADDING",(0, 0), (-1, -1), 2)]))

    if face_crop_b64:
        # FACE_DRAW = content area setelah dikurangi hero_tbl padding (12+12)
        face_drawing = _embed_face_circle(face_crop_b64, sc["accent"], size=FACE_DRAW)
        face_cell = Table(
            [[face_drawing],
             [_para("Foto Analisis", 7, "#999999", TA_CENTER)]],
            colWidths=[FACE_DRAW]   # content area, bukan FACE_COL
        )
        face_cell.setStyle(TableStyle([
            ("ALIGN",         (0, 0), (-1, -1), "CENTER"),
            ("LEFTPADDING",   (0, 0), (-1, -1), 0),
            ("RIGHTPADDING",  (0, 0), (-1, -1), 0),
            ("TOPPADDING",    (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        hero_row = [season_circle, info_table, face_cell]
    else:
        hero_row = [season_circle, info_table]

    hero_tbl = Table([hero_row], colWidths=hero_cols)
    hero_tbl.setStyle(TableStyle([
        ("BACKGROUND",    (0, 0), (-1, -1), _hc(sc["bg"])),
        ("LEFTPADDING",   (0, 0), (-1, -1), 12),
        ("RIGHTPADDING",  (0, 0), (-1, -1), 12),
        ("TOPPADDING",    (0, 0), (-1, -1), 12),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
        ("VALIGN",        (0, 0), (-1, -1), "MIDDLE"),
        ("BOX",           (0, 0), (-1, -1), 1.2, _hc(sc["accent"])),
    ]))
    story.append(hero_tbl)
    story.append(Spacer(1, 12))

    # ── Keywords ──
    keywords = season.get("keywords", [])
    if keywords:
        kw_row = [[_badge(kw, sc["accent"]) for kw in keywords[:6]]]
        kw_n   = len(keywords[:6])
        kw_tbl = Table(kw_row, colWidths=[W_inner / kw_n] * kw_n)
        kw_tbl.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER"),
                                    ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
        story.append(kw_tbl)
        story.append(Spacer(1, 14))

    # ── Analisis Kulit ──
    story.append(_section_title("Analisis Warna Kulit", sc["accent"], icon_color=sc["accent"]))
    story.append(Spacer(1, 6))

    skin_hex = skin.get("hex", "#ccb090")
    skin_hsl = skin.get("hsl", {})
    face_ok  = result_data.get("face_detected", False)
    face_txt = "Wajah terdeteksi oleh OpenCV" if face_ok else "Wajah tidak terdeteksi"

    # Swatch kulit: lingkaran besar
    skin_circle = Drawing(48, 48)
    skin_circle.add(Circle(24, 24, 22, fillColor=_hc(skin_hex),
                           strokeColor=colors.HexColor("#bbbbbb"), strokeWidth=0.5))

    skin_info = Table([
        [_para("Warna Kulit Dominan", 8, "#777777")],
        [_para(skin_hex.upper(), 16, skin_hex if skin_hex != "#ccb090" else "#555555", bold=True)],
        [_para(f"H: {skin_hsl.get('h','?')}  S: {skin_hsl.get('s','?')}%  L: {skin_hsl.get('l','?')}%", 9, "#555555")],
        [_para(face_txt, 8, "#888888" if face_ok else "#cc8844")],
    ], colWidths=[W_inner - 72],
        style=TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0),
                          ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))

    skin_tbl = Table([[skin_circle, skin_info]], colWidths=[56, W_inner - 56])
    skin_tbl.setStyle(TableStyle([
        ("BACKGROUND",    (0, 0), (-1, -1), colors.HexColor("#f3f0fa")),
        ("BOX",           (0, 0), (-1, -1), 0.5, colors.HexColor("#d0c8e8")),
        ("LEFTPADDING",   (0, 0), (-1, -1), 12),
        ("RIGHTPADDING",  (0, 0), (-1, -1), 12),
        ("TOPPADDING",    (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
        ("VALIGN",        (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.append(skin_tbl)
    story.append(Spacer(1, 10))

    # ── Metode & bukti: angka yang dipakai, bukan hanya hasilnya ──
    story.append(_section_title("Metode dan Bukti", sc["accent"], icon_color=sc["accent"]))
    story.append(Spacer(1, 6))
    # Halaman ini dipakai untuk mempertanggungjawabkan hasil; pembaca harus bisa
    # melacak keputusan musim ke angka yang benar-benar dihitung server.
    rule = result_data.get("classification", {}).get("rule", {}) or {}
    face_box = result_data.get("face_box") or {}
    pixels = skin.get("pixels")
    methods_rows = [
        [_para("Piksel contoh", 8.5, "#666666"),
         _para("seluruh area (masker kulit gagal)" if skin.get("fallback")
               else f"{pixels:,}".replace(",", ".") + " piksel" if pixels else "-", 8.5, "#222222")],
        [_para("Bidang wajah", 8.5, "#666666"),
         _para(f"{face_box.get('w', 0)} x {face_box.get('h', 0)} px" if face_box else "-", 8.5, "#222222")],
        [_para("Aturan undertone", 8.5, "#666666"),
         _para(("hangat" if rule.get("warm") else "dingin") +
               f" - H {rule.get('hue', '?')} derajat (hangat 10-45)" if rule.get("hue") is not None else "-",
               8.5, "#222222")],
        [_para("Aturan kedalaman", 8.5, "#666666"),
         _para(("terang" if rule.get("light") else "gelap") +
               f" - L {rule.get('lightness', '?')}% (ambang {rule.get('light_threshold', 58)}%)"
               if rule.get("lightness") is not None else "-", 8.5, "#222222")],
        [_para("Sumber angka", 8.5, "#666666"),
         _para("OpenCV Haar Cascade + NumPy di server Python", 8.5, "#222222")],
    ]
    methods_tbl = Table(methods_rows, colWidths=[W_inner * 0.38, W_inner * 0.62])
    methods_tbl.setStyle(TableStyle([
        ("BACKGROUND",    (0, 0), (-1, -1), colors.HexColor("#fafafa")),
        ("BOX",           (0, 0), (-1, -1), 0.4, colors.HexColor("#dddddd")),
        ("INNERGRID",     (0, 0), (-1, -1), 0.3, colors.HexColor("#eeeeee")),
        ("LEFTPADDING",   (0, 0), (-1, -1), 8),
        ("RIGHTPADDING",  (0, 0), (-1, -1), 8),
        ("TOPPADDING",    (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(methods_tbl)
    story.append(Spacer(1, 14))

    # ── Skor Klasifikasi ──
    story.append(_section_title("Skor Klasifikasi Musim", sc["accent"], icon_color=sc["accent"]))
    story.append(Spacer(1, 8))

    for key in ["spring", "summer", "autumn", "winter"]:
        val   = scores.get(key, 0)
        label = SEASON_LABELS[key]
        bar   = _score_bar(label, val, SEASON_DOT_COLORS[key], width=W_inner - 4)
        story.append(bar)
        story.append(Spacer(1, 5))

    story.append(Spacer(1, 10))

    # ── Palet Terbaik ──
    best_colors = season.get("best_colors", [])[:6]
    if best_colors:
        # KeepTogether: judul + grid tidak boleh pecah antar halaman. Tanpa ini
        # judul "Palet Warna Terbaik" bisa tertinggal sendiri di kaki halaman
        # dan isinya pindah ke halaman berikutnya.
        story.append(KeepTogether([
            _section_title("Palet Warna Terbaik", sc["accent"], icon_color=sc["accent"]),
            Spacer(1, 8),
            _color_grid(best_colors, W_inner),
            Spacer(1, 6),
        ]))

    # ════════════════════════════════════════════════════
    # HALAMAN 2 — Rekomendasi
    # ════════════════════════════════════════════════════
    story.append(PageBreak())

    story.append(Spacer(1, 4))
    story.append(_heading("REKOMENDASI PERSONAL COLOR", 13, sc["accent"], TA_CENTER))
    story.append(Spacer(1, 12))

    # ── Palet Hindari ──
    avoid_colors = season.get("avoid_colors", [])[:6]
    if avoid_colors:
        story.append(_section_title("Warna yang Perlu Dihindari", "#999999", icon_color="#cc4444"))
        story.append(Spacer(1, 6))
        story.append(_color_grid(avoid_colors, W_inner, dim=True))
        story.append(Spacer(1, 14))

    # ── Rekomendasi Makeup ──
    makeup = season.get("makeup", {})
    if makeup:
        story.append(KeepTogether([
            _section_title("Rekomendasi Makeup", sc["accent"], icon_color=sc["accent"]),
            Spacer(1, 8),
            _makeup_table(makeup, W_inner, sc),
            Spacer(1, 14),
        ]))

    # ── Fashion ──
    fashion = season.get("fashion", {})
    if fashion:
        story.append(KeepTogether([
            _section_title("Rekomendasi Fashion", sc["accent"], icon_color=sc["accent"]),
            Spacer(1, 8),
            _fashion_table(fashion, W_inner, sc),
            Spacer(1, 14),
        ]))

    # ── Selebriti ──
    celebs = season.get("celebrities", [])
    if celebs:
        story.append(KeepTogether([
            _section_title("Selebriti dengan Tipe Serupa", sc["accent"], icon_color=sc["accent"]),
            Spacer(1, 8),
            _celeb_table(celebs, W_inner, sc),
            Spacer(1, 14),
        ]))

    # ── Catatan Akhir ──
    story.append(HRFlowable(width=W_inner, color=_hc(sc["accent"]), thickness=0.5))
    story.append(Spacer(1, 8))
    story.append(_para(
        "Analisis ini dihasilkan oleh sistem ColorInsight menggunakan OpenCV dan Google Gemini. "
        "Hasil bersifat referensi dan dapat bervariasi tergantung kondisi pencahayaan saat foto diambil.",
        8, "#999999", TA_CENTER
    ))

    doc.build(story,
              onFirstPage=page_cb.draw_page,
              onLaterPages=page_cb.draw_page)
    return buf.getvalue()


# ══════════════════════════════════════════════════════════════════════════
# HELPER BUILDERS
# ══════════════════════════════════════════════════════════════════════════

def _para(text: str, size: float = 10, color: str = "#333333",
          align=TA_LEFT, bold: bool = False, leading: float = None) -> Paragraph:
    """
    Buat Paragraph dengan font yang tepat.
    Teks berisi karakter non-ASCII (Korea, CJK, dll) otomatis
    menggunakan ArialUnicode agar tidak muncul sebagai kotak.
    """
    font = _font_name(str(text), bold=bold)
    style = ParagraphStyle(
        "p",
        fontName=font,
        fontSize=size,
        textColor=_hc(color) if isinstance(color, str) else color,
        alignment=align,
        leading=leading or (size * 1.4),
        spaceAfter=0, spaceBefore=0,
    )
    return Paragraph(str(text), style)


def _heading(text: str, size: float, color: str, align=TA_LEFT) -> Paragraph:
    style = ParagraphStyle(
        "h", fontName="Helvetica-Bold", fontSize=size,
        textColor=_hc(color),
        alignment=align,
        leading=size * 1.3,
        spaceBefore=4, spaceAfter=4,
    )
    return Paragraph(text, style)


def _section_title(text: str, color: str, icon_color: str = "#c97d6e") -> Table:
    """
    Section title dengan lingkaran kecil berwarna + teks + garis aksen kiri.
    """
    title_cell = _para(text, 10.5, color, bold=True)

    inner = Table([[title_cell]], colWidths=[None])
    inner.setStyle(TableStyle([
        ("LEFTPADDING",   (0, 0), (-1, -1), 12),
        ("RIGHTPADDING",  (0, 0), (-1, -1), 8),
        ("TOPPADDING",    (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("VALIGN",        (0, 0), (-1, -1), "MIDDLE"),
        ("LINEBEFORE",    (0, 0), (0, -1), 4, _hc(icon_color)),
        ("BACKGROUND",    (0, 0), (-1, -1), colors.HexColor("#f5f2fc")),
    ]))
    return inner


def _badge(text: str, color: str) -> Paragraph:
    style = ParagraphStyle(
        "badge", fontName="Helvetica-Bold", fontSize=8,
        textColor=_hc(color),
        alignment=TA_CENTER,
        borderColor=_hc(color),
        borderWidth=0.8,
        borderPadding=3,
        borderRadius=8,
    )
    return Paragraph(str(text), style)


def _color_grid(color_list: list, width: float, dim: bool = False) -> Table:
    """Grid lingkaran warna dengan kode HEX + nama di bawah."""
    n       = len(color_list)
    col_w   = width / n
    diam    = min(col_w - 12, 52)
    radius  = diam / 2

    swatches = []
    hex_lbls = []
    nm_lbls  = []

    for item in color_list:
        hex_c = item.get("hex", "#cccccc")
        name  = item.get("name", "")

        fill = _hc(hex_c)
        if dim:
            fill = colors.Color(fill.red * 0.6 + 0.4,
                                fill.green * 0.6 + 0.4,
                                fill.blue * 0.6 + 0.4)

        d  = Drawing(col_w, diam + 4)
        cx = col_w / 2
        cy = radius + 2

        d.add(Circle(cx, cy, radius,
                     fillColor=fill,
                     strokeColor=colors.HexColor("#cccccc"),
                     strokeWidth=0.8))

        if dim:
            lw = radius * 0.45
            d.add(Line(cx - lw, cy - lw, cx + lw, cy + lw,
                       strokeColor=colors.HexColor("#cc4444"), strokeWidth=1.8))
            d.add(Line(cx + lw, cy - lw, cx - lw, cy + lw,
                       strokeColor=colors.HexColor("#cc4444"), strokeWidth=1.8))

        swatches.append(d)
        hex_lbls.append(_para(hex_c.upper(), 6.5, "#888888", TA_CENTER))
        nm_lbls.append(_para(name, 7.5, "#333333", TA_CENTER))

    tbl = Table([swatches, hex_lbls, nm_lbls], colWidths=[col_w] * n)
    tbl.setStyle(TableStyle([
        ("ALIGN",         (0, 0), (-1, -1), "CENTER"),
        ("VALIGN",        (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING",   (0, 0), (-1, -1), 2),
        ("RIGHTPADDING",  (0, 0), (-1, -1), 2),
        ("TOPPADDING",    (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    return tbl


def _makeup_table(makeup: dict, width: float, sc: dict) -> Table:
    accent = sc["accent"]

    def chip_text(items: list) -> str:
        return "   ".join(f"- {i['name']}" for i in items) if items else "-"

    rows = [
        [_para("Kategori", 8.5, "#ffffff", bold=True),
         _para("Detail", 8.5, "#ffffff", bold=True)],
        [_para("Foundation", 8.5, "#555555", bold=True),
         _para(makeup.get("foundation", "-"), 8.5, "#333333")],
        [_para("Blush", 8.5, "#555555", bold=True),
         _para(makeup.get("blush", "-"), 8.5, "#333333")],
        [_para("Lipstik", 8.5, "#555555", bold=True),
         _para(chip_text(makeup.get("lipstick", [])), 8.5, "#333333")],
        [_para("Eyeshadow", 8.5, "#555555", bold=True),
         _para(chip_text(makeup.get("eyeshadow", [])), 8.5, "#333333")],
        [_para("Eyeliner", 8.5, "#555555", bold=True),
         _para(makeup.get("eyeliner", "-"), 8.5, "#333333")],
    ]

    col1 = 80
    tbl  = Table(rows, colWidths=[col1, width - col1])
    tbl.setStyle(TableStyle([
        ("BACKGROUND",    (0, 0), (-1, 0),  _hc(accent)),
        ("ROWBACKGROUNDS",(0, 1), (-1, -1),
         [colors.HexColor("#f8f6ff"), colors.HexColor("#f0ecfa")]),
        ("GRID",          (0, 0), (-1, -1), 0.3, colors.HexColor("#d8d0ee")),
        ("LEFTPADDING",   (0, 0), (-1, -1), 8),
        ("RIGHTPADDING",  (0, 0), (-1, -1), 8),
        ("TOPPADDING",    (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("VALIGN",        (0, 0), (-1, -1), "MIDDLE"),
    ]))
    return tbl


def _fashion_table(fashion: dict, width: float, sc: dict) -> Table:
    accent = sc["accent"]
    col_w  = (width - 6) / 2

    def bullet_list(lst: list) -> str:
        return "\n".join(f"- {i}" for i in lst) if lst else "-"

    casual_txt = bullet_list(fashion.get("casual", []))
    formal_txt = bullet_list(fashion.get("formal", []))
    acc_txt    = "   ".join(fashion.get("accessories", []))

    rows = [
        [_para("Kasual", 9, "#ffffff", TA_CENTER, bold=True),
         _para("Formal", 9, "#ffffff", TA_CENTER, bold=True)],
        [_para(casual_txt, 8.5, "#333333", leading=13),
         _para(formal_txt, 8.5, "#333333", leading=13)],
    ]
    top_tbl = Table(rows, colWidths=[col_w, col_w])
    top_tbl.setStyle(TableStyle([
        ("BACKGROUND",    (0, 0), (-1, 0), _hc(accent)),
        ("BACKGROUND",    (0, 1), (-1, 1), colors.HexColor("#f8f6ff")),
        ("GRID",          (0, 0), (-1, -1), 0.3, colors.HexColor("#d8d0ee")),
        ("LEFTPADDING",   (0, 0), (-1, -1), 8),
        ("RIGHTPADDING",  (0, 0), (-1, -1), 8),
        ("TOPPADDING",    (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("VALIGN",        (0, 0), (-1, -1), "TOP"),
    ]))

    acc_tbl = Table(
        [[_para("Aksesori", 8.5, "#555555", bold=True),
          _para(acc_txt, 8.5, "#333333")]],
        colWidths=[65, width - 65]
    )
    acc_tbl.setStyle(TableStyle([
        ("BACKGROUND",    (0, 0), (-1, -1), colors.HexColor("#f0ecfa")),
        ("GRID",          (0, 0), (-1, -1), 0.3, colors.HexColor("#d8d0ee")),
        ("LEFTPADDING",   (0, 0), (-1, -1), 8),
        ("TOPPADDING",    (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("VALIGN",        (0, 0), (-1, -1), "MIDDLE"),
    ]))

    wrapper = Table([[top_tbl], [acc_tbl]], colWidths=[width])
    wrapper.setStyle(TableStyle([
        ("LEFTPADDING",   (0, 0), (-1, -1), 0),
        ("RIGHTPADDING",  (0, 0), (-1, -1), 0),
        ("TOPPADDING",    (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    return wrapper


def _celeb_table(celebs: list, width: float, sc: dict) -> Table:
    """
    Grid selebriti: lingkaran inisial berwarna + nama + asal.
    Tidak menggunakan emoji — semua vektor.
    """
    per_row   = 4
    col_w     = width / per_row
    accent    = sc["accent"]
    rows      = []
    current   = []

    # Palet warna berbeda untuk tiap kartu
    palette = [sc["accent"], "#9b7fd4", "#6aabcc", "#d47f7f",
               "#7fc4a0", "#c4a07f", "#a07fc4", "#7f9fc4"]

    for idx, celeb in enumerate(celebs[:8]):
        name   = celeb.get("name", "?")
        origin = celeb.get("origin", "")
        # Bersihkan origin dari flag emoji (ambil hanya teks)
        origin_clean = "".join(ch for ch in origin if ord(ch) < 0x1F000 and ord(ch) != 0x200d)
        origin_clean = origin_clean.strip()

        circle = _initials_circle(name, palette[idx % len(palette)], size=44)

        cell = Table([
            [circle],
            [_para(name, 7.5, "#222222", TA_CENTER, bold=True)],
            [_para(origin_clean, 7, "#777777", TA_CENTER)],
        ], colWidths=[col_w - 10])
        cell.setStyle(TableStyle([
            ("ALIGN",         (0, 0), (-1, -1), "CENTER"),
            ("BACKGROUND",    (0, 0), (-1, -1), colors.HexColor("#f5f2fc")),
            ("BOX",           (0, 0), (-1, -1), 0.5, colors.HexColor("#d8d0ee")),
            ("TOPPADDING",    (0, 0), (-1, -1), 8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ("LEFTPADDING",   (0, 0), (-1, -1), 4),
            ("RIGHTPADDING",  (0, 0), (-1, -1), 4),
        ]))
        current.append(cell)

        if len(current) == per_row:
            rows.append(current)
            current = []

    if current:
        while len(current) < per_row:
            current.append(Spacer(1, 1))
        rows.append(current)

    if not rows:
        return Spacer(1, 1)

    tbl = Table(rows, colWidths=[col_w] * per_row)
    tbl.setStyle(TableStyle([
        ("LEFTPADDING",   (0, 0), (-1, -1), 4),
        ("RIGHTPADDING",  (0, 0), (-1, -1), 4),
        ("TOPPADDING",    (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("VALIGN",        (0, 0), (-1, -1), "TOP"),
    ]))
    return tbl
