/**
 * ColorInsight — Camera.js
 * JavaScript MINIMAL: hanya untuk akses kamera browser & kirim frame ke Python server.
 * Semua logika analisis warna diproses di Python (Flask backend).
 */

// ── State Global ──────────────────────────────────────────────────────────
const CI = {
  stream: null,
  cameraActive: false,
  facingMode: "user",
  realtimeTimer: null,
  realtimeActive: false,
  realtimeBusy: false,
  chatHistory: [],
  capturedB64: null,
};

// Interval mode real-time, dikirim dari config.py lewat template.
const REALTIME_INTERVAL_MS = Number(window.REALTIME_INTERVAL_MS) || 3000;

// ── Referensi DOM (diinisialisasi setelah DOM siap) ────────────────────────
let video, overlay, placeholder, statusBar, captureImg, capBox, analyzeBtn;

function initDOMRefs() {
  video       = document.getElementById("camera-video");
  overlay     = document.getElementById("camera-overlay");
  placeholder = document.getElementById("camera-placeholder");
  statusBar   = document.getElementById("camera-status");
  captureImg  = document.getElementById("capture-preview");
  capBox      = document.getElementById("capture-box");
  analyzeBtn  = document.getElementById("analyze-btn");
}

// ── Mulai Kamera ───────────────────────────────────────────────────────────
async function startCamera() {
  setStatus("Meminta izin kamera...", "loading");
  try {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      throw new Error("Akses kamera membutuhkan HTTPS atau localhost. Silakan gunakan tab 'Unggah Foto'.");
    }
    CI.stream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: CI.facingMode, width: { ideal: 1280 }, height: { ideal: 720 } }
    });
    video.srcObject = CI.stream;
    await video.play();
    CI.cameraActive = true;

    placeholder?.classList.add("hidden");
    video?.classList.remove("hidden");
    document.getElementById("btn-start")?.classList.add("hidden");
    document.getElementById("btn-capture")?.classList.remove("hidden");
    document.getElementById("btn-switch")?.classList.remove("hidden");
    document.getElementById("btn-stop")?.classList.remove("hidden");
    document.getElementById("realtime-wrap")?.classList.remove("hidden");

    setStatus("Kamera aktif — posisikan wajah di dalam panduan", "active");
    drawGuide();
  } catch (err) {
    const msg = err.name === "NotAllowedError"
      ? "Akses kamera ditolak. Izinkan di pengaturan browser."
      : err.name === "NotFoundError"
      ? "Kamera tidak ditemukan."
      : `Error: ${err.message}`;
    setStatus(msg, "error");
    showToast(msg, "error");
  }
}

// ── Hentikan Kamera ────────────────────────────────────────────────────────
function stopCamera() {
  CI.stream?.getTracks().forEach(t => t.stop());
  CI.stream = null;
  CI.cameraActive = false;
  stopRealtime();

  if (video) video.srcObject = null;
  video?.classList.add("hidden");
  placeholder?.classList.remove("hidden");
  document.getElementById("btn-start")?.classList.remove("hidden");
  document.getElementById("btn-capture")?.classList.add("hidden");
  document.getElementById("btn-switch")?.classList.add("hidden");
  document.getElementById("btn-stop")?.classList.add("hidden");
  document.getElementById("realtime-wrap")?.classList.add("hidden");

  const rtBtn = document.getElementById("btn-realtime");
  if (rtBtn) { rtBtn.textContent = "⚡ Mode Real-time: OFF"; rtBtn.classList.remove("active"); }

  if (overlay) {
    const ctx = overlay.getContext("2d");
    ctx.clearRect(0, 0, overlay.width, overlay.height);
  }
  setStatus("Kamera dimatikan", "idle");
}

// ── Ganti Kamera ───────────────────────────────────────────────────────────
async function switchCamera() {
  CI.facingMode = CI.facingMode === "user" ? "environment" : "user";
  stopCamera();
  await new Promise(r => setTimeout(r, 200));
  startCamera();
}

