/* Tema değiştirici (varsayılan: koyu tema) */
(function () {
  const STORAGE_KEY = "theme";
  const THEMES = { dark: "dark", light: "light" };

  function getStoredTheme() {
    try {
      const v = localStorage.getItem(STORAGE_KEY);
      return v === THEMES.light ? THEMES.light : THEMES.dark;
    } catch (_) {
      return THEMES.dark;
    }
  }

  function storeTheme(theme) {
    try {
      localStorage.setItem(STORAGE_KEY, theme);
    } catch (_) {
      // localStorage devre dışı olabilir; sessizce geç.
    }
  }

  function applyTheme(theme) {
    document.documentElement.dataset.theme = theme;
    updateToggleButton(theme);
  }

  function emojiForTheme(theme) {
    // Butonda, geçileceği tema ikonunu göster.
    return theme === THEMES.dark ? "🌙" : "☀️";
  }

  function updateToggleButton(theme) {
    const btn = document.getElementById("themeToggle");
    if (!btn) return;

    btn.textContent = emojiForTheme(theme);
    btn.setAttribute("aria-label", theme === THEMES.dark ? "Açık tema" : "Koyu tema");

    // Bootstrap buton sınıfları varsa kontrastı koru.
    if (btn.classList.contains("btn")) {
      btn.classList.toggle("btn-outline-light", theme === THEMES.dark);
      btn.classList.toggle("btn-outline-dark", theme !== THEMES.dark);
    }
  }

  function toggleTheme() {
    const current = document.documentElement.dataset.theme === THEMES.light ? THEMES.light : THEMES.dark;
    const next = current === THEMES.dark ? THEMES.light : THEMES.dark;
    storeTheme(next);
    applyTheme(next);
  }

  function ensureDashboardToggleButton() {
    // React panel sayfalarında butonu mümkünse üst başlığa enjekte et.
    const header = document.querySelector(".dashboard-header");
    if (!header) return;

    const host = header.querySelector(".user-info-header") || header;
    if (!host) return;

    if (document.getElementById("themeToggle")) return;

    const btn = document.createElement("button");
    btn.type = "button";
    btn.id = "themeToggle";
    btn.className = "theme-toggle-btn";
    btn.addEventListener("click", toggleTheme);

    host.insertBefore(btn, host.firstChild);
    updateToggleButton(document.documentElement.dataset.theme || THEMES.dark);
  }

  function ensureBootstrapToggleButton() {
    // Base template'te buton DOM'da var; sadece click olayını bağla.
    const btn = document.getElementById("themeToggle");
    if (!btn) return;
    if (btn.dataset.bound === "1") return;
    btn.dataset.bound = "1";
    btn.addEventListener("click", toggleTheme);
    updateToggleButton(document.documentElement.dataset.theme || THEMES.dark);
  }

  // Sayfa başındaki inline script yoksa da temayı uygula.
  applyTheme(getStoredTheme());

  function tick() {
    ensureBootstrapToggleButton();
    ensureDashboardToggleButton();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", tick);
  } else {
    tick();
  }

  // React sayfalarda sonradan render olabildiği için DOM değişimlerini izle.
  const obs = new MutationObserver(function () {
    tick();
  });

  try {
    obs.observe(document.documentElement, { childList: true, subtree: true });
  } catch (_) {
    // Bazı ortamlarda observe başarısız olabilir; sessizce geç.
  }
})();
