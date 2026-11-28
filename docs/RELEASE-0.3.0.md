# Version 0.3.0 · 29 November 2026

Components now use compact cards with collapsible care rules. Filter by currently assigned asset (including Unassigned), component type and active/retired status. Sort by Name or Next upcoming in either direction. Next upcoming compares the greatest enabled, known care-rule percentage for each component: ascending puts the most urgent first. This is threshold progress, not a predicted calendar date; components without a known due rule remain last in both directions.

Add/Edit/Duplicate Component includes an optional Component type with suggestions from recorded types. Existing components begin with no type. Replacements inherit their predecessor's type.

The inspection/replacement log includes Remove from asset and Delete permanently. Removal closes active installations and logs a removal event while keeping the component and history. It can be installed again later. Permanent deletion requires typing the exact component name; it erases that component, its installation history, maintenance, care rules and notifications. It preserves asset activities/readings and inventory/stock movements. Children must be detached or deleted first. Retired components can be deleted using their card's Delete permanently action after selecting All components or Retired in the status filter. No replacement component or stock consumption is created by removal/deletion.

Garmin mapping changes now apply to existing activities without manual assignments. Components derive usage from the activity ledger and their installation intervals/profiles, including historical activities imported after the component was created and later corrections. Activities shows import coverage by exact type/profile, making differences such as Cycling versus Road Cycling visible. Asset details offer a full-history resync from In use since, and Add/Edit Asset lets you select timer, moving or elapsed time. New imports default to timer duration, with moving duration as fallback. Existing rows retain their legacy hours until resynced; missing selected durations are reported. Reimport old date windows once to retrieve the separate duration values. Hours are decimal hours, not H:MM. Pagination continues until an empty page and rejects repeated pages before reconciling missing activities.

Database migrations add duration columns, asset time basis and component type without rebuilding SQLite's referenced tables. Older portable backups remain restorable. Keep a backup before updating.

Local validation: 67 backend tests, 3 frontend tests, production frontend build, and browser checks of component creation, compact layout, filters, sort controls, removal fields and exact-name deletion confirmation. The populated v0.1 migration test preserves existing installations through the latest schema. Live Garmin and HA integration testing was not performed; mocked Garmin tests cover late historical import, corrections, mapping updates, time basis and pagination. PostgreSQL/container/image publication checks run in GitHub Actions.

Update the TrueNAS app using the published latest image:

```bash
sudo midclt call -j app.pull_images asset-tracker '{"redeploy": true}'
```

Refresh the browser and check that the sidebar shows v0.3.0.