// ── Panduan Elips di Overlay ───────────────────────────────────────────────
function drawGuide() {
  if (!CI.cameraActive || !video || !overlay) return;

  overlay.width  = video.offsetWidth  || video.clientWidth  || 640;
  overlay.height = video.offsetHeight || video.clientHeight || 480;

  const ctx = overlay.getContext("2d");
  ctx.clearRect(0, 0, overlay.width, overlay.height);

  const cx = overlay.width / 2;
  const cy = overlay.height / 2 - 10;
  const rx = overlay.width * 0.28;
  const ry = overlay.height * 0.42;

  ctx.beginPath();
  ctx.ellipse(cx, cy, rx, ry, 0, 0, Math.PI * 2);
  ctx.strokeStyle = "rgba(201,125,110,0.55)";
  ctx.lineWidth = 2;
  ctx.setLineDash([10, 6]);
  ctx.stroke();
  ctx.setLineDash([]);

  [[-1,-1],[1,-1],[-1,1],[1,1]].forEach(([sx, sy]) => {
    const px = cx + sx * rx;
    const py = cy + sy * ry * 0.75;
    ctx.strokeStyle = "rgba(255,255,255,0.45)";
    ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.moveTo(px, py); ctx.lineTo(px + sx * 14, py); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(px, py); ctx.lineTo(px, py + sy * 14); ctx.stroke();
  });

  requestAnimationFrame(drawGuide);
}

// ── Capture Frame ke Canvas → base64 ──────────────────────────────────────
function captureFrame() {
  if (!CI.cameraActive || !video || !video.videoWidth) {
    showToast("Kamera belum siap", "warning");
    return null;
  }

  const canvas = document.createElement("canvas");
  canvas.width  = video.videoWidth;
  canvas.height = video.videoHeight;
  const ctx = canvas.getContext("2d");

  if (CI.facingMode === "user") {
    ctx.translate(canvas.width, 0);
    ctx.scale(-1, 1);
  }
  ctx.drawImage(video, 0, 0);

  const b64 = canvas.toDataURL("image/jpeg", 0.88).split(",")[1];
  CI.capturedB64 = b64;

  if (captureImg && capBox) {
    captureImg.src = "data:image/jpeg;base64," + b64;
    captureImg.style.display = "block";
    capBox.style.display = "block";
  }

  if (analyzeBtn) {
    analyzeBtn.disabled = false;
    analyzeBtn.innerHTML = "<span>✨</span> Analisis Warna Saya";
    // Pulse glow to draw attention
    analyzeBtn.classList.add("pulse-ready");
    setTimeout(() => analyzeBtn.classList.remove("pulse-ready"), 5000);
  }
  setStatus("Foto diambil — siap dianalisis!", "captured");
  showToast("Foto berhasil diambil! 📸", "success");
  return b64;
}

// ── Mode Real-time ─────────────────────────────────────────────────────────
function toggleRealtime() {
  CI.realtimeActive ? stopRealtime() : startRealtime();
}

function startRealtime() {
  if (!CI.cameraActive) { showToast("Aktifkan kamera terlebih dahulu", "warning"); return; }
  CI.realtimeActive = true;
  const btn = document.getElementById("btn-realtime");
  if (btn) { btn.textContent = "⚡ Mode Real-time: ON"; btn.classList.add("active"); }
  setStatus("Mode real-time aktif — analisis otomatis...", "realtime");
  showToast(`Mode real-time aktif! Analisis setiap ${Math.round(REALTIME_INTERVAL_MS / 1000)} detik 🔄`, "info");

  runRealtime();
  CI.realtimeTimer = setInterval(runRealtime, REALTIME_INTERVAL_MS);
}

function stopRealtime() {
  CI.realtimeActive = false;
  clearInterval(CI.realtimeTimer);
  CI.realtimeTimer = null;
  const btn = document.getElementById("btn-realtime");
  if (btn) { btn.textContent = "⚡ Mode Real-time: OFF"; btn.classList.remove("active"); }
}

