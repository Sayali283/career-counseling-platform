document.addEventListener("DOMContentLoaded", function () {
    const sidebar = document.getElementById("sidebar");
    const toggle = document.getElementById("menuToggle");
    const navLinks = document.querySelectorAll(".sidebar .nav-link");

    if (toggle && sidebar) {
        toggle.addEventListener("click", () => {
            sidebar.classList.toggle("active");
        });
    }

    const currentPath = window.location.pathname;
    navLinks.forEach((link) => {
        if (link.getAttribute("href") === currentPath) {
            link.classList.add("active");
        }
        if (window.innerWidth <= 768 && sidebar) {
            link.addEventListener("click", () => {
                sidebar.classList.remove("active");
            });
        }
    });
});
