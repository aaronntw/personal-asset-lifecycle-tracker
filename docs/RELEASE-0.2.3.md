# Version 0.2.3 · 29 November 2026

Add, Edit and Duplicate Component now show only **In use since**. The separate optional Installation date/time field has been removed. The Install / transfer dialog uses the same label.

With an asset selected, In use since represents the current installation start. It still defaults to the selected asset's date until manually changed. Correcting it updates the active installation and recalculates usage, rather than merely changing the component's calendar date. Completed installation intervals are preserved, and corrections that overlap previous installations or violate parent/child installation order are rejected. Unchanged timestamps retain their original precision. Existing components display their recorded active installation date; no database migration or history rewrite is needed to upgrade.

59 backend tests pass locally, including current-date corrections, usage recalculation, transfers, legacy installations, unassigned parts and parent/child validation. The frontend build and summary test pass. Browser checks confirm exactly one date control in Add and Edit, with edited dates persisting after save/reopen. Cloud validation and image publication results are available in GitHub Actions.