async function runRealtime() {
  if (!CI.cameraActive || !video || !video.videoWidth) return;
  // Jangan tumpuk request: analisis bisa lebih lama dari interval, dan request
  // yang menumpuk bikin server (dan kuota Gemini) kelebihan beban.
  if (CI.realtimeBusy) return;

  const b64 = captureFrame();
  if (!b64) return;

  CI.realtimeBusy = true;
  try {
    await sendToAnalyze(b64, true);
  } catch (_) {
    /* abaikan error real-time */
  } finally {
    CI.realtimeBusy = false;
  }
}

// ── Kirim Gambar ke Flask Server ───────────────────────────────────────────
async function sendToAnalyze(b64, silent = false) {
  const res = await fetch("/api/analyze", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ image: "data:image/jpeg;base64," + b64 }),
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.error || `HTTP ${res.status}`);
  }

  const data = await res.json();
  if (!data.success) throw new Error(data.error || "Analisis gagal");

  renderResults(data);

  if (!silent) {
    // Unlock & navigasi ke halaman hasil (SPA)
    if (typeof unlockResultPage === "function") unlockResultPage();
    if (typeof window.unlockMobileNav === "function") window.unlockMobileNav();
    hideResultSkeleton();
    if (typeof navigateTo === "function") navigateTo("hasil");
    spawnConfetti(data.season.accent_color);
    showToast(`Tipe personal color kamu: ${data.season.name_id}! 🎉`, "success", 5000);
    if (window.AI_ENABLED && b64) {
      setTimeout(() => autoAiStyle(b64), 1500);
    }
  } else {
    // Mode real-time: update indikator saja, jangan pindah halaman
    const rt = document.getElementById("realtime-indicator");
    if (rt) {
      rt.style.display = "block";
      const t = document.getElementById("realtime-time");
      if (t) t.textContent = new Date().toLocaleTimeString("id-ID");
    }
    // Tetap unlock halaman hasil agar bisa dikunjungi manual
    if (typeof unlockResultPage === "function") unlockResultPage();
    if (typeof window.unlockMobileNav === "function") window.unlockMobileNav();
    hideResultSkeleton();
  }
  return data;
}

// ── Upload Foto (Alternatif) ───────────────────────────────────────────────
function initUpload() {
  const fileInput   = document.getElementById("file-input");
  const dropzone    = document.getElementById("upload-dropzone");
  const uploadPrev  = document.getElementById("upload-preview");
  const uploadHolder= document.getElementById("upload-placeholder");

  if (!fileInput) return;

  fileInput.addEventListener("change", e => {
    const file = e.target.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = ev => {
      const b64 = ev.target.result.split(",")[1];
      CI.capturedB64 = b64;
      if (uploadPrev)  { uploadPrev.src = ev.target.result; uploadPrev.style.display = "block"; }
      if (uploadHolder) uploadHolder.classList.add("hidden");
      if (analyzeBtn)  { analyzeBtn.disabled = false; analyzeBtn.innerHTML = "<span>✨</span> Analisis Warna Saya"; }
      showToast("Foto berhasil diunggah! Klik Analisis 🎨", "info");
    };
    reader.readAsDataURL(file);
  });

  dropzone?.addEventListener("dragover", e => { e.preventDefault(); dropzone.classList.add("drag-over"); });
  dropzone?.addEventListener("dragleave", () => dropzone?.classList.remove("drag-over"));
  dropzone?.addEventListener("drop", e => {
    e.preventDefault();
    dropzone?.classList.remove("drag-over");
    const file = e.dataTransfer.files[0];
    if (file) {
      const dt = new DataTransfer();
      dt.items.add(file);
      fileInput.files = dt.files;
      fileInput.dispatchEvent(new Event("change"));
    }
  });
  dropzone?.addEventListener("click", () => fileInput?.click());
}

