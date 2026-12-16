"""
ColorInsight — PDF Generator (reportlab)

Lembar bukti, bukan brosur. Halaman 1 adalah ruang cuci: satu cetakan foto
dengan angka ukurnya di margin. Halaman 2–3 adalah catatan meja periksa:
metode, palet, dan rekomendasi.

Aturan yang dipegang di sini:
- Setiap angka yang dicetak berasal dari result_data (server), tidak ada yang
  dikarang untuk mengisi ruang kosong.
- Font dibundel di static/fonts supaya PDF tetap sama di laptop lain dan di
  Docker (venue Wi-Fi sering memblokir Google Fonts).
"""

import base64
import io
import os

from PIL import Image
from reportlab.graphics.shapes import Circle, Drawing, Line, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as pdfcanvas
from reportlab.platypus import (
    BaseDocTemplate,
    Flowable,
    Frame,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

import config

PAGE_W, PAGE_H = A4
M = 48.0  # margin (17 mm)
CONTENT = PAGE_W - M * 2

# ── Warna: satu ruang, satu lampu ─────────────────────────────────────────
ROOM = "#0E0D10"
ROOM_2 = "#151419"
HAIR = "#2A282E"
PAPER = "#E9E6DF"
PAPER_2 = "#DED9CD"
INK = "#14130F"
INK_SOFT = "#4B473F"
SAFE = "#CC4529"  # safelight, di atas ruang gelap
SAFE_PAPER = "#A5351C"  # versi yang tetap > 4.5:1 di atas kertas
MUTED = "#8E8A93"
MUTED_STRONG = "#A7A2AC"
MUTED_SOFT = "#7B7683"
RULE_PAPER = "#B9B1A2"

# ── Font bundel ───────────────────────────────────────────────────────────
_FONT_DIR = os.path.join(os.path.dirname(__file__), "..", "static", "fonts")
_FONT_FILES = {
    "Display": "Archivo-Regular.ttf",
    "Display-Semi": "Archivo-SemiBold.ttf",
    "Mono": "RobotoMono-Regular.ttf",
    "Mono-Medium": "RobotoMono-Medium.ttf",
    "Type": "SpecialElite.ttf",
    "KR": "NotoSansKR-Season.ttf",
}
# Cadangan kalau font bundel tidak ada (mis. modul dipakai di luar repo).
# Hangul di font KR akan jadi kotak dengan cadangan ini — PDF tetap terbangun.
_FALLBACK = {
    "Display": "Helvetica",
    "Display-Semi": "Helvetica-Bold",
    "Mono": "Courier",
    "Mono-Medium": "Courier-Bold",
    "Type": "Courier",
    "KR": "Helvetica",
}
_REGISTERED: dict[str, str] = {}


def _register_fonts() -> None:
    if _REGISTERED:
        return
    for name, filename in _FONT_FILES.items():
        path = os.path.join(_FONT_DIR, filename)
        if os.path.exists(path):
            try:
                pdfmetrics.registerFont(TTFont(name, path))
                _REGISTERED[name] = name
            except Exception:  # font rusak = pakai cadangan, jangan gagalkan ekspor
                _REGISTERED[name] = _FALLBACK[name]
        else:
            _REGISTERED[name] = _FALLBACK[name]


def _f(name: str) -> str:
    _register_fonts()
    return _REGISTERED.get(name, _FALLBACK[name])


def _dr(w, h=None):
    return Drawing(w, w if h is None else h)


def _hc(hex_str: str) -> colors.Color:
    h = hex_str.lstrip("#")
    return colors.Color(
        int(h[0:2], 16) / 255, int(h[2:4], 16) / 255, int(h[4:6], 16) / 255
    )


def _blend(hex_str: str, toward: str, amount: float) -> colors.Color:
    a, b = _hc(hex_str), _hc(toward)
    return colors.Color(
        *(c * (1 - amount) + d * amount for c, d in zip(a.rgb(), b.rgb()))
    )


SEASON_LABELS = {
    "spring": "Musim Semi",
    "summer": "Musim Panas",
    "autumn": "Musim Gugur",
    "winter": "Musim Dingin",
}


# ── Paragraf bergaya lembar bukti ────────────────────────────────────────
def _p(
    text,
    size=9.0,
    color=INK,
    font="Display",
    leading=None,
    align=TA_LEFT,
    space_after=0,
) -> Paragraph:
    style = ParagraphStyle(
        "p",
        fontName=_f(font),
        fontSize=size,
        leading=leading or size * 1.45,
        textColor=_hc(color),
        alignment=align,
        spaceAfter=space_after,
    )
    return Paragraph(str(text), style)


def _cap(text, size=6.6, color=MUTED, align=TA_LEFT) -> Paragraph:
    """Keterangan mesin tik — satu-satunya gaya teks kecil di lembar ini."""
    return _p(
        text, size=size, color=color, font="Type", leading=size * 1.5, align=align
    )


def _rule(width=CONTENT, color=HAIR, thickness=0.6, before=0) -> "Rule":
    return Rule(width, color, thickness, before)


class Rule(Flowable):
    """Garis tipis; tingginya sendiri supaya platypus tidak menyisakan celah."""

    def __init__(self, width, color, thickness=0.6, before=0):
        Flowable.__init__(self)
        self.width = width
        self._thickness = thickness
        self._color = _hc(color)
        self._before = before

    def wrap(self, aw, ah):
        return self.width, self._thickness + self._before

    def draw(self):
        c = self.canv
        c.setStrokeColor(self._color)
        c.setLineWidth(self._thickness)
        c.line(0, self._thickness / 2, self.width, self._thickness / 2)


class MarkField(Flowable):
    """
    Skor sebagai deret tanda, bukan bar progres: 20 kotak, yang terisi
    menunjukkan porsi. Skor 0 dan 100 terlihat jelas — itu yang sebenarnya
    dikembalikan aturan klasifikasi.
    """

    def __init__(self, score, width, ticks=20, tick=4.6, gap=3.4, color=SAFE):
        Flowable.__init__(self)
        self.width = width
        self._score = max(0.0, min(100.0, float(score or 0)))
        self._ticks = ticks
        self._tick = tick
        self._gap = gap
        self._color = _hc(color)
        self._height = tick

    def wrap(self, aw, ah):
        return self.width, self._height

    def draw(self):
        c = self.canv
        filled = round(self._score / 100.0 * self._ticks)
        for i in range(self._ticks):
            x = i * (self._tick + self._gap)
            c.setFillColor(self._color if i < filled else _hc("#232128"))
            c.rect(x, 0, self._tick, self._tick, stroke=0, fill=1)


class PrintSheet(Flowable):
    """
    Cetakan foto: kertas dengan margin bawah tebal, lubang film di tepi atas,
    dan keterangan mesin tik. Satu-satunya benda terang di halaman.
    """

    EDGE = 11.0

    def __init__(self, image_reader, width, caption=(), note="", image_height=None):
        Flowable.__init__(self)
        self.width = width
        self._img = image_reader
        self._caption = caption
        self._note = note
        inner = width - self.EDGE * 2
        self._inner = inner
        self._inner_h = image_height or inner
        self.height = self.EDGE + self._inner_h + 44

    def wrap(self, aw, ah):
        return self.width, self.height

    def draw(self):
        c = self.canv
        w, h = self.width, self.height
        inner, edge = self._inner, self.EDGE

        c.setFillColor(_hc(PAPER))
        c.rect(0, 0, w, h, stroke=0, fill=1)

        # Lubang film di margin atas (satu-satunya ornamen berulang).
        holes = 9
        hole_w, hole_h = 7.0, 4.4
        span = inner - hole_w
        for i in range(holes):
            x = edge + i * (span / (holes - 1))
            c.setFillColor(_hc(ROOM))
            c.roundRect(
                x, h - edge / 2 - hole_h / 2, hole_w, hole_h, 1.2, stroke=0, fill=1
            )

        ih = self._inner_h
        if self._img is not None:
            c.drawImage(
                self._img,
                edge,
                h - edge - ih,
                inner,
                ih,
                mask="auto",
                preserveAspectRatio=True,
                anchor="c",
            )
        else:
            c.setFillColor(_hc(PAPER_2))
            c.rect(edge, h - edge - ih, inner, ih, stroke=0, fill=1)
            c.setFillColor(_hc(INK_SOFT))
            c.setFont(_f("Type"), 8)
            c.drawCentredString(w / 2, h - edge - ih / 2, "tanpa foto")

        y = 26
        c.setFillColor(_hc(INK_SOFT))
        c.setFont(_f("Type"), 6.4)
        for line in self._caption:
            c.drawString(edge, y, line)
            y -= 9

        if self._note:
            c.setFont(_f("Mono"), 6.2)
            c.setFillColor(_hc("#6E6A62"))
            c.drawRightString(w - edge, 26, self._note)


class VerdictBlock(Flowable):
    """Nama musim, dilingkari grease pencil, plus nama Korea dan tipenya."""

    def __init__(self, name, korean, type_label, width):
        Flowable.__init__(self)
        self.width = width
        self._name = name or "-"
        self._korean = korean or ""
        self._type = type_label or ""
        self.height = 66

    def wrap(self, aw, ah):
        return self.width, self.height

    def draw(self):
        c = self.canv
        size = 19.0
        font = _f("Display-Semi")
        text = self._name.upper()
        while c.stringWidth(text, font, size) > self.width - 14 and size > 12:
            size -= 0.5
        tw = c.stringWidth(text, font, size)

        base_y = self.height - 24
        c.setFillColor(_hc(PAPER))
        c.setFont(font, size)
        c.drawString(0, base_y, text)

        _grease_ring(c, tw / 2, base_y + size * 0.34, tw / 2 + 9, size * 0.74)

        y = base_y - 19
        if self._korean:
            c.setFillColor(_hc(MUTED_STRONG))
            c.setFont(_f("KR"), 9.5)
            c.drawString(0, y, self._korean)
            y -= 15
        if self._type:
            c.setFillColor(_hc(PAPER_2))
            c.setFont(_f("Mono"), 8.4)
            c.drawString(0, y, self._type)


def _grease_ring(c, cx, cy, rx, ry, color=SAFE, seed=7):
    """
    Lingkaran grease pencil: tiga sapuan yang tidak bertemu, tebal berbeda,
    dengan jitter kecil. Satu elips sempurna terbaca sebagai kotak seleksi UI.
    """
    import math
    import random

    rnd = random.Random(seed)
    c.saveState()
    c.translate(cx, cy)
    c.rotate(-5.0)
    c.setStrokeColor(_hc(color))
    for r_off, lw, start, end in (
        (0.9, 1.7, 6, 344),
        (-1.3, 1.2, 58, 402),
        (1.9, 0.8, 186, 486),
    ):
        c.setLineWidth(lw)
        p = c.beginPath()
        steps = 26
        for k in range(steps + 1):
            t = math.radians(start + (end - start) * k / steps)
            jx, jy = rnd.uniform(-1.1, 1.1), rnd.uniform(-1.0, 1.0)
            x, y = math.cos(t) * (rx + r_off + jx), math.sin(t) * (ry + r_off + jy)
            p.moveTo(x, y) if k == 0 else p.lineTo(x, y)
        c.drawPath(p, stroke=1, fill=0)
    c.restoreState()


class MetricsBlock(Flowable):
    """Lima nilai yang benar-benar diukur, label mesin tik + angka mono."""

    def __init__(self, rows, width):
        Flowable.__init__(self)
        self.width = width
        self._rows = rows
        # 34pt kepala: label "HASIL UKUR" butuh jarak sendiri, kalau tidak baris
        # pertama menimpanya (terlihat sebagai dua label yang bertumpuk).
        self.height = 34 + len(rows) * 26

    def wrap(self, aw, ah):
        return self.width, self.height

    def draw(self):
        c = self.canv
        y = self.height
        c.setFillColor(_hc(MUTED_STRONG))
        c.setFont(_f("Type"), 7.0)
        c.drawString(0, y - 8, "HASIL UKUR")
        y -= 30
        for label, value in self._rows:
            c.setFillColor(_hc(MUTED_STRONG))
            c.setFont(_f("Type"), 6.8)
            c.drawString(0, y + 10, label.upper())
            c.setFillColor(_hc(PAPER))
            c.setFont(_f("Mono-Medium"), 10.2)
            c.drawString(0, y - 2, value)
            y -= 26


class LegendRow(Flowable):
    """Cara membaca lembar ini: nomor + satu kalimat, tiga kolom."""

    def __init__(self, items, width):
        Flowable.__init__(self)
        self.width = width
        self._items = items
        self.height = 46

    def wrap(self, aw, ah):
        return self.width, self.height

    def draw(self):
        c = self.canv
        col = self.width / max(1, len(self._items))
        for i, (num, text) in enumerate(self._items):
            x = i * col
            c.setFillColor(_hc(SAFE))
            c.setFont(_f("Mono"), 7.4)
            c.drawString(x, self.height - 10, num)
            para = _p(text, size=7.8, color=MUTED, leading=10.4)
            _, h = para.wrap(col - 12, 40)
            para.drawOn(c, x, self.height - 14 - h)


class PipelineRow(Flowable):
    """Lima tahap pipeline sebagai satu baris; setiap tahap punya nomor."""

    def __init__(self, items, width):
        Flowable.__init__(self)
        self.width = width
        self._items = items
        self.height = 44

    def wrap(self, aw, ah):
        return self.width, self.height

    def draw(self):
        c = self.canv
        col = self.width / max(1, len(self._items))
        for i, (num, title, sub) in enumerate(self._items):
            x = i * col
            if i:
                c.setStrokeColor(_hc(HAIR))
                c.setLineWidth(0.5)
                c.line(x - 8, 2, x - 8, self.height - 6)
            c.setFillColor(_hc(SAFE))
            c.setFont(_f("Mono"), 7.0)
            c.drawString(x, self.height - 10, num)
            c.setFillColor(_hc(PAPER))
            c.setFont(_f("Display-Semi"), 8.2)
            c.drawString(x + 18, self.height - 10, title)
            c.setFillColor(_hc(MUTED_STRONG))
            c.setFont(_f("Mono"), 6.6)
            c.drawString(x, self.height - 22, sub)


class SectionHead(Flowable):
    """Judul bagian: label mesin tik + garis rambut sampai margin kanan."""

    def __init__(self, label, width, color=SAFE_PAPER):
        Flowable.__init__(self)
        self.width = width
        self._label = label.upper()
        self._color = _hc(color)
        self.height = 18

    def wrap(self, aw, ah):
        return self.width, self.height

    def draw(self):
        c = self.canv
        c.setFillColor(self._color)
        c.setFont(_f("Type"), 8.2)
        c.drawString(0, 4, self._label)
        tw = c.stringWidth(self._label, _f("Type"), 8.2)
        c.setStrokeColor(_hc(RULE_PAPER))
        c.setLineWidth(0.5)
        c.line(tw + 8, 7, self.width, 7)


def _palette_table(items, width, dim=False) -> Table:
    items = list(items or [])[:6]
    n = len(items) or 1
    col = width / n
    swatches, hexes, names = [], [], []
    for item in items:
        hex_c = item.get("hex", "#CCCCCC")
        # Warna yang dihindari tetap dicetak dengan warna aslinya: yang dicoret
        # harus tetap terbaca sebagai warna, bukan diganti abu-abu.
        d = _dr(col, 40)
        d.add(
            Rect(
                3,
                12,
                col - 6,
                26,
                rx=1.0,
                ry=1.0,
                fillColor=_hc(hex_c),
                strokeColor=_hc(RULE_PAPER),
                strokeWidth=0.6,
            )
        )
        if dim:
            d.add(Line(3, 12, col - 3, 38, strokeColor=_hc(PAPER), strokeWidth=1.5))
            d.add(Line(3, 38, col - 3, 12, strokeColor=_hc(PAPER), strokeWidth=1.5))
        swatches.append(d)
        hexes.append(_cap(hex_c.upper(), 6.4, INK_SOFT, TA_CENTER))
        names.append(_p(item.get("name", ""), 7.6, INK, leading=9.8, align=TA_CENTER))

    tbl = Table([swatches, hexes, names], colWidths=[col] * n)
    tbl.setStyle(
        TableStyle(
            [
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 2),
                ("RIGHTPADDING", (0, 0), (-1, -1), 2),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    return tbl


LABEL_W = 150.0


def _spec_table(rows, width) -> Table:
    """Label + nilai, garis rambut antar baris; tanpa kotak, tanpa latar."""
    data = [
        [
            _cap(label.upper(), 6.7, INK_SOFT),
            _p(value, 8.5, INK, font="Mono", leading=11.8),
        ]
        for label, value in rows
    ]
    tbl = Table(data, colWidths=[LABEL_W, width - LABEL_W])
    tbl.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LINEBELOW", (0, 0), (-1, -1), 0.4, _hc(RULE_PAPER)),
            ]
        )
    )
    return tbl


