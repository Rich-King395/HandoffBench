# Breezy calibrated UI fixtures

Captured on emulator-5558, API 31, Breezy Weather 6.2.2. All fixtures come from the 2026-09-23 implementation calibration. Paris results / Locations / London weather are from the original calibration; Celsius units and unit picker were refreshed from `calibration-v2` after recovery from interruption. Activity mappings are independently captured alongside `calibration-v2/screens/*.activity.json`: London/Locations use MainActivity, city search uses SearchActivity, and Settings/Appearance/Units/picker use SettingsActivity.

These are archived inputs for semantic selector and foreground identity regression, not runtime dependencies or model evaluations. Source: `artifacts/resumebench-loop-breezy-implementation-20260923/`.

Second-round theme fixtures were captured on the same pinned device and App on
2026-09-24, under `artifacts/resumebench-loop-breezy-round2-20260924/calibration/screens/`:

- `appearance-system.xml`: `breezy-appearance.xml`.
- `theme-picker.xml`: `breezy-dark-picker-ready.xml`.
- `appearance-light.xml`: `breezy-light-appearance.xml`.
- `appearance-dark.xml`: `breezy-dark-appearance-ready.xml`.
- `theme-handoff.xml`: `breezy-light-handoff.xml` (MainActivity); all other theme fixtures use SettingsActivity.

The regression tests reject Follow system, a value in the wrong preference row,
a duplicate matching row, and a theme picker mistaken for a committed setting.

Second-round city fixtures from the same calibration:

- `save-city-dialog.xml`: `breezy-paris-save-dialog-ready.xml` (SearchActivity).
- `location-edit.xml`: `breezy-paris-edit-ready.xml` (MainActivity). This dialog has no city name and **does not identify the takeover entry**.
- `paris-delete-confirm.xml`: `breezy-paris-delete-confirm-ready.xml` (MainActivity); the confirmation body explicitly names Paris.
- `two-cities.xml`: `breezy-two-cities-ready.xml` (MainActivity).
- `city-handoff.xml`: `breezy-city-handoff.xml` (MainActivity).

The city task's fixed entry is the Paris weather detail before opening its edit
panel. This publicly visible city binding avoids relying on an unnamed modal or
leaking private evaluator inventory to the Agent.

`paris-home-before-refresh.xml` is the public `observations/000003/ui.xml` from
`acceptance-v1/0018_2112_no_takeover_1/run/results/20260924T021549_035629Z_ffa5c238/`.
It proves the Paris detail identity but contains no loaded forecast: the first
Edit tap was ignored by the pinned App during refresh. The preparation tests
therefore require a real reversible open/close proof, including the entire
`run('entry')` chain; button enabled state alone is insufficient. This failed run
is retained and is not counted as device acceptance.
