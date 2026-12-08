// roadmap.js
AOS.init();

// Modal Logic
document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll(".roadmap-content").forEach(el => {
    el.addEventListener("click", () => {
      let modalId = el.getAttribute("data-modal");
      document.getElementById(modalId).style.display = "block";
    });
  });

  document.querySelectorAll(".close").forEach(el => {
    el.addEventListener("click", () => {
      el.closest(".modal").style.display = "none";
    });
  });

  window.onclick = function(event) {
    if (event.target.classList.contains("modal")) {
      event.target.style.display = "none";
    }
  };
});
