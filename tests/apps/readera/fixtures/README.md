These UI fixtures contain only normalized public XML and foreground activity.

`library.json` and `hidden_reader.json` preserve the actual activity/XML pair from
acceptance-v1 / 0001_2098_takeover_1 / run / private observations 000001 and 000017.
`reader_toolbar.json` uses the saved calibration XML
trial/screens/readera-epub-toolbar-via-content.xml and the independently measured
reader component org.readera/org.readera.read.ReadActivity. The old manual UI
check incorrectly supplied the library activity for this reader XML; that input
was not a measured activity and must not be reused as evidence.

`opening_transition.json` and `loaded_reader.json` retain actual activity/XML
pairs from acceptance-v2 / 0002_2098_replay_1 / private observations 000004 and
000005. The former already exposes the reader canvas while aeh/ags are present
and the bottom t9/t8 reading progress controls are absent. The latter exposes
those progress controls after the transition. The one-shot reveal must wait
for the loaded page, and must never match a visible title or Exit reading.

Round-two PDF fixtures `readera-pdf-open`, `readera-pdf-settled`,
`readera-pdf-toolbar`, and `readera-have-read-committed` preserve the
2026-09-23 round-two `calibration/screens` raw XML and corresponding
`.activity.json` readings. Only the ordinary Appium `normalize_source` class-tag
conversion and Android component expansion were applied. The open-frame still
contains library `hs` despite already reporting the reading activity; the settled
PDF uses `s9`/disabled `s8` (not EPUB `t9`/`t8`). The toolbar has two `api` IDs,
so the handoff matches the exact document title together with Exit reading.
