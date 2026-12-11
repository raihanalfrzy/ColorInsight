/**
 * ColorInsight — UI Utilitas
 * Includes: toast, confetti, theme toggle, mobile nav, ripple, animateCounter
 */

// ── Fungsi Global (harus bisa dipanggil dari camera.js) ───────────────────
function showToast(message, type = "info", duration = 3500) {
  let container = document.querySelector(".toast-container");
  if (!container) {
    container = Object.assign(document.createElement("div"), { className: "toast-container" });
    Object.assign(container.style, {
      position: "fixed", top: "24px", right: "24px",
      display: "flex", flexDirection: "column", gap: "10px",
      zIndex: "9999", pointerEvents: "none",
    });
    document.body.appendChild(container);
  }

  const icons  = { success: "✅", error: "❌", info: "ℹ️", warning: "⚠️" };
  const colors = {
    success: "rgba(100,200,120,0.15)", error: "rgba(220,80,80,0.15)",
    info: "rgba(201,125,110,0.15)", warning: "rgba(230,180,50,0.15)",
  };

  const toast = document.createElement("div");
  Object.assign(toast.style, {
    display: "flex", alignItems: "center", gap: "12px",
    padding: "14px 20px", background: colors[type] || colors.info,
    border: "1px solid rgba(255,255,255,0.1)", borderRadius: "12px",
    backdropFilter: "blur(20px)", fontFamily: "Outfit,sans-serif", fontSize: "0.9rem",
    color: "#f0ecf8", pointerEvents: "all", maxWidth: "340px",
    boxShadow: "0 8px 32px rgba(0,0,0,0.4)",
    animation: "toastIn 0.3s cubic-bezier(0.34,1.56,0.64,1)",
  });
  toast.innerHTML = `<span style="font-size:1.1rem;flex-shrink:0">${icons[type] || "ℹ️"}</span><span>${message}</span>`;

  if (!document.getElementById("toast-style")) {
    const s = Object.assign(document.createElement("style"), {
      id: "toast-style",
      textContent: `
        @keyframes toastIn  { from { transform: translateX(100%); opacity: 0 } to { transform: translateX(0); opacity: 1 } }
        @keyframes toastOut { from { transform: translateX(0);    opacity: 1 } to { transform: translateX(110%); opacity: 0 } }
      `,
    });
    document.head.appendChild(s);
  }

  container.appendChild(toast);
  setTimeout(() => {
    toast.style.animation = "toastOut 0.3s ease forwards";
    setTimeout(() => toast.remove(), 300);
  }, duration);
}

function copyToClipboard(hex, name) {
  navigator.clipboard.writeText(hex)
    .then(() => showToast(`${name} disalin ke clipboard`, "success"))
    .catch(() => {});
}

function spawnConfetti(color) {
  const canvas = Object.assign(document.createElement("canvas"), {
    style: "position:fixed;inset:0;pointer-events:none;z-index:9998",
    width: innerWidth, height: innerHeight,
  });
  document.body.appendChild(canvas);
  const ctx = canvas.getContext("2d");

  const particles = Array.from({ length: 80 }, () => ({
    x: Math.random() * canvas.width,
    y: Math.random() * -canvas.height,
    vx: (Math.random() - 0.5) * 3,
    vy: Math.random() * 4 + 2,
    size: Math.random() * 8 + 4,
    angle: Math.random() * Math.PI * 2,
    spin: (Math.random() - 0.5) * 0.1,
    col: [color, "#fff", "#f0ecf8", color + "88"][Math.floor(Math.random() * 4)],
    alpha: 1,
  }));

  let frame;
  (function animate() {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    particles.forEach(p => {
      p.x += p.vx; p.y += p.vy; p.angle += p.spin; p.alpha -= 0.008;
      if (p.alpha <= 0) return;
      ctx.save(); ctx.globalAlpha = p.alpha;
      ctx.translate(p.x, p.y); ctx.rotate(p.angle);
      ctx.fillStyle = p.col;
      ctx.fillRect(-p.size / 2, -p.size / 2, p.size, p.size);
      ctx.restore();
    });
    if (particles.some(p => p.alpha > 0)) frame = requestAnimationFrame(animate);
    else { cancelAnimationFrame(frame); canvas.remove(); }
  })();
}

// ── Inisialisasi UI setelah DOM siap ──────────────────────────────────────
document.addEventListener("DOMContentLoaded", () => {

  // Navbar scroll effect
  const navbar = document.getElementById("navbar");
  window.addEventListener("scroll", () => navbar?.classList.toggle("scrolled", scrollY > 40));

  // Animate on scroll
  const animateObserver = new IntersectionObserver((entries) => {
    entries.forEach((e, i) => {
      if (e.isIntersecting) {
        setTimeout(() => e.target.classList.add("visible"), i * 80);
        animateObserver.unobserve(e.target);
      }
    });
  }, { threshold: 0.12 });
  document.querySelectorAll(".animate-on-scroll").forEach(el => animateObserver.observe(el));

  // Tabs
  document.querySelectorAll("[data-tab-group]").forEach(group => {
    group.querySelectorAll(".tab-btn").forEach(btn => {
      btn.addEventListener("click", () => {
        group.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));
        group.querySelectorAll(".tab-panel").forEach(p => p.classList.remove("active"));
        btn.classList.add("active");
        group.querySelector(`[data-tab-panel="${btn.dataset.tab}"]`)?.classList.add("active");
      });
    });
  });

  // Smooth scroll
  document.querySelectorAll("a[href^='#']").forEach(a => {
    a.addEventListener("click", e => {
      const t = document.querySelector(a.getAttribute("href"));
      if (t) { e.preventDefault(); t.scrollIntoView({ behavior: "smooth" }); }
    });
  });

  // Chat Panel (FAB)
  const chatFab   = document.getElementById("chat-fab");
  const chatPanel = document.getElementById("chat-panel");
  const chatClose = document.getElementById("chat-close");
  chatFab?.addEventListener("click", () => {
    chatPanel?.classList.toggle("open");
    if (chatFab) chatFab.style.transform = chatPanel?.classList.contains("open") ? "scale(0.9) rotate(20deg)" : "";
  });
  chatClose?.addEventListener("click", () => {
    chatPanel?.classList.remove("open");
    if (chatFab) chatFab.style.transform = "";
  });

  // ── Theme Toggle ──────────────────────────────────────────────────────────
  initThemeToggle();

  // ── Mobile Nav ────────────────────────────────────────────────────────────
  initMobileNav();

  // ── Ripple Effect on all buttons ─────────────────────────────────────────
  addRippleEffect();

}); // end DOMContentLoaded

