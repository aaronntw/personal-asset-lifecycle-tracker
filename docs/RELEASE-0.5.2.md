# v0.5.2 - Inspections do not consume stock

Released 30 November 2026.

Inspection forms no longer offer inventory consumption. The server rejects inspection requests containing an inventory item before writing care history or stock movements, including requests from older clients. This applies to both Assets and Components.

Service and replacement can still optionally consume stock. The empty option now says "Do not use inventory"; quantity appears only after selecting an inventory item. Switching from replacement to inspection cannot submit the retained stock selection.

Existing history and stock movements are preserved. To correct an earlier unintended deduction, use a positive inventory adjustment for the amount incorrectly consumed and record the reason in its note. No database migration is required.

Validation includes regression tests for both asset and component inspections and the existing service/replacement stock tests.

Update TrueNAS:

```bash
sudo midclt call -j app.pull_images asset-tracker '{"redeploy": true}'
```