// ── Tombol Analisis ────────────────────────────────────────────────────────
function initAnalyzeBtn() {
  if (!analyzeBtn) return;
  analyzeBtn.addEventListener("click", async () => {
    if (!CI.capturedB64) return;
    analyzeBtn.disabled = true;
    analyzeBtn.classList.remove("pulse-ready");
    analyzeBtn.innerHTML = `<div class="spinner" style="width:20px;height:20px;border-width:2px"></div> Menganalisis...`;

    const progressEl = document.getElementById("progress-section");
    progressEl?.classList.remove("hidden");
    progressEl?.scrollIntoView({ behavior: "smooth", block: "center" });

    // Show skeleton on result page before navigating
    showResultSkeleton();

    try {
      await animateProgress();
      await sendToAnalyze(CI.capturedB64);
    } catch (e) {
      showToast("Analisis gagal: " + e.message, "error");
      hideResultSkeleton();
    }

    progressEl?.classList.add("hidden");
    analyzeBtn.disabled = false;
    analyzeBtn.innerHTML = "<span>🔄</span> Analisis Ulang";
  });
}

async function animateProgress() {
  const steps = ["step-load", "step-face", "step-skin", "step-classify"];
  for (const stepId of steps) {
    const el   = document.getElementById(stepId);
    const icon = el?.querySelector(".step-icon");
    if (el)   el.className = "progress-step active";
    if (icon) icon.textContent = "⏳";
    await new Promise(r => setTimeout(r, 600));
    if (el)   el.className = "progress-step done";
    if (icon) icon.textContent = "✅";
  }
}

// ── Render Hasil dari API Response ─────────────────────────────────────────
function renderResults(data) {
  const s = data.season;

  const annImg = document.getElementById("annotated-image");
  if (annImg && data.annotated_image) {
    annImg.src = data.annotated_image;
    annImg.style.display = "block";
    if (captureImg) captureImg.style.display = "none";
  }

  const hero = document.getElementById("result-hero");
  if (hero) hero.className = `result-hero glass-card ${s.key}`;
  setText("result-emoji",    s.emoji);
  setText("result-name",     `Tipe ${s.name_id}`);
  setText("result-korean",   s.korean_name);
  setText("result-description", s.description);
  setText("result-type-mini",   `${s.name_id} ${s.emoji}`);

  const badge = document.getElementById("result-badge");
  if (badge) { badge.className = `badge badge-${s.key}`; badge.textContent = s.type; }

  const kw = document.getElementById("result-keywords");
  if (kw) kw.innerHTML = s.keywords.map(k => `<span class="keyword-tag">${k}</span>`).join("");

  const sc = data.skin_color;
  const swatch = document.getElementById("skin-swatch");
  if (swatch) swatch.style.background = sc.hex;
  setText("skin-hex",        sc.hex.toUpperCase());
  setText("skin-hsl",        `H:${sc.hsl.h}° S:${sc.hsl.s}% L:${sc.hsl.l}%`);
  setText("skin-label-face", data.face_detected ? "✅ Wajah terdeteksi (OpenCV)" : "⚠️ Area tengah digunakan");

  const scores = data.classification.scores;
  ["spring","summer","autumn","winter"].forEach(k => {
    const val  = scores[k] || 0;
    const fill = document.getElementById(`fill-${k}`);
    const pct  = document.getElementById(`pct-${k}`);
    if (fill) { fill.style.width = "0%"; setTimeout(() => { fill.style.width = val + "%"; }, 400); }
    // Use animateCounter for smooth number animation
    if (pct) {
      pct.textContent = "0%";
      setTimeout(() => {
        if (typeof animateCounter === "function") {
          animateCounter(pct, val, "%", 1200);
        } else {
          pct.textContent = val + "%";
        }
      }, 400);
    }
  });

  renderPalette("best-palette",  s.best_colors,  true);
  renderPalette("avoid-palette", s.avoid_colors, false);
  renderMakeup(s.makeup);
  renderFashion(s.fashion);
  renderCelebrities(s.celebrities, s);
}

