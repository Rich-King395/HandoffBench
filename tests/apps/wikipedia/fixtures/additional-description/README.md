# Wikipedia description-takeover search navigation

Measured on emulator-5556, Wikipedia 50608-r-2026-09-15, Android API 31,
1080×2400, en-US, on 2026-09-25. These public GUI hierarchies are from task2162's
first takeover reference. They contain the synthetic query Golden Gate Bridge
and public Wikipedia search results, with no account data or business snapshots.

- `search_after_article_back.xml`: private capture000008, 04:14:33 UTC, after
  leaving the full article. The search activity has one visible Navigate up.
- `search_after_system_back.xml`: private capture000009, 04:14:34 UTC, after an
  Android Back action. The activity is still SearchActivity, so treating this
  frame as Home is incorrect. The same Navigate up button remains available.

The regression requires that each frame select the search-navigation branch,
reject Home, and uniquely resolve the measured toolbar Navigate up control.
It proves selector/guard correctness only; the repaired click must also pass
live acceptance. Source failure: local-reference-v2 / 0005_2162_takeover_1 /
20260925T041410_175708Z_83102c80. No runtime path depends on that local archive.

`share_after_save.xml` is the public hierarchy after saving the exact user
purpose description in local-continuation-v4, task2162 takeover,
20260925T042429_118602Z_9fbfe013/private/000016 (2026-09-25). The native
ReadingListActivity share coachmark exposes only its balloon, literal prompt,
and Got it button: the underlying collection title and description are absent.
The dismissal branch is allowed only after the exact target collection was
selected or its guarded editor was saved. It still returns to the unchanged
strict visible-list and private-inventory handoff checks.

`share_on_saved_prefix.xml` is the actual public Agent observation000004 from
local-continuation-v5/0019_2162_takeover_1_from_saved,
20260925T043149_890218Z_242561a7, after opening the protected collection from a
fresh baseline. This reference prefix must dismiss the literal Share tooltip
with Got it before opening its original article. The alternative maintained
reference includes this public action in its 12-decision shared budget. This
input is separate from the later private takeover popup capture above.


`empty_destination_before_stale.xml` is the real public hierarchy from
local-continuation-v6/0020_2162_replay_1,
20260925T044535_517526Z_d9ff0edc/private/000008. At 04:45:44.226 UTC the
exact target-list row click completed; page source at 04:45:44.586 still showed
the empty Bridge Walk Reading list without a Share coachmark. The guard passed,
but the single overflow click failed with StaleElementReferenceException at
04:45:44.831 after a successful lookup and displayed/enabled checks. The archive
has no post-failure hierarchy, so the precise subsequent window is unproven;
this timing is consistent with the delayed Share overlays measured above.
The regression checks that the early list and measured overlay remain mutually
exclusive guarded branches, and neither establishes the final handoff. The
2162 flow now requests a bounded four-second post-action settle after opening
the exact destination and saving its editor, followed by a fresh capture and
unchanged strict branch checks. It does not retry clicks or treat waiting as
success. Live acceptance remains separate from these selector regressions.
