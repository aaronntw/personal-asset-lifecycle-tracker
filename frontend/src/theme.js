// The same saved-preference/system-default behavior as EV Efficiency Tracker.
const key = 'personal-asset-lifecycle-theme';

export function initialTheme(environment = globalThis) {
  try {
    const saved = environment.localStorage?.getItem(key);
    if (saved === 'light' || saved === 'dark') return saved;
  } catch { /* A private browser may block storage. */ }
  return environment.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}

export function saveTheme(theme, environment = globalThis) {
  try { environment.localStorage?.setItem(key, theme); } catch { /* Keep the switch usable. */ }
}

export function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', theme === 'dark' ? '#101720' : '#f5f7fa');
}

if (typeof document !== 'undefined') applyTheme(initialTheme());
