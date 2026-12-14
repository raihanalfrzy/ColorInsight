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

## 3. Toggle bahasa (ID/EN)  ☑ selesai

`static/js/i18n.js`: kamus `{id, en}` untuk teks antarmuka, atribut `data-i18n`
(plus `data-i18n-attr` untuk placeholder/aria-label dan `data-i18n-vars` untuk
angka dari Jinja), pilihan disimpan di `localStorage` (`ci-lang`). Kontrolnya
dua tombol kecil ID/EN di rel atas, yang aktif terisi lampu safelight.

Batasnya dinyatakan di UI: **deskripsi musim, saran model, dan pesan galat dari
server tetap Bahasa Indonesia** — menerjemahkan keluaran model berarti mengklaim
sesuatu yang tidak dikendalikan aplikasi.

Sekalian: copy Indonesia yang kaku ditulis ulang. Deskripsi empat musim tidak
lagi berteriak ("Kamu memancarkan kehangatan dan kesegaran!") tapi menjelaskan
apa yang diukur dan warna apa yang biasanya bekerja.

## 4. PDF: lembar bukti, bukan brosur  ☑ selesai

Generator lama masih desain lavender/pastel dari versi pertama, tidak lagi sama
dengan antarmuka. Sekarang tiga lembar (A4):

1. **Cetakan** (ruang gelap): foto yang diukur dengan kotak wajah OpenCV, lima
   nilai ukur, skor empat musim sebagai deret tanda, jalur data lima tahap.
2. **Catatan** (kertas terang): tabel metode dan bukti (piksel, bidang wajah,
   aturan hue/lightness, kalibrasi cahaya), palet bekerja, palet dihindari
   (dicetak dengan warna aslinya lalu dicoret), makeup, fashion.
3. **Pengesahan**: bukti deteksi lebih besar, selebriti, catatan, kolom tanda
   tangan di dasar halaman.

Font dibundel di `static/fonts/` (Archivo, Roboto Mono, Special Elite, subset
Noto Sans KR untuk 봄/여름/가을/겨울). Tanpa itu Hangul jadi kotak di Linux dan
Docker, dan PDF di laptop lain tidak sama. Kalau font hilang, generator jatuh ke
Helvetica/Courier dan tetap menghasilkan PDF.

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
  Jendela pipi dirapatkan ke 52–72% tinggi dan 10–30% / 70–90% lebar: jendela
  lama ikut menangkap sudut mulut dan lipatan hidung–bibir pada wajah tersenyum.
- UI menampilkan jumlah piksel contoh + aturan yang dipakai.
- Redesain "Lembar Bukti" (HTML/CSS/JS baru), 124 test lulus.

## 8. Kalibrasi cahaya (kertas putih)  ☑ selesai

Lampu ruangan menggeser hue kulit: di bawah tungsten semua orang terlihat hangat,
di bawah neon semua terlihat dingin — musim jadi ditentukan lampu, bukan kulit.
`modules/lighting.py` menghitung gain per kanal dari **satu foto kertas putih**
(metode kalibrasi warna standar), lalu gain itu diterapkan ke frame analisis.
Kertas juga menormalkan kecerahan gain supaya lightness (ambang L 58%) tidak ikut
bergeser.

- `POST /api/light` menyimpan gain di session (per pengguna, bukan global),
  `GET` membacanya, `DELETE` menghapus.
- UI: blok "Kalibrasi cahaya" di panel analisis; hasil PDF mencetak suhu cahaya
  dan gain-nya sebagai bagian dari bukti.
- Kondisi cahaya dilaporkan (`clip`, `luma`, `warning`) tanpa menyembunyikan
  hasil: gelap/silau adalah saran foto ulang, bukan alasan menolak analisis.

Yang **tidak** diklaim: menaksir illuminant dari frame wajah sendiri. Kulit
selalu hangat, jadi acuan dari kulit akan menghapus warna kulit itu sendiri.
Tanpa kertas putih, koreksi dilewati dan itu dilaporkan.

## Masih terbuka

- [ ] README: rate limit, cache selebriti, langkah kunci Gemini dari Raihan,
      angka ukuran Docker vs VM.
- [ ] `DESIGN.md` (token + aturan dunia Lembar Bukti).
- [ ] **Keputusan Anda**: hue 3,9° (merah) tetap dinilai "dingin" karena aturan
      `is_warm = 10 <= h <= 45`. Itu aturan ambang Penulisan Ilmiah — tidak diubah
      tanpa persetujuan. UI kini menampilkan aturan itu apa adanya.
- [ ] Kunci Gemini dari Raihan: tempel di `.env`, set `AI_PROVIDER=gemini`,
      restart, cek `/api/status`.
- [ ] Kotak Haar masih memuat dagu/leher di tepi bawah (tidak ada landmark untuk
      memotongnya). Tepi atas sudah dipangkas ke kulit pertama kalau kotak mulai
      di rambut. Kalau butuh kotak ketat, jalannya adalah detektor berlandmark
      (YuNet di OpenCV, model 232 KB) — itu mengubah arsitektur yang ditulis di
      Penulisan, jadi perlu keputusan.
