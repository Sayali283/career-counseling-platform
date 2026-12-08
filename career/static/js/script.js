document.addEventListener("DOMContentLoaded", function () {
    const themeToggle = document.getElementById("theme-toggle");
    if (themeToggle) {
        const currentTheme = localStorage.getItem("theme") || "light";
        document.body.classList.toggle("dark-mode", currentTheme === "dark");
        themeToggle.classList.toggle("fa-sun", currentTheme === "light");
        themeToggle.classList.toggle("fa-moon", currentTheme === "dark");

        themeToggle.addEventListener("click", () => {
            const isDark = document.body.classList.toggle("dark-mode");
            localStorage.setItem("theme", isDark ? "dark" : "light");
            themeToggle.classList.toggle("fa-sun", !isDark);
            themeToggle.classList.toggle("fa-moon", isDark);
        });
    }

    const domainButtons = document.querySelectorAll(".domain-btn");
    domainButtons.forEach((btn, index) => {
        btn.style.animationDelay = `${index * 0.1}s`;
    });
});