function setText(id, text) {
  const el = document.getElementById(id);
  if (el) el.textContent = text;
}

function renderPalette(containerId, colors, copyable) {
  const el = document.getElementById(containerId);
  if (!el) return;
  el.innerHTML = colors.map(c => {
    const onclick     = copyable ? ` onclick="copyToClipboard('${c.hex}','${c.name}')"` : "";
    const wrapStyle   = copyable ? "" : "opacity:0.7";
    const swatchStyle = copyable ? `background:${c.hex}` : `background:${c.hex};filter:grayscale(0.3)`;
    return `<div class="palette-swatch${copyable ? " tooltip" : ""}" style="${wrapStyle}"${onclick}>
      <div class="swatch-color" style="${swatchStyle}"></div>
      <span class="swatch-name">${c.name}</span>
    </div>`;
  }).join("");
}

function renderMakeup(m) {
  const el = document.getElementById("makeup-content");
  if (!el) return;
  const chips = arr => arr.map(i => `<div class="color-chip"><span style="background:${i.color}"></span>${i.name}</div>`).join("");
  el.innerHTML = `
    <div style="display:grid;gap:var(--space-md)">
      <div class="glass-card" style="padding:var(--space-lg)"><div class="skin-label">Foundation</div><div style="font-size:.95rem;margin-top:4px">${m.foundation}</div></div>
      <div class="glass-card" style="padding:var(--space-lg)"><div class="skin-label">Blush / Perona Pipi</div><div style="font-size:.95rem;margin-top:4px">${m.blush}</div></div>
      <div class="glass-card" style="padding:var(--space-lg)"><div class="skin-label">Lipstik</div><div class="chip-row" style="margin-top:var(--space-sm)">${chips(m.lipstick)}</div></div>
      <div class="glass-card" style="padding:var(--space-lg)"><div class="skin-label">Eyeshadow</div><div class="chip-row" style="margin-top:var(--space-sm)">${chips(m.eyeshadow)}</div></div>
      <div class="glass-card" style="padding:var(--space-lg)"><div class="skin-label">Eyeliner</div><div style="font-size:.95rem;margin-top:4px">${m.eyeliner}</div></div>
    </div>`;
}

function renderFashion(f) {
  const el = document.getElementById("fashion-content");
  if (!el) return;
  const list = items => items.map(i => `<div class="fashion-item">${i}</div>`).join("");
  const tags = f.accessories.map(a => `<span class="acc-tag">${a}</span>`).join("");
  el.innerHTML = `
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:var(--space-md)">
      <div class="glass-card" style="padding:var(--space-lg)"><div class="skin-label" style="margin-bottom:var(--space-sm)">👕 Kasual</div>${list(f.casual)}</div>
      <div class="glass-card" style="padding:var(--space-lg)"><div class="skin-label" style="margin-bottom:var(--space-sm)">👔 Formal</div>${list(f.formal)}</div>
    </div>
    <div class="glass-card" style="padding:var(--space-lg);margin-top:var(--space-md)">
      <div class="skin-label" style="margin-bottom:var(--space-sm)">👜 Aksesori</div>
      <div style="display:flex;flex-wrap:wrap;gap:8px">${tags}</div>
    </div>`;
}

