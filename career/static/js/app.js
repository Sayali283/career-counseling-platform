(function () {
  const html = document.documentElement;
  const savedTheme = localStorage.getItem("cc_theme") || "dark";
  html.setAttribute("data-theme", savedTheme);
  html.setAttribute("data-bs-theme", savedTheme);

  window.getCsrfToken = function () {
    const tokenInput = document.querySelector("[name=csrfmiddlewaretoken]");
    if (tokenInput && tokenInput.value) return tokenInput.value;
    const cookie = document.cookie.split("; ").find((row) => row.startsWith("csrftoken="));
    return cookie ? decodeURIComponent(cookie.split("=")[1]) : "";
  };

  document.addEventListener("DOMContentLoaded", function () {
    const sidebar = document.getElementById("sidebar");
    const backdrop = document.getElementById("sidebarBackdrop");
    const menuToggle = document.getElementById("menuToggle");
    const themeToggle = document.getElementById("themeToggle");
    const themeIcon = document.getElementById("themeIcon");

    function syncThemeIcon(theme) {
      if (!themeIcon) return;
      themeIcon.className = theme === "dark" ? "fas fa-sun" : "fas fa-moon";
    }
    syncThemeIcon(savedTheme);

    if (themeToggle) {
      themeToggle.addEventListener("click", () => {
        const next = html.getAttribute("data-theme") === "dark" ? "light" : "dark";
        html.setAttribute("data-theme", next);
        html.setAttribute("data-bs-theme", next);
        localStorage.setItem("cc_theme", next);
        syncThemeIcon(next);
      });
    }

    function toggleSidebar(forceState) {
      if (!sidebar) return;
      const open = typeof forceState === "boolean" ? forceState : !sidebar.classList.contains("active");
      sidebar.classList.toggle("active", open);
      if (backdrop) backdrop.classList.toggle("active", open);
    }

    if (menuToggle) {
      menuToggle.addEventListener("click", () => toggleSidebar());
    }
    if (backdrop) {
      backdrop.addEventListener("click", () => toggleSidebar(false));
    }

    // Highlight active nav item
    const currentPath = window.location.pathname;
    document.querySelectorAll(".sidebar .nav-link[href]").forEach((link) => {
      const href = link.getAttribute("href");
      if (href && (href === currentPath || (href !== "/" && currentPath.startsWith(href)))) {
        link.classList.add("active");
      }
      link.addEventListener("click", () => {
        if (window.innerWidth < 992) toggleSidebar(false);
      });
    });

    // Animated KPI count-up
    document.querySelectorAll("[data-count-to]").forEach((el) => {
      const target = parseInt(el.getAttribute("data-count-to"), 10);
      if (Number.isNaN(target) || target <= 0) return;
      const suffix = el.getAttribute("data-count-suffix") || "";
      let current = 0;
      const step = Math.max(1, Math.ceil(target / 24));
      const timer = setInterval(() => {
        current = Math.min(target, current + step);
        el.textContent = current + suffix;
        if (current >= target) clearInterval(timer);
      }, 20);
    });

    // Auto-dismiss flash alerts after 5 seconds
    document.querySelectorAll(".auto-dismiss-alert").forEach((alertEl) => {
      setTimeout(() => {
        if (window.bootstrap && bootstrap.Alert) {
          bootstrap.Alert.getOrCreateInstance(alertEl).close();
        }
      }, 5000);
    });
  });
})();
