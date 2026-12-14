"""
ColorInsight — Test Kalibrasi Cahaya

Yang diuji di sini bukan "apakah angka cocok dengan kamera tertentu" (tidak ada
kamera di test), tapi tiga janji modulnya:

1. acuan kertas putih mengembalikan hue kulit yang digeser lampu ruangan;
2. tanpa kertas putih, kalibrasi MENOLAK (bukan menebak dari kulit);
3. kondisi cahaya dilaporkan (gelap/silau) tanpa menyembunyikan hasil.
"""

import base64
import json

import numpy as np
import pytest

from modules import lighting
from modules.color_classifier import extract_skin_color

SKIN_BGR = (128, 158, 198)  # kulit hangat sedang
LUMA_W = np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)


def _scene(cast=(1.0, 1.0, 1.0)) -> np.ndarray:
    """Dinding abu netral + satu bidang kulit, dikali cast per kanal (RGB)."""
    frame = np.zeros((200, 200, 3), dtype=np.float32)
    frame[:] = (150, 150, 150)
    frame[60:140, 60:140] = SKIN_BGR
    rgb = frame[:, :, ::-1] * np.array(cast, dtype=np.float32)
    return np.clip(rgb, 0, 255)[:, :, ::-1].round().astype(np.uint8)


def _paper(cast=(1.0, 1.0, 1.0), value: int = 205) -> np.ndarray:
    """Kertas putih di bawah cahaya yang sama dengan scene."""
    red = value * np.array(cast, dtype=np.float32)
    rgb = np.tile(red, (120, 120, 1))
    return np.clip(rgb, 0, 255)[:, :, ::-1].round().astype(np.uint8)


def _hue(bgr_image: np.ndarray) -> float:
    return extract_skin_color(bgr_image[60:140, 60:140])["hsl"]["h"]


def _jpeg_data_url(bgr_image: np.ndarray) -> str:
    import cv2

    ok, buffer = cv2.imencode(".jpg", bgr_image, [cv2.IMWRITE_JPEG_QUALITY, 95])
    assert ok
    return "data:image/jpeg;base64," + base64.b64encode(buffer.tobytes()).decode()


# ── Unit: koreksi warna ───────────────────────────────────────────────────


def test_neutral_paper_is_a_no_op():
    gains = lighting.gains_from_reference(_paper())
    out = lighting.apply_gains(_scene(), gains["gain"])
    assert gains["gain"]["r"] == pytest.approx(1.0, abs=0.02)
    assert np.array_equal(out, _scene())


@pytest.mark.parametrize(
    "name,cast,cct_band",
    [
        ("tungsten", (1.0, 0.85, 0.70), (2800, 5200)),  # hangat: biru kurang
        ("neon", (0.85, 1.0, 1.10), (6500, 11000)),  # dingin: merah kurang
    ],
)
def test_cast_is_removed(name, cast, cct_band):
    raw_hue = _hue(_scene(cast))
    gains = lighting.gains_from_reference(_paper(cast))
    out = lighting.apply_gains(_scene(cast), gains["gain"])
    corrected_hue = _hue(out)

    # Hue kulit harus kembali ke nilai netral (25,7°) — bukan hanya "berubah".
    assert abs(corrected_hue - _hue(_scene())) < 3.0, name
    assert abs(corrected_hue - raw_hue) > 0.5, "koreksi tidak melakukan apa pun"
    # Suhu cahaya yang dilaporkan masuk rentang lampu yang disimulasikan.
    assert cct_band[0] <= gains["cct"] <= cct_band[1]


def test_correction_keeps_lightness():
    """Gain warna tidak boleh mengubah lightness: ambang L 58% harus tetap sah."""
    gains = lighting.gains_from_reference(_paper((1.0, 0.85, 0.70)))
    out = lighting.apply_gains(_scene((1.0, 0.85, 0.70)), gains["gain"])
    lum_in = float(
        (
            _scene((1.0, 0.85, 0.70))[60:140, 60:140].astype(np.float32) @ LUMA_W[::-1]
        ).mean()
        / 255.0
    )
    lum_out = float(
        (out[60:140, 60:140].astype(np.float32) @ LUMA_W[::-1]).mean() / 255.0
    )
    assert abs(lum_out - lum_in) < 0.02


def test_no_white_paper_means_error_not_a_guess():
    # Wajah mengisi seluruh bingkai: tidak ada acuan netral sama sekali.
    face_only = np.full((200, 200, 3), SKIN_BGR, np.uint8)
    with pytest.raises(ValueError) as exc:
        lighting.gains_from_reference(face_only)
    assert "Kertas putih tidak terlihat" in str(exc.value)


def test_assess_flags_dark_and_blown_out():
    assert lighting.assess(np.full((60, 60, 3), 12, np.uint8))["warning"] == "gelap"
    assert lighting.assess(np.full((60, 60, 3), 253, np.uint8))["warning"] == "terang"
    assert lighting.assess(_scene())["warning"] is None


# ── API: kalibrasi disimpan per pengguna ─────────────────────────────────


def test_calibrate_store_and_clear(client):
    resp = client.post(
        "/api/light", json={"image": _jpeg_data_url(_paper((1.0, 0.85, 0.70)))}
    )
    assert resp.status_code == 200, resp.data
    body = json.loads(resp.data)
    assert body["ok"] and body["calibrated"]
    assert 2800 <= body["cct"] <= 5200

    state = json.loads(client.get("/api/light").data)
    assert state["calibrated"] and state["gain"] == body["gain"]

    cleared = json.loads(client.delete("/api/light").data)
    assert cleared == {"ok": True, "calibrated": False}
    assert json.loads(client.get("/api/light").data)["calibrated"] is False


def test_calibrate_rejects_a_coloured_frame(client):
    """Bunga ungu bukan kertas putih: 400, bukan gain yang dikarang."""
    purple = np.full((120, 120, 3), (140, 40, 180), np.uint8)
    resp = client.post("/api/light", json={"image": _jpeg_data_url(purple)})
    assert resp.status_code == 400
    assert "Kertas putih" in json.loads(resp.data)["error"]


def test_analyze_reports_lighting_state(client, fake_face, dummy_face_b64):
    client.delete("/api/light")
    plain = json.loads(client.post("/api/analyze", json={"image": dummy_face_b64}).data)
    assert plain["lighting"]["calibrated"] is False
    assert "warning" in plain["lighting"]

    client.post("/api/light", json={"image": _jpeg_data_url(_paper((1.0, 0.85, 0.70)))})
    calib = json.loads(client.post("/api/analyze", json={"image": dummy_face_b64}).data)
    assert calib["lighting"]["calibrated"] is True
    assert calib["lighting"]["cct"] is not None
    client.delete("/api/light")
