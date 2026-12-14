/**
 * PrepMate Theme Switcher (Light Mode & Black/Emerald Dark Mode)
 * Persists preference across refreshes and syncs with user profile when logged in.
 */

(function () {
  const STORAGE_KEY = "prepmate_theme";

  function applyTheme(theme) {
    const valid = theme === "light" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", valid);
    localStorage.setItem(STORAGE_KEY, valid);

    document.querySelectorAll("[data-theme-label]").forEach((el) => {
      el.textContent = valid === "dark" ? "Dark Mode" : "Light Mode";
    });
    document.querySelectorAll("[data-theme-icon]").forEach((icon) => {
      icon.setAttribute("data-lucide", valid === "dark" ? "sun" : "moon");
    });

    if (window.lucide && typeof window.lucide.createIcons === "function") {
      window.lucide.createIcons();
    }

    window.dispatchEvent(new CustomEvent("prepmate:theme-changed", { detail: { theme: valid } }));
  }

  async function toggleTheme() {
    const current = document.documentElement.getAttribute("data-theme") || "dark";
    const next = current === "dark" ? "light" : "dark";
    applyTheme(next);

    // Sync to server profile silently if user is authenticated
    if (document.body.dataset.authenticated === "true") {
      try {
        await fetch("/api/profile", {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ preferred_theme: next }),
        });
      } catch (_) {
        // Non-blocking
      }
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    const saved = localStorage.getItem(STORAGE_KEY) || document.documentElement.getAttribute("data-theme") || "dark";
    applyTheme(saved);

    document.querySelectorAll("[data-theme-toggle]").forEach((btn) => {
      btn.addEventListener("click", toggleTheme);
    });
  });

  window.PrepMateTheme = { applyTheme, toggleTheme };
})();
