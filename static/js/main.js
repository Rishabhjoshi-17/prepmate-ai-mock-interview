/**
 * Shared PrepMate UI utilities: API wrapper, toast alerts, logout, and sidebar toggle.
 */

window.PrepMate = {
  showToast(message, type = "success") {
    let container = document.getElementById("toast-container");
    if (!container) {
      container = document.createElement("div");
      container.id = "toast-container";
      container.className = "toast-container";
      document.body.appendChild(container);
    }

    const toast = document.createElement("div");
    toast.className = `toast ${type}`;
    const span = document.createElement("span");
    span.textContent = message;
    const closeBtn = document.createElement("button");
    closeBtn.className = "btn-sm btn-secondary";
    closeBtn.style.padding = "0.15rem 0.45rem";
    closeBtn.textContent = "×";
    closeBtn.onclick = () => toast.remove();

    toast.appendChild(span);
    toast.appendChild(closeBtn);
    container.appendChild(toast);

    setTimeout(() => {
      if (toast.parentNode) toast.remove();
    }, 4500);
  },

  async apiFetch(url, options = {}) {
    const config = {
      headers: {
        "Content-Type": "application/json",
        ...(options.headers || {}),
      },
      ...options,
    };
    const response = await fetch(url, config);
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.error || `Request failed (${response.status})`);
    }
    return data;
  },

  getChartColors() {
    const styles = getComputedStyle(document.documentElement);
    return {
      accent: styles.getPropertyValue("--accent").trim() || "#3b82f6",
      accentSoft: styles.getPropertyValue("--accent-soft").trim() || "rgba(59,130,246,0.15)",
      warning: styles.getPropertyValue("--warning").trim() || "#f59e0b",
      danger: styles.getPropertyValue("--danger").trim() || "#f87171",
      grid: styles.getPropertyValue("--chart-grid").trim() || "rgba(148,163,184,0.2)",
      tick: styles.getPropertyValue("--chart-tick").trim() || "#94a3a0",
      text: styles.getPropertyValue("--text-primary").trim() || "#f1f5f9",
    };
  },

  escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text == null ? "" : String(text);
    return div.innerHTML;
  },
};

document.addEventListener("DOMContentLoaded", () => {
  if (window.lucide && typeof window.lucide.createIcons === "function") {
    window.lucide.createIcons();
  }

  const sidebar = document.getElementById("app-sidebar");
  const menuBtn = document.getElementById("mobile-menu-toggle");
  if (menuBtn && sidebar) {
    menuBtn.addEventListener("click", () => sidebar.classList.toggle("open"));
  }

  document.querySelectorAll("[data-logout-btn]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        await PrepMate.apiFetch("/api/logout", { method: "POST" });
        window.location.href = "/login";
      } catch (err) {
        PrepMate.showToast(err.message, "error");
      }
    });
  });
});
