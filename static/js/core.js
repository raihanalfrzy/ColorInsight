/**
 * ColorInsight — core.js
 *
 * Logika yang tidak menyentuh DOM sama sekali: validasi berkas, pengecilan
 * gambar di browser, dan panggilan ke API. Dipisah dari camera.js/ui.js supaya
 * aturan (mis. batas ukuran) hanya hidup di satu tempat dan bisa diuji tanpa
 * merender halaman.
 *
 * Dimuat sebagai skrip klasik (bukan modul) agar tetap jalan tanpa build step;
 * semuanya diekspos di window.CI.
 */
(function (global) {
  "use strict";

  const MAX_UPLOAD_MB = Number(global.MAX_UPLOAD_MB) || 5;
  const MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024;
  const MAX_SIDE = Number(global.MAX_IMAGE_SIZE) || 1024;
  const JPEG_QUALITY = 0.9;

  const ACCEPTED = ["image/jpeg", "image/png", "image/webp", "image/heic", "image/heif"];

  // ── Utilitas kecil ───────────────────────────────────────────────────────
  function formatBytes(bytes) {
    if (!bytes && bytes !== 0) return "-";
    if (bytes < 1024) return bytes + " B";
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(0) + " KB";
    return (bytes / (1024 * 1024)).toFixed(1) + " MB";
  }

  function escapeHtml(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  /** Teks dari model: escape dulu, baru izinkan **tebal** dan baris baru. */
  function formatAiText(text) {
    return escapeHtml(text)
      .replace(/\*\*(.+?)\*\*/gs, "<strong>$1</strong>")
      .replace(/\n{2,}/g, "<br><br>")
      .replace(/\n/g, "<br>");
  }

  // ── Validasi berkas: SEBELUM diunggah, bukan di server ───────────────────
  /**
   * Tolak berkas yang pasti gagal di server, sebelum satu byte pun dikirim.
   *
   * Kenapa penting: server membatasi body request 8 MB, sementara base64
   * membengkak ~33%. Berkas 8 MB menjadi ~11 MB dan ditolak setelah pengguna
   * menunggu unggahan penuh — di depan panel itu terlihat seperti aplikasi
   * rusak. Di sini berkas ditolak dalam milidetik, dengan alasan yang jelas.
   */
  function validateFile(file) {
    if (!file) return { ok: false, reason: "Tidak ada berkas yang dipilih." };

    const type = (file.type || "").toLowerCase();
    const name = (file.name || "").toLowerCase();
    const extOk = /\.(jpe?g|png|webp|heic|heif)$/.test(name);
    if (type && !ACCEPTED.includes(type) && !extOk) {
      return { ok: false, reason: "Format tidak didukung. Pakai JPG, PNG, atau WEBP." };
    }

    if (file.size > MAX_UPLOAD_BYTES) {
      return {
        ok: false,
        reason:
          "Foto " + formatBytes(file.size) + " terlalu besar (maks " + MAX_UPLOAD_MB + " MB). " +
          "Kecilkan dulu, atau ambil foto baru lewat kamera.",
        tooLarge: true,
        size: file.size,
        limit: MAX_UPLOAD_BYTES,
      };
    }
    if (file.size < 1024) {
      return { ok: false, reason: "Berkas terlalu kecil — sepertinya bukan foto." };
    }
    return { ok: true, size: file.size, limit: MAX_UPLOAD_BYTES };
  }

  /**
   * Jenis gambar dari ISI berkas, bukan dari nama atau file.type.
   *
   * Keduanya datang dari klien: berkas apa pun yang diganti namanya jadi .jpg
   * tetap lolos validasi, lalu ditolak server setelah unggahan penuh. Enam
   * belas byte pertama sudah cukup untuk memastikan ini benar-benar gambar.
   */
  async function sniffImage(file) {
    const head = new Uint8Array(await file.slice(0, 16).arrayBuffer());
    const tag = function (from, to) {
      return String.fromCharCode.apply(null, Array.prototype.slice.call(head, from, to));
    };
    if (head[0] === 0xff && head[1] === 0xd8 && head[2] === 0xff) return "image/jpeg";
    if (head[0] === 0x89 && tag(1, 4) === "PNG") return "image/png";
    if (tag(0, 4) === "RIFF" && tag(8, 12) === "WEBP") return "image/webp";
    // HEIC/HEIF: kotak 'ftyp' di byte 4, mereknya di byte 8.
    if (tag(4, 8) === "ftyp" && /^(heic|heix|hevc|hevx|mif1|msf1)$/.test(tag(8, 12))) return "image/heic";
    return "";
  }

  // ── Berkas → base64 (dikecilkan di browser) ──────────────────────────────
  function readAsDataUrl(file) {
    return new Promise(function (resolve, reject) {
      const reader = new FileReader();
      reader.onload = function () { resolve(String(reader.result || "")); };
      reader.onerror = function () { reject(new Error("Berkas tidak bisa dibaca.")); };
      reader.readAsDataURL(file);
    });
  }

  function loadImage(dataUrl) {
    return new Promise(function (resolve, reject) {
      const img = new Image();
      img.onload = function () { resolve(img); };
      img.onerror = function () {
        // HEIC/HEIF tidak bisa didekode sebagian browser: kirim apa adanya,
        // server (Pillow) yang menangani. Jangan gagal di sini.
        resolve(null);
      };
      img.src = dataUrl;
    });
  }

  /**
   * Berkas → base64 JPEG yang sudah dikecilkan (sisi terpanjang <= 1024 px).
   *
   * Pengecilan di browser memotong payload 5–10x untuk foto ponsel, sehingga
   * unggahan cepat dan server tidak perlu men-decode gambar 12 MP.
   */
  async function fileToBase64(file) {
    const verdict = validateFile(file);
    if (!verdict.ok) throw new Error(verdict.reason);

    const kind = await sniffImage(file);
    if (!kind) {
      throw new Error("Isi berkas bukan foto JPG/PNG/WEBP — mengganti nama berkas tidak cukup.");
    }

    const dataUrl = await readAsDataUrl(file);
    const img = await loadImage(dataUrl);
    if (!img) {
      // Safari bisa men-dekode HEIC, Chrome tidak. Kalau browser di sini tidak,
      // jangan kirim byte HEIC apa adanya: Pillow di server tidak punya HEIF,
      // jadi unggahan penuh pasti berakhir dengan "format tidak dikenali".
      if (kind === "image/heic") {
        throw new Error(
          "Foto HEIC/HEIF tidak bisa dibaca browser ini. Di iPhone: Pengaturan → Kamera → Format → Paling Kompatibel, atau kirim ulang sebagai JPG."
        );
      }
      throw new Error("Berkas rusak atau tidak bisa dibaca. Coba foto lain.");
    }

    const scale = Math.min(1, MAX_SIDE / Math.max(img.width, img.height));
    const width = Math.max(1, Math.round(img.width * scale));
    const height = Math.max(1, Math.round(img.height * scale));

    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext("2d");
    ctx.drawImage(img, 0, 0, width, height);

    const out = canvas.toDataURL("image/jpeg", JPEG_QUALITY);
    return {
      base64: out.split(",")[1],
      preview: out,
      width: width,
      height: height,
      shrunk: scale < 1,
      bytes: Math.round((out.length - "data:image/jpeg;base64,".length) * 0.75),
    };
  }

  // ── Panggilan API ────────────────────────────────────────────────────────
  function errorFromResponse(res, data) {
    if (res.status === 429) {
      const wait = (data && data.retry_after) || res.headers.get("Retry-After") || 60;
      return "Terlalu banyak permintaan. Coba lagi dalam " + wait + " detik.";
    }
    if (data && typeof data.error === "string" && data.error.trim()) return data.error;
    return "Permintaan gagal (HTTP " + res.status + ").";
  }

  async function postJson(path, body) {
    const res = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
    });
    const data = await res.json().catch(function () { return {}; });
    if (!res.ok || data.success === false) {
      const err = new Error(errorFromResponse(res, data));
      if (data && data.code) err.code = data.code;
      throw err;
    }
    return data;
  }

  /** Analisis wajah + warna dengan kalibrasi kertas putih dalam satu frame. */
  async function analyze(base64, options) {
    const payload = {
      image: "data:image/jpeg;base64," + base64,
      in_frame: true,
    };
    if (options && options.paperBox) payload.paper_box = options.paperBox;
    const data = await postJson("/api/analyze", payload);
    if (!data.success) throw new Error(data.error || "Analisis gagal.");
    return data;
  }

  /**
   * Analisis gaya AI untuk hasil yang sudah ada di server.
   *
   * Tanpa body gambar: server memakai foto yang disimpan saat /api/analyze,
   * jadi tidak ada unggahan ulang ~1 MB setiap kali AI dijalankan.
   */
  function aiStyle() {
    return postJson("/api/ai/style", {});
  }

  function aiOutfit(base64) {
    return postJson("/api/ai/outfit", { image: "data:image/jpeg;base64," + base64 });
  }

  function aiMakeup() {
    return postJson("/api/ai/makeup", {});
  }

  function aiCelebrities() {
    return postJson("/api/ai/celebrities", {});
  }

  // ── Kalibrasi cahaya (foto kertas putih) ────────────────────────────────
  /**
   * Kirim satu foto kertas putih; server menghitung gain per kanal dari kertas
   * itu. Koreksi ini yang membuat hue kulit tidak bergeser karena lampu ruangan.
   */
  async function calibrateLight(file) {
    const shot = await fileToBase64(file);
    return postJson("/api/light", { image: "data:image/jpeg;base64," + shot.base64 });
  }

  async function lightState() {
    const res = await fetch("/api/light");
    return res.json().catch(function () { return { calibrated: false }; });
  }

  async function clearLight() {
    const res = await fetch("/api/light", { method: "DELETE" });
    return res.json().catch(function () { return { calibrated: false }; });
  }

  async function aiChat(message, history) {
    const res = await fetch("/api/ai/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: message, history: history || [] }),
    });
    const data = await res.json().catch(function () { return {}; });
    // Guard rail menolak dengan 400 + alasan; itu jawaban yang harus dibaca
    // pengguna, bukan lemparan error.
    if (!res.ok) {
      const reason = (data && typeof data.error === "string" && data.error.trim())
        ? data.error
        : errorFromResponse(res, data);
      return { reply: reason, rejected: res.status === 400, rateLimited: res.status === 429 };
    }
    return { reply: data.reply || "Maaf, saya belum bisa menjawab sekarang." };
  }

  // Gabung, bukan ganti: i18n.js memasang CI.t dan CI.i18n lebih dulu,
  // dan modul lain memanggilnya. Assignment biasa akan menghapus keduanya.
  global.CI = Object.assign(global.CI || {}, {
    MAX_UPLOAD_MB: MAX_UPLOAD_MB,
    MAX_UPLOAD_BYTES: MAX_UPLOAD_BYTES,
    MAX_SIDE: MAX_SIDE,
    validateFile: validateFile,
    fileToBase64: fileToBase64,
    analyze: analyze,
    aiStyle: aiStyle,
    aiOutfit: aiOutfit,
    aiMakeup: aiMakeup,
    aiCelebrities: aiCelebrities,
    aiChat: aiChat,
    calibrateLight: calibrateLight,
    lightState: lightState,
    clearLight: clearLight,
    formatBytes: formatBytes,
    escapeHtml: escapeHtml,
    formatAiText: formatAiText,
  });
})(window);
