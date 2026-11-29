# Version 0.5.0 · 30 November 2026

Assets and Components now open in a compact list by default, with optional photo-grid views. Rows show a thumbnail, name, type, location/assignment, concise usage and care status. Full records open in a detail drawer containing pictures, notes, metrics, care rules, history and actions. Secondary actions move to the row's overflow menu, leaving Log care as the main row action. Desktop and mobile layouts are supported. View preference is remembered separately per page.

Both pages include search across names, types, location/assignment and notes; asset grouping by location/category and component grouping by assigned asset/type; and pagination at 10, 25 or 50 items. Group counts describe the current page. Asset category and component type filters allow multiple checkbox selections; any selected type matches, and those results combine with the other filters. Clearing the selection shows all types. Existing component sort/status filters are retained. Pagination/search are client-side; backend usage aggregation retains the existing scan-based design.

Components now have optional multiline notes up to 4,000 characters in Add/Edit/Duplicate. Detail drawers show expandable notes so lists remain compact. Legacy edit clients that omit notes preserve saved text; explicit empty notes clear it. Existing components start with blank notes. Duplicate presets copy notes. Replacement retains notes on the old component and starts the new physical component with blank notes. Old/new portable backups are supported.

Assets and components accept private pictures stored in a configurable S3-compatible bucket, including MinIO. Uploads and images pass through authenticated backend routes. JPEG/PNG/WebP inputs are validated and re-encoded with separate thumbnails; up to 12 pictures per record, 8 MiB and 24 MP per input. Removing records/pictures queues failed storage deletions for retry. Integrations displays storage configuration and pending cleanup status. Read [Picture storage setup](PICTURES.md) before enabling it on TrueNAS.

Migration 0007 adds component notes; 0008 adds picture reference/cleanup metadata. Existing components, assignments and histories are preserved. JSON exports hold picture references, while image bytes require a separate bucket backup. Use a matching image/database backup for rollback.

Validation: 109 backend tests, 5 frontend tests and the production frontend build pass locally. New checks cover notes/legacy edits and backups, multi-type filters combined with assignment/location, picture validation/authentication/limits, S3 failures/cleanup, thumbnail access, and picture-reference restores. Browser checks use 30 synthetic assets and 38+ components to verify list/grid, pagination, filtering, search, notes save/duplicate, drawer actions, photo upload/view/removal confirmation, and a 390×844 mobile viewport without horizontal overflow. Storage tests use substitutes and SDK configuration; a real MinIO/AWS connection, Garmin account and HA installation were not tested. PostgreSQL and production container checks run in GitHub Actions.

After image publication, update TrueNAS and refresh the browser:

```bash
sudo midclt call -j app.pull_images asset-tracker '{"redeploy": true}'
```

Check v0.5.0 in the sidebar. Configure the S3 environment on the running app to enable Add picture; the rest of the application works without storage configuration.