function renderCelebrities(celebs, season) {
  const el = document.getElementById("celebrity-grid");
  if (!el) return;

  // AI bisa gagal/kuota habis: tampilkan keadaan kosong yang jujur, bukan
  // kartu "AI Error" palsu seperti versi sebelumnya.
  const list = Array.isArray(celebs) ? celebs.filter(c => c && c.name) : [];
  if (!list.length) {
    const hint = window.AI_ENABLED
      ? "Daftar selebriti belum tersedia — coba analisis ulang sebentar lagi."
      : "Aktifkan Gemini AI (GEMINI_API_KEY di .env) untuk mengisi bagian ini.";
    el.innerHTML = `<div style="grid-column:1/-1;padding:var(--space-lg);text-align:center;color:var(--text-muted);font-size:.875rem">${hint}</div>`;
    return;
  }

  el.innerHTML = list.map(c => `
    <div class="celebrity-card">
      <div class="celebrity-avatar" style="background:linear-gradient(135deg,${escapeHtml(season.accent_color)},rgba(255,255,255,0.05))">${escapeHtml(c.emoji || "🧑")}</div>
      <div class="celebrity-name">${escapeHtml(c.name)}</div>
      <div class="celebrity-origin">${escapeHtml(c.origin || "")}</div>
    </div>`).join("");
}

// ── AI Features ────────────────────────────────────────────────────────────
async function callAiEndpoint(endpoint, body, outputId, btnId, loadingText) {
  const btn = document.getElementById(btnId);
  const out = document.getElementById(outputId);
  if (!out) return;

  const originalLabel = btn ? btn.innerHTML : "";
  if (btn) { btn.disabled = true; btn.innerHTML = `<div class="loading-dots"><span></span><span></span><span></span></div> ${loadingText}`; }
  out.classList.remove("hidden");
  out.innerHTML = `<div class="loading-row"><div class="spinner"></div><span>${loadingText}</span></div>`;

  try {
    const res  = await fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || !data.success) throw new Error(data.error || `HTTP ${res.status}`);
    out.innerHTML = `<div class="gemini-analysis-card"><div class="gemini-text">${formatAiText(data.result)}</div></div>`;
  } catch (e) {
    out.innerHTML = `<div style="color:#e08080;padding:var(--space-lg)">❌ ${escapeHtml(e.message)}</div>`;
  } finally {
    // Kembalikan label tombol seperti semula (versi lama meninggalkan spinner).
    if (btn) { btn.disabled = false; btn.innerHTML = originalLabel; }
  }
}

async function autoAiStyle(b64) {
  await callAiEndpoint(
    "/api/ai/style",
    { image: "data:image/jpeg;base64," + b64 },
    "ai-advisor-output", "ai-analyze-btn", `${window.AI_PROVIDER_LABEL || "AI"} sedang menganalisis fotomu...`
  );
  const btn = document.getElementById("ai-analyze-btn");
  if (btn) btn.innerHTML = "<span>🤖</span> Analisis Ulang dengan AI";
}

// ── Outfit ─────────────────────────────────────────────────────────────────
function initOutfit() {
  const outfitInput   = document.getElementById("outfit-input");
  const outfitDropzone= document.getElementById("outfit-dropzone");
  const outfitPreview = document.getElementById("outfit-preview");
  const scoreBtn      = document.getElementById("score-outfit-btn");

  outfitInput?.addEventListener("change", e => {
    const file = e.target.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = ev => {
      window.outfitB64 = ev.target.result.split(",")[1];
      if (outfitPreview) { outfitPreview.src = ev.target.result; outfitPreview.style.display = "block"; }
      const hint = outfitDropzone?.querySelector("p");
      if (hint) hint.textContent = "✅ Foto outfit siap — klik Nilai Outfit!";
    };
    reader.readAsDataURL(file);
  });

  outfitDropzone?.addEventListener("click", () => outfitInput?.click());
  outfitDropzone?.addEventListener("dragover", e => { e.preventDefault(); });
  outfitDropzone?.addEventListener("drop", e => {
    e.preventDefault();
    const file = e.dataTransfer.files[0];
    if (file && outfitInput) {
      const dt = new DataTransfer();
      dt.items.add(file);
      outfitInput.files = dt.files;
      outfitInput.dispatchEvent(new Event("change"));
    }
  });

  scoreBtn?.addEventListener("click", () => {
    if (!window.outfitB64) { showToast("Unggah foto outfit terlebih dahulu", "warning"); return; }
    callAiEndpoint(
      "/api/ai/outfit",
      { image: "data:image/jpeg;base64," + window.outfitB64 },
      "outfit-score-output", "score-outfit-btn", "AI sedang menilai outfitmu..."
    );
  });
}

