# Tasks creation reference UI evidence

Synthetic Tasks.org 13.6.3 editors, Android API 31, 1080x2400, English.
Captured 2026-09-25 during controlled ResumeBench engineering references.

- `2159-keyboard-before-entry.xml`: long title wraps; the keyboard clips the owned list row, before takeover.
- `2165-handoff.xml`: short title allowed earlier takeover; the due-date flow has finished and the keyboard is hidden.

These maintained public XML inputs reproduce the difference between revealing a clipped list and preserving an already valid handoff. No private database or account data is included. Tests must not depend on the local artifacts directory.
