# v0.5.1 — Sub-component visibility

Released 30 November 2026.

Assets and Components now show assigned sub-components in both compact lists and photo grids: a count, the first two names and an expandable full list with types. Asset details list all currently installed components; component details list their direct active children. Overview asset cards also show installed-component counts.

Asset counts use current installations, including nested components, and exclude retired components and past installations. Component children use the saved parent relationship and exclude retired components; they may be unassigned to an asset. The display uses all records, independent of search, filters and pagination. This update does not change assignments or historical usage and needs no database migration.

Validation: frontend relationship tests and production build, plus release CI for SQLite/PostgreSQL and container startup.

Update TrueNAS:

```bash
sudo midclt call -j app.pull_images asset-tracker '{"redeploy": true}'
```
