# ColorInsight

Aplikasi analisis personal color: deteksi wajah + ekstraksi warna kulit di server
(Python, OpenCV), klasifikasi musim warna, lalu saran gaya dari model AI.

- Backend: Python 3.12 / Flask, dijalankan dengan gunicorn
- Deteksi wajah: OpenCV Haar Cascade (server-side, tanpa kirim foto ke pihak lain selain penyedia AI)
- AI: Gemini (`google-genai`) **atau** endpoint apa pun yang OpenAI-compatible
  (OpenAI, OpenRouter, 9router, Ollama, LM Studio, vLLM)

## Menjalankan (lokal, dengan uv)

```bash
uv venv --python 3.12
uv pip install --python .venv/bin/python -r requirements.txt pytest
cp .env.example .env          # lalu isi kredensial AI
.venv/bin/python -m gunicorn --workers 1 --threads 4 --bind 127.0.0.1:5051 app:app
```

Buka http://127.0.0.1:5051

> Kamera browser hanya aktif di HTTPS atau `localhost`. Untuk uji dari HP,
> jalankan dengan `SSL_ADHOC=1` (sertifikat self-signed) atau taruh di belakang
> reverse proxy TLS.

## Konfigurasi AI

Semua kredensial dibaca dari `.env` (tidak pernah dari kode).

**Gemini** (default):

```
AI_PROVIDER=gemini
GEMINI_API_KEY=...
```

Model tidak di-hardcode: aplikasi membaca daftar model dari API lalu memakai yang
pertama tersedia sesuai `GEMINI_MODEL_PREFERENCES`. Kalau Google menutup sebuah
model, aplikasi pindah sendiri ke model berikutnya.

**Endpoint OpenAI-compatible** (mis. 9router di mesin yang sama):

```
AI_PROVIDER=openai
OPENAI_BASE_URL=http://127.0.0.1:20128/v1
OPENAI_MODEL=hermes-aux
OPENAI_API_KEY=...            # opsional untuk endpoint loopback
```

Cek status yang benar-benar dipakai:

```bash
curl -s http://127.0.0.1:5051/api/status
# {"ai_enabled":true,"provider":"openai","model":"hermes-aux",...}
```

## Bahasa dan font

Antarmuka punya dua bahasa (ID/EN) lewat `static/js/i18n.js`; pilihannya disimpan
di `localStorage`. Isi musim, saran AI, dan pesan galat server tetap Bahasa
Indonesia — tombolnya menyatakan itu, bukan berpura-pura dwibahasa penuh.

Font tidak diambil dari Google Fonts saat runtime: Archivo, Roboto Mono, Special
Elite, dan subset Noto Sans KR (untuk 봄/여름/가을/겨울) ada di `static/fonts/`
dengan lisensi SIL Open Font License. Dipakai bersama oleh CSS dan generator PDF,
jadi lembar cetak tetap sama di laptop lain tanpa internet.

## Kalibrasi cahaya

Lampu ruangan menggeser hue kulit. Foto selembar kertas putih di bawah cahaya
yang sama (tombol **Foto kertas putih** di panel analisis); server menghitung gain
per kanal dari kertas itu dan memakainya untuk analisis berikutnya. Hasil PDF
mencetak suhu cahaya dan gain-nya. Tanpa kalibrasi, angka memakai warna kamera
apa adanya dan PDF menulis "tanpa kalibrasi".

## Docker

```bash
docker compose up -d --build
```

Catatan: kalau gateway AI (9router/Ollama) berjalan di **host**, alamat
`127.0.0.1` di dalam container bukan host. Compose sudah mengarahkan
`OPENAI_BASE_URL` ke `host.docker.internal` dan menambahkan `extra_hosts`.
9router menolak klien non-loopback tanpa API key, jadi `OPENAI_API_KEY` wajib
diisi saat memakai container.

## Test

```bash
.venv/bin/python -m pytest tests/ -q
```

Test bersifat hermetik: `.env` milik developer tidak dipakai, dan test penyedia
AI memakai server HTTP tiruan sehingga tidak butuh API key.

## Struktur

```
app.py                  routes Flask + error handling
config.py               semua konfigurasi dari environment
modules/ai_common.py    prompt (satu sumber untuk semua penyedia) + helper gambar
modules/gemini_ai.py    penyedia Gemini (resolusi model runtime)
modules/openai_provider.py  penyedia OpenAI-compatible
modules/llm.py          pemilih penyedia (AI_PROVIDER)
modules/face_analysis.py    decode gambar + deteksi wajah
modules/lighting.py         kalibrasi cahaya dari kertas putih
modules/color_classifier.py data 4 musim + klasifikasi deterministik
modules/pdf_generator.py    export hasil ke PDF (3 lembar, font bundel)
static/js/i18n.js           kamus ID/EN untuk teks antarmuka
static/fonts/               font bundel (OFL) untuk CSS dan PDF
```
