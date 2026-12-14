/**
 * ColorInsight — ui.js
 *
 * Semua yang mengubah DOM: router tiga lembar, notifikasi, penyajian hasil,
 * lembar (tab), ekspor PDF, panel AI, dan ColorAI. Tidak ada akses kamera di
 * sini — itu tugas camera.js.
 *
 * Catatan keamanan: setiap nilai yang berasal dari server/model dimasukkan
 * lewat CI.escapeHtml() (atau textContent) sebelum masuk template string di
 * bawah; markup statis adalah satu-satunya HTML literal.
 */
(function () {
  "use strict";

  const $ = function (sel, root) { return (root || document).querySelector(sel); };
  const $$ = function (sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); };
  const PAGES = ["landing", "analisis", "hasil"];
  const MARK_COUNT = 32;

  const state = { page: "landing", hasResult: false, data: null, aiRuns: {}, outfitB64: null };

  // ── Notifikasi ───────────────────────────────────────────────────────────
  let toastStack = null;

  function toast(message, kind, ms) {
    if (!toastStack) {
      toastStack = document.createElement("div");
      toastStack.className = "toast-stack";
      toastStack.setAttribute("role", "status");
      toastStack.setAttribute("aria-live", "polite");
      document.body.appendChild(toastStack);
    }
    const el = document.createElement("div");
    el.className = "toast" + (kind === "error" ? " is-error" : kind === "ok" ? " is-ok" : "");
    el.textContent = String(message == null ? "" : message);
    toastStack.appendChild(el);
    window.setTimeout(function () {
      el.classList.add("is-out");
      window.setTimeout(function () { el.remove(); }, 220);
    }, ms || 4200);
  }

  // ── Router ──────────────────────────────────────────────────────────────
  function go(page) {
    if (PAGES.indexOf(page) === -1) return;
    if (page === "hasil" && !state.hasResult) return;

    $$(".page").forEach(function (el) { el.classList.remove("is-active"); });
    const target = document.getElementById("page-" + page);
    if (target) target.classList.add("is-active");

    state.page = page;
    $$(".rail-link").forEach(function (link) {
      link.classList.toggle("is-current", link.getAttribute("data-page") === page);
    });
    closeMenu();
    window.scrollTo(0, 0);
    // Beri tahu modul lain (camera.js) — dipakai untuk melepas kamera saat
    // pengguna pindah lembar, tanpa polling.
    window.dispatchEvent(new CustomEvent("ci:page", { detail: { page: page } }));
  }

  function unlockResult() {
    state.hasResult = true;
    ["nav-hasil", "mobile-nav-hasil"].forEach(function (id) {
      const el = document.getElementById(id);
      if (!el) return;
      el.classList.remove("is-locked");
      el.removeAttribute("aria-disabled");
    });
  }

  // ── Tema ────────────────────────────────────────────────────────────────
  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    const button = document.getElementById("theme-toggle");
    if (button) button.setAttribute("aria-pressed", theme === "light" ? "true" : "false");
  }

  function initTheme() {
    const stored = window.localStorage ? localStorage.getItem("ci-theme") : null;
    const prefersLight = window.matchMedia && window.matchMedia("(prefers-color-scheme: light)").matches;
    applyTheme(stored || (prefersLight ? "light" : "dark"));

    const button = document.getElementById("theme-toggle");
    if (!button) return;
    button.addEventListener("click", function () {
      const next = document.documentElement.getAttribute("data-theme") === "light" ? "dark" : "light";
      applyTheme(next);
      try { localStorage.setItem("ci-theme", next); } catch (error) { /* mode privat */ }
    });
  }

  // ── Menu ponsel ─────────────────────────────────────────────────────────
  function closeMenu() {
    const nav = document.getElementById("mobile-nav");
    const toggle = document.getElementById("nav-toggle");
    if (nav) nav.classList.remove("is-open");
    if (toggle) toggle.setAttribute("aria-expanded", "false");
  }

  function pushHash(page) {
    const map = { landing: "#beranda", analisis: "#analisis", hasil: "#hasil" };
    if (window.location.hash !== map[page]) {
      history.pushState({ page: page }, "", map[page]);
    }
  }

  function initNav() {
    document.addEventListener("click", function (event) {
      const link = event.target.closest("[data-page]");
      if (!link) return;
      event.preventDefault();
      if (link.classList.contains("is-locked")) return;
      const page = link.getAttribute("data-page");
      go(page);
      pushHash(page);
    });

    const toggle = document.getElementById("nav-toggle");
    const nav = document.getElementById("mobile-nav");
    if (toggle && nav) {
      toggle.addEventListener("click", function () {
        const open = nav.classList.toggle("is-open");
        toggle.setAttribute("aria-expanded", open ? "true" : "false");
      });
    }

    // Satu entri riwayat per lembar: tombol back browser tidak memuat ulang.
    window.addEventListener("popstate", function (event) {
      const page = (event.state && event.state.page) || "landing";
      if (page !== state.page) go(page);
    });
    history.replaceState({ page: "landing" }, "", "#beranda");
  }

  // ── Penyajian hasil ─────────────────────────────────────────────────────
  function renderScore(key, pct, isWinner) {
    const marks = document.getElementById("marks-" + key);
    const pctEl = document.getElementById("pct-" + key);
    const row = document.querySelector('.score-row[data-score="' + key + '"]');
    if (marks) {
      const filled = Math.max(0, Math.min(MARK_COUNT, Math.round((Number(pct) || 0) / 100 * MARK_COUNT)));
      let html = "";
      for (let i = 0; i < MARK_COUNT; i++) html += '<i class="' + (i < filled ? "on" : "") + '"></i>';
      marks.innerHTML = html;
    }
    if (pctEl) pctEl.textContent = (Number(pct) || 0) + "%";
    if (row) row.setAttribute("data-win", isWinner ? "true" : "false");
  }

  function renderPalette(containerId, colors) {
    const el = document.getElementById(containerId);
    if (!el) return;
    el.innerHTML = (colors || []).map(function (color) {
      const name = CI.escapeHtml(color.name);
      const hex = CI.escapeHtml(color.hex);
      return '<button class="palet" type="button" data-hex="' + hex + '" data-name="' + name + '">' +
        '<span class="chip" style="background:' + hex + '"></span>' +
        '<span class="name">' + name + "<span>" + hex.toUpperCase() + "</span></span>" +
        "</button>";
    }).join("");
  }

  function renderMakeup(makeup) {
    const el = document.getElementById("makeup-content");
    if (!el || !makeup) return;
    const chips = function (items) {
      return '<div class="chips">' + (items || []).map(function (item) {
        return '<span class="chip-item"><span class="chip-dot" style="background:' +
          CI.escapeHtml(item.color) + '"></span>' + CI.escapeHtml(item.name) + "</span>";
      }).join("") + "</div>";
    };
    const row = function (label, body) {
      return '<div class="makeup-row"><dt>' + label + "</dt><dd>" + body + "</dd></div>";
    };
    el.innerHTML = '<dl class="makeup-list">' +
      row("Alas bedak", CI.escapeHtml(makeup.foundation)) +
      row("Perona pipi", CI.escapeHtml(makeup.blush)) +
      row("Lipstik", chips(makeup.lipstick)) +
      row("Perona mata", chips(makeup.eyeshadow)) +
      row("Pensil mata", CI.escapeHtml(makeup.eyeliner)) +
      "</dl>";
  }

  function renderFashion(fashion) {
    const el = document.getElementById("fashion-content");
    if (!el || !fashion) return;
    const list = function (items) {
      return "<ul>" + (items || []).map(function (item) {
        return "<li>" + CI.escapeHtml(item) + "</li>";
      }).join("") + "</ul>";
    };
    const tags = (fashion.accessories || []).map(function (item) {
      return '<span class="chip-item">' + CI.escapeHtml(item) + "</span>";
    }).join("");
    el.innerHTML = '<div class="fashion-grid">' +
      '<div class="fashion-col"><h4>Kasual</h4>' + list(fashion.casual) + "</div>" +
      '<div class="fashion-col"><h4>Formal</h4>' + list(fashion.formal) + "</div>" +
      '<div class="fashion-col"><h4>Aksesori</h4><div class="chips">' + tags + "</div></div>" +
      "</div>";
  }

  function num(value) {
    return String(value == null ? "-" : value).replace(".", ",");
  }

  function renderResult(data) {
    const season = data.season || {};
    const skin = data.skin_color || { hsl: {} };
    const rule = (data.classification && data.classification.rule) || {};
    const scores = (data.classification && data.classification.scores) || {};

    const photo = document.getElementById("print-photo");
    const empty = document.getElementById("print-empty");
    if (photo && data.annotated_image) {
      photo.src = data.annotated_image;
      photo.hidden = false;
      if (empty) empty.hidden = true;
    }

    const faceNote = document.getElementById("print-face-note");
    if (faceNote) {
      faceNote.textContent = CI.t("result.face");
    }
    const boxNote = document.getElementById("print-box-note");
    if (boxNote) {
      const box = data.face_box;
      boxNote.textContent = box ? CI.t("result.box", { w: box.w, h: box.h }) : "";
    }

    const swatch = document.getElementById("skin-swatch");
    if (swatch) swatch.style.background = skin.hex || "#000";
    const hexEl = document.getElementById("skin-hex");
    if (hexEl) hexEl.textContent = (skin.hex || "").toUpperCase();
    const hslEl = document.getElementById("skin-hsl");
    if (hslEl && skin.hsl) {
      hslEl.textContent = "H " + num(skin.hsl.h) + "° · S " + num(skin.hsl.s) + "% · L " + num(skin.hsl.l) + "%";
    }

    const pixels = document.getElementById("m-pixels");
    if (pixels) {
      if (skin.fallback) {
        pixels.textContent = CI.t("result.pixelsAll");
      } else {
        pixels.textContent = skin.pixels == null ? "-" : Number(skin.pixels).toLocaleString("id-ID");
      }
    }
    const faceField = document.getElementById("m-face");
    if (faceField) {
      faceField.textContent = data.face_detected && data.face_box
        ? Math.round((data.face_box.w * data.face_box.h) / 1000) + "k px"
        : "tidak ada";
    }
    const warm = document.getElementById("m-warm");
    if (warm) {
      warm.textContent = rule.warm == null
        ? "-"
        : (rule.warm ? "hangat" : "dingin") + " · H " + num(rule.hue) + "°";
    }
    const lightEl = document.getElementById("m-light");
    if (lightEl) lightEl.textContent = lightText(data.lighting);

    const depth = document.getElementById("m-depth");
    if (depth) {
      depth.textContent = rule.light == null
        ? "-"
        : (rule.light ? "terang" : "gelap") + " · L " + num(rule.lightness) + "% (ambang " + rule.light_threshold + "%)";
    }

    const seasonEl = document.getElementById("result-season");
    if (seasonEl) seasonEl.textContent = season.name_id || "-";
    const typeEl = document.getElementById("result-type");
    if (typeEl) typeEl.textContent = season.type || "-";
    const koreanEl = document.getElementById("result-korean");
    if (koreanEl) koreanEl.textContent = season.korean_name || "";
    const descEl = document.getElementById("result-desc");
    if (descEl) descEl.textContent = season.description || "";
    const keywords = document.getElementById("result-keywords");
    if (keywords) {
      keywords.innerHTML = (season.keywords || []).map(function (word) {
        return "<li>" + CI.escapeHtml(word) + "</li>";
      }).join("");
    }

    const winner = data.classification && data.classification.winner;
    Object.keys(scores).forEach(function (key) {
      renderScore(key, scores[key], key === winner);
    });

    renderPalette("best-palette", season.best_colors);
    renderPalette("avoid-palette", season.avoid_colors);
    renderMakeup(season.makeup);
    renderFashion(season.fashion);

    state.data = data;
  }

  function showResult(data) {
    unlockResult();
    // Analisis baru = foto baru. Keluaran AI lama (dan penanda "sudah jalan")
    // harus dibuang, kalau tidak lembar ini menampilkan bacaan foto sebelumnya
    // sementara angkanya sudah berganti.
    state.aiRuns = {};
    ["advisor-out", "makeup-ai-out", "outfit-out", "celebrity-grid"].forEach(function (id) {
      const node = document.getElementById(id);
      if (node) node.innerHTML = "";
    });
    const status = document.getElementById("celebrity-status");
    if (status) status.textContent = "";
    renderResult(data);
    const skeleton = document.getElementById("result-skeleton");
    const content = document.getElementById("result-content");
    if (skeleton) skeleton.hidden = true;
    if (content) {
      content.hidden = false;
      content.classList.remove("is-revealed");
      void content.offsetWidth; // paksa reflow supaya animasi jalan lagi
      content.classList.add("is-revealed");
    }
    go("hasil");
    pushHash("hasil");

    if (window.AI_ENABLED) runAdvisor(true);
    loadCelebrities(true);
    if (window.Cam && window.Cam.stop) window.Cam.stop();
  }

  // ── Kalibrasi cahaya ────────────────────────────────────────────────────
  let lightState = { calibrated: false, gain: null, cct: null };

  function lightText(info) {
    const L = info || {};
    let text = L.calibrated
      ? CI.t("light.calibrated") + (L.cct ? " · " + Number(L.cct).toLocaleString(CI.i18n.current() === "id" ? "id-ID" : "en-GB") + " K" : "")
      : CI.t("light.none");
    // Kondisi cahaya adalah peringatan, bukan alasan menyembunyikan hasil.
    if (L.warning === "gelap") text += " · " + CI.t("light.dark");
    else if (L.warning === "terang") text += " · " + CI.t("light.bright");
    return text;
  }

  function renderLightStatus() {
    const status = document.getElementById("light-status");
    const reset = document.getElementById("btn-light-reset");
    if (!status) return;
    if (reset) reset.hidden = !lightState.calibrated;
    if (!lightState.calibrated) {
      status.textContent = CI.t("light.note");
      return;
    }
    const g = lightState.gain || {};
    const gains = [g.r, g.g, g.b].map(function (v) { return num(v); }).join(" / ");
    status.textContent = CI.t("status.light.on", {
      cct: lightState.cct ? Number(lightState.cct).toLocaleString("id-ID") : "-",
      gains: gains,
    });
  }

  function initLight() {
    const input = document.getElementById("file-light");
    const reset = document.getElementById("btn-light-reset");
    if (!input) return;

    input.addEventListener("change", async function () {
      const file = input.files && input.files[0];
      if (!file) return;
      const status = document.getElementById("light-status");
      if (status) status.textContent = CI.t("status.light.measuring");
      try {
        const info = await CI.calibrateLight(file);
        lightState = { calibrated: true, gain: info.gain, cct: info.cct };
        renderLightStatus();
        toast(CI.t("status.light.ok"), "ok", 2600);
      } catch (e) {
        if (status) status.textContent = e.message || CI.t("status.light.failed");
      } finally {
        input.value = "";
      }
    });

    if (reset) {
      reset.addEventListener("click", async function () {
        await CI.clearLight();
        lightState = { calibrated: false };
        renderLightStatus();
        toast(CI.t("status.light.cleared"), "ok", 2000);
      });
    }

    CI.lightState().then(function (info) {
      lightState = { calibrated: !!(info && info.calibrated), gain: info && info.gain, cct: info && info.cct };
      renderLightStatus();
    }).catch(function () { renderLightStatus(); });
  }

  function showSkeleton() {
    const skeleton = document.getElementById("result-skeleton");
    const content = document.getElementById("result-content");
    if (skeleton) skeleton.hidden = false;
    if (content) content.hidden = true;
    unlockResult();
    go("hasil");
  }

  // ── Panel AI ────────────────────────────────────────────────────────────
  function setAiLoading(out, text) {
    if (!out) return;
    out.innerHTML = '<div class="ai-loading"><span class="dots"><span></span><span></span><span></span></span>' +
      CI.escapeHtml(text) + "</div>";
  }

  function setAiText(out, text) {
    if (!out) return;
    out.innerHTML = '<div class="ai-card">' + CI.formatAiText(text) + "</div>";
  }

  function setAiError(out, text) {
    if (!out) return;
    out.innerHTML = '<div class="ai-card ai-error">' + CI.escapeHtml(text) + "</div>";
  }

  async function runAdvisor(auto) {
    const out = document.getElementById("advisor-out");
    if (!out) return;
    if (auto && state.aiRuns.advisor) return;
    state.aiRuns.advisor = true;
    setAiLoading(out, "Membaca foto dan paletmu…");
    try {
      const data = await CI.aiStyle();
      setAiText(out, data.result);
      const note = document.getElementById("advisor-note");
      if (note) note.textContent = CI.t("status.ai.auto", { model: data.model || "model" });
    } catch (error) {
      setAiError(out, error.message + " Tekan “Jalankan ulang bacaan gaya” untuk mencoba lagi.");
      state.aiRuns.advisor = false;
    }
  }

  async function runMakeup() {
    const out = document.getElementById("makeup-ai-out");
    const btn = document.getElementById("btn-makeup");
    if (btn) btn.disabled = true;
    setAiLoading(out, "Menyusun saran dandanan…");
    try {
      const data = await CI.aiMakeup();
      setAiText(out, data.result);
    } catch (error) {
      setAiError(out, error.message);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function runOutfit() {
    const out = document.getElementById("outfit-out");
    const btn = document.getElementById("btn-outfit");
    if (!state.outfitB64) {
      setAiError(out, "Pilih foto outfit dulu.");
      return;
    }
    if (btn) btn.disabled = true;
    setAiLoading(out, "Menilai outfit terhadap paletmu…");
    try {
      const data = await CI.aiOutfit(state.outfitB64);
      setAiText(out, data.result);
    } catch (error) {
      setAiError(out, error.message);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  // ── Selebriti ───────────────────────────────────────────────────────────
  function initials(name) {
    return String(name || "?").trim().split(/\s+/).slice(0, 2).map(function (part) {
      return part.charAt(0).toUpperCase();
    }).join("");
  }

  function celebCard(item) {
    const name = CI.escapeHtml(item.name);
    const origin = CI.escapeHtml(item.origin || "");
    const photo = CI.escapeHtml(item.photo_url || "");
    const credit = CI.escapeHtml(item.credit_url || "#");
    // Monogram selalu dirender di bawah foto: kalau foto gagal (404 Wikipedia)
    // kartu tetap utuh, bukan kotak kosong.
    return '<article class="celeb">' +
      '<div class="celeb-photo">' +
        '<span class="celeb-mono" aria-hidden="true">' + initials(item.name) + "</span>" +
        (photo ? '<img src="' + photo + '" alt="Foto ' + name + '" loading="lazy" onerror="this.remove()">' : "") +
      "</div>" +
      '<div class="celeb-meta"><span class="celeb-name">' + name + "</span>" +
        '<span class="celeb-origin">' + origin + "</span>" +
        '<a class="celeb-credit" href="' + credit + '" target="_blank" rel="noopener">Wikipedia</a>' +
      "</div></article>";
  }

  function celebSkeleton(count) {
    let html = "";
    for (let i = 0; i < count; i++) {
      html += '<article class="celeb is-skeleton"><div class="celeb-photo"></div>' +
        '<div class="celeb-meta"><span class="celeb-name">&nbsp;</span></div></article>';
    }
    return html;
  }

  async function loadCelebrities(auto) {
    const grid = document.getElementById("celebrity-grid");
    const status = document.getElementById("celebrity-status");
    if (!grid) return;

    const cached = state.data && state.data.season && state.data.season.celebrities;
    if (cached && cached.length) {
      grid.innerHTML = cached.map(celebCard).join("");
      if (status) status.textContent = CI.t("status.celeb.cached");
      return;
    }
    if (!window.AI_ENABLED) {
      grid.innerHTML = "";
      if (status) status.textContent = CI.t("status.celeb.empty");
      return;
    }
    if (auto && state.aiRuns.celebs) return;
    state.aiRuns.celebs = true;

    grid.innerHTML = celebSkeleton(4);
    if (status) status.textContent = CI.t("status.celeb.loading");
    try {
      const data = await CI.aiCelebrities();
      const list = (data.celebrities || []).filter(function (item) { return item && item.name; });
      if (!list.length) {
        grid.innerHTML = "";
        if (status) status.textContent = CI.t("status.celeb.invalid");
        state.aiRuns.celebs = false;
        return;
      }
      grid.innerHTML = list.map(celebCard).join("");
      if (status) status.textContent = CI.t("status.celeb.done");
    } catch (error) {
      grid.innerHTML = "";
      if (status) status.textContent = error.message;
      state.aiRuns.celebs = false;
    }
  }

  // ── Lembar (tab) ────────────────────────────────────────────────────────
  function initSheets() {
    $$(".sheet-tab").forEach(function (tab) {
      tab.addEventListener("click", function () {
        const name = tab.getAttribute("data-sheet");
        $$(".sheet-tab").forEach(function (other) {
          const active = other === tab;
          other.classList.toggle("is-active", active);
          other.setAttribute("aria-selected", active ? "true" : "false");
        });
        $$(".sheet-panel").forEach(function (panel) {
          panel.classList.toggle("is-active", panel.getAttribute("data-sheet-panel") === name);
        });
        if (name === "selebriti") loadCelebrities(false);
      });
    });
  }

  // ── PDF ─────────────────────────────────────────────────────────────────
  async function exportPdf() {
    const btn = document.getElementById("btn-pdf");
    const status = document.getElementById("pdf-status");
    if (btn) btn.disabled = true;
    if (status) status.textContent = CI.t("status.pdf.working");
    try {
      const res = await fetch("/api/export/pdf");
      if (!res.ok) {
        const data = await res.json().catch(function () { return {}; });
        throw new Error(data.error || "PDF gagal dibuat.");
      }
      const disposition = res.headers.get("Content-Disposition") || "";
      const match = disposition.match(/filename[^;=\n]*=((['"]).*?\2|[^;\n]*)/);
      const filename = match ? match[1].replace(/['"]/g, "") : "ColorInsight_hasil.pdf";
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      if (status) status.textContent = CI.t("status.pdf.done");
      toast("PDF terunduh: " + filename, "ok");
    } catch (error) {
      if (status) status.textContent = "";
      toast(error.message, "error");
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  // ── ColorAI ─────────────────────────────────────────────────────────────
  const CHAT_MAX_PAIRS = 8;
  const chatHistory = [];

  function appendChat(text, role) {
    const log = document.getElementById("chat-messages");
    if (!log) return null;
    const row = document.createElement("div");
    row.className = "chat-row " + role;
    const p = document.createElement("p");
    p.innerHTML = CI.formatAiText(text);
    row.appendChild(p);
    log.appendChild(row);
    log.scrollTop = log.scrollHeight;
    return row;
  }

  async function sendChat(event) {
    if (event) event.preventDefault();
    const input = document.getElementById("chat-input");
    const send = document.getElementById("chat-send");
    const message = ((input && input.value) || "").trim();
    if (!message) return;

    input.value = "";
    appendChat(message, "user");
    if (send) send.disabled = true;
    const thinking = appendChat("…", "ai");

    try {
      const result = await CI.aiChat(message, chatHistory);
      if (thinking) thinking.remove();
      appendChat(result.reply, "ai");
      if (!result.rejected) {
        chatHistory.push({ role: "user", content: message });
        chatHistory.push({ role: "model", content: result.reply });
        if (chatHistory.length > CHAT_MAX_PAIRS * 2) {
          chatHistory.splice(0, chatHistory.length - CHAT_MAX_PAIRS * 2);
        }
      }
    } catch (error) {
      if (thinking) thinking.remove();
      appendChat("Koneksi gagal: " + error.message, "ai");
    } finally {
      if (send) send.disabled = false;
      if (input) input.focus();
    }
  }

  function initChat() {
    const fab = document.getElementById("chat-fab");
    const panel = document.getElementById("chat-panel");
    const close = document.getElementById("chat-close");
    const form = document.getElementById("chat-form");
    if (!fab || !panel) return;

    const setOpen = function (open) {
      panel.hidden = !open;
      fab.setAttribute("aria-expanded", open ? "true" : "false");
      if (open) {
        const input = document.getElementById("chat-input");
        if (input) input.focus();
      }
    };

    fab.addEventListener("click", function () { setOpen(panel.hidden); });
    if (close) close.addEventListener("click", function () { setOpen(false); });
    if (form) form.addEventListener("submit", sendChat);
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && !panel.hidden) setOpen(false);
    });
  }

  // ── Inisialisasi ────────────────────────────────────────────────────────
  document.addEventListener("DOMContentLoaded", function () {
    if (CI.i18n) CI.i18n.init();
    initTheme();
    initNav();
    initSheets();
    initChat();
    initLight();

    const pdf = document.getElementById("btn-pdf");
    if (pdf) pdf.addEventListener("click", exportPdf);

    const advisor = document.getElementById("btn-advisor");
    if (advisor) advisor.addEventListener("click", function () { runAdvisor(false); });

    const makeup = document.getElementById("btn-makeup");
    if (makeup) makeup.addEventListener("click", runMakeup);

    const outfit = document.getElementById("btn-outfit");
    if (outfit) outfit.addEventListener("click", runOutfit);

    document.addEventListener("click", function (event) {
      const button = event.target.closest(".palet");
      if (!button) return;
      const hex = button.getAttribute("data-hex") || "";
      const name = button.getAttribute("data-name") || "";
      if (!navigator.clipboard) return;
      navigator.clipboard.writeText(hex).then(function () {
        toast(CI.t("status.copy", { name: name, hex: hex.toUpperCase() }), "ok", 2600);
      }).catch(function () {});
    });
  });

  window.App = {
    // Teks yang disusun JS (status, metrik) harus digambar ulang saat bahasa berganti.
    onLangChange: function () {
      renderLightStatus();
      if (state.data) renderResult(state.data);
    },
    go: go,
    toast: toast,
    showResult: showResult,
    showSkeleton: showSkeleton,
    unlockResult: unlockResult,
    loadCelebrities: loadCelebrities,
    pushHash: pushHash,
    state: state
  };
})();
