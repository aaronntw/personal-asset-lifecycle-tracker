# Version 0.4.1 · 29 November 2026

Component and asset care forms now include **Performed at** for replacement, service and inspection; component removal also accepts this date. The unchanged default records the actual save time. A chosen date/time is interpreted in the browser's local timezone and saved in UTC. Existing API clients may omit `occurred_at` and continue to record care now.

For a component replacement, the chosen date closes the old installation, sets the new component's In use since/start date and starts its installation on the same asset. Activity/sensor usage before that boundary stays with the old component; usage at or after it belongs to the replacement. Late imports and corrected activities use the same intervals. The retired component's calendar age stops at its replacement date. The maintenance record and any consumed-stock movement carry the selected date. Stock availability is checked against current on-hand quantity; historical stock balances are not replayed.

Future dates, dates before the component/asset start and missing-timezone API timestamps are rejected. A component replacement/removal that would precede a later transfer, removal, care event or child installation is rejected rather than rewriting that history. Active/non-retired children must still be removed/detached first. Backdated services and asset care logs are allowed out of entry order: rule baselines use the most recent performed date, not the most recently entered record. Asset care retains the original device identity/start date and installed components.

Care and stock histories display in performed-date order. Existing records keep their original dates; this release does not edit an already logged replacement date or convert existing history. There is no database migration.

Validation: 91 backend tests and 3 frontend tests pass locally, as does the production frontend build. Regression cases include timezone conversion, exact timestamp boundaries, backdated usage split, late imports, retired age, inventory timestamps/rollback, transfer conflicts, service ordering, uninstalled parts, asset rule dates and legacy clients. Browser checks verify the date picker and saved replacement/history dates. PostgreSQL, container and image publication checks run in GitHub Actions.

After publication, pull/redeploy and refresh the browser:

```bash
sudo midclt call -j app.pull_images asset-tracker '{"redeploy": true}'
```

Check v0.4.1 in the sidebar. On a component, choose Log inspection / replacement / removal → Replacement, set Performed at to the actual replacement date/time, and save.
