# Version 0.4.0 · 29 November 2026

Assets can now have care rules and maintenance histories directly. Smart sensors no longer require a placeholder component to schedule a battery check. Asset rules appear in the shared care queue and notification outbox with separate identifiers. Service/replacement logs can consume spare stock and record costs; only the selected rule's usage/age interval restarts. Device identity, In use since and component installations remain intact. Component rules and replacements retain their existing behavior.

Asset setup includes editable Custom, Smart sensor / IoT device, Appliance and Vehicle templates, independent locations with suggestions/filtering, optional model and battery type, and optional Home Assistant entity references. Manual battery readings are available directly on smart-device cards. Home Assistant can push linked battery/availability events through `/api/ha/states` using the existing dedicated ingest token. Cards display battery, availability, freshness and last seen. Entering an entity ID alone does not establish a live HA connection; see [Smart home setup](SMART-HOME.md).

The component form initially shows name, type, optional asset assignment and In use since. Hierarchy and opening usage are expandable. Only relevant selected measurements appear in opening usage, and outdoor/indoor/manual profiles appear only for Garmin-enabled assignments. Existing profiles and hidden usage offsets are preserved. Asset care history is available on its detail card and in History alongside component care.

Migration 0006 adds asset metadata and independent care/state tables. Existing referenced tables are not rebuilt, and component/rule/installation histories are preserved. Older backups without the new metadata/tables remain restorable; newer backups include them. Keep a backup and use its matching image for rollback.

Local validation: 83 backend tests and 3 frontend tests pass, as does the production frontend build. New tests cover direct care without components, separate rule resets, stock rollback, replacement logs retaining device age, state authentication/validation/replay/ordering, unknown/stale battery rules, notification deduplication, source changes, and old/new backup restores. Browser checks cover template defaults, saving a hallway sensor, direct care rules/logging/history, manual battery readings, location filtering and the minimal component form. No live Garmin or Home Assistant testing was performed. PostgreSQL and container/publication checks run in GitHub Actions.

After image publication:

```bash
sudo midclt call -j app.pull_images asset-tracker '{"redeploy": true}'
```

Refresh the browser and check v0.4.0 in the sidebar. For a smart device, start in Assets → Add asset → Smart sensor / IoT device. Existing components are retained; this upgrade does not automatically convert previously entered sensor components into assets.
