# Personal Asset Lifecycle Tracker

Self-hosted React/Vite PWA + FastAPI + SQLAlchemy application for assets, physical components, maintenance and spare stock. Version **0.7.0**. PostgreSQL and SQLite use the same Alembic schema. Default timezone: `Asia/Kuala_Lumpur`; costs: MYR.

Assets can be archived or restored from their detail drawer. The status filter defaults to active assets. Archive time must follow recorded usage and installation starts. Retain attached parts for storage or end all current installations for reuse. Historical Garmin activity remains eligible outside archived periods. HA rejects events inside those periods. After restore the first cumulative counter establishes a fresh baseline. Ownership fields are optional and amounts are in MYR.

The interface follows EV Efficiency Tracker: centered pages, horizontal navigation, summary cards and saved light/dark themes, with modern styling for desktop and mobile. Compact lists and optional photo grids keep larger collections manageable.

Standalone devices and appliances can have their own care rules and histories. Choose a setup template, assign a room/location, and optionally record model/battery information or link Home Assistant entities. Components are optional replaceable parts. See [Smart home and device care](docs/SMART-HOME.md) and [v0.7.0 release notes](docs/RELEASE-0.7.0.md).

Assets/Components use compact searchable lists, optional photo grids and full detail drawers. Type/category filters support multiple selections. Component notes support multiline text. Pictures use a private configurable S3/MinIO bucket; see [Picture setup and backups](docs/PICTURES.md).



## Implemented

- Authenticated single-owner workspace with signed, HttpOnly sessions, 12-hour expiry, login throttling, same-origin write checks and a separate HA ingestion token.
- Assets with opening mileage/runtime; nested components; installation, removal, transfers and retirement history; indoor/outdoor/manual wear profiles.
- Independent service/replacement rules for km, hours, days, cycles, quantity and condition, custom thresholds and warning percentages. Any due rule can trigger care. Condition supports upper/lower thresholds and becomes unknown after 48 hours without a current gauge.
- Service resets its selected rule. Replacement retires the old physical component, creates a fresh one, transfers its rules and installation, and optionally consumes stock in the same transaction. Inspections retain notes and costs.
- Spare inventory, purchase/use adjustments, stock ledger, low-stock thresholds and nonnegative stock validation.
- Official Garmin Personal API token acquisition, memory token cache/renewal, paginated historical import, activity corrections, local default gear mappings, manual assignment overrides, indoor profiles and repeat-import deduplication.
- Fully fetched date windows reconcile activities missing upstream without deleting their audit records. Reappearing activities resume usage. Reconciliation uses Garmin local dates; rows without `startTimeLocal` are never inferred deleted.
- HA cumulative odometer, runtime, cycles/quantity and condition ingestion. Replayed readings are idempotent; stale counters, source conflicts and counter resets are rejected. First counter reading establishes a baseline; opening mileage is entered on the asset.
- Persistent notification outbox, deduplication and capped exponential retries. HA handles Telegram/email. “Accepted” confirms an HTTP success from HA, not delivery to the recipient.
- Responsive UI, install manifest, PNG icons, service worker and offline information screen. Private API responses are never cached; offline editing is intentionally unavailable.
- JSON backup/export and offline restore to an empty database, including SQLite → PostgreSQL portability.

## Run with Docker Compose

1. Copy `.env.example` to `.env`. Set a randomly generated `APP_SECRET_KEY` of at least 32 characters and a strong `WEB_AUTH_PASSWORD` of at least 12 characters. Set `WEB_AUTH_USERNAME` as desired. Example secret generation: `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
2. For plain HTTP **local testing only**, set `COOKIE_SECURE=false`. For Caddy/HTTPS use `true` (the default). A secure session cookie will not work over an ordinary LAN HTTP address.
3. Run `docker compose up -d --build` from this repository.
4. Open `http://localhost:4887` for local HTTP, or your configured HTTPS hostname. Sign in with the configured account. Health endpoint: `/api/health`.

One image contains compiled React, Nginx and FastAPI. Container health checks run every two minutes. Successful health probes are omitted from the API access log; failed probes and other requests remain logged. This reduces probe traffic by 75% compared with the former 30-second interval, with slower detection of a new unhealthy state. Container port 80 maps to 4887. SQLite persists under `/data/lifecycle.db`. Startup applies Alembic migrations before starting the API. The entrypoint shuts down both processes if either exits; Docker restarts the container.