def _kv_table(rows, width, label_w=LABEL_W) -> Table:
    data = [
        [_cap(label.upper(), 6.7, INK_SOFT), _p(value, 8.6, INK, leading=12)]
        for label, value in rows
    ]
    tbl = Table(data, colWidths=[label_w, width - label_w])
    tbl.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LINEBELOW", (0, 0), (-1, -1), 0.4, _hc(RULE_PAPER)),
            ]
        )
    )
    return tbl


def _initials_circle(name, size=30.0) -> Drawing:
    """Monogram: inisial dalam lingkaran garis rambut. Tanpa foto, tanpa emoji."""
    d = _dr(size, size)
    r = size / 2
    d.add(
        Circle(
            r,
            r,
            r - 0.7,
            fillColor=_hc(PAPER),
            strokeColor=_hc(INK_SOFT),
            strokeWidth=0.6,
        )
    )
    parts = [p for p in str(name).split() if p]
    initials = (
        (parts[0][0] + (parts[1][0] if len(parts) > 1 else "")).upper()
        if parts
        else "?"
    )
    d.add(
        String(
            r,
            r - size * 0.115,
            initials,
            fontSize=size * 0.36,
            fillColor=_hc(INK),
            fontName=_f("Mono-Medium"),
            textAnchor="middle",
        )
    )
    return d


