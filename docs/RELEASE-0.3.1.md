# Version 0.3.1 · 29 November 2026

Asset setup is now suitable for household appliances, IoT devices, vehicles and other personal items. New assets have Garmin disabled. Choose the measurements to display: distance, runtime, usage cycles or quantity. Leave them all unchecked for age-based care only. Opening usage fields and asset cards follow that choice; component cards and prior-usage fields follow the assigned asset's measurements. Recorded history is retained when a measurement is hidden. Categories remain customizable.

Use Garmin activity import is an optional per-asset checkbox. Only enabled assets show Garmin time settings, activity totals and history resync. Assigning Garmin activities or saving a gear mapping enables Garmin for the target asset. Disabling it requires reassigning existing Garmin mappings and activities first. Household assets continue to use manual measurements or Home Assistant ingestion; no Garmin key is needed. For example, a coffee machine can track runtime/cycles, a rice cooker can track cooking cycles, and an IoT sensor can use days-based battery-service rules with no usage measurements selected.

The migration enables Garmin only on assets already referenced by mappings or assigned activities. Existing assets keep their previously displayed km/hours/cycles until edited, preserving vehicle displays. New assets default to hours/cycles. Old backups infer Garmin use from their mappings/activities; no component histories or measurements are removed. The backup reader also accepts older component rows without a type.

Validation includes isolated household-asset tests for defaults, disabling sync, cycles cascading to components/rules, populated-schema upgrades, legacy edits and old backup restore, plus the existing SQLite suite and frontend build/tests. Browser checks cover creating a household appliance with Garmin off, showing/hiding measurements and using an age-only asset. No live Garmin or Home Assistant testing was performed. PostgreSQL and production container checks run in GitHub Actions.

After publication, update TrueNAS and refresh the browser:

```bash
sudo midclt call -j app.pull_images asset-tracker '{"redeploy": true}'
```

The sidebar should show v0.3.1. Edit existing household assets to choose their measurements and hide distance if it does not apply.
