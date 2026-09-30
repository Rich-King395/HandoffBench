# Maps Distance units: recorded UI evidence

These ten normalized XML captures were recorded on the calibrated signed-out
Maps 11.129.0103 / Android API 31 / en-US / 1080×2400 environment. Each JSON
sidecar names its source artifact and includes the XML and original state hashes;
`manifest.json` lists every source. The XML is recorded evidence; the fake-device
navigation used by offline tests is a synthetic sequence of those recordings.

| Fixture | Recorded page and evidence |
| --- | --- |
| `home`, `profile` | Explore home and signed-out account menu |
| `settings_automatic`, `units_automatic` | Original Automatic summary and checked option |
| `settings_miles`, `units_miles` | Summary and reopened dialog after choosing Miles |
| `settings_kilometers_saved`, `units_kilometers` | Summary and reopened dialog after choosing Kilometers |
| `settings_kilometers`, `home_returned` | Back from units to Settings; Back from Settings directly to home |

The setting is saved when an option is chosen. That behavior is supported by the
real selection/reopen recordings. The private reader itself never selects an
option: it reads checked state and, when available, compares the Settings summary
before and after its navigation. This is UI evidence, not a database query.

`resumebench.maps_preferences` exposes:

- `classify_maps_page(state)`: returns `page` (`home`, `profile`, `settings`,
  `units`) and `distance_units` (`automatic`, `kilometers`, `miles`, or `None` for
  home/profile). Unsupported or ambiguous UI raises `MapsPreferencesError`.
- `read_maps_preferences(device, directory, deadline=...)`: records private
  captures, actions, selection evidence, and `receipt.json`. The directory must
  be new. It returns `status: ok` only after returning to the original page kind.
- `validate_maps_preferences_rule(rule)` and `check_maps_preferences(rule, state)`:
  validate `{source: maps_preferences, package: com.google.android.apps.maps,
  expected_units: ...}` and evaluate `state.maps_preferences`. `ui_check` is an
  optional named rule combined separately by the main Checker. A complete,
  restored but different setting gives `false`; absent/inconsistent evidence or
  failed restoration gives `error`.
- `HOME_PROFILE_SELECTOR`, `PROFILE_SETTINGS_SELECTOR`, and
  `SETTINGS_UNITS_SELECTOR`: calibrated read-navigation selectors reused by the
  external preparation helper.

The caller must enforce the calibrated environment and invoke the reader only
at preflight or terminal verification. It is not safe to navigate while an
Agent is acting. Private captures/action receipts must not enter Agent history.
Any compatibility `provider_status` field still describes this UI collection.

The reader supports only these four calibrated views, including the exact
recorded Settings viewport. It rejects other screens, route editors, foreign
windows, ambiguous controls and unrecognized transitions without guessing
recovery actions. Returning to home/profile means the same page kind, not
identical dynamic map pixels. The reader neither scrolls nor launches Maps;
it never taps unit options or other settings. A profile-origin read reopens the
profile after Settings returns directly to home.

`fragment.json` preserves the reviewed candidate configuration, with its
artifact source hash in `fragment_source.json`; it is archival, not the test
authority. After registration, the fragment tests extract Maps 2011 from the
current formal suite, then use temporary registries for schema-negative cases.
The frozen candidate itself is not evidence of a real Agent run.
The entry binds all unit choices to one dialog list; the handoff binds
the saved Kilometers summary to the Distance units row in the Settings list.
The goal verifies Distance units, not preservation of every unrelated setting.

`home_dynamic_hint` is the unchanged normalized XML from the 2026-09-26
Worker4 baseline-creation failure. The same signed-out Explore homepage showed
“Try gas stations, ATMs” instead of “Search here” in its unique search box. Its
sidecar records the original state/XML hashes; tests use this portable copy,
without reading `.runtime` or the historical creation directory. Only these two
recorded hints are accepted together with the existing structural home checks.
Search/result, route and popup counterexamples use other portable recordings
and explicitly marked in-memory mutations; they are not new device evidence.
