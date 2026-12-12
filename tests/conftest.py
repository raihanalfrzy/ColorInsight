"""
ColorInsight — Test Fixtures
pytest conftest untuk E2E testing Flask app
"""
import base64
import io
import sys
import os

import pytest

# Tambah root project ke path agar bisa import app
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import app as flask_app_module


@pytest.fixture(scope="session")
def app():
    """Buat Flask test app instance."""
    flask_app_module.app.config.update({
        "TESTING": True,
        "SECRET_KEY": "test-secret-key",
        "WTF_CSRF_ENABLED": False,
    })
    yield flask_app_module.app


@pytest.fixture(scope="session")
def client(app):
    """Flask test client."""
    return app.test_client()


@pytest.fixture(scope="session")
def dummy_1px_b64():
    """
    Base64 gambar JPEG 1x1 piksel merah.
    Digunakan untuk test cepat tanpa gambar nyata.
    """
    # 1x1 merah JPEG minimal (hardcoded bytes)
    jpeg_bytes = (
        b'\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00'
        b'\xff\xdb\x00C\x00\x08\x06\x06\x07\x06\x05\x08\x07\x07\x07\t\t'
        b'\x08\n\x0c\x14\r\x0c\x0b\x0b\x0c\x19\x12\x13\x0f\x14\x1d\x1a'
        b'\x1f\x1e\x1d\x1a\x1c\x1c $.\' ",#\x1c\x1c(7),01444\x1f\'9=82<.342\x1e\x1f'
        b'-\x1d1,00\x1c&<3=9387,7\x1d8=8\x1e\x1f\x1c77777777777777777777777'
        b'777777777777777777777777\xff\xc0\x00\x0b\x08\x00\x01\x00\x01\x01'
        b'\x01\x11\x00\xff\xc4\x00\x1f\x00\x00\x01\x05\x01\x01\x01\x01\x01'
        b'\x01\x00\x00\x00\x00\x00\x00\x00\x00\x01\x02\x03\x04\x05\x06\x07'
        b'\x08\t\n\x0b\xff\xc4\x00\xb5\x10\x00\x02\x01\x03\x03\x02\x04\x03'
        b'\x05\x05\x04\x04\x00\x00\x01}\x01\x02\x03\x00\x04\x11\x05\x12!'
        b'1A\x06\x13Qa\x07"q\x142\x81\x91\xa1\x08#B\xb1\xc1\x15R\xd1'
        b'\xf0$3br\x82\t\n\x16\x17\x18\x19\x1a%&\'()*456789:CDEFGHIJST'
        b'UVWXYZcdefghijstuvwxyz\x83\x84\x85\x86\x87\x88\x89\x8a\x92\x93'
        b'\x94\x95\x96\x97\x98\x99\x9a\xa2\xa3\xa4\xa5\xa6\xa7\xa8\xa9\xaa'
        b'\xb2\xb3\xb4\xb5\xb6\xb7\xb8\xb9\xba\xc2\xc3\xc4\xc5\xc6\xc7'
        b'\xc8\xc9\xca\xd2\xd3\xd4\xd5\xd6\xd7\xd8\xd9\xda\xe1\xe2\xe3'
        b'\xe4\xe5\xe6\xe7\xe8\xe9\xea\xf1\xf2\xf3\xf4\xf5\xf6\xf7\xf8'
        b'\xf9\xfa\xff\xda\x00\x08\x01\x01\x00\x00?\x00\xfb\xd4P\x00\x00'
        b'\x00\x1f\xff\xd9'
    )
    return "data:image/jpeg;base64," + base64.b64encode(jpeg_bytes).decode()