// ── Theme Toggle ──────────────────────────────────────────────────────────
function initThemeToggle() {
  const btn = document.getElementById("theme-toggle");
  if (!btn) return;

  // Restore saved theme
  const saved = localStorage.getItem("ci-theme") || "dark";
  applyTheme(saved);

  btn.addEventListener("click", () => {
    const current = document.documentElement.getAttribute("data-theme") || "dark";
    const next = current === "dark" ? "light" : "dark";
    applyTheme(next);
    localStorage.setItem("ci-theme", next);

    // Micro-animation: rotate + scale
    btn.style.transform = "scale(0.85) rotate(20deg)";
    setTimeout(() => { btn.style.transform = ""; }, 200);

    showToast(
      next === "light" ? "☀️ Mode terang diaktifkan" : "🌙 Mode gelap diaktifkan",
      "info", 2000
    );
  });
}

function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
}

// ── Mobile Nav ────────────────────────────────────────────────────────────
function initMobileNav() {
  const hamburger = document.getElementById("nav-hamburger");
  const mobileNav = document.getElementById("mobile-nav");
  if (!hamburger || !mobileNav) return;

  hamburger.addEventListener("click", () => {
    const isOpen = mobileNav.classList.contains("open");
    if (isOpen) {
      closeMobileNav();
    } else {
      mobileNav.classList.add("open");
      hamburger.classList.add("open");
      document.body.style.overflow = "hidden";
    }
  });

  // Close on Escape key
  document.addEventListener("keydown", e => {
    if (e.key === "Escape") closeMobileNav();
  });
}

function closeMobileNav() {
  const hamburger = document.getElementById("nav-hamburger");
  const mobileNav = document.getElementById("mobile-nav");
  mobileNav?.classList.remove("open");
  hamburger?.classList.remove("open");
  document.body.style.overflow = "";
}

// Unlock mobile hasil link too when result is available
const _origUnlockResult = window.unlockResultPage;
window.unlockMobileNav = function() {
  const mobileHasil = document.getElementById("mobile-nav-hasil");
  if (mobileHasil) {
    mobileHasil.style.opacity = "";
    mobileHasil.style.pointerEvents = "";
  }
};

// ── Ripple Effect ─────────────────────────────────────────────────────────
function addRippleEffect() {
  document.querySelectorAll(".btn, .btn-cam").forEach(btn => {
    btn.addEventListener("pointerdown", function(e) {
      const rect = this.getBoundingClientRect();
      const size = Math.max(rect.width, rect.height) * 2;
      const x = e.clientX - rect.left - size / 2;
      const y = e.clientY - rect.top  - size / 2;

      const ripple = document.createElement("span");
      ripple.className = "ripple";
      Object.assign(ripple.style, {
        width: size + "px",
        height: size + "px",
        left: x + "px",
        top: y + "px",
      });

      this.appendChild(ripple);
      setTimeout(() => ripple.remove(), 600);
    });
  });

  // Also attach to dynamically created buttons after a short delay
  setTimeout(() => {
    document.querySelectorAll(".btn, .btn-cam").forEach(btn => {
      if (btn._rippleAttached) return;
      btn._rippleAttached = true;
      btn.addEventListener("pointerdown", function(e) {
        const rect = this.getBoundingClientRect();
        const size = Math.max(rect.width, rect.height) * 2;
        const x = e.clientX - rect.left - size / 2;
        const y = e.clientY - rect.top  - size / 2;
        const ripple = document.createElement("span");
        ripple.className = "ripple";
        Object.assign(ripple.style, {
          width: size + "px", height: size + "px",
          left: x + "px", top: y + "px",
        });
        this.appendChild(ripple);
        setTimeout(() => ripple.remove(), 600);
      });
    });
  }, 1500);
}

// ── Animate Counter ───────────────────────────────────────────────────────
/**
 * Animate a number from 0 to target value in an element.
 * @param {HTMLElement} el - The element whose textContent to animate
 * @param {number} target - Target number (e.g. 85 for "85%")
 * @param {string} suffix - Suffix to append (e.g. "%")
 * @param {number} duration - Animation duration in ms
 */
function animateCounter(el, target, suffix = "%", duration = 1200) {
  if (!el) return;
  const start = performance.now();
  const startVal = 0;

  function update(now) {
    const elapsed = now - start;
    const progress = Math.min(elapsed / duration, 1);
    // Ease out cubic
    const eased = 1 - Math.pow(1 - progress, 3);
    const current = Math.round(startVal + (target - startVal) * eased);
    el.textContent = current + suffix;
    if (progress < 1) requestAnimationFrame(update);
  }

  requestAnimationFrame(update);
}
