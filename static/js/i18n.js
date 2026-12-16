/**
 * ColorInsight — i18n
 *
 * Dua bahasa untuk antarmuka: Indonesia (default) dan Inggris. Yang diterjemahkan
 * hanya teks milik aplikasi. Isi dari server — deskripsi musim, saran model,
 * pesan galat — tetap Bahasa Indonesia, dan tombol bahasanya menyatakan itu.
 * Menerjemahkan keluaran model berarti mengklaim sesuatu yang tidak kita kendalikan.
 *
 * Pemakaian: <span data-i18n="nav.home">Beranda</span>
 *            <input data-i18n="chat.placeholder" data-i18n-attr="placeholder">
 * Teks dinamis dari JS: CI.t("status.analyzing")
 */
(function (global) {
  "use strict";

  const DICT = {
    id: {
      "nav.home": "Beranda",
      "nav.analysis": "Analisis",
      "nav.result": "Hasil",
      "nav.menu": "Menu",
      "nav.pages": "Halaman",
      "brand.sub": "ruang cuci",
      "ai.ready": "AI siap",
      "ai.off": "AI nonaktif",
      "ai.ready.title": "Penyedia AI aktif",
      "ai.off.title": "Penyedia AI belum dikonfigurasi",
      "lang.toggle": "Ganti bahasa",
      "lang.note": "Isi musim dan saran model tetap Bahasa Indonesia.",

      "landing.headline": "Satu foto masuk. Angkanya keluar. <em>Musimnya tercetak.</em>",
      "landing.lede":
        "Kamera mengambil satu bingkai. Server Python menandai wajah dengan OpenCV, menghitung " +
        "H, S, dan L dari piksel kulit, lalu memilih satu dari empat musim. Tidak ada angka " +
        "yang dikarang model bahasa — model baru menulis saran setelah angkanya jadi.",
      "landing.start": "Mulai cetak",
      "landing.or": "atau pilih berkas foto",
      "landing.formats": "JPG, PNG, atau WEBP sampai {mb} MB. Ukurannya diperiksa di browser, jadi foto kebesaran sudah ditolak sebelum diunggah.",
      "landing.demo": "Cetakan uji — empat musim, satu wajah",
      "landing.demo.note": "Angka di atas keluar dari satu foto uji di mesin ini. Angka Anda akan berbeda.",
      "landing.credit": "Terinspirasi PSY222/Colorinsight",
      "landing.privacy": "Foto diproses di server dan tidak disimpan setelah lembar dicetak.",

      "pipeline.title": "Alur satu foto, ujung ke ujung",
      "pipeline.1.title": "Kamera browser",
      "pipeline.1.body": "Bingkai diambil di klien, diperkecil ke {px} px, lalu dikirim ke /api/analyze.",
      "pipeline.2.title": "OpenCV · Haar Cascade",
      "pipeline.2.body": "Wajah dilacak di server, kotaknya digambar ke foto, area kulit di dalamnya dipotong.",
      "pipeline.3.title": "NumPy · rata-rata piksel",
      "pipeline.3.body": "Piksel kulit dirata-ratakan dalam BGR lalu dikonversi ke HSL — bukan tebakan warna dominan.",
      "pipeline.4.title": "Aturan ambang",
      "pipeline.4.body": "H 10–45° menentukan hangat, L 58% menentukan terang, sisanya jadi skor empat musim.",
      "pipeline.5.title": "Model bahasa",
      "pipeline.5.body": "Baru setelah angka jadi: saran gaya, dandanan, dan selebriti dengan tipe yang sama.",

      "analysis.crumb": "Lembar 02 · Analisis",
      "analysis.camera": "Kamera",
      "analysis.upload": "Unggah berkas",
      "camera.off.title": "Kamera belum menyala",
      "camera.off.body": "Izinkan akses kamera, letakkan wajah di elips, dan pegang kertas putih di kotak samping wajah.",
      "camera.guide.face": "Wajah",
      "camera.guide.paper": "Kertas putih",
      "camera.start": "Nyalakan kamera",
      "camera.live": "LANGSUNG",
      "camera.idle": "Kamera belum aktif",
      "camera.flip": "Ganti kamera depan/belakang",
      "camera.realtime": "langsung",
      "camera.release": "Matikan kamera dan lepaskan perangkat",
      "camera.capture": "Ambil foto",
      "camera.captured": "Bingkai diambil — kamera dilepas supaya tidak menyala terus",
      "upload.pick": "Pilih atau jatuhkan foto",
      "upload.hint": "atau klik untuk memilih · JPG, PNG, WEBP · pegang kertas putih di samping wajah",
      "analyze.btn": "Cetak hasil",
      "analyze.note": "Ambil atau pilih foto dengan kertas putih di samping wajah.",
      "progress.title": "Proses",
      "stage.send": "Bingkai dikirim ke Flask",
      "stage.decode": "Pillow membaca gambar",
      "stage.face": "OpenCV melacak wajah",
      "stage.skin": "NumPy menghitung HSL",
      "stage.rule": "Aturan memilih musim",
      "tips.title": "Supaya angkanya benar",
      "tips.1": "Cahaya siang dari depan, bukan lampu kuning dari atas.",
      "tips.2": "Wajah menghadap kamera, tidak menunduk.",
      "tips.3": "Tanpa filter dan tanpa makeup tebal.",
      "tips.4": "Lepas kacamata yang memantulkan cahaya.",
      "light.title": "Kalibrasi cahaya · Wajib",
      "light.note": "Pegang selembar kertas putih di samping wajah dalam foto yang sama. Kamera memotret wajah dan kertas dengan keseimbangan warna yang identik sehingga server bisa mengoreksi bias lampu secara konsisten.",
      "light.btn": "Foto kertas putih",
      "light.reset": "Hapus kalibrasi",
      "size.title": "Batas ukuran",
      "size.note": "Foto di atas {mb} MB langsung ditolak browser, jadi tidak ada unggahan yang sia-sia. Foto besar dikecilkan ke {px} px dulu supaya cepat.",

      "result.back": "Analisis ulang",
      "result.crumb": "Lembar 03 · Hasil",
      "result.loading": "Mencetak lembar…",
      "result.loading.note": "Server menghitung warna kulit, lalu memutuskan musimnya. Biasanya di bawah satu detik.",
      "result.empty": "Belum ada foto yang dicetak.",
      "result.face": "Wajah terdeteksi OpenCV",
      "metric.pixels": "piksel contoh",
      "metric.face": "bidang wajah",
      "metric.light": "cahaya",
      "metric.warm": "aturan undertone",
      "metric.depth": "aturan kedalaman",
      "result.pdf": "Unduh lembar PDF",
      "score.title": "Sebaran empat musim",
      "score.note": "Setiap tanda mewakili 3,1%. Musim dengan tanda terbanyak menang lewat aturan ambang, bukan tebakan model.",
      "tabs.palette": "Palet",
      "tabs.makeup": "Dandanan",
      "tabs.fashion": "Busana",
      "tabs.celebrity": "Selebriti",
      "tabs.advisor": "Penasihat",
      "palette.best": "Warna yang bekerja untukmu",
      "palette.copy": "klik untuk menyalin kode",
      "palette.avoid": "Warna yang mencuri perhatian dari wajahmu",
      "ai.disabled": "Fitur AI nonaktif. Isi kredensial di .env (lihat .env.example).",
      "celeb.title": "Selebriti dengan tipe warna yang sama",
      "celeb.note": "Foto diambil dari Wikipedia/Wikimedia saat diminta, lalu disimpan di cache server.",
      "advisor.title": "Bacaan gaya dari fotomu",
      "advisor.note": "Dijalankan otomatis setelah analisis selesai — hasilnya sudah siap saat lembar ini dibuka.",
      "advisor.rerun": "Jalankan ulang bacaan gaya",
      "makeup.ask": "Minta saran dandanan dari {provider}",
      "outfit.title": "Nilai outfit",
      "outfit.pick": "Pilih foto outfit",
      "outfit.hint": "dinilai terhadap palet musimmu",
      "outfit.run": "Nilai outfit",
      "chat.sub": "asisten · {provider}",
      "chat.sub.off": "asisten nonaktif",
      "chat.greet": "Halo. Saya ColorAI — saya membaca musim warnamu setelah analisis, lalu menjawab pertanyaan soal palet, dandanan, atau busana. Angka kulit tetap datang dari OpenCV, bukan dari saya.",
      "chat.off": "Penyedia AI belum dikonfigurasi di server, jadi saya belum bisa menjawab.",
      "chat.placeholder": "Tanya soal warna, dandanan, busana…",
      "chat.send": "Kirim",

      "cam.noapi": "Browser ini tidak memberi akses kamera. Pakai tab Unggah berkas.",
      "cam.asking": "Meminta izin kamera…",
      "cam.on": "Kamera aktif — wajah di elips, kertas putih di kotak samping",
      "cam.denied": "Izin kamera ditolak. Izinkan di pengaturan situs, atau unggah berkas.",
      "cam.notfound": "Kamera tidak ditemukan di perangkat ini. Pakai tab Unggah berkas.",
      "cam.fail": "Kamera gagal dinyalakan: {msg}",
      "cam.released": "Kamera dilepas",
      "cam.notready": "Kamera belum siap. Tunggu sebentar lalu coba lagi.",
      "cam.live.on": "Mode langsung: mengirim bingkai tiap {sec} detik",
      "cam.live.result": "Mode langsung: {name}",
      "cam.live.nopaper": "Mode langsung: pegang kertas putih di kotak acuan…",
      "cam.live.stop": "Mode langsung berhenti: {msg}",
      "cam.realtime.on": "langsung aktif",
      "note.processing": "Memproses di server…",
      "note.done": "Selesai. Lembar hasil sudah tercetak.",
      "note.released": "Kamera dilepas. Nyalakan lagi atau unggah berkas.",
      "note.ready": "Foto siap dicetak. Pastikan wajah dan kertas putih terlihat jelas.",
      "upload.meta": "Berkas {size} → {w}×{h} px",
      "upload.shrunk": " (dikecilkan di browser)",
      "result.box": "kotak {w}×{h} px",
      "result.pixelsAll": "seluruh area",
      "status.analyzing": "Menganalisis…",
      "status.done": "Selesai.",
      "status.light.measuring": "Mengukur kertas putih…",
      "status.light.ok": "Cahaya dikalibrasi dari kertas putih.",
      "status.light.cleared": "Kalibrasi dihapus.",
      "status.light.failed": "Kalibrasi gagal.",
      "status.light.on": "Terkalibrasi dari kertas di frame: cahaya {cct} K · Gain {gains}.",
      "status.light.off": "Belum dikalibrasi. Lampu ruangan masih ikut menentukan warna kulit.",
      "status.pdf.working": "Menyiapkan PDF…",
      "status.pdf.done": "PDF terunduh.",
      "status.ai.auto": "Dijalankan otomatis setelah analisis ({model}).",
      "status.celeb.empty": "Penyedia AI belum dikonfigurasi, jadi daftar selebriti tidak bisa dibuat.",
      "status.celeb.loading": "Menyusun daftar selebriti dengan tipe warna yang sama…",
      "status.celeb.invalid": "Model tidak mengembalikan daftar yang valid. Jalankan analisis ulang untuk mencoba lagi.",
      "status.celeb.done": "Foto: Wikipedia/Wikimedia (lisensi bebas), disimpan di cache server.",
      "status.celeb.cached": "Foto dimuat dari Wikipedia/Wikimedia saat kartu terlihat.",
      "status.copy": "{name} disalin ({hex})",
      "light.calibrated": "terkalibrasi",
      "light.none": "tanpa kalibrasi",
      "light.dark": "gelap, foto ulang",
      "light.bright": "terlalu terang"
    },

    en: {
      "nav.home": "Home",
      "nav.analysis": "Analysis",
      "nav.result": "Result",
      "nav.menu": "Menu",
      "nav.pages": "Pages",
      "brand.sub": "darkroom",
      "ai.ready": "AI ready",
      "ai.off": "AI offline",
      "ai.ready.title": "AI provider is live",
      "ai.off.title": "AI provider is not configured",
      "lang.toggle": "Switch language",
      "lang.note": "Season copy and model answers stay in Indonesian.",

      "landing.headline": "One photo in. Numbers out. <em>The season, printed.</em>",
      "landing.lede":
        "The camera takes one frame. A Python server marks the face with OpenCV, computes H, S " +
        "and L from the skin pixels, then picks one of four seasons. No number is written by a " +
        "language model — the model only adds advice once the numbers exist.",
      "landing.start": "Start the print",
      "landing.or": "or choose a photo file",
      "landing.formats": "JPG, PNG or WEBP up to {mb} MB. Size is checked in the browser, so an oversized photo never gets uploaded.",
      "landing.demo": "Test print — four seasons, one face",
      "landing.demo.note": "Those numbers come from one test photo on this machine. Yours will differ.",
      "landing.credit": "Inspired by PSY222/Colorinsight",
      "landing.privacy": "Photos are processed on the server and not kept after the sheet is printed.",

      "pipeline.title": "One photo, end to end",
      "pipeline.1.title": "Browser camera",
      "pipeline.1.body": "The frame is taken client-side, shrunk to {px} px, then posted to /api/analyze.",
      "pipeline.2.title": "OpenCV · Haar Cascade",
      "pipeline.2.body": "The face is tracked on the server, its box drawn onto the photo, and the skin area inside it cut out.",
      "pipeline.3.title": "NumPy · pixel average",
      "pipeline.3.body": "Skin pixels are averaged in BGR and converted to HSL — not a guess at the dominant colour.",
      "pipeline.4.title": "Threshold rules",
      "pipeline.4.body": "H 10–45° decides warm, L 58% decides light; the rest becomes the four-season score.",
      "pipeline.5.title": "Language model",
      "pipeline.5.body": "Only after the numbers exist: style, makeup and same-season celebrity suggestions.",

      "analysis.crumb": "Sheet 02 · Analysis",
      "analysis.camera": "Camera",
      "analysis.upload": "Upload a file",
      "camera.off.title": "Camera is off",
      "camera.off.body": "Allow camera access, place your face inside the ellipse, and hold white paper in the guide box beside it.",
      "camera.guide.face": "Face",
      "camera.guide.paper": "White paper",
      "camera.start": "Turn the camera on",
      "camera.live": "LIVE",
      "camera.idle": "Camera is not active",
      "camera.flip": "Switch front/back camera",
      "camera.realtime": "live",
      "camera.release": "Turn the camera off and release the device",
      "camera.capture": "Take the photo",
      "camera.captured": "Frame captured — camera released so it does not keep running",
      "upload.pick": "Choose or drop a photo",
      "upload.hint": "or click to choose · JPG, PNG, WEBP · hold white paper beside your face",
      "analyze.btn": "Print the result",
      "analyze.note": "Take or choose a photo with white paper beside your face.",
      "progress.title": "Process",
      "stage.send": "Frame sent to Flask",
      "stage.decode": "Pillow reads the image",
      "stage.face": "OpenCV tracks the face",
      "stage.skin": "NumPy computes HSL",
      "stage.rule": "Rules pick the season",
      "tips.title": "So the numbers are right",
      "tips.1": "Daylight from the front, not a yellow lamp from above.",
      "tips.2": "Face the camera, don't look down.",
      "tips.3": "No filters, no heavy makeup.",
      "tips.4": "Take off glasses that catch the light.",
      "light.title": "Light calibration · Required",
      "light.note": "Hold a sheet of white paper beside your face in the same photo. The camera captures face and paper under identical white balance so the server corrects room light consistently.",
      "light.btn": "Photograph white paper",
      "light.reset": "Remove calibration",
      "size.title": "Size limit",
      "size.note": "Photos over {mb} MB are rejected by the browser, so nothing is uploaded for nothing. Large photos are shrunk to {px} px first.",

      "result.back": "Analyse again",
      "result.crumb": "Sheet 03 · Result",
      "result.loading": "Printing the sheet…",
      "result.loading.note": "The server measures skin colour, then decides the season. Usually under a second.",
      "result.empty": "No photo printed yet.",
      "result.face": "Face detected by OpenCV",
      "metric.pixels": "sample pixels",
      "metric.face": "face box",
      "metric.light": "light",
      "metric.warm": "undertone rule",
      "metric.depth": "depth rule",
      "result.pdf": "Download the PDF sheet",
      "score.title": "Season spread",
      "score.note": "Each mark is 3.1%. The season with the most marks wins by threshold rule, not by a model guess.",
      "tabs.palette": "Palette",
      "tabs.makeup": "Makeup",
      "tabs.fashion": "Fashion",
      "tabs.celebrity": "Celebrities",
      "tabs.advisor": "Advisor",
      "palette.best": "Colours that work for you",
      "palette.copy": "click to copy the code",
      "palette.avoid": "Colours that steal attention from your face",
      "ai.disabled": "AI features are off. Add credentials in .env (see .env.example).",
      "celeb.title": "Celebrities with the same colour type",
      "celeb.note": "Photos are fetched from Wikipedia/Wikimedia on request, then cached on the server.",
      "advisor.title": "Style reading from your photo",
      "advisor.note": "Runs automatically once analysis finishes — the reading is ready when you open this sheet.",
      "advisor.rerun": "Run the style reading again",
      "makeup.ask": "Ask {provider} for makeup advice",
      "outfit.title": "Score an outfit",
      "outfit.pick": "Choose an outfit photo",
      "outfit.hint": "scored against your season palette",
      "outfit.run": "Score the outfit",
      "chat.sub": "assistant · {provider}",
      "chat.sub.off": "assistant offline",
      "chat.greet": "Hello. I am ColorAI — I read your colour season after the analysis, then answer questions about palettes, makeup or fashion. The skin numbers still come from OpenCV, not from me.",
      "chat.off": "The AI provider is not configured on the server, so I cannot answer yet.",
      "chat.placeholder": "Ask about colour, makeup, fashion…",
      "chat.send": "Send",

      "cam.noapi": "This browser gives no camera access. Use the Upload tab.",
      "cam.asking": "Asking for camera permission…",
      "cam.on": "Camera live — face in ellipse, white paper in the side box",
      "cam.denied": "Camera permission denied. Allow it in site settings, or upload a file.",
      "cam.notfound": "No camera on this device. Use the Upload tab.",
      "cam.fail": "The camera failed to start: {msg}",
      "cam.released": "Camera released",
      "cam.notready": "Camera is not ready. Wait a moment and try again.",
      "cam.live.on": "Live mode: sending a frame every {sec} seconds",
      "cam.live.result": "Live mode: {name}",
      "cam.live.nopaper": "Live mode: hold white paper inside the guide box…",
      "cam.live.stop": "Live mode stopped: {msg}",
      "cam.realtime.on": "live on",
      "note.processing": "Processing on the server…",
      "note.done": "Done. The result sheet is printed.",
      "note.released": "Camera released. Turn it on again or upload a file.",
      "note.ready": "Photo ready to print. Make sure both face and white paper are visible.",
      "upload.meta": "File {size} → {w}×{h} px",
      "upload.shrunk": " (shrunk in the browser)",
      "result.box": "box {w}×{h} px",
      "result.pixelsAll": "whole area",
      "status.analyzing": "Analysing…",
      "status.done": "Done.",
      "status.light.measuring": "Measuring the white paper…",
      "status.light.ok": "Light calibrated from white paper.",
      "status.light.cleared": "Calibration removed.",
      "status.light.failed": "Calibration failed.",
      "status.light.on": "Calibrated from in-frame paper: {cct} K · Gain {gains}.",
      "status.light.off": "Not calibrated. Room light still has a say in your skin colour.",
      "status.pdf.working": "Preparing the PDF…",
      "status.pdf.done": "PDF downloaded.",
      "status.ai.auto": "Runs automatically after analysis ({model}).",
      "status.celeb.empty": "The AI provider is not configured, so the celebrity list cannot be built.",
      "status.celeb.loading": "Building the list of same-season celebrities…",
      "status.celeb.invalid": "The model did not return a usable list. Run the analysis again to retry.",
      "status.celeb.done": "Photos: Wikipedia/Wikimedia (free licences), cached on the server.",
      "status.celeb.cached": "Photos load from Wikipedia/Wikimedia when a card becomes visible.",
      "status.copy": "{name} copied ({hex})",
      "light.calibrated": "calibrated",
      "light.none": "no calibration",
      "light.dark": "dark, retake",
      "light.bright": "too bright"
    }
  };

  const STORAGE_KEY = "ci-lang";
  let lang = "id";

  function storage() {
    try {
      return global.localStorage;
    } catch (e) {
      return null;
    }
  }

  /** Teks untuk sebuah kunci, dengan nilai {placeholder} diisi dari vars. */
  function t(key, vars) {
    const table = DICT[lang] || DICT.id;
    let text = table[key] != null ? table[key] : (DICT.id[key] != null ? DICT.id[key] : key);
    if (vars) {
      Object.keys(vars).forEach(function (name) {
        text = text.replace(new RegExp("\\{" + name + "\\}", "g"), vars[name]);
      });
    }
    return text;
  }

  function apply(root) {
    const scope = root || document;
    scope.querySelectorAll("[data-i18n]").forEach(function (el) {
      const key = el.getAttribute("data-i18n");
      const rawVars = el.getAttribute("data-i18n-vars");
      const vars = {};
      if (rawVars) {
        rawVars.split("|").forEach(function (pair) {
          const cut = pair.indexOf("=");
          if (cut > 0) vars[pair.slice(0, cut).trim()] = pair.slice(cut + 1).trim();
        });
      }
      const value = t(key, vars);
      const attr = el.getAttribute("data-i18n-attr");
      if (attr) el.setAttribute(attr, value);
      // Nilai data-i18n-html hanya berasal dari DICT statis di file ini (teks
      // landing dengan <em>), bukan masukan pengguna — aman untuk innerHTML.
      // Nilai data-i18n-html hanya berasal dari DICT statis di file ini (teks
      // landing dengan <em>), bukan masukan pengguna — aman untuk innerHTML.
      else if (el.getAttribute("data-i18n-html") != null) el.innerHTML = value;
      else el.textContent = value;
    });
    document.documentElement.lang = lang;
    // Bilah bahasa menyatakan batasnya sendiri: isi dari server tidak ikut berganti.
    const note = document.getElementById("lang-note");
    if (note) note.textContent = t("lang.note");
  }

  function setLang(next) {
    lang = next === "en" ? "en" : "id";
    const store = storage();
    if (store) store.setItem(STORAGE_KEY, lang);
    markButtons();
    apply();
    if (global.App && global.App.onLangChange) global.App.onLangChange(lang);
  }

  function current() {
    return lang;
  }

  function init() {
    const store = storage();
    const saved = store && store.getItem(STORAGE_KEY);
    lang = saved === "en" ? "en" : "id";
    apply();

    const group = document.getElementById("lang-toggle");
    if (group) {
      group.setAttribute("aria-label", t("lang.toggle"));
      group.setAttribute("title", t("lang.note"));
      group.querySelectorAll("button[data-lang]").forEach(function (button) {
        button.addEventListener("click", function () {
          setLang(button.getAttribute("data-lang"));
        });
      });
      markButtons();
    }
  }

  /** Tandai bahasa yang aktif di grup tombol ID/EN. */
  function markButtons() {
    const group = document.getElementById("lang-toggle");
    if (!group) return;
    group.querySelectorAll("button[data-lang]").forEach(function (button) {
      button.setAttribute("aria-pressed", button.getAttribute("data-lang") === lang ? "true" : "false");
    });
  }

  global.CI = global.CI || {};
  global.CI.t = t;
  global.CI.i18n = { init: init, apply: apply, setLang: setLang, current: current, dict: DICT };
})(window);
