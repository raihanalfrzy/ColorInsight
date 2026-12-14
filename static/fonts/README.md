# Font bundel

Empat berkas dipakai bersama oleh CSS dan generator PDF (`modules/pdf_generator.py`).
Sengaja tidak diambil dari Google Fonts saat runtime: laptop venue dan container
Docker harus menghasilkan lembar yang sama tanpa internet.

| Berkas | Asal | Perubahan |
|---|---|---|
| `Archivo-Regular.ttf`, `Archivo-SemiBold.ttf` | [google/fonts · ofl/archivo](https://github.com/google/fonts/tree/main/ofl/archivo) | instance statis (wdth 100, wght 400/600) dari variable font |
| `RobotoMono-Regular.ttf`, `RobotoMono-Medium.ttf` | [google/fonts · ofl/robotomono](https://github.com/google/fonts/tree/main/ofl/robotomono) | instance statis (wght 400/500) |
| `SpecialElite.ttf` | [google/fonts · apache/specialelite](https://github.com/google/fonts/tree/main/apache/specialelite) | tanpa perubahan |
| `NotoSansKR-Season.ttf` | [google/fonts · ofl/notosanskr](https://github.com/google/fonts/tree/main/ofl/notosanskr) | subset Hangul: 봄 여름 가을 겨울 웜 쿨 톤 |

Lisensi: **SIL Open Font License 1.1** (semua berkas). Teks lisensi lengkap:
<https://openfontlicense.org>. Berkas ini bukan karya proyek ColorInsight; hanya
dipakai dan sebagian di-instance/subset sesuai izin OFL.

Catatan subset: `NotoSansKR-Season.ttf` **hanya** memuat suku kata yang dipakai
nama musim Korea. Kalau nanti ada teks Hangul lain di PDF, subset harus dibuat
ulang (`fonttools subset NotoSansKR.ttf --text='…'`), kalau tidak glyph-nya
hilang — bukan kotak, tapi spasi kosong.
