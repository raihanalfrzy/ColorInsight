# TODO — ColorInsight

Daftar ini milik proyek. Status di bawah hanya dicentang kalau sudah dijalankan
dan diperiksa, bukan karena kodenya sudah ditulis.

## 1. Tanpa wajah terdeteksi → gagal  ☑ selesai

`/api/analyze` sekarang mengembalikan **422** `{"code": "no_face"}` kalau Haar
Cascade tidak menemukan wajah. Jalur "pakai area tengah" dihapus: menebak warna
kulit dari latar menghasilkan angka yang salah tapi terlihat sah.
`tests/test_e2e.py` menguji kedua jalur (ditolak / berhasil dengan fixture wajah).

## 2. Bahasa Indonesia yang benar  ☑ sebagian besar

- Kata Inggris di data musim diganti: `Peach→Persik`, `Bold→Berani`, `Vivid→Tegas`,
  `Dingin & Bold→Dingin & Berani`, `Bold dan mencolok!→Berani dan mencolok!`.
- Label memakai istilah Indonesia: `Foundation→Alas bedak`, `Blush→Perona pipi`,
  `Eyeshadow→Perona mata`, `Eyeliner→Pensil mata`, tab `Advisor→Penasihat`,
  `real-time→langsung`, `Frame→Bingkai`.
- **Sisa**: istilah "undertone", "outfit", dan nama Korea (겨울 쿨톤) sengaja
  dipertahankan karena dipakai di literatur personal color Indonesia.

## 3. Toggle bahasa (ID/EN)  ☐ belum

Belum dikerjakan. Rencana: `static/js/i18n.js` dengan kamus `{id, en}` dan atribut
`data-i18n` pada teks statis, tombol di rel atas, pilihan disimpan di
`localStorage` (kunci `ci-lang`). Pesan dari server dan saran model tetap Bahasa
Indonesia — tombol harus menyatakan itu, jangan berpura-pura dwibahasa penuh.

## 4. Perbaiki pembuatan PDF  ☑ selesai

- Tabel **"Metode dan Bukti"** di halaman 1: piksel contoh, bidang wajah, aturan
  undertone (hue + rentang 10–45°), aturan kedalaman (L + ambang 58%), sumber angka.
- Judul "Palet Warna Terbaik" dibungkus `KeepTogether` supaya tidak tertinggal
  sendirian di kaki halaman (bug yang muncul begitu tabel metode ditambahkan).
- Teks "Menggunakan area tengah gambar" dihapus (tidak ada lagi jalur itu).
- Diperiksa dengan `pdftotext` + render halaman 1: 3 halaman, tabel rata, tidak
  ada teks terpotong.

## 5. Analisis ulang memakai cache lama  ☑ selesai

Penyebabnya di klien, bukan server: `state.aiRuns` menandai bacaan gaya AI "sudah
jalan", jadi analisis kedua menampilkan teks foto **sebelumnya**. Sekarang
`showResult()` mengosongkan `aiRuns` dan membersihkan keluaran AI + grid selebriti
setiap hasil baru. Cache selebriti per musim di server tetap disengaja (isi sama
untuk musim yang sama).

## 6. Toggle terang/gelap  ☑ selesai

Tombol di rel atas, `data-theme` di `<html>`, pilihan disimpan di
`localStorage` (`ci-theme`), menghormati `prefers-color-scheme` saat pertama
dibuka, dan diterapkan sebelum CSS dilukis (tidak ada kedipan). Tema terang
bukan inversi: kertas cetakan dipindah ke "meja periksa" terang, aksen safelight
digelapkan agar kontras tetap AA.

## 7. Pemeriksaan sebelum dibuka ke internet  ☑ selesai

- `scripts/preflight.py` — 20 pemeriksaan: secret key, DEBUG, CORS wildcard,
  rate limit, batas unggah vs batas body, `.env` terlacak git, pola kunci API di
  file terlacak, izin `.env`, header keamanan, cache selebriti bisa ditulis,
  `mem_limit` compose, worker gunicorn tunggal, container non-root.
  `python scripts/preflight.py [--strict]`, keluar 1 kalau ada FAIL.
- Header keamanan dipasang di aplikasi (CSP, nosniff, DENY frame, Referrer-Policy,
  Permissions-Policy, COOP) supaya tetap ada walau proxy dilewati.
- `docker-compose.yml`: `mem_limit` 512m (puncak terukur 188 MB), `cpus: "1.0"`.
- Status sekarang: **0 gagal, 2 peringatan** (izin `.env` sudah diperbaiki jadi
  600; peringatan tersisa: TLS/HSTS harus di reverse proxy — memang di luar app).

## Dikerjakan di luar daftar (dari sesi sebelumnya)

- Rate limit per IP pada `/api/analyze` dan `/api/ai/*`.
- Foto selebriti dari Wikipedia/Wikimedia + cache; analisis tidak lagi menunggu AI
  (dulu memblokir 69 detik).
- Kamera dilepas setelah capture / pindah lembar / tab disembunyikan.
- Berkas ditolak di browser sebelum diunggah, lalu dikecilkan ke 1024 px.
- Warna kotak deteksi diperbaiki: OpenCV memakai BGR, jadi nilai lama tampil biru.
- Sampel kulit dipindah ke dua pipi (dulu dahi+alis ikut menangkap rambut & mata).
- UI menampilkan jumlah piksel contoh + aturan yang dipakai.
- Redesain "Lembar Bukti" (HTML/CSS/JS baru), 124 test lulus.

## Masih terbuka

- [ ] Toggle bahasa ID/EN (item 3).
- [ ] README: rate limit, cache selebriti, langkah kunci Gemini dari Raihan,
      angka ukuran Docker vs VM.
- [ ] `DESIGN.md` (token + aturan dunia Lembar Bukti).
- [ ] **Keputusan Anda**: hue 3,9° (merah) tetap dinilai "dingin" karena aturan
      `is_warm = 10 <= h <= 45`. Itu aturan ambang Penulisan Ilmiah — tidak diubah
      tanpa persetujuan. UI kini menampilkan aturan itu apa adanya.
- [ ] Kunci Gemini dari Raihan: tempel di `.env`, set `AI_PROVIDER=gemini`,
      restart, cek `/api/status`.