Do not run more than **one application instance or one Uvicorn worker**: that instance owns the scheduler. Use PostgreSQL for the primary production deployment. No Redis or separate worker is required for this release.

## TrueNAS SCALE and Caddy

Use `deploy/truenas-sqlite.yaml` or `deploy/truenas-postgres.yaml` as Custom App YAML. Replace the dataset path and required environment values using your TrueNAS configuration. The SQLite dataset must be writable by the container. For PostgreSQL create a dedicated database and role; it needs schema migration privileges. Use your existing DB hostname and port (e.g. your configured 65432 port), rather than deploying another server unnecessarily.

Source repository: [aaronntw/personal-asset-lifecycle-tracker](https://github.com/aaronntw/personal-asset-lifecycle-tracker). Check [GitHub Actions](https://github.com/aaronntw/personal-asset-lifecycle-tracker/actions) for image publication status before deploying. Main builds publish `latest` only after validation; the `v0.2.0` image requires a successful version-tag build. You can also build locally.

Example Caddy configuration (replace the hostname and TrueNAS address):

```caddyfile
lifecycle.example.com {
    reverse_proxy 192.168.0.200:4887
}
```

Preserve the browser's original Host header; do not rewrite it to the upstream address. Keep `COOKIE_SECURE=true`. Restrict database ports to the private network. Treat HA ingestion tokens and webhook URLs as credentials. In this single-owner application an ingestion token may update any known asset ID; do not share it with untrusted parties.

### Environment

| Variable | Purpose/default |
|---|---|
| `APP_SECRET_KEY` | Required, 32+ chars. Changing it invalidates sessions. |
| `WEB_AUTH_USERNAME` / `WEB_AUTH_PASSWORD` | Owner account; username defaults to `admin`, password required (12+ chars). No public registration. |
| `COOKIE_SECURE` | `true`; use `false` only for local HTTP testing. |
| `DB_TYPE` | `sqlite` or `postgres`; default `sqlite`. |
| `SQLITE_PATH` | `/data/lifecycle.db` in Docker, `./data/lifecycle.db` outside Docker. |
| `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | PostgreSQL connection. Port defaults to 5432. |
| `POSTGRES_SSLMODE` | `prefer`; use `verify-full` and appropriate trust configuration when needed. |
| `DATABASE_URL` | Optional full SQLAlchemy URL, overrides other DB settings; PostgreSQL uses `postgresql+psycopg://`. |
| `GARMIN_API_KEY` | Personal API key; optional. No Garmin account password is used. |
| `GARMIN_SYNC_INTERVAL_MINUTES` | `360`, minimum 5. Background sync covers the last 14 days. |
| `HA_INGEST_TOKEN` | Dedicated Bearer token for `/api/metrics/ingest`. Empty disables ingestion. |
| `HA_NOTIFICATION_WEBHOOK_URL` | Optional operator-controlled outgoing HA destination. |
| `SCHEDULER_ENABLED` | `true`; disable for tests or maintenance. Five-minute tick; sync checkpoint and notification state persist in SQL. |
| `TZ` | `Asia/Kuala_Lumpur`. Database timestamps use UTC; UI displays this timezone. |

Secrets support file variants: `APP_SECRET_KEY_FILE`, `WEB_AUTH_PASSWORD_FILE`, `POSTGRES_PASSWORD_FILE`, `GARMIN_API_KEY_FILE`, `HA_INGEST_TOKEN_FILE`, `HA_NOTIFICATION_WEBHOOK_URL_FILE`. Mount Docker secrets and set the corresponding path instead of an inline secret.

## First setup and lifecycle behavior

1. Add a bike, vehicle, shoe or appliance under **Assets**. Select a previously used category from the suggestions or type a new one, and enter the required In use since date/time. Opening odometer/runtime values represent usage before this application's imported history. Avoid overlapping an opening offset with imported historical activities.
2. Add each physical part under **Components**. Duplicate opens the component form with editable copied details and creates a separate physical part, without copying maintenance or installation history. Optionally select an asset in Add/Edit Component: selection defaults the component in-use date to the asset date until you edit the date yourself. There is one In use since field: it is the start of the selected asset installation. Changing it corrects the current installation and recalculates usage. For a transfer it sets the transfer time, while closed installation intervals remain intact. Existing dates are preserved when saving unchanged details. Clear the asset to remove the current installation. Enter prior component usage and its original in-use date. Choose whether indoor, outdoor and manual usage should count. For direct-drive trainers exclude indoor distance on tyres, while allowing it on the chain.
3. Install the part on an asset with its actual installation timestamp. Only usage occurring during installation intervals counts. Set In use since before importing earlier activity history so the intended usage is included. A parent must be installed before its child; remove children before transferring the parent.
4. Add independent service and replacement rules. A 200-km lube rule and 3,000-km replacement rule accumulate separately. Logging service against the lube rule does not reset replacement mileage. Calendar age starts at the component's in-use date, including time off the asset.
5. Add spare items, adjust stock for purchases, and select spare consumption during maintenance. Replacement automatically creates a fresh physical component; its usage starts at zero.

**Counter versus delta:** a vehicle odometer sends `counter`; a manual “rode 50 km” entry sends `delta`. Use one source and mode per asset metric. First counter = baseline, subsequent positive differences = usage. Rejecting a reset prevents false wear; restore the original cumulative scale upstream before sending further readings. A counter change spans the time between readings but is attributed to the later reading; record a reading immediately before a component swap for accurate allocation.

**Activity usage:** km = `distance / 1000`; hours = `movingDuration / 3600`, falling back to `duration`; cycles = one imported activity. Profiles inferred from `indoor`, `virtual` and `treadmill` activity type keys can be corrected manually. This is a local wear profile, not a claim that Garmin exposes a universal indoor flag. The backend prevents simultaneous sensor and activity-derived km/hours/cycles on one asset. Component opening offsets apply to that physical component only; asset opening offsets are not automatically inherited by newly fitted parts.

## Garmin: official endpoints only

Verified on 28 November 2026 against [Garmin's Personal API page](https://developer.garmin.com/gc-developer-program/personal/personal-api/), [FAQ](https://developer.garmin.com/gc-developer-program/personal/personal-faq/), and [official Swagger documentation](https://developer.garmin.com/gc-developer-program/personal/swagger-docs/).

- `POST https://personal.connectapi.garmin.com/personalapitoken-service/personal-api/personal-api-key/token` with `Authorization: ApiKey …`.
- `GET https://personal.connectapi.garmin.com/activitylist-service/activities/search/activities` with Bearer token; `start`, `limit`, `startDate`, `endDate`, `sortOrder`, `excludeChildren`.
- The verified Swagger excerpt and schemas are saved in `docs/garmin-contract.json`; `scripts/fetch-garmin-schema.cjs` refreshes that data from Garmin's embedded Swagger bundle without executing remote JavaScript.

Garmin documents up to 24 hours of access-token validity and no refresh tokens. The client requests a new token before expiry and retries one unauthorized activity request after reissuing the token. Garmin's [official reference authenticator](https://github.com/garmin/connect-personal-api-python/blob/958ef5883ba3b74f1b27a5c00dafc4e96351e723/src/garmin_personal_api/auth.py) reads a plain-text JWT, not a JSON access_token object. Version 0.2.2 follows this contract and reads the JWT exp claim only to schedule renewal. Malformed and expired tokens fail closed; no bearer token is used as a local sign-in credential. Authentication requests use Accept: */*. Keys and tokens remain server-side; tokens are cached only in process memory. In Integrations, Add / replace key sends the key to the official token endpoint and saves it only after successful authentication. Saved keys are encrypted with a key derived from APP_SECRET_KEY; keep that secret stable across upgrades. A web-saved key takes precedence over GARMIN_API_KEY. Remove saved key falls back to the environment key. The page records the last successful authentication; this is not a guarantee that the key has not subsequently expired or been revoked.

Create your key in Garmin Connect Web under Personal API Key, then save and authenticate it on Integrations, or supply `GARMIN_API_KEY` to the running container. Local development loads the repository `.env` at process startup without overriding existing environment variables. In TrueNAS, merely editing a host `.env` does not update the running container: pass the variable in the app YAML and recreate the app, or use the web key form. JSON exports never include saved credentials; re-enter the key after restoring a portable backup. Add **Integrations → Default gear mapping** by choosing an imported activity type or entering the exact official `activityType.typeKey` (e.g. `road_cycling`). Default gear is optional. Saving Unassigned clears automatic assignments for that exact type and profile, preserving manual overrides. Select a gear later to apply it to existing eligible rides, then **Activities → Sync date range** for historical backfill. Manual assignments persist through refreshes. Reimports update existing IDs and recalculate wear. Missing activities are excluded only after the entire requested date window is fetched successfully. Automatic reconciliation covers 14 days; manually resync older windows to discover older edits/deletions.

There is no direct gear-odometer integration: a supported gear endpoint was not identified in the verified schema. No `python-garminconnect`, private web endpoints or account-password login is included. This connector is for the owner's personal data, consistent with Garmin's stated personal-use audience. No live Garmin calls were tested with credentials.

## Home Assistant

See `deploy/home-assistant.yaml` for an ingestion `rest_command`, Xpeng odometer automation, and Telegram/email notification gateway. Replace the entity ID, asset ID, URLs and notify service placeholders. Configure the upstream odometer in **km**; convert miles in HA if necessary. `occurred_at` must include a timezone, and `external_id` must identify the event consistently for retries.

Example incoming payload:

```json
{"asset_id":1,"source":"sensor.xpeng_g6_odometer","external_id":"2026-11-28T08:00:00Z","metric":"km","mode":"counter","profile":"outdoor","value":48500,"occurred_at":"2026-11-28T08:00:00Z"}
```

Send to `POST /api/metrics/ingest` with `Authorization: Bearer YOUR_TOKEN`. Condition is a current gauge; all other metrics are cumulative counters or deltas. The HA example uses a local-only notification webhook, so the app must be able to reach HA over your local network. The webhook POST includes `notification_id`, `event`, and rule/stock details. Outbound delivery is at-least-once: a network timeout can occur after HA accepted a request. Dedupe by `notification_id` in HA if needed. Up to 12 automatic attempts are made before marking a delivery failed; use Retry in the app after correcting HA.

An overdue rule generates one alert per rule/service baseline/state. Low-stock alerts generate at most one per item per UTC day. Notification quiet hours, weekly digests and advanced delivery policies are not implemented in this release. HA may apply those policies downstream.

## Backups, import and upgrades

Use **History → Export full backup** for a portable JSON backup; it includes all activities even though the UI shows only 1,000. Protect exports as private data. For raw SQLite backups stop the app before copying the database file, or use SQLite's online backup facility. Use `pg_dump` for PostgreSQL.

Restore offline into an **empty** migrated database, with the server stopped:

```bash
python -m alembic -c backend/alembic.ini upgrade head
python -m backend.app.backup /secure/path/lifecycle-backup.json
```

Set the destination DB environment before these commands. This can move a JSON export from SQLite to PostgreSQL. Restore validates the format, table names, columns, parent graph and database constraints and uses one transaction; only restore trusted exports. It refuses nonempty targets. Secrets and user login settings are not included in exports. Reset pending notification state before starting the scheduler if restoring old backups could resend alerts.

Before upgrades: back up, pull/build the new image, recreate the container and check `/api/health` and core records. Migrations run automatically. Never downgrade an image against a newer schema without restoring a compatible backup. Version 0.2.0 upgrades the 0.1.0 schema automatically. Existing asset in-use dates initially use their original creation timestamps; edit them in Assets if necessary. Existing installations, stock and maintenance histories are preserved. Back up before upgrading, keep APP_SECRET_KEY unchanged, pull latest and recreate the container. Use an appropriate image with its matching database backup for rollback.

## Cloud and local development

A `.devcontainer/devcontainer.json` is included for GitHub Codespaces or another compatible cloud development host. Open this repository there, let dependency setup finish, and use a private port forward for 5173. This task could list a ready cloud configuration but had no cloud execution/launch capability; all observed build and test results came from the local Windows workspace.

Local development with Python 3.12+ and Node 22+:

```bash
python -m venv .venv
# Activate .venv using your shell, then:
pip install -r backend/requirements-lock.txt
npm --prefix frontend ci
python scripts/preview.py
# In another terminal:
npm --prefix frontend run dev
```

The preview helper uses an isolated `data/preview.db`, disables background integrations, and supplies `preview` / `preview-only-password` unless overridden. It binds only to loopback and must never be used as the production startup command or on a public cloud forward. For Codespaces configure your own credentials first and use the documented production environment settings, with private port access; use `uvicorn backend.app.main:app --host 0.0.0.0` and `npm --prefix frontend run dev -- --host 0.0.0.0` only inside that private development host. Run migrations first. For an HTTPS cloud forward set `COOKIE_SECURE=true`.

Tests and build:

```bash
python -m pytest backend/tests -q
npm --prefix frontend test
npm --prefix frontend run build
```

`TEST_DATABASE_URL` runs the same API tests on a dedicated PostgreSQL database. **Tests drop all application tables in that database. Never point it at production.** The default is a fresh temporary SQLite database. Backend tests include migration application, transfers, services, replacement transactions, sensor replay/reset, auth, Garmin pagination/corrections, deletion reconciliation, notification retry and backup round trips.

Direct Python dependencies are in `backend/requirements.txt`; `requirements-lock.txt` freezes the tested full resolution for Python 3.12. Windows-only dependencies are harmless pure packages on Linux. Unlike your EV tracker's hardened lock, these pins do not carry distribution hashes. Re-audit dependencies and review base-image security updates before production.

## GHCR workflow and EV Tracker conventions

The reference was read from [aaronntw/ev-efficiency-tracker](https://github.com/aaronntw/ev-efficiency-tracker), default-branch tree `52fd6e6592b17f9b880b2e4e1a96efccd6cdd930`, including Dockerfile, entrypoint, Compose, README and publishing workflow. This app reuses its architecture and DB environment naming, one-image layout, `/data`, Asia/Kuala_Lumpur convention, and existing pinned Node/Python base images and Actions references. Authentication is enforced in FastAPI rather than optional Nginx Basic Auth. This app uses port 4887; the EV tracker uses 4886. Component details can be edited to correct prior usage, profile selection and hierarchy; profile changes recalculate historical wear. Detach children by editing their parent before replacing a parent component. Input date/time fields use the browser's local timezone; saved timestamps are UTC and read-only dates display in `TZ`.

The application source is maintained at [aaronntw/personal-asset-lifecycle-tracker](https://github.com/aaronntw/personal-asset-lifecycle-tracker). The CI workflow tests SQLite and PostgreSQL, builds the PWA, builds and smoke-tests the container, then publishes GHCR with SBOM/provenance. Main publishes a commit-named `sha-…` tag; pushing a version tag matching `frontend/package.json`, e.g. `v0.2.0`, publishes that version. A successfully pulled and started image is promoted to `latest`. Configure package visibility/access as appropriate on GitHub. Retain the version/digest you deployed for rollback.

## Validation limits and remaining scope

See `docs/VALIDATION.md` for the observed checks and blockers. This is an initial implementation, not a live deployment. Garmin, HA, PostgreSQL, Docker/TrueNAS and GHCR require environment-backed validation. General sensor stale alerts, credential-expiry notifications, receipt attachments, Strava, InfluxDB, predictive maintenance, multi-user accounts, offline writes and PWA push are not implemented. The current deployment is single-instance; query aggregation scans usage records and should be profiled before very large imports. Component removal preserves installation and maintenance history. Permanent component deletion is available in the care log after exact-name confirmation; it erases that component’s installations, rules, maintenance and notifications. Detach/delete child components first. Asset usage and stock ledgers are retained. Asset deletion is available from its care log with exact-name confirmation. Component installation history blocks deletion until the linked components are deleted, preserving their derived usage. Imported Garmin activities are retained as unassigned; the asset’s own readings, care records, mappings and device states are erased.

## Missing Garmin configuration controls

The Add / replace key button requires version 0.2.0 or newer. If the sidebar still says v0.1.0, pull the latest image and redeploy/recreate the TrueNAS app; a :latest reference alone does not replace an already running container. Refresh the browser afterwards and check /api/health for the running backend version. Version 0.2.2 also fixes the official plain-text token parser. Your app YAML may omit GARMIN_API_KEY when using the web key form. To configure it through environment variables instead, explicitly pass GARMIN_API_KEY in the app YAML; a host .env file alone does not update the running container.