def _celeb_table(celebs, width) -> Table:
    # Enam selebriti jadi dua baris penuh dengan tiga kolom; delapan pakai empat.
    per_row = 3 if len(celebs or []) <= 6 else 4
    col = width / per_row
    rows, current = [], []
    for celeb in list(celebs or [])[:8]:
        name = celeb.get("name", "?")
        origin = celeb.get("origin", "") or ""
        # Buang emoji bendera: lembar ini tidak memakai emoji sama sekali.
        origin = "".join(
            ch for ch in origin if ord(ch) < 0x1F000 and ord(ch) != 0x200D
        ).strip()
        card = Table(
            [
                [_initials_circle(name)],
                [_p(name, 7.8, INK, leading=9.6, align=TA_CENTER)],
                [_cap(origin, 6.2, INK_SOFT, TA_CENTER)],
            ],
            colWidths=[col - 12],
        )
        card.setStyle(
            TableStyle(
                [
                    ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                    ("TOPPADDING", (0, 0), (-1, -1), 2),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                    ("LINEBELOW", (0, 0), (-1, -1), 0.4, _hc(RULE_PAPER)),
                ]
            )
        )
        current.append(card)
        if len(current) == per_row:
            rows.append(current)
            current = []
    if current:
        while len(current) < per_row:
            current.append("")
        rows.append(current)

    tbl = Table(rows or [[""]], colWidths=[col] * per_row)
    tbl.setStyle(
        TableStyle(
            [
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 1),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    return tbl


# ── Angka: koma desimal, tanpa angka karangan ────────────────────────────
def _n1(value) -> str:
    return "-" if value is None else f"{float(value):.1f}".replace(".", ",")


def _n2(value) -> str:
    return "-" if value is None else f"{float(value):.2f}".replace(".", ",")


def _photo_reader(data_url, box=None, target=560, aspect=(1.0, 1.0)):
    """Potong di sekitar wajah (kotak wajah + dua pipi) dengan aspek tertentu."""
    if not data_url:
        return None
    try:
        raw = data_url.split(",", 1)[1] if "," in data_url else data_url
        img = Image.open(io.BytesIO(base64.b64decode(raw))).convert("RGB")
    except Exception:  # data URL rusak: lembar tanpa foto lebih baik daripada 500
        return None

    w, h = img.size
    aw, ah = aspect
    ratio = aw / ah

    if box and box.get("w") and box.get("h"):
        bw, bh = int(box["w"]), int(box["h"])
        cx, cy = box["x"] + bw / 2, box["y"] + bh / 2
        base = max(bw, bh) * 1.9  # wajah + margin, bukan seluruh frame
        crop_w, crop_h = (base * ratio, base) if ratio >= 1 else (base, base / ratio)
    else:
        cx, cy = w / 2, h / 2
        crop_w = min(w, h * ratio)
        crop_h = crop_w / ratio

    crop_w, crop_h = min(crop_w, w), min(crop_h, h)
    x1 = max(0.0, min(w - crop_w, cx - crop_w / 2))
    y1 = max(0.0, min(h - crop_h, cy - crop_h / 2))
    img = img.crop((int(x1), int(y1), int(x1 + crop_w), int(y1 + crop_h)))
    if img.width > target:
        img = img.resize((target, max(1, int(target / ratio))), Image.LANCZOS)

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88)
    return ImageReader(io.BytesIO(buf.getvalue()))


def _sheet_one(r, season, skin, hsl, rule, scores, light) -> list:
    width_photo, gap = 300.0, 24.0
    right = CONTENT - width_photo - gap

    photo = PrintSheet(
        _photo_reader(r.get("annotated_image"), r.get("face_box"), aspect=(5, 6)),
        width_photo,
        caption=(
            "Bingkai yang diukur · kotak wajah OpenCV",
            "Dua pipi dirata-ratakan jadi satu HEX",
        ),
        note=(
            f"{r['face_box']['w']}×{r['face_box']['h']} px" if r.get("face_box") else ""
        ),
        image_height=300.0,
    )

    metrics = [
        ("kulit · HEX", (skin.get("hex") or "-").upper()),
        (
            "kulit · HSL",
            f"H {_n1(hsl.get('h'))}°  S {_n1(hsl.get('s'))}%  L {_n1(hsl.get('l'))}%",
        ),
        (
            "piksel contoh",
            "seluruh area"
            if skin.get("fallback")
            else (
                f"{int(skin.get('pixels')):,}".replace(",", ".") + " px"
                if skin.get("pixels")
                else "-"
            ),
        ),
        (
            "bidang wajah",
            (
                f"x {r['face_box']['x']} · y {r['face_box']['y']} · "
                f"{r['face_box']['w']}×{r['face_box']['h']}"
            )
            if r.get("face_box")
            else "-",
        ),
        ("cahaya", _light_line(light)),
    ]

    right_col = [
        VerdictBlock(
            season.get("name_id"), season.get("korean_name"), season.get("type"), right
        ),
        Spacer(1, 12),
        MetricsBlock(metrics, right),
    ]
    if season.get("description"):
        # Deskripsi menemani angka, bukan mengalahkan angka: baris ukur tetap di atas.
        right_col += [
            Spacer(1, 12),
            _p(season.get("description"), 8.6, PAPER_2, leading=12.6),
        ]
    col = Table([[item] for item in right_col], colWidths=[right])
    col.setStyle(
        TableStyle(
            [
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )

    top = Table([[photo, "", col]], colWidths=[width_photo, gap, right])
    top.setStyle(
        TableStyle(
            [
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )

    story = [
        top,
        Spacer(1, 22),
        _rule(CONTENT, HAIR),
        Spacer(1, 14),
        SectionHead("Skor empat musim", CONTENT, SAFE),
        Spacer(1, 2),
    ]

    rows = []
    best = max(scores, key=scores.get) if scores else None
    for key in ("spring", "summer", "autumn", "winter"):
        score = scores.get(key, 0)
        is_winner = key == best
        rows.append(
            [
                _p(SEASON_LABELS[key], 8.4, PAPER if is_winner else MUTED, leading=10),
                MarkField(score, 172, color=SAFE if is_winner else "#3A363F"),
                _p(
                    f"{_n1(score)}%",
                    9.0,
                    PAPER if is_winner else MUTED,
                    font="Mono",
                    leading=10,
                ),
            ]
        )
    score_tbl = Table(rows, colWidths=[94, 172, CONTENT - 266])
    score_tbl.setStyle(
        TableStyle(
            [
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    story += [score_tbl, Spacer(1, 16), _rule(CONTENT, HAIR), Spacer(1, 14)]

    story += [
        LegendRow(
            [
                ("01", "Cetakan dan kotak wajah adalah bukti deteksi, bukan hiasan."),
                (
                    "02",
                    "Baris angka adalah hasil ukur server: HEX, HSL, piksel, bidang.",
                ),
                (
                    "03",
                    "Skor menunjukkan aturan mana yang menang, bukan tebakan model.",
                ),
            ],
            CONTENT,
        ),
        Spacer(1, 18),
    ]

    # Aturan yang menang, ditulis apa adanya.
    bar = Table(
        [[_p(_rule_sentence(rule, light), 7.6, PAPER_2, font="Mono", leading=10.8)]],
        colWidths=[CONTENT],
    )
    bar.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), _hc(ROOM_2)),
                ("LEFTPADDING", (0, 0), (-1, -1), 12),
                ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                ("TOPPADDING", (0, 0), (-1, -1), 10),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
                ("BOX", (0, 0), (-1, -1), 0.5, _hc(HAIR)),
            ]
        )
    )
    story += [
        bar,
        Spacer(1, 16),
        _cap("JALUR DATA", 6.8, MUTED_STRONG),
        Spacer(1, 6),
        PipelineRow(
            [
                ("01", "Kirim", "browser → Flask"),
                ("02", "Baca", f"Pillow, {config.MAX_IMAGE_SIZE} px"),
                ("03", "Wajah", "OpenCV Haar"),
                ("04", "Kulit", "NumPy HSL"),
                ("05", "Musim", "aturan ambang"),
            ],
            CONTENT,
        ),
    ]
    return story


def _light_line(light) -> str:
    if not light:
        return "-"
    if light.get("calibrated"):
        cct = light.get("cct")
        label = "kertas putih (dalam frame)" if light.get("mode") == "in_frame" else "kertas putih"
        text = label + (f" · {int(cct):,} K".replace(",", ".") if cct else "")
    else:
        text = "tanpa kalibrasi"
    warn = light.get("warning")
    if warn == "gelap":
        text += " · gelap"
    elif warn == "terang":
        text += " · terlalu terang"
    return text


def _rule_sentence(rule, light) -> str:
    parts = []
    if rule:
        parts.append(
            f"undertone {'hangat' if rule.get('warm') else 'dingin'} "
            f"H {_n1(rule.get('hue'))}° (hangat 10–45°)"
        )
        parts.append(
            f"kedalaman {'terang' if rule.get('light') else 'gelap'} "
            f"L {_n1(rule.get('lightness'))}% (ambang "
            f"{rule.get('light_threshold', 58)}%)"
        )
    parts.append("bobot aturan, bukan model bahasa")
    return "  ·  ".join(parts)


def _light_detail(light) -> str:
    if not light:
        return "tidak ada data cahaya"
    if not light.get("calibrated"):
        return "tidak dikalibrasi — warna kamera apa adanya"
    gain = light.get("gain") or {}
    parts = [f"{_n2(gain.get(k))}" for k in ("r", "g", "b") if gain.get(k) is not None]
    cct = light.get("cct")
    label = "kertas putih (dalam frame)" if light.get("mode") == "in_frame" else "kertas putih"
    return (
        label
        + (f" · {int(cct):,} K".replace(",", ".") if cct else "")
        + (" · gain " + " / ".join(parts) if parts else "")
    )


def _sheet_two(r, season, skin, hsl, rule, light) -> list:
    makeup = season.get("makeup") or {}
    fashion = season.get("fashion") or {}
    box = r.get("face_box") or {}
    pixels = skin.get("pixels")

    if skin.get("fallback"):
        pixel_text = "seluruh area (masker kulit tidak menemukan piksel)"
    elif pixels:
        pixel_text = f"{int(pixels):,}".replace(",", ".") + " piksel (dua pipi)"
    else:
        pixel_text = "-"

    spec = [
        ("Sumber angka", "OpenCV Haar Cascade + NumPy, di server Python"),
        (
            "Bidang wajah",
            f"{box.get('x', '-')}, {box.get('y', '-')} · {box.get('w', '-')}×{box.get('h', '-')} px"
            if box
            else "wajah tidak terdeteksi",
        ),
        ("Piksel contoh", pixel_text),
        (
            "Aturan undertone",
            f"hue {_n1(rule.get('hue'))}° → {'hangat' if rule.get('warm') else 'dingin'} "
            f"(rentang hangat 10–45°)"
            if rule.get("hue") is not None
            else "-",
        ),
        (
            "Aturan kedalaman",
            f"L {_n1(rule.get('lightness'))}% → {'terang' if rule.get('light') else 'gelap'} "
            f"(ambang {rule.get('light_threshold', 58)}%)"
            if rule.get("lightness") is not None
            else "-",
        ),
        ("Kalibrasi cahaya", _light_detail(light)),
        ("Klasifikasi", "aturan ambang tetap; model bahasa tidak memilih musim"),
    ]

    story = [
        SectionHead("Metode dan bukti", CONTENT),
        Spacer(1, 4),
        _spec_table(spec, CONTENT),
        Spacer(1, 16),
    ]

    best = season.get("best_colors") or []
    if best:
        story += [
            SectionHead("Palet yang bekerja", CONTENT),
            Spacer(1, 4),
            _palette_table(best, CONTENT),
            Spacer(1, 14),
        ]

    avoid = season.get("avoid_colors") or []
    if avoid:
        story += [
            SectionHead("Warna yang menurunkan kontras", CONTENT),
            Spacer(1, 4),
            _palette_table(avoid, CONTENT, dim=True),
            Spacer(1, 14),
        ]

    if makeup:

        def chips(items):
            return " · ".join(item.get("name", "") for item in (items or [])) or "-"

        rows = [
            ("Alas bedak", makeup.get("foundation", "-")),
            ("Perona pipi", makeup.get("blush", "-")),
            ("Lipstik", chips(makeup.get("lipstick"))),
            ("Perona mata", chips(makeup.get("eyeshadow"))),
            ("Pensil mata", makeup.get("eyeliner", "-")),
        ]
        story += [
            SectionHead("Makeup", CONTENT),
            Spacer(1, 4),
            _kv_table(rows, CONTENT),
            Spacer(1, 14),
        ]

    if fashion:

        def bullets(items):
            items = [i for i in (items or []) if i]
            return "<br/>".join("— " + str(i) for i in items) if items else "—"

        cols = Table(
            [
                [
                    _cap("KASUAL", 6.7, INK_SOFT),
                    _cap("FORMAL", 6.7, INK_SOFT),
                ],
                [
                    _p(bullets(fashion.get("casual")), 8.4, INK_SOFT, leading=12.6),
                    _p(bullets(fashion.get("formal")), 8.4, INK_SOFT, leading=12.6),
                ],
            ],
            colWidths=[CONTENT / 2 - 8, CONTENT / 2 - 8],
        )
        cols.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 0),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 16),
                    ("TOPPADDING", (0, 0), (-1, -1), 2),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        accessories = " · ".join(fashion.get("accessories") or []) or "-"
        story += [
            SectionHead("Fashion", CONTENT),
            Spacer(1, 4),
            cols,
            _kv_table([("Aksesori", accessories)], CONTENT),
        ]
    return story


def _sheet_three(r, season) -> list:
    """Lembar pengesahan: bukti deteksi besar, selebriti, catatan, tanda tangan."""
    proof = PrintSheet(
        _photo_reader(
            r.get("annotated_image"), r.get("face_box"), aspect=(3, 2), target=760
        ),
        372.0,
        caption=(
            "Bukti deteksi pada resolusi lebih besar · kotak wajah dan dua kotak pipi",
            "Piksel di dalam dua kotak pipi itu yang dirata-ratakan menjadi HEX kulit",
        ),
        note=(
            f"{r['face_box']['w']}×{r['face_box']['h']} px" if r.get("face_box") else ""
        ),
        image_height=(372.0 - PrintSheet.EDGE * 2) * 2 / 3,
    )

    celebs = season.get("celebrities") or []
    body = (
        _celeb_table(celebs, CONTENT)
        if celebs
        else _p(
            "Daftar selebriti belum tersedia dari server untuk musim ini: daftar itu diambil "
            "dari model, bukan hasil ukur, jadi tidak dikarang di sini.",
            8.6,
            INK_SOFT,
            leading=12,
        )
    )

    notes = [
        (
            "01",
            "Semua angka di lembar ini dihitung server dari satu foto. Tidak ada angka "
            "yang ditulis model bahasa.",
        ),
        (
            "02",
            "Saran gaya dari model muncul di layar, tidak dicetak di sini: teks model "
            "tidak bisa dipertanggungjawabkan sebagai hasil ukur.",
        ),
        (
            "03",
            "Hasil bersifat referensi, bukan diagnosis medis. Cahaya yang berbeda bisa "
            "menggeser hue kulit beberapa derajat.",
        ),
    ]
    note_rows = [
        [
            _p(num, 8.2, SAFE_PAPER, font="Mono", leading=12.6),
            _p(text, 8.8, INK_SOFT, leading=13.4),
        ]
        for num, text in notes
    ]
    notes_tbl = Table(note_rows, colWidths=[30, CONTENT - 30])
    notes_tbl.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )

    # Nama musim diulang di lembar pengesahan, dengan nama Korea di font Korea.
    title = Table(
        [
            [
                _p(
                    season.get("name_id") or "-",
                    24,
                    INK,
                    font="Display-Semi",
                    leading=28,
                ),
                _p(
                    season.get("korean_name") or "",
                    11.5,
                    INK_SOFT,
                    font="KR",
                    leading=28,
                    align=TA_CENTER,
                ),
                _p(
                    season.get("type") or "",
                    8.6,
                    INK_SOFT,
                    font="Mono",
                    leading=28,
                    align=TA_CENTER,
                ),
            ]
        ],
        colWidths=[CONTENT * 0.52, CONTENT * 0.26, CONTENT * 0.22],
    )
    title.setStyle(
        TableStyle(
            [
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
            ]
        )
    )

    return [
        SectionHead("Pengesahan", CONTENT),
        Spacer(1, 4),
        title,
        Spacer(1, 8),
        _rule(CONTENT, RULE_PAPER),
        Spacer(1, 10),
        proof,
        Spacer(1, 10),
        SectionHead("Selebriti dengan tipe serupa", CONTENT),
        Spacer(1, 2),
        body,
        Spacer(1, 8),
        SectionHead("Catatan", CONTENT),
        Spacer(1, 4),
        notes_tbl,
    ]


