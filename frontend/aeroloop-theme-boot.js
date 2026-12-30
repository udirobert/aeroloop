(function () {
  'use strict';

  const storageKey = 'aeroloop-theme';
  const legacyKeys = ['aeroloop-dash-theme', 'aeroloop-east-africa-theme'];

  function normalize(theme) {
    if (theme === 'dark' || theme === 'night') return 'dark';
    if (theme === 'light' || theme === 'day') return 'light';
    return null;
  }

  function systemTheme() {
    return matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
  }

  function readStoredTheme() {
    try {
      const shared = normalize(localStorage.getItem(storageKey));
      if (shared) return { theme: shared, legacy: false };
      for (const key of legacyKeys) {
        const legacy = normalize(localStorage.getItem(key));
        if (legacy) return { theme: legacy, legacy: true };
      }
    } catch (e) {}
    return { theme: null, legacy: false };
  }

  const queryTheme = normalize(new URLSearchParams(location.search).get('theme'));
  const stored = readStoredTheme();
  const followSystem = !queryTheme && !stored.theme;
  let theme = queryTheme || stored.theme || systemTheme();

  function paint() {
    document.body.dataset.theme = theme;
    document.documentElement.style.colorScheme = theme;
  }

  function persist() {
    try { localStorage.setItem(storageKey, theme); } catch (e) {}
  }

  function syncControls() {
    const opposite = theme === 'dark' ? 'light' : 'dark';
    document.querySelectorAll('.theme-toggle').forEach(button => {
      button.textContent = theme === 'dark' ? 'Dark' : 'Light';
      button.title = `Switch to ${opposite} theme`;
      button.setAttribute('aria-label', `Switch to ${opposite} theme`);
      button.setAttribute('aria-pressed', theme === 'dark' ? 'true' : 'false');
    });
  }

  function notify() {
    syncControls();
    document.dispatchEvent(new CustomEvent('aeroloop:themechange', { detail: { theme }, bubbles: true }));
  }

  function setTheme(next, options = {}) {
    const normalized = normalize(next);
    if (!normalized) return;
    theme = normalized;
    paint();
    if (options.persist !== false) persist();
    if (options.notify !== false) notify();
  }

  window.__aeroloopTheme = {
    get: () => theme,
    set: next => setTheme(next),
    toggle: () => setTheme(theme === 'dark' ? 'light' : 'dark')
  };

  paint();
  if (stored.legacy) persist();

  function bindControls() {
    document.querySelectorAll('.theme-toggle').forEach(button => {
      if (button.dataset.themeBound) return;
      button.dataset.themeBound = 'true';
      button.addEventListener('click', () => window.__aeroloopTheme.toggle());
    });
    syncControls();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', bindControls);
  } else {
    bindControls();
  }

  if (followSystem) {
    matchMedia('(prefers-color-scheme: dark)').addEventListener('change', event => {
      setTheme(event.matches ? 'dark' : 'light', { persist: false });
    });
  }
})();
