# v0.7.0 - A modern interface shared with EV Efficiency Tracker

Released 20 December 2026.

Asset Tracker now follows the layout and interaction conventions of [EV Efficiency Tracker](https://github.com/aaronntw/ev-efficiency-tracker/tree/52fd6e6592b17f9b880b2e4e1a96efccd6cdd930/frontend/src): centered pages, horizontal navigation, summary cards, compact filters and saved light/dark themes. Blue/slate surfaces, consistent vector icons, readable typography, spacing and softer cards modernize the design across all pages.

## What changed

- A responsive header replaces the fixed sidebar, with navigation, theme switching, refresh and sign-out controls. Narrow screens scroll the navigation horizontally.
- The overview has six summary cards for assets, active components, due-soon rules, overdue rules, low stock and care records. Asset, component, stock and history cards provide shortcuts to their pages.
- The system color preference is used initially. A chosen light/dark preference is saved only for this app in the current browser, independently of EV Tracker. If browser storage is blocked, the switch continues to work for the session.
- Both themes cover lists, photo grids, status badges, tables, forms, menus, nested dialogs, drawers and care histories.
- Existing search, grouping, pagination, multi-select types, pictures, sub-components, component notes and dated care histories remain available. Inspections still cannot consume inventory; new stock items still accept an initial quantity.
- System fonts replace the external Google Fonts request. Updated app icons and offline-page colors match the new styling. The offline shell cache version is refreshed without caching private API data.
- Visible keyboard focus, a skip-to-content link, labeled icon controls and reduced-motion support improve accessibility.

## Upgrade

The interface itself requires no new environment settings or additional schema changes. This release incorporates the current main branch, preserving asset archival/restoration and ownership records, optional Garmin default mappings, and titled/editable care histories. Upgrading from v0.5.4 also applies the existing 0009-0011 migrations automatically for those features; back up your database before upgrading. Existing data, authentication, Garmin, Home Assistant and S3 storage configuration are preserved. Pull and redeploy the image:

```bash
sudo midclt call -j app.pull_images asset-tracker '{"redeploy": true}'
```

Reload the app and check the footer for v0.7.0. The image remains `ghcr.io/aaronntw/personal-asset-lifecycle-tracker:latest`.

## Validation

- All 11 frontend regression tests pass, covering existing filtering, current sub-components, dated history isolation/order and theme preference fallback/persistence.
- All 129 backend tests pass locally after merging current main.
- Production Vite build.
- Interactive checks with an isolated sample database at 1440px desktop and 390px mobile widths: both themes, saved preference after reload, lists/grids, multiple type selections, search, asset/component drawers, nested inspection/edit forms, dated component history and creating stock with an opening quantity. No horizontal document overflow was observed. No browser console errors/warnings were observed.
- Release CI checks the backend on SQLite and PostgreSQL, builds the container, checks startup, then verifies the published image before promoting latest.

The merged interface was additionally checked for asset status/ownership fields, optional Garmin mapping controls and titled/editable care histories.

Browser checks used sample records and no real integration credentials. Live Garmin, Home Assistant and MinIO/S3 integrations were not retested for this interface release.
