(() => {
  const root = document.documentElement;
  const system = window.matchMedia("(prefers-color-scheme: light)");
  const saved = () => {
    try {
      const value = localStorage.getItem("theme");
      return value === "light" || value === "dark" ? value : null;
    } catch {
      return null;
    }
  };
  let theme = saved() || (system.matches ? "light" : "dark");
  const label = () => {
    const button = document.getElementById("theme");
    if (button) button.textContent = theme === "light" ? "Dark theme" : "Light theme";
  };
  const apply = (next) => {
    theme = next;
    root.dataset.theme = theme;
    document.querySelector('meta[name="theme-color"]').content = theme === "light" ? "#f7f7fa" : "#060608";
    label();
    window.dispatchEvent(new Event("themechange"));
  };
  apply(theme);
  document.addEventListener("DOMContentLoaded", () => {
    label();
    document.getElementById("theme").addEventListener("click", () => {
      apply(theme === "light" ? "dark" : "light");
      try {
        localStorage.setItem("theme", theme);
      } catch {}
    });
  });
  system.addEventListener("change", () => { if (!saved()) apply(system.matches ? "light" : "dark"); });
  window.addEventListener("storage", (event) => { if (event.key === "theme" && saved()) apply(saved()); });
})();
