/**
 * ColorInsight — camera.js
 *
 * Kamera, berkas, dan alur analisis. Satu aturan penting yang dijaga di sini:
 * kamera adalah perangkat keras bersama. Begitu frame diambil, atau pengguna
 * pindah lembar, atau tab di latar belakang, track-nya dilepas — bukan
 * dibiarkan menyala (lampu kamera tetap hidup adalah bug yang terlihat).
 */
(function () {
  "use strict";

  const REALTIME_MS = Number(window.REALTIME_INTERVAL_MS) || 3000;
  const MAX_SIDE = Number(window.MAX_IMAGE_SIZE) || 1024;

  const cam = {
    stream: null,
    active: false,
    facing: "user",
    realtime: false,
    realtimeTimer: null,
    busy: false,
    raf: null,
    captured: null,
    paperBox: null,
    analyzing: false,
  };

  // Tata letak panduan viewfinder (koordinat ternormalisasi 0–1):
  // Wajah di elips kiri-tengah, kertas putih di kotak sisi kanan.
  const FACE_GUIDE = { cx: 0.37, cy: 0.50, rx: 0.19, ry: 0.35 };
  const PAPER_GUIDE = { x: 0.64, y: 0.18, w: 0.28, h: 0.64 };

  const el = {};
  function refs() {
    el.video = document.getElementById("camera-video");
    el.overlay = document.getElementById("camera-overlay");
    el.placeholder = document.getElementById("camera-placeholder");
    el.status = document.getElementById("camera-status");
    el.start = document.getElementById("btn-start");
    el.shutter = document.getElementById("btn-shutter");
    el.flip = document.getElementById("btn-flip");
    el.release = document.getElementById("btn-release");
    el.realtime = document.getElementById("btn-realtime");
    el.live = document.getElementById("vf-live");
    el.captureWrap = document.getElementById("capture-wrap");
    el.captureImg = document.getElementById("capture-preview");
    el.analyze = document.getElementById("btn-analyze");
    el.note = document.getElementById("analyze-note");
    el.progress = document.getElementById("progress-block");
    el.panelCamera = document.getElementById("panel-camera");
    el.panelUpload = document.getElementById("panel-upload");
    el.uploadError = document.getElementById("upload-error");
    el.uploadWrap = document.getElementById("upload-preview-wrap");
    el.uploadImg = document.getElementById("upload-preview");
    el.uploadMeta = document.getElementById("upload-meta");
    el.outfitInput = document.getElementById("outfit-input");
    el.outfitWrap = document.getElementById("outfit-preview-wrap");
    el.outfitImg = document.getElementById("outfit-preview");
    el.outfitBtn = document.getElementById("btn-outfit");
  }

  function setStatus(text, kind) {
    if (!el.status) return;
    el.status.textContent = text;
    el.status.className = "vf-status" + (kind === "ok" ? " is-ok" : kind === "err" ? " is-err" : "");
  }

  function setNote(text, isError) {
    if (!el.note) return;
    el.note.textContent = text;
    el.note.classList.toggle("is-error", !!isError);
  }

  function setBusy(button, busy, label) {
    if (!button) return;
    button.disabled = busy;
    const span = button.querySelector("span");
    if (span && label) span.textContent = label;
  }

  // ── Kamera ───────────────────────────────────────────────────────────────
  async function start() {
    if (cam.active) return;
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setStatus(CI.t("cam.noapi"), "err");
      switchPanel("upload");
      return;
    }
    setStatus(CI.t("cam.asking"));
    try {
      cam.stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: cam.facing, width: { ideal: 1280 }, height: { ideal: 720 } },
        audio: false,
      });
      el.video.srcObject = cam.stream;
      el.video.hidden = false;
      await el.video.play();
      cam.active = true;

      if (el.placeholder) el.placeholder.hidden = true;
      if (el.start) el.start.hidden = true;
      [el.shutter, el.flip, el.release, el.realtime].forEach(function (node) {
        if (node) node.hidden = false;
      });

      setStatus(CI.t("cam.on"), "ok");
      drawGuide();
    } catch (error) {
      const message = error && error.name === "NotAllowedError"
        ? CI.t("cam.denied")
        : error && error.name === "NotFoundError"
          ? CI.t("cam.notfound")
          : CI.t("cam.fail", { msg: (error && error.message) || "-" });
      setStatus(message, "err");
      stop();
    }
  }

  /** Lepas perangkat. Ini satu-satunya jalan mematikan kamera. */
  function stop() {
    stopRealtime();
    if (cam.stream) {
      cam.stream.getTracks().forEach(function (track) { track.stop(); });
      cam.stream = null;
    }
    cam.active = false;
    if (cam.raf) {
      cancelAnimationFrame(cam.raf);
      cam.raf = null;
    }
    if (el.video) {
      el.video.pause();
      el.video.srcObject = null;
      el.video.hidden = true;
    }
    if (el.overlay) {
      const ctx = el.overlay.getContext("2d");
      if (ctx) ctx.clearRect(0, 0, el.overlay.width, el.overlay.height);
    }
    if (el.placeholder) el.placeholder.hidden = false;
    if (el.start) el.start.hidden = false;
    [el.shutter, el.flip, el.release, el.realtime].forEach(function (node) {
      if (node) node.hidden = true;
    });
    if (el.realtime) el.realtime.setAttribute("aria-pressed", "false");
    if (el.live) el.live.hidden = true;
    setStatus(CI.t("cam.released"));
  }

  async function flip() {
    cam.facing = cam.facing === "user" ? "environment" : "user";
    stop();
    await new Promise(function (resolve) { setTimeout(resolve, 180); });
    start();
  }

  /** Panduan elips wajah + kotak kertas putih di atas video; berhenti sendiri saat kamera mati. */
  function drawGuide() {
    if (!cam.active || !el.video || !el.overlay) return;
    const width = el.video.clientWidth || 640;
    const height = el.video.clientHeight || 480;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);

    if (el.overlay.width !== Math.round(width * dpr) || el.overlay.height !== Math.round(height * dpr)) {
      el.overlay.width = Math.round(width * dpr);
      el.overlay.height = Math.round(height * dpr);
    }
    const ctx = el.overlay.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, width, height);

    const cx = width * FACE_GUIDE.cx;
    const cy = height * FACE_GUIDE.cy;
    ctx.beginPath();
    ctx.ellipse(cx, cy, width * FACE_GUIDE.rx, height * FACE_GUIDE.ry, 0, 0, Math.PI * 2);
    ctx.strokeStyle = "rgba(233,230,223,.65)";
    ctx.lineWidth = 1.25;
    ctx.setLineDash([7, 6]);
    ctx.stroke();
    ctx.setLineDash([]);

    const px = width * PAPER_GUIDE.x;
    const py = height * PAPER_GUIDE.y;
    const pw = width * PAPER_GUIDE.w;
    const ph = height * PAPER_GUIDE.h;
    ctx.strokeStyle = "rgba(140,220,210,.88)";
    ctx.lineWidth = 1.5;
    ctx.setLineDash([6, 5]);
    ctx.strokeRect(px, py, pw, ph);
    ctx.setLineDash([]);

    ctx.font = "600 11px ui-monospace, SFMono-Regular, Menlo, monospace";
    ctx.textAlign = "center";
    ctx.fillStyle = "rgba(233,230,223,.85)";
    ctx.fillText(CI.t("camera.guide.face"), cx, Math.max(18, cy - height * FACE_GUIDE.ry - 8));
    ctx.fillStyle = "rgba(140,220,210,.95)";
    ctx.fillText(CI.t("camera.guide.paper"), px + pw / 2, py + 18);

    cam.raf = requestAnimationFrame(drawGuide);
  }

  /** Petakan kotak panduan viewfinder ke koordinat video asli (memperhitungkan object-fit: cover). */
  function mapOverlayRectToVideo(rect) {
    if (!el.video || !el.video.videoWidth || !el.video.videoHeight) return null;
    const boxW = el.video.clientWidth || 640;
    const boxH = el.video.clientHeight || 480;
    const boxAspect = boxW / boxH;
    const vidAspect = el.video.videoWidth / el.video.videoHeight;

    let visW = 1, visH = 1, offX = 0, offY = 0;
    if (vidAspect > boxAspect) {
      visW = boxAspect / vidAspect;
      offX = (1 - visW) / 2;
    } else if (vidAspect < boxAspect) {
      visH = vidAspect / boxAspect;
      offY = (1 - visH) / 2;
    }

    let nx = offX + rect.x * visW;
    const nw = rect.w * visW;
    const ny = offY + rect.y * visH;
    const nh = rect.h * visH;
    if (cam.facing !== "user") {
      nx = 1 - (nx + nw);
    }
    return {
      x: Math.max(0, Math.min(1, nx)),
      y: Math.max(0, Math.min(1, ny)),
      w: Math.max(0.05, Math.min(1, nw)),
      h: Math.max(0.05, Math.min(1, nh)),
    };
  }

  // ── Frame ────────────────────────────────────────────────────────────────
  function grabFrame() {
    if (!cam.active || !el.video || !el.video.videoWidth) return null;
    const video = el.video;
    const scale = Math.min(1, MAX_SIDE / Math.max(video.videoWidth, video.videoHeight));
    const width = Math.round(video.videoWidth * scale);
    const height = Math.round(video.videoHeight * scale);

    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext("2d");
    if (cam.facing === "user") {
      // Cermin hanya untuk kamera depan supaya sama dengan yang dilihat pengguna.
      ctx.translate(width, 0);
      ctx.scale(-1, 1);
    }
    ctx.drawImage(video, 0, 0, width, height);
    return canvas.toDataURL("image/jpeg", 0.9).split(",")[1];
  }

  function capture() {
    const paperBox = mapOverlayRectToVideo(PAPER_GUIDE);
    const base64 = grabFrame();
    if (!base64) {
      setStatus(CI.t("cam.notready"), "err");
      return;
    }
    cam.captured = base64;
    cam.paperBox = paperBox;
    if (el.captureImg) el.captureImg.src = "data:image/jpeg;base64," + base64;
    if (el.captureWrap) el.captureWrap.hidden = false;
    enableAnalyze("Frame siap dicetak — kamera sudah dilepas supaya tidak menyala terus.");

    // BUG LAMA: setelah menekan tombol foto, stream dibiarkan hidup sehingga
    // indikator kamera tetap menyala selama halaman terbuka. Frame sudah
    // tersimpan di memori, jadi perangkat dilepas sekarang juga.
    stop();
  }

  function enableAnalyze(note) {
    if (el.analyze) el.analyze.disabled = false;
    if (note) setNote(note, false);
  }

  // ── Mode real-time ───────────────────────────────────────────────────────
  function startRealtime() {
    if (!cam.active) return;
    cam.realtime = true;
    if (el.realtime) {
      el.realtime.setAttribute("aria-pressed", "true");
      el.realtime.textContent = CI.t("cam.realtime.on");
    }
    if (el.live) el.live.hidden = false;
    setStatus(CI.t("cam.live.on", { sec: Math.round(REALTIME_MS / 1000) }), "ok");
    cam.realtimeTimer = window.setInterval(runRealtime, REALTIME_MS);
  }

  function stopRealtime() {
    cam.realtime = false;
    if (cam.realtimeTimer) {
      window.clearInterval(cam.realtimeTimer);
      cam.realtimeTimer = null;
    }
    if (el.realtime) {
      el.realtime.setAttribute("aria-pressed", "false");
      el.realtime.textContent = CI.t("camera.realtime");
    }
    if (el.live) el.live.hidden = true;
  }

  async function runRealtime() {
    // Jangan menumpuk permintaan: satu frame bisa lebih lama dari intervalnya.
    if (cam.busy || !cam.active) return;
    const paperBox = mapOverlayRectToVideo(PAPER_GUIDE);
    const base64 = grabFrame();
    if (!base64) return;
    cam.busy = true;
    try {
      const data = await CI.analyze(base64, { paperBox: paperBox });
      cam.captured = base64;
      cam.paperBox = paperBox;
      setStatus(CI.t("cam.live.result", { name: data.season ? data.season.name_id : "-" }), "ok");
    } catch (error) {
      if (error && error.code === "no_paper") {
        setStatus(CI.t("cam.live.nopaper"));
        return;
      }
      setStatus(CI.t("cam.live.stop", { msg: error.message }), "err");
      stopRealtime();
    } finally {
      cam.busy = false;
    }
  }

  // ── Berkas ───────────────────────────────────────────────────────────────
  function showUploadError(message) {
    if (!el.uploadError) return;
    el.uploadError.textContent = message;
    el.uploadError.hidden = false;
  }

  function clearUploadError() {
    if (el.uploadError) el.uploadError.hidden = true;
  }

  async function handleFile(file, options) {
    if (!file) return;
    clearUploadError();

    // Ditolak di sini, sebelum diunggah: server tidak perlu memproses berkas
    // yang pasti ditolak, dan pengguna tidak menunggu unggahan sia-sia.
    const verdict = CI.validateFile(file);
    if (!verdict.ok) {
      showUploadError(verdict.reason);
      App.toast(verdict.reason, "error", 6000);
      return;
    }

    const drop = options && options.drop;
    if (drop) drop.classList.add("is-busy");
    try {
      const result = await CI.fileToBase64(file);
      cam.captured = result.base64;
      cam.paperBox = null;

      if (el.uploadImg) el.uploadImg.src = result.preview || "data:image/jpeg;base64," + result.base64;
      if (el.uploadWrap) el.uploadWrap.hidden = false;
      if (el.uploadMeta) {
        const bytes = result.bytes ? CI.formatBytes(result.bytes) : CI.formatBytes(file.size);
        el.uploadMeta.textContent = CI.t("upload.meta", {
          size: bytes,
          w: result.width || "-",
          h: result.height || "-",
        }) + (result.shrunk ? CI.t("upload.shrunk") : "");
      }
      if (options && options.onReady) options.onReady(result);
      enableAnalyze(CI.t("note.ready"));
    } catch (error) {
      showUploadError(error.message);
    } finally {
      if (drop) drop.classList.remove("is-busy");
    }
  }

  function wireDrop(dropId, inputId) {
    const drop = document.getElementById(dropId);
    const input = document.getElementById(inputId);
    if (!drop || !input) return;

    input.addEventListener("change", function () {
      const file = input.files && input.files[0];
      handleFile(file, {
        drop: drop,
        onReady: function () {
          // Seret-dan-lepas di beranda langsung membawa pengguna ke lembar
          // analisis dengan foto siap cetak.
          if (dropId === "drop-landing") {
            switchPanel("upload");
            App.go("analisis");
            App.pushHash("analisis");
          }
        },
      });
      input.value = "";
    });

    ["dragenter", "dragover"].forEach(function (name) {
      drop.addEventListener(name, function (event) {
        event.preventDefault();
        drop.classList.add("is-over");
      });
    });
    ["dragleave", "dragend"].forEach(function (name) {
      drop.addEventListener(name, function () {
        drop.classList.remove("is-over");
      });
    });
    drop.addEventListener("drop", function (event) {
      event.preventDefault();
      drop.classList.remove("is-over");
      const file = event.dataTransfer && event.dataTransfer.files && event.dataTransfer.files[0];
      if (!file) return;
      input.files = event.dataTransfer.files;
      input.dispatchEvent(new Event("change"));
    });
  }

  // ── Analisis ─────────────────────────────────────────────────────────────
  const STAGES = ["send", "decode", "face", "skin", "rule"];

  function resetStages() {
    STAGES.forEach(function (name) {
      const node = document.querySelector('.stages li[data-stage="' + name + '"]');
      if (node) node.className = "";
    });
  }

  function markStage(index, done) {
    const node = document.querySelector('.stages li[data-stage="' + STAGES[index] + '"]');
    if (!node) return;
    node.className = done ? "is-done" : "is-active";
  }

  function startStageTicker() {
    resetStages();
    let index = 0;
    markStage(0, false);
    const timer = window.setInterval(function () {
      if (index >= STAGES.length - 1) return;
      markStage(index, true);
      index += 1;
      markStage(index, false);
    }, 650);
    return timer;
  }

  function finishStages() {
    STAGES.forEach(function (_name, index) { markStage(index, true); });
  }

  async function analyze() {
    if (cam.analyzing) return;
    if (!cam.captured) {
      App.toast(CI.t("analyze.note"), "error");
      return;
    }

    cam.analyzing = true;
    setBusy(el.analyze, true, "Mencetak…");
    setNote(CI.t("note.processing"), false);
    if (el.progress) el.progress.hidden = false;

    const ticker = startStageTicker();
    // Kalau server lambat (>1,2 dtk), pindah ke lembar hasil dengan keadaan
    // "mencetak" supaya pengguna melihat progres, bukan halaman diam.
    const skeletonTimer = window.setTimeout(function () {
      App.showSkeleton();
    }, 1200);

    try {
      const data = await CI.analyze(cam.captured, { paperBox: cam.paperBox });
      window.clearTimeout(skeletonTimer);
      finishStages();
      App.showResult(data);
      setNote(CI.t("note.done"), false);
    } catch (error) {
      window.clearTimeout(skeletonTimer);
      if (App.state.page === "hasil") App.go("analisis");
      resetStages();
      showUploadError(error.message);
      setNote(error.message, true);
      App.toast(error.message, "error", 7000);
    } finally {
      window.clearInterval(ticker);
      window.setTimeout(function () { if (el.progress) el.progress.hidden = true; }, 900);
      setBusy(el.analyze, false, "Cetak hasil");
      cam.analyzing = false;
    }
  }

  // ── Panel kamera / unggah ────────────────────────────────────────────────
  function switchPanel(which) {
    const camera = which === "camera";
    const tabCamera = document.getElementById("tab-camera");
    const tabUpload = document.getElementById("tab-upload");
    if (tabCamera) {
      tabCamera.classList.toggle("is-active", camera);
      tabCamera.setAttribute("aria-selected", camera ? "true" : "false");
    }
    if (tabUpload) {
      tabUpload.classList.toggle("is-active", !camera);
      tabUpload.setAttribute("aria-selected", camera ? "false" : "true");
    }
    if (el.panelCamera) el.panelCamera.hidden = !camera;
    if (el.panelUpload) el.panelUpload.hidden = camera;
    if (!camera) stop();
  }

  // ── Outfit ───────────────────────────────────────────────────────────────
  function wireOutfit() {
    const input = el.outfitInput;
    if (!input) return;
    input.addEventListener("change", async function () {
      const file = input.files && input.files[0];
      input.value = "";
      if (!file) return;
      const verdict = CI.validateFile(file);
      if (!verdict.ok) {
        App.toast(verdict.reason, "error", 6000);
        return;
      }
      try {
        const result = await CI.fileToBase64(file);
        App.state.outfitB64 = result.base64;
        if (el.outfitImg) el.outfitImg.src = result.preview || "data:image/jpeg;base64," + result.base64;
        if (el.outfitWrap) el.outfitWrap.hidden = false;
        if (el.outfitBtn) el.outfitBtn.disabled = false;
      } catch (error) {
        App.toast(error.message, "error");
      }
    });
  }

  // ── Inisialisasi ─────────────────────────────────────────────────────────
  document.addEventListener("DOMContentLoaded", function () {
    refs();

    if (el.start) el.start.addEventListener("click", start);
    if (el.shutter) el.shutter.addEventListener("click", capture);
    if (el.flip) el.flip.addEventListener("click", flip);
    if (el.release) el.release.addEventListener("click", function () {
      stop();
      if (el.captureWrap) el.captureWrap.hidden = true;
      setNote(CI.t("note.released"));
    });
    if (el.realtime) el.realtime.addEventListener("click", function () {
      cam.realtime ? stopRealtime() : startRealtime();
    });
    if (el.analyze) el.analyze.addEventListener("click", analyze);

    document.getElementById("tab-camera")?.addEventListener("click", function () { switchPanel("camera"); });
    document.getElementById("tab-upload")?.addEventListener("click", function () { switchPanel("upload"); });

    const landingStart = document.getElementById("btn-start-landing");
    if (landingStart) {
      landingStart.addEventListener("click", function () {
        App.go("analisis");
        App.pushHash("analisis");
      });
    }

    wireDrop("drop-upload", "file-upload");
    wireDrop("drop-landing", "file-landing");
    wireOutfit();

    // Perangkat kamera dilepas saat pengguna meninggalkan lembar analisis,
    // memindahkan tab ke latar, atau menutup halaman. Tanpa ini, indikator
    // kamera tetap menyala dan baterai terkuras di latar belakang.
    const releaseOnLeave = function () { if (cam.active) stop(); };
    window.addEventListener("pagehide", releaseOnLeave);
    window.addEventListener("beforeunload", releaseOnLeave);
    document.addEventListener("visibilitychange", function () {
      if (document.hidden) releaseOnLeave();
    });

    let lastPage = "landing";
    window.addEventListener("ci:page", function (event) {
      const next = event.detail && event.detail.page;
      if (lastPage === "analisis" && next !== "analisis") releaseOnLeave();
      lastPage = next || lastPage;
    });
  });

  window.Cam = {
    start: start,
    stop: stop,
    capture: capture,
    state: cam,
  };
})();