# ── Halaman: latar, kepala, kaki ─────────────────────────────────────────
def _decorate(c, doc):
    dark = doc.page == 1
    c.saveState()
    c.setFillColor(_hc(ROOM if dark else PAPER))
    c.rect(0, 0, PAGE_W, PAGE_H, stroke=0, fill=1)

    if dark:
        # Lampu safelight di sudut ruang: cahaya, bukan hiasan.
        from_target = (PAGE_W - 30, PAGE_H + 40)
        for radius, alpha in ((250, 0.055), (170, 0.045), (100, 0.04)):
            c.setFillColor(_hc(SAFE))
            c.setFillAlpha(alpha)
            c.circle(from_target[0], from_target[1], radius, stroke=0, fill=1)
        c.setFillAlpha(1)

    ink = PAPER if dark else INK
    soft = MUTED_SOFT if dark else INK_SOFT

    # Tanda merek: satu kotak lampu, bukan logo.
    c.setFillColor(_hc(SAFE if dark else SAFE_PAPER))
    c.rect(M, PAGE_H - 38, 5.4, 5.4, stroke=0, fill=1)
    c.setFillColor(_hc(ink))
    c.setFont(_f("Display-Semi"), 8.6)
    c.drawString(M + 12, PAGE_H - 37, "COLORINSIGHT")
    c.setFillColor(_hc(soft))
    c.setFont(_f("Mono"), 6.6)
    c.drawRightString(PAGE_W - M, PAGE_H - 36, f"Lembar bukti · {_date_id()}")
    c.setStrokeColor(_hc(HAIR if dark else RULE_PAPER))
    c.setLineWidth(0.6)
    c.line(M, PAGE_H - 44, PAGE_W - M, PAGE_H - 44)

    c.setFont(_f("Type"), 6.2)
    c.setFillColor(_hc(soft))
    c.drawString(M, 22, "ColorInsight · analisis referensi, bukan diagnosis medis")
    c.restoreState()


