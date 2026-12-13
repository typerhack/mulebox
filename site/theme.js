// Run before the stylesheets so the first paint uses the shared preference.
(() => {
  const key = 'mulebox-theme';
  const system = matchMedia('(prefers-color-scheme: dark)');
  const root = document.documentElement;
  const next = { system: 'light', light: 'dark', dark: 'system' };
  let choice;
  try { choice = localStorage.getItem(key); } catch { /* Storage may be disabled. */ }

  function apply() {
    if (choice !== 'dark' && choice !== 'light') choice = 'system';
    const theme = choice === 'system' ? (system.matches ? 'dark' : 'light') : choice;
    root.dataset.theme = theme;
    root.style.colorScheme = theme;
    const button = document.getElementById('theme-toggle');
    if (!button) return;
    button.dataset.choice = choice;
    button.title = `Current theme is ${choice}. Switch to ${next[choice]}.`;
    button.setAttribute('aria-label', button.title);
    for (const img of document.querySelectorAll('img[data-light][data-dark]')) {
      const src = img.dataset[theme];
      const link = img.closest('a');
      if (link && [img.dataset.light, img.dataset.dark].includes(link.getAttribute('href'))) {
        link.href = src;
      }
      if (img.getAttribute('src') !== src) img.src = src;
    }
    document.dispatchEvent(new Event('themechange'));
  }

  apply();
  document.addEventListener('DOMContentLoaded', () => {
    const button = document.getElementById('theme-toggle');
    button.onclick = () => {
      choice = next[choice];
      apply();
      try { localStorage.setItem(key, choice); } catch { /* Keep the in-page choice. */ }
    };
    apply();
    button.hidden = false;
  });
  system.addEventListener('change', apply);
  window.addEventListener('storage', event => {
    if (event.key === key || event.key === null) {
      choice = event.newValue;
      apply();
    }
  });
})();
