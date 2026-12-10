(function () {
  const ICON_SVG = {
    sun: '<svg class="i" viewBox="0 0 24 24"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.5 1.5M17.5 17.5L19 19M5 19l1.5-1.5M17.5 6.5L19 5"/></svg>',
    moon: '<svg class="i" viewBox="0 0 24 24"><path d="M21 13A9 9 0 1111 3a7 7 0 0010 10z"/></svg>'
  };

  function getPreferredTheme() {
    let theme = window.matchMedia && window.matchMedia("(prefers-color-scheme:dark)").matches ? "dark" : "light";
    try {
      theme = localStorage.getItem("pm-theme") || theme;
    } catch (e) {}
    return theme === "dark" ? "dark" : "light";
  }

  function applyTheme(t) {
    document.documentElement.setAttribute("data-theme", t);
    const btn = document.getElementById("themeBtn");
    if (btn) {
      btn.innerHTML = t === "dark" ? ICON_SVG.sun : ICON_SVG.moon;
    }
  }

  let currentTheme = getPreferredTheme();
  applyTheme(currentTheme);

  window.getCsrfToken = function () {
    const tokenInput = document.querySelector("[name=csrfmiddlewaretoken]");
    if (tokenInput && tokenInput.value) return tokenInput.value;
    const cookie = document.cookie.split("; ").find((r) => r.startsWith("csrftoken="));
    return cookie ? decodeURIComponent(cookie.split("=")[1]) : "";
  };

  window.pmEsc = function (s) {
    return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  };

  window.pmToast = function (text) {
    const el = document.getElementById("toast");
    if (!el) return;
    el.textContent = text;
    el.classList.add("show");
    clearTimeout(window.pmToast._t);
    window.pmToast._t = setTimeout(() => el.classList.remove("show"), 2200);
  };

  window.pmPlacePill = function (segEl) {
    if (!segEl || !segEl.isConnected) return;
    const active = segEl.querySelector(".on");
    const pill = segEl.querySelector(".pill");
    if (!active || !pill) return;
    pill.style.width = active.offsetWidth + "px";
    pill.style.transform = `translateX(${active.offsetLeft}px)`;
  };

  window.pmInitSegs = function (root) {
    const scope = root || document;
    scope.querySelectorAll(".seg").forEach((segEl) => {
      if (segEl.dataset.pmBound) {
        window.pmPlacePill(segEl);
        return;
      }
      segEl.dataset.pmBound = "1";
      segEl.querySelectorAll("button, a").forEach((btn) => {
        btn.addEventListener("click", () => {
          segEl.querySelector(".on")?.classList.remove("on");
          btn.classList.add("on");
          window.pmPlacePill(segEl);
        });
      });
      requestAnimationFrame(() => requestAnimationFrame(() => window.pmPlacePill(segEl)));
      window.addEventListener("resize", () => window.pmPlacePill(segEl));
    });
  };

  function moveNavInd() {
    const nav = document.getElementById("nav");
    const ind = document.getElementById("navInd");
    if (!nav || !ind) return;
    const items = Array.from(nav.querySelectorAll("a[data-nav], button[data-nav]"));
    let idx = items.findIndex((el) => el.getAttribute("aria-current") === "page");
    if (idx < 0) idx = 0;
    ind.style.transition = "none";
    ind.style.transform = `translateY(${idx * 48}px)`;
    requestAnimationFrame(() => {
      ind.style.transition = "";
    });
  }

  function initDashFx() {
    const reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion:reduce)").matches;
    const banner = document.querySelector(".banner");
    const rotEl = document.querySelector(".rot");
    if (rotEl && !reduce) {
      const words = ["Web Developers", "Data Scientists", "Security Analysts", "UI/UX Designers", "Cloud Engineers", "AI Engineers"];
      let idx = 0;
      setInterval(() => {
        rotEl.classList.add("out");
        setTimeout(() => {
          idx = (idx + 1) % words.length;
          rotEl.textContent = words[idx];
          rotEl.classList.remove("out");
        }, 280);
      }, 2400);
    }

    document.querySelectorAll("[data-count]").forEach((el) => {
      const target = parseInt(el.getAttribute("data-count"), 10);
      if (reduce || Number.isNaN(target)) return;
      const t0 = performance.now();
      const tick = (now) => {
        const p = Math.min(1, (now - t0) / 900);
        el.textContent = String(Math.round(target * (1 - Math.pow(1 - p, 3))));
        if (p < 1) requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    });

    if (banner && !reduce) {
      banner.addEventListener("pointermove", (e) => {
        const r = banner.getBoundingClientRect();
        banner.style.setProperty("--mx", ((e.clientX - r.left) / r.width - 0.5).toFixed(2));
        banner.style.setProperty("--my", ((e.clientY - r.top) / r.height - 0.5).toFixed(2));
      });
      banner.addEventListener("pointerleave", () => {
        banner.style.setProperty("--mx", "0");
        banner.style.setProperty("--my", "0");
      });
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    applyTheme(currentTheme);
    const themeBtn = document.getElementById("themeBtn");
    if (themeBtn) {
      themeBtn.addEventListener("click", () => {
        currentTheme = currentTheme === "dark" ? "light" : "dark";
        applyTheme(currentTheme);
        try {
          localStorage.setItem("pm-theme", currentTheme);
        } catch (e) {}
      });
    }

    moveNavInd();
    window.pmInitSegs(document);
    initDashFx();

    const menuBtn = document.getElementById("menuBtn");
    const backdrop = document.getElementById("sideBackdrop");
    const mobileDrawer = document.getElementById("mobileQuickDrawer");
    const drawerLinks = document.querySelectorAll("#mobileQuickDrawer a");
    const isCompactViewport = () => window.innerWidth <= 1024;

    function closeMobileDrawer() {
      document.body.classList.remove("side-open");
      if (backdrop) backdrop.classList.remove("show");
      if (mobileDrawer) {
        mobileDrawer.classList.remove("show");
        mobileDrawer.setAttribute("aria-hidden", "true");
      }
      if (menuBtn && isCompactViewport()) {
        menuBtn.setAttribute("aria-expanded", "false");
      }
    }

    function syncMenuAria() {
      if (!menuBtn) return;
      if (isCompactViewport()) {
        menuBtn.setAttribute("aria-expanded", String(document.body.classList.contains("side-open")));
      } else {
        closeMobileDrawer();
        menuBtn.setAttribute("aria-expanded", String(!document.documentElement.classList.contains("pm-side-collapsed")));
      }
    }
    syncMenuAria();

    if (menuBtn) {
      menuBtn.addEventListener("click", () => {
        if (isCompactViewport()) {
          const opening = !document.body.classList.contains("side-open");
          document.body.classList.toggle("side-open", opening);
          if (backdrop) backdrop.classList.toggle("show", opening);
          if (mobileDrawer) {
            mobileDrawer.classList.toggle("show", opening);
            mobileDrawer.setAttribute("aria-hidden", String(!opening));
          }
          menuBtn.setAttribute("aria-expanded", String(opening));
        } else {
          const collapsed = document.documentElement.classList.toggle("pm-side-collapsed");
          try {
            localStorage.setItem("pm-side", collapsed ? "closed" : "open");
          } catch (e) {}
          menuBtn.setAttribute("aria-expanded", String(!collapsed));
          setTimeout(() => document.querySelectorAll(".seg").forEach((s) => window.pmPlacePill(s)), 300);
        }
      });
    }

    if (backdrop) {
      backdrop.addEventListener("click", closeMobileDrawer);
    }
    drawerLinks.forEach((link) => {
      link.addEventListener("click", () => {
        if (isCompactViewport()) closeMobileDrawer();
      });
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") closeMobileDrawer();
    });
    window.addEventListener("resize", syncMenuAria);

    const searchInput = document.getElementById("q");
    if (searchInput) {
      searchInput.addEventListener("input", () => {
        if (typeof window.pmOnSearch === "function") {
          window.pmOnSearch(searchInput.value);
        }
      });
      searchInput.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && typeof window.pmOnSearch !== "function") {
          const val = searchInput.value.trim();
          const domainsUrl = searchInput.getAttribute("data-domains-url") || "/domains/";
          window.location.href = val ? `${domainsUrl}?q=${encodeURIComponent(val)}` : domainsUrl;
        }
      });
    }

    document.querySelectorAll(".pm-alert[data-autodismiss]").forEach((alertEl) => {
      setTimeout(() => alertEl.remove(), 5000);
    });
  });
})();