class _NumberedCanvas(pdfcanvas.Canvas):
    """Nomor halaman "01 / 03" dan blok tanda tangan di halaman terakhir."""

    def __init__(self, *args, **kwargs):
        pdfcanvas.Canvas.__init__(self, *args, **kwargs)
        self._states = []

    def showPage(self):
        self._states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._states)
        for index, state in enumerate(self._states, start=1):
            self.__dict__.update(state)
            dark = self._pageNumber == 1
            self.setFont(_f("Mono"), 6.8)
            self.setFillColor(_hc(MUTED_STRONG if dark else INK_SOFT))
            self.drawRightString(
                PAGE_W - M, 22, f"{self._pageNumber:02d} / {total:02d}"
            )
            if index == total:
                _signature_block(self)
            pdfcanvas.Canvas.showPage(self)
        pdfcanvas.Canvas.save(self)


def _signature_block(c):
    """Blok pengesahan di dasar halaman terakhir."""
    y = 74
    c.setStrokeColor(_hc(INK_SOFT))
    c.setLineWidth(0.6)
    c.setFont(_f("Type"), 6.8)
    c.setFillColor(_hc(INK_SOFT))
    c.drawString(M, y + 26, "DIPERIKSA OLEH")
    c.line(M, y, M + CONTENT * 0.56, y)
    c.drawString(M + CONTENT * 0.66, y + 26, "TANGGAL")
    c.line(M + CONTENT * 0.66, y, PAGE_W - M, y)
    c.setFont(_f("Type"), 6.2)
    c.setFillColor(_hc("#6E6A62"))
    c.drawString(
        M,
        y - 12,
        "Lembar dicetak dari hasil analisis server; angka tidak diubah setelah dicetak.",
    )


