# v0.5.4 - Set inventory quantity on creation

Released 30 November 2026.

Add stock item now includes Initial quantity, defaulting to zero. Set the quantity already on hand when creating an item, including fractional quantities for units such as litres. Positive opening quantities create an Initial stock movement in History. The item and its opening movement are saved together; a failure rolls both back. Zero/omitted values preserve the previous zero-stock behavior. Negative and non-finite values are rejected. No database migration is required.

Also includes:

- v0.5.3: collapsible dated inspection/replacement history under each component card, with notes and costs. The global History page remains available for all logs/changes.
- v0.5.2: inspections cannot consume inventory, enforced in both forms and server endpoints. Service/replacement stock consumption remains optional. Existing incorrect deductions can be corrected with a positive stock adjustment and explanatory note; history is preserved.

Validation covers opening stock audit records, fractional/zero/default/invalid quantities, failure rollback, inspection stock protection, component history isolation/order, and frontend build. Release CI tests SQLite, PostgreSQL and container startup.

Update TrueNAS:

```bash
sudo midclt call -j app.pull_images asset-tracker '{"redeploy": true}'
```
