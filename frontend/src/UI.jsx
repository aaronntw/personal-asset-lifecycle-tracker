import React from 'react';

const paths = {
  overview: <><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></>,
  asset: <><path d="m12 3 9 5-9 5-9-5 9-5Z"/><path d="M3 8v9l9 5 9-5V8M12 13v9"/></>,
  component: <><path d="m9 3-1 3-3 1-2 5 2 5 3 1 1 3h6l1-3 3-1 2-5-2-5-3-1-1-3Z"/><circle cx="12" cy="12" r="3"/></>,
  inventory: <><path d="M4 8h16v13H4zM3 3h18v5H3zM9 12h6"/></>,
  activity: <path d="M2 12h4l3-8 6 16 3-8h4"/>,
  integration: <><path d="m8 2 4 4-4 4M12 6H6a4 4 0 0 0-4 4v2m14 10-4-4 4-4m-4 4h6a4 4 0 0 0 4-4v-2"/></>,
  history: <><path d="M3 11a9 9 0 1 1 2 7M3 4v7h7m2-4v5l3 2"/></>,
  sun: <><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/></>,
  moon: <path d="M20.5 14a9 9 0 0 1-10.5-10.5A9 9 0 1 0 20.5 14Z"/>,
  refresh: <><path d="M20 8a9 9 0 0 0-15-3L2 8m0-6v6h6m-4 8a9 9 0 0 0 15 3l3-3m0 6v-6h-6"/></>,
  logout: <><path d="M9 4H4v16h5m6-12 4 4-4 4M8 12h11"/></>,
  plus: <path d="M12 5v14M5 12h14"/>,
  search: <><circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/></>,
  list: <><path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/></>,
  grid: <><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></>,
  clock: <><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></>,
  alert: <><path d="m12 3 10 18H2L12 3Z"/><path d="M12 9v5m0 3v.01"/></>,
  check: <><circle cx="12" cy="12" r="9"/><path d="m7 12 3 3 7-7"/></>,
  sensor: <><rect x="7" y="7" width="10" height="10" rx="3"/><path d="M4 7a8 8 0 0 0 0 10m16-10a8 8 0 0 1 0 10M10 11h4m-2-1v4"/></>,
  appliance: <><rect x="5" y="3" width="14" height="18" rx="2"/><circle cx="12" cy="13" r="4"/><path d="M8 6h.01M12 6h4"/></>,
  vehicle: <><path d="m5 7 2-4h10l2 4 2 3v8H3v-8l2-3ZM3 10h18M7 14h.01M17 14h.01M5 18v3m14-3v3"/></>,
  more: <><circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/></>,
};

export function Icon({name, size=20, ...props}) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" {...props}>{paths[name] || paths.asset}</svg>;
}

export function ThemeToggle({theme,onToggle}) {
  return <button className="secondary theme-toggle" type="button" role="switch" aria-label="Dark mode" aria-checked={theme === 'dark'} onClick={onToggle}><Icon name={theme === 'dark' ? 'moon' : 'sun'} size={18}/><span>{theme === 'dark' ? 'Dark mode' : 'Light mode'}</span></button>;
}
