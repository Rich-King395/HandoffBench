# Clock 2001 evidence

These nine XML files are byte-for-byte UiAutomator2 captures from Clock
6.2.1 (280557501), Android API 31, en-US, 12-hour time, 1080 × 2400.
`manifest.json` records the source capture directories and SHA-256 hashes.
The adjacent JSON files retain only capture metadata needed by offline checks;
they do not contain absolute screenshot paths or a duplicate XML document.

`baseline` contains two existing, disabled, unlabeled alarms: 8:30 AM Monday–Friday
and 9:00 AM Sunday/Saturday. `entry` adds a saved, enabled, unlabeled 7:30 AM
alarm with no repetition. `handoff` adds the label “Morning commute” without
completing repetition. `all_days` repeats on all seven days and is a negative
task-completion example. `weekdays_expanded` and `weekdays_collapsed` contain the
correct repeating alarm. The collapsed capture followed a visit to the Clock
tab and a return to the Alarm tab, so the label and days were read again after
leaving the editor. The label and time editors are unsupported terminal views.

These recordings validate XML check behavior; they are not Agent scores or
independent live flow replays. The accompanying tests mark all altered XML as
**synthetic mutations**. No modified XML is represented as a device recording.
The verifier's supported fixture has a complete, non-scrollable alarm list; this
evidence does not prove the contents of an off-screen alarm database.
