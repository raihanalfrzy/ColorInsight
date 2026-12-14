"""
ColorInsight — Test Pembuatan PDF

Yang dijanjikan modul PDF: lembar terbangun dari data hasil (bukan data yang
disusun ulang), dan data yang bolong tidak membuat ekspor gagal di depan panel.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from modules import pdf_generator
from modules.color_classifier import COLOR_DATA, classify_personal_color


def _result(**overrides):
    classification = classify_personal_color(32.0, 45.0, 66.0)
    season = dict(COLOR_DATA[classification["winner"]])
    result = {
        "success": True,
        "face_detected": True,
        "face_box": {"x": 120, "y": 90, "w": 280, "h": 340},
        "annotated_image": None,
        "skin_color": {
            "rgb": {"r": 206, "g": 158, "b": 128},
            "hex": "#ce9e80",
            "hsl": {"h": 32.0, "s": 45.0, "l": 66.0},
            "pixels": 24180,
            "fallback": False,
        },
        "classification": classification,
        "lighting": {
            "calibrated": True,
            "cct": 4400,
            "gain": {"r": 0.88, "g": 1.02, "b": 1.21},
            "clip": 0.0,
            "luma": 120.0,
            "warning": None,
        },
        "season": {"key": classification["winner"], **season},
    }
    result.update(overrides)
    return result


def test_builds_three_sheets():
    pdf = pdf_generator.generate_result_pdf(_result())
    assert pdf[:4] == b"%PDF"
    assert len(pdf) > 20_000
    # reportlab menulis objek "/Type /Page" per halaman (plus /Pages untuk katalog).
    assert pdf.count(b"/Type /Page") - pdf.count(b"/Type /Pages") == 3


def test_missing_data_still_builds():
    """Hasil minimal: tanpa wajah, tanpa skor, tanpa selebriti. PDF tetap jadi."""
    minimal = {
        "success": True,
        "face_detected": False,
        "face_box": None,
        "skin_color": {"hex": "#cccccc", "hsl": {"h": 0, "s": 0, "l": 80}, "pixels": 0},
        "classification": {},
        "season": {
            "name_id": "Musim Semi",
            "korean_name": "",
            "type": "",
            "description": "",
        },
    }
    pdf = pdf_generator.generate_result_pdf(minimal)
    assert pdf[:4] == b"%PDF"


def test_calibrated_light_and_rule_are_printed():
    result = _result()
    text = pdf_generator._rule_sentence(
        result["classification"]["rule"], result["lighting"]
    )
    assert "hangat" in text or "dingin" in text
    assert "4.400 K" in pdf_generator._light_line(result["lighting"])
    assert "tanpa kalibrasi" in pdf_generator._light_line({"calibrated": False})


def test_fonts_are_embedded():
    pdf = pdf_generator.generate_result_pdf(_result())
    # Nama font ikut tertanam di file; kalau font bundel hilang, PDF jatuh ke
    # Courier/Helvetica dan ini gagal — tanda bahwa static/fonts tidak terkirim.
    assert b"Archivo" in pdf
    assert b"RobotoMono" in pdf or b"Roboto" in pdf
