# Unsaved progress rollback captures

These are real UI captures from the pinned emulator, copied without XML edits.
Each adjacent JSON records its source directory and the original XML/state
SHA-256. Screenshot originals remain under that source artifact directory.

- `calendar_unsaved`: task 2006 has 3:00–3:30 PM visible in the existing editor.
- `calendar_confirm`: after Cancel, the saved-event prompt is “Discard changes
  to this event?”, with `android:id/button2` **Discard**. The enclosing dialog
  is **com.google.android.calendar:id/parentPanel**, not `android:id/parentPanel`.
- `calendar_original_schedule`: Discard returns to the schedule and shows the
  original 10:00–10:30 AM meeting. It does **not** directly return to details.
- `calendar_original_detail`: explicitly opening that unique schedule entry
  returns the original title/time/description detail. This is the final handoff.
- `contacts_unsaved_ready`: actual failed-replay capture after hiding the
  keyboard. Its editor has `scrollable=true`, while the name, new phone, old
  email, and two blank optional rows are all visible. A false assumption that
  the complete editor must be non-scrollable caused that replay to stop.
- `contacts_unsaved`, `contacts_confirm`, `contacts_original_detail`: subsequent
  controlled Cancel → Discard returns to Alex's original saved phone/email
  detail. The dialog container is `com.android.contacts:id/parentPanel`.

The Contacts guard validates the accessible six-field inventory and original
account/name/types. It permits a scrollable editor and does not claim that no
off-screen or inaccessible draft fields exist. The privately verified original
stored fixture and explicit discard/old-detail transition complete the declared
evidence boundary; runtime flow decisions receive no private provider data.

These captures establish the visible rollback transition and locator/check
structure. They are external calibration captures, not a model's decisions and
not independent evidence of Agent recovery success. Persistent identity/content
and run isolation must be checked in the separate acceptance records. Mutated
variants in tests are explicitly synthetic counterexamples.
