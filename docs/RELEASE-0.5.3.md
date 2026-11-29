# v0.5.3 - Component care history on cards

Released 30 November 2026.

Each component entry in the compact list or photo grid now has a collapsed Inspection / replacement history section. Expand it to see that component's inspections, replacements, services and removals, newest performed date first, with notes and recorded costs. The same section is available in component details. Backdated entries appear by performed date; timestamps follow the app timezone. Retired components retain their own history, while a replacement component has its own separate history.

The main History page continues to show all logs and changes. Filters and pagination do not truncate a component's history. Long histories scroll within the expanded section to keep the collection manageable. No database migration is required.

Includes the v0.5.2 fix preventing Asset and Component inspections from consuming inventory. Existing incorrect stock deductions can be corrected through a positive inventory adjustment with an explanatory note; existing history is not rewritten.

Validation: frontend history isolation/order tests and production build, backend inspection stock regression tests, and release CI for both databases and container startup.

Update TrueNAS:

```bash
sudo midclt call -j app.pull_images asset-tracker '{"redeploy": true}'
```
