function applyTheme(theme) {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem('volleyScoutTheme', theme);
    const button = document.querySelector('#themeToggle');
    if (button) {
        button.textContent = theme === 'dark' ? '☀️ Tema chiaro' : '🌙 Tema scuro';
    }
}

function toggleTheme() {
    const current = document.documentElement.dataset.theme || 'light';
    applyTheme(current === 'dark' ? 'light' : 'dark');
}

(function initTheme() {
    const saved = localStorage.getItem('volleyScoutTheme');
    const preferred = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
    applyTheme(saved || preferred);
})();

/* Bridge older scout.js calls to the current renderer while the bundled
   scout.js script loads; the getter resolves the implementation at call time. */
if (!Object.prototype.hasOwnProperty.call(window, 'render')) {
    Object.defineProperty(window, 'render', {
        configurable: true,
        get() {
            return window.renderState || window.renderAll;
        },
        set(renderer) {
            Object.defineProperty(window, 'render', {
                configurable: true,
                writable: true,
                value: renderer
            });
        }
    });
}
