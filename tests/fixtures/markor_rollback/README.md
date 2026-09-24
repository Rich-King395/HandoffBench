# Recorded Markor Undo states

These are real normalized UI XML captures from Markor 2.10.9 on API 31,
emulator-5554, en-US, 1080×2400. XML files were copied byte for byte; the small
JSON sidecars retain activity/screen metadata and identify the source XML and
its SHA-256. `manifest.json` binds them to the original recorded replay result.
Screenshots and full session events remain in the source artifact directory.

External preparation opened the existing `packing.txt`, moved the caret to the
end and entered ` Tickets.` with native Android text input. Its separate
preparation receipt proved that the saved complete file inventory still held
`Passport, charger.` and the unchanged `weekend.txt`; no replacement of the
whole editor body was used to fabricate the Undo history.

The model-free recorded takeover used the real Undo control nine times. Each
capture shows a strictly shorter suffix, ending at `Passport, charger.`.
The terminal Undo control is disabled, but **Save is still enabled** in this
recorded handoff. The enabled/disabled Save marker is therefore not a substitute
for independently reading saved bytes. The acceptance harness reads the private
complete file inventory after replay and before restoration; these UI fixtures
alone do not assert post-replay persistence.

The declared DAG also permits an Undo to remove multiple suffix characters if
its exact resulting text matches one shorter state. This particular recording
demonstrates the nine-step native-input path, not every possible input method.
Empty text, changes to the original prefix and unchanged outcomes are excluded.

Sources:

- Recorded preparation (local-only provenance): `artifacts/resumebench-rollback-20260919/calibration/markor-entry/preparation-tagyrdc5/result.json`
- Recorded replay (local-only provenance): `artifacts/resumebench-rollback-20260919/calibration/markor-undo-flow/20260919T094254_099104Z_5585cc88/result.json`
- [Fixed-version Undo implementation](https://github.com/gsantner/markor/blob/v2.10.9/app/src/main/java/net/gsantner/opoc/frontend/textview/TextViewUndoRedo.java)