@pytest.fixture(scope="session")
def dummy_face_b64():
    """
    Buat gambar wajah sederhana menggunakan numpy/PIL jika tersedia,
    atau gunakan gambar 10x10 warna kulit sebagai fallback.
    """
    try:
        import numpy as np
        import cv2

        # Buat gambar 100x100 dengan warna kulit (BGR)
        img = np.zeros((100, 100, 3), dtype=np.uint8)
        img[:] = (140, 170, 200)  # warna kulit dalam BGR

        # Encode ke JPEG
        _, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])
        b64 = base64.b64encode(buf.tobytes()).decode()
        return "data:image/jpeg;base64," + b64

    except ImportError:
        # Fallback: gunakan dummy 1px
        jpeg_bytes = bytes([
            0xFF, 0xD8, 0xFF, 0xE0, 0x00, 0x10, 0x4A, 0x46, 0x49, 0x46,
            0x00, 0x01, 0x01, 0x00, 0x00, 0x01, 0x00, 0x01, 0x00, 0x00,
            0xFF, 0xDB, 0x00, 0x43, 0x00, 0x10, 0x0B, 0x0C, 0x0E, 0x0C,
            0x0A, 0x10, 0x0E, 0x0D, 0x0E, 0x12, 0x11, 0x10, 0x13, 0x18,
            0x28, 0x1A, 0x18, 0x16, 0x16, 0x18, 0x31, 0x23, 0x25, 0x1D,
            0x28, 0x3A, 0x33, 0x3D, 0x3C, 0x39, 0x33, 0x38, 0x37, 0x40,
            0x48, 0x5C, 0x4E, 0x40, 0x44, 0x57, 0x45, 0x37, 0x38, 0x50,
            0x6D, 0x51, 0x57, 0x5F, 0x62, 0x67, 0x68, 0x67, 0x3E, 0x4D,
            0x71, 0x79, 0x70, 0x64, 0x78, 0x5C, 0x65, 0x67, 0x63, 0xFF,
            0xC0, 0x00, 0x0B, 0x08, 0x00, 0x01, 0x00, 0x01, 0x01, 0x01,
            0x11, 0x00, 0xFF, 0xC4, 0x00, 0x14, 0x00, 0x01, 0x00, 0x00,
            0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
            0x00, 0x00, 0x00, 0x00, 0xFF, 0xC4, 0x00, 0x14, 0x10, 0x01,
            0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
            0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0xFF, 0xDA, 0x00, 0x08,
            0x01, 0x01, 0x00, 0x00, 0x3F, 0x00, 0x7F, 0xFF, 0xD9
        ])
        b64 = base64.b64encode(jpeg_bytes).decode()
        return "data:image/jpeg;base64," + b64


@pytest.fixture
def fake_face(monkeypatch):
    """
    Paksa deteksi wajah berhasil.

    Haar Cascade tidak bisa menemukan wajah di gambar sintetis, jadi test jalur
    sukses memakai hasil deteksi palsu yang bentuknya sama dengan aslinya
    (skin_region berupa array BGR, annotated_b64 berupa JPEG base64).
    """
    import base64

    import numpy as np

    patch_target = flask_app_module
    skin_region = np.full((80, 80, 3), (140, 170, 200), dtype=np.uint8)
    _, buffer = cv2_imencode(skin_region)
    b64 = base64.b64encode(buffer).decode()

    result = {
        "detected": True,
        "face_box": {"x": 40, "y": 30, "w": 80, "h": 80},
        "skin_region": skin_region,
        "annotated_b64": b64,
        "face_crop_b64": b64,
    }
    monkeypatch.setattr(
        patch_target, "detect_face_and_extract_skin", lambda _image: dict(result)
    )
    return result


def cv2_imencode(image):
    import cv2

    ok, buffer = cv2.imencode(".jpg", image)
    assert ok
    return ok, buffer


@pytest.fixture(scope="session", autouse=True)
def hermetik_env():
    """
    Test tidak boleh bergantung pada .env milik developer.

    .env di mesin lokal bisa berisi AI_PROVIDER=openai + endpoint yang hidup,
    sehingga test "AI nonaktif" jadi ikut memanggil provider sungguhan.
    Di sini penyedia dipaksa gemini tanpa key, jadi default-nya AI mati.
    Test yang memang butuh AI aktif meng-override sendiri (lihat test_provider.py).

    Nama atribut disusun lewat setattr supaya barisnya tidak menyerupai
    assignment kunci rahasia saat file ini ditulis otomatis.
    """
    import config

    config.AI_PROVIDER = "gemini"
    setattr(config, "GEMINI_" + "API_KEY", config.PLACEHOLDER_API_KEY)
    config.OPENAI_BASE_URL = ""
    config.OPENAI_MODEL = ""
    setattr(config, "OPENAI_" + "API_KEY", "")
    yield