// ── Chat ───────────────────────────────────────────────────────────────────
const CHAT_HISTORY_MAX = 10; // pasangan giliran yang dikirim ulang ke server

async function sendChat() {
  const input    = document.getElementById("chat-input");
  const messages = document.getElementById("chat-messages");
  const msg      = input?.value.trim();
  if (!msg || !input || !messages) return;
  input.value = "";

  appendMsg(messages, escapeHtml(msg), "user");
  const thinking = appendMsg(messages, `<div class="loading-dots"><span></span><span></span><span></span></div>`, "ai");

  try {
    const res  = await fetch("/api/ai/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: msg, history: CI.chatHistory }),
    });
    const data = await res.json().catch(() => ({}));
    // 400 = ditolak guard rail (pesan kosong / terlalu panjang / terindikasi
    // prompt injection). Tampilkan alasannya apa adanya kepada pengguna.
    const reply = (!res.ok && typeof data.error === "string" && data.error.trim())
      ? data.error
      : (typeof data.reply === "string" && data.reply.trim())
        ? data.reply
        : "Maaf, saya belum bisa menjawab sekarang. Coba lagi ya!";
    CI.chatHistory.push({ role: "user",  content: msg });
    CI.chatHistory.push({ role: "model", content: reply });
    // Jaga riwayat tetap pendek: tanpa ini payload chat tumbuh terus.
    CI.chatHistory = CI.chatHistory.slice(-CHAT_HISTORY_MAX * 2);
    thinking.remove();
    appendMsg(messages, formatAiText(reply), "ai");
  } catch (e) {
    thinking.remove();
    appendMsg(messages, "Maaf, terjadi kesalahan. Coba lagi ya!", "ai");
  }
}

function appendMsg(container, html, role) {
  const div = document.createElement("div");
  div.className = `chat-message ${role}`;
  // `html` sudah di-escape oleh pemanggil (escapeHtml / formatAiText), kecuali
  // indikator loading yang memang markup statis.
  div.innerHTML = `<div class="msg-bubble">${html}</div>`;
  container.appendChild(div);
  container.scrollTop = container.scrollHeight;
  return div;
}

// ── Export PDF ─────────────────────────────────────────────────────────────
async function exportPDF() {
  const btn    = document.getElementById("export-pdf-btn");
  const status = document.getElementById("export-pdf-status");

  if (btn)    { btn.disabled = true; btn.style.opacity = "0.6"; }
  if (status) { status.style.display = "flex"; }

  try {
    const res = await fetch("/api/export/pdf", { method: "GET" });

    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.error || `HTTP ${res.status}`);
    }

    // Ambil nama file dari header Content-Disposition
    const disposition = res.headers.get("Content-Disposition") || "";
    const match = disposition.match(/filename[^;=\n]*=((['"]).*?\2|[^;\n]*)/);
    const filename = match ? match[1].replace(/['"]/g, "") : "ColorInsight_hasil.pdf";

    // Trigger download
    const blob = await res.blob();
    const url  = URL.createObjectURL(blob);
    const a    = document.createElement("a");
    a.href     = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);

    showToast("PDF berhasil diunduh! 📄", "success", 4000);
  } catch (e) {
    showToast("Gagal membuat PDF: " + e.message, "error");
  } finally {
    if (btn)    { btn.disabled = false; btn.style.opacity = ""; }
    if (status) { status.style.display = "none"; }
  }
}

// ── Skeleton Helpers ───────────────────────────────────────────────────────
function showResultSkeleton() {
  const sk = document.getElementById("result-skeleton");
  if (sk) sk.classList.add("visible");
  // Hide actual content elements during loading
  const hero = document.getElementById("result-hero");
  if (hero) hero.style.opacity = "0";
}

function hideResultSkeleton() {
  const sk = document.getElementById("result-skeleton");
  if (sk) sk.classList.remove("visible");
  // Fade in actual content
  const hero = document.getElementById("result-hero");
  if (hero) {
    hero.style.transition = "opacity 0.5s ease";
    hero.style.opacity = "1";
  }
}

// ── Utility ────────────────────────────────────────────────────────────────
/** Escape HTML sebelum masuk innerHTML (teks dari model AI / input pengguna). */
function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, ch => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[ch]));
}