def _date_id() -> str:
    from datetime import datetime

    months = [
        "Januari",
        "Februari",
        "Maret",
        "April",
        "Mei",
        "Juni",
        "Juli",
        "Agustus",
        "September",
        "Oktober",
        "November",
        "Desember",
    ]
    now = datetime.now()
    return f"{now.day} {months[now.month - 1]} {now.year}"


def generate_result_pdf(result_data: dict) -> bytes:
    _register_fonts()

    season = result_data.get("season") or {}
    skin = result_data.get("skin_color") or {}
    hsl = skin.get("hsl") or {}
    classif = result_data.get("classification") or {}
    rule = classif.get("rule") or {}
    scores = classif.get("scores") or {}
    light = result_data.get("lighting") or {}

    story = []
    story += _sheet_one(result_data, season, skin, hsl, rule, scores, light)
    story.append(PageBreak())
    story.append(Spacer(1, 6))
    story += _sheet_two(result_data, season, skin, hsl, rule, light)
    story.append(PageBreak())
    story.append(Spacer(1, 6))
    story += _sheet_three(result_data, season)

    buf = io.BytesIO()
    doc = BaseDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=M,
        rightMargin=M,
        topMargin=62,
        bottomMargin=40,
        title="Lembar Bukti Personal Color — ColorInsight",
        author="ColorInsight",
        subject="Analisis personal color: angka ukur dan rekomendasi",
        creator="ColorInsight (reportlab)",
    )
    frame = Frame(
        M,
        34,
        CONTENT,
        PAGE_H - 62 - 34,
        id="sheet",
        leftPadding=0,
        rightPadding=0,
        topPadding=0,
        bottomPadding=0,
    )
    doc.addPageTemplates([PageTemplate(id="sheet", frames=[frame], onPage=_decorate)])
    doc.build(story, canvasmaker=_NumberedCanvas)
    return buf.getvalue()
