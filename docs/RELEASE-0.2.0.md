# Version 0.2.0 · 29 November 2026

- Asset category suggestions reuse recorded categories while allowing new categories.
- Asset in-use date/time is required for new records and editable for existing records.
- Duplicate opens an editable component form with copied fields and saves an independent part. History, accumulated imported wear and maintenance records are not cloned.
- Optional asset selection in Add/Edit Component saves the assignment atomically. Selecting an asset defaults the component in-use date to the asset date, unless manually overridden. The optional installation date can override the initial installation timestamp; subsequent transfers preserve historical intervals.
- Garmin keys can be saved and authenticated on Integrations using the official Personal API token endpoint. Keys are encrypted at rest using APP_SECRET_KEY, never returned by APIs and excluded from portable JSON exports. Failed replacement keys do not overwrite a working key. Saved keys are used by both manual and scheduled sync.
- Local startup loads .env values without overriding container environment variables. TrueNAS deployments must pass environment values explicitly or configure Garmin through the page.

## Upgrade

Back up first, retain APP_SECRET_KEY, pull the new image and recreate the app. Startup applies migration 0002. Existing asset dates are populated from their original creation timestamps and can be corrected in Assets. Existing installations, inventory, activities and service histories remain intact. A portable JSON backup from 0.1.0 can be restored into an empty 0.2.0 database; asset dates are backfilled on restore. Re-enter web-saved credentials after portable restore.

Changing APP_SECRET_KEY invalidates sign-in sessions and prevents decrypting saved Garmin keys. The page then asks you to re-enter the key. Full database backups contain encrypted credentials; retain the matching app secret securely.

## Verification

32 backend tests pass on local SQLite, including upgrade of a populated 0.1 schema with installed components, date inheritance/override, transactional assignments, encrypted secret storage, no secret disclosure, authentication failures, rotation and web-key sync selection. The frontend production build and summary test pass. Browser checks confirmed category suggestions, saved date edits, asset date inheritance, manual date override, saved duplicate components and the masked Garmin key form.

Garmin network calls in automated tests used simulated responses. No real Personal API key was used for live testing. Refer to the repository's GitHub Actions runs for PostgreSQL, Docker and image publication results for this release.