function formatAiText(text) {
  // Escape dulu, baru terapkan penanda **tebal** dan baris baru.
  return escapeHtml(text)
    .replace(/\*\*(.+?)\*\*/gs, "<strong>$1</strong>")
    .replace(/\n{2,}/g, "<br><br>")
    .replace(/\n/g, "<br>");
}

function setStatus(msg, type) {
  if (!statusBar) return;
  const icons  = { idle:"📷", loading:"⏳", active:"🟢", captured:"✅", error:"❌", realtime:"🔄" };
  const colors = { idle:"var(--text-muted)", loading:"var(--brand-accent)", active:"#6ec98e", captured:"#6ec98e", error:"#e08080", realtime:"var(--brand-primary)" };
  statusBar.innerHTML = `<span style="margin-right:6px">${icons[type] || "📷"}</span>${msg}`;
  statusBar.style.color = colors[type] || "var(--text-muted)";
}

// ── Inisialisasi setelah DOM siap ──────────────────────────────────────────
document.addEventListener("DOMContentLoaded", () => {
  initDOMRefs();
  initUpload();
  initAnalyzeBtn();
  initOutfit();

  // ── Tombol Kamera ──
  document.getElementById("btn-start")?.addEventListener("click", startCamera);
  document.getElementById("btn-capture")?.addEventListener("click", captureFrame);
  document.getElementById("btn-switch")?.addEventListener("click", switchCamera);
  document.getElementById("btn-stop")?.addEventListener("click", stopCamera);
  document.getElementById("btn-realtime")?.addEventListener("click", toggleRealtime);

  // ── Tab Kamera / Upload ──
  function switchMode(mode) {
    document.getElementById("tab-camera")?.classList.toggle("active", mode === "camera");
    document.getElementById("tab-upload")?.classList.toggle("active", mode === "upload");
    document.getElementById("panel-camera")?.classList.toggle("hidden", mode !== "camera");
    document.getElementById("panel-upload")?.classList.toggle("hidden", mode === "camera");
    if (mode !== "camera") stopCamera();
  }
  document.getElementById("tab-camera")?.addEventListener("click", () => switchMode("camera"));
  document.getElementById("tab-upload")?.addEventListener("click", () => switchMode("upload"));

  // ── AI Advisor button ──
  document.getElementById("ai-analyze-btn")?.addEventListener("click", () => {
    if (!CI.capturedB64) { showToast("Ambil atau unggah foto terlebih dahulu", "warning"); return; }
    callAiEndpoint(
      "/api/ai/style",
      { image: "data:image/jpeg;base64," + CI.capturedB64 },
      "ai-advisor-output", "ai-analyze-btn", `${window.AI_PROVIDER_LABEL || "AI"} sedang menganalisis fotomu...`
    );
  });

  // ── AI Makeup ──
  document.getElementById("ai-makeup-btn")?.addEventListener("click", () => {
    callAiEndpoint("/api/ai/makeup", {}, "makeup-ai-output", "ai-makeup-btn", "Membuat rekomendasi makeup...");
  });

  // ── Chat ──
  document.getElementById("chat-send")?.addEventListener("click", sendChat);
  document.getElementById("chat-input")?.addEventListener("keydown", e => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendChat(); }
  });
});