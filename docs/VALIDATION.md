# Validation record · 28 November 2026

## Observed results

Execution host: local Windows workspace, Python 3.12.14, Node 24.19.0, npm 11.17.0. Docker/CI target Python 3.12.15 and Node 22.23.4 follow the inspected EV Tracker configuration. These targets were not executed locally.

| Check | Result |
|---|---|
| Backend API suite on temporary SQLite | **17 passed** |
| Initial Alembic migration versus SQLAlchemy metadata | Passed within backend suite |
| Portable backup export/restore round trip | Passed within backend suite |
| Authentication, origin check, ingestion-token isolation, login throttling | Passed within backend suite |
| Component transfer, profile exclusion, service reset, replacement/stock atomicity | Passed within backend suite |
| Counter replay, stale readings, counter reset, future reading rejection | Passed within backend suite |
| Garmin pagination/token renewal against simulated HTTP responses | Passed; **not live Garmin testing** |
| Activity reimport/correction/reassignment and missing-upstream reconciliation | Passed with synthetic fixtures |
| Notification deduplication, failure retry and accepted delivery state | Passed with simulated HA responses |
| Frontend summary test | **1 passed** |
| Vite production build | **Passed**, 29 modules; JS about 218 kB before gzip |
| npm install audit / production dependency audit | **0 reported vulnerabilities** at execution time |
| Compose configuration parsing | **Passed** for local Compose and TrueNAS templates (no engine required) |
| Python source compilation | **Passed** |
| Python dependency consistency (`pip check`) | **Passed** |
| Browser sign-in/out and saved asset/component/install/rule/service/history | **Passed** using isolated preview database |
| Responsive browser checks | 390×844 and 1365×900; inspected layout and document widths without page-level horizontal overflow |

The test client emits one Starlette deprecation warning for `httpx`; it does not affect the passing tests. The preview account and synthetic records are development-only, in ignored `data/preview.db`. They are excluded from the source archive.

## Official Garmin verification

Read Garmin's public Personal API introduction, FAQ and embedded official Swagger schema over the network. Saved the contract data in `garmin-contract.json`. The implemented network requests use only `personal.connectapi.garmin.com` and the documented token/activity-search paths. No undocumented gear endpoint or unofficial Garmin library is used.

The token endpoint and API-key header are verified publicly. The initial implementation assumed a JSON token response; that assumption was corrected in v0.2.2 after inspecting Garmin’s official reference client. The endpoint returns a plain-text JWT with an exp claim. A real key has still not been used for live testing. A real account is also needed to confirm permissions, rate limits, activity subtype coverage, and historical-window behavior.

## Blockers and checks not performed

- **Cloud execution:** a ready Default cloud environment was listed, but this session exposed no launch/execute tool. Implementation and tests ran locally. A devcontainer is provided for cloud continuation; no cloud deployment is claimed.
- **Docker runtime/image build:** Docker CLI is installed, but `docker info` reported no running `dockerDesktopLinuxEngine` pipe. Container build, healthcheck, Nginx production routing/security headers, PID supervision and TrueNAS deployment are unverified locally.
- **PostgreSQL:** no reachable PostgreSQL test instance or supplied database credentials. Both configuration and PostgreSQL CI test job are included; no local PostgreSQL pass is claimed.
- **Garmin:** no Personal API key supplied. All connector network tests used `httpx.MockTransport`; no account data or live integration was fetched.
- **Home Assistant:** no HA endpoint/token/webhook or configured Telegram/email services supplied. Examples are templates; real metric ingestion and downstream delivery are unverified.
- **GHCR:** at the initial local-validation stage no source or image had been published. The source repository is now [aaronntw/personal-asset-lifecycle-tracker](https://github.com/aaronntw/personal-asset-lifecycle-tracker). Use its [Actions runs](https://github.com/aaronntw/personal-asset-lifecycle-tracker/actions) as the authoritative record of subsequent CI and image publication. `v0.1.0` requires a successful matching version-tag build.
- **PWA install:** manifest, worker, fallback and icons are generated and included in the build. Actual OS installation and long-lived offline lifecycle were not tested.

## Before a production release

1. Run the included CI on the new repository, including the PostgreSQL suite and container smoke test. Review dependency audit results and build security updates.
2. Verify production sign-in behind Caddy with secure cookies and the original Host header; unauthenticated `/api/state` must return 401.
3. With a Personal API key, test a small Garmin date range, repeat it, compare units/counts with Garmin, then map gear and backfill historical windows. Confirm the token response shape.
4. Send two odometer readings and a replay from HA. Confirm only the delta affects wear. Test the configured Telegram/email actions and retry behavior.
5. Restore a fresh export to an empty test database and compare record counts before relying on backups.

Limitations are described in README. Particularly: single app instance, scan-based usage aggregation, no offline writes, no automatic reconciliation of Garmin windows older than 14 days without a manual resync, and no general sensor-staleness/credential-expiry notification system in this version.
