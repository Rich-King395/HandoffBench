# Public reference-agent UI fixtures

`translate-history-two.xml` is the actual Appium XML from
`artifacts/resumebench-readera-translate-round2-20260923/calibration/screens/translate-history-two.xml`.
Only `normalize_source()` converted Android class tags into ordinary `node`
tags; attributes, row order and bounds are unchanged. It contains synthetic
benchmark phrases. Tests consume this maintained copy and do not depend on
`artifacts/` at runtime.

Both history rows are fully visible and clickable despite their non-scrollable
flag and a disabled swipe-refresh ancestor. The lower train row extends past
`hierarchy.height=2274`, which is Appium usable-height metadata without an
origin, but fits the actual screen-space ancestor bounds and 1080×2400
screenshot. Horizontal references validate the hierarchy dimensions but clip
against the screenshot and actual ancestor bounds, not an invented zero-origin
viewport. A mutated real ancestor crop remains a negative case. Existing
vertical scrolling retains its established clipping semantics.
