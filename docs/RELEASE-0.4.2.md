# Version 0.4.2 · 29 November 2026

Assets now have **Delete asset** beside Log care. The shortcut opens the same care dialog with Delete permanently selected; deletion is also an option inside Log care. Type the asset name exactly to confirm, matching the component deletion workflow. Date, stock and cost fields are hidden for deletion.

Deletion removes the asset, its own care rules/maintenance, sensor readings, device states, gear mappings and asset notifications. Imported Garmin activities remain in Activities with no assigned asset; existing manual-assignment preferences are retained. Inventory, stock movements, integration credentials and other assets are retained. Deletion cannot consume stock or record a cost.

An asset with component installation history cannot be deleted. This includes current, transferred, removed and retired component records: erasing the asset's readings would otherwise erase their derived usage, and the installations reference that asset. The confirmation explains this and lists up to ten linked component names. Delete the linked component records first if their histories are intentionally being discarded, or retain the asset to preserve them. Removing/transferring a component alone retains its historical installation reference. This follows the component deletion rule that linked child components must be handled first. A failed deletion rolls back all changes.

There is no database migration. Local validation includes 97 backend tests, 3 frontend tests and the production frontend build. New tests cover confirmation, authentication, stock preservation, owned-record cleanup, imported activity retention/reimport, current/historical component references and rollback. Browser checks verify the shortcut, deletion warning, field visibility and linked-component names; actual deletion transactions were tested in isolated backend tests. PostgreSQL, container and publication checks run in GitHub Actions.

After publication, update TrueNAS and refresh the browser:

```bash
sudo midclt call -j app.pull_images asset-tracker '{"redeploy": true}'
```

Check v0.4.2 in the sidebar, then open Assets → Delete asset on the intended asset.
