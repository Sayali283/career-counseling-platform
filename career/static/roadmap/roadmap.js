// roadmap.js
document.addEventListener("DOMContentLoaded", () => {
  if (window.AOS) AOS.init();

  document.querySelectorAll(".roadmap-content").forEach(el => {
    el.addEventListener("click", () => {
      const modalId = el.getAttribute("data-modal");
      const modal = document.getElementById(modalId);
      if (modal) modal.style.display = "block";
    });
  });

  document.querySelectorAll(".modal .close").forEach(el => {
    el.addEventListener("click", () => {
      const modal = el.closest(".modal");
      if (modal) modal.style.display = "none";
    });
  });

  window.addEventListener("click", (event) => {
    if (event.target.classList?.contains("modal")) {
      event.target.style.display = "none";
    }
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      document.querySelectorAll(".modal").forEach((m) => {
        if (m.style.display === "block") m.style.display = "none";
      });
    }
  });
});
