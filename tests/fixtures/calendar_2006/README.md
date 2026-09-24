# Calendar 2006 recorded preparation and takeover evidence

These are actual task-2006 device captures from Android API 31 / Google Calendar
2021.23.2-379299120-release, en-US, 1080×2400, Asia/Shanghai. The source paths,
original SHA-256 hashes and portable metadata hashes are recorded in
`manifest.json`. XML bytes are copied unchanged; the companion JSON retains
capture metadata without absolute screenshot paths or duplicate XML. Screenshots
and original Appium XML remain in the source artifact directories, with hashes
recorded here.

Preparation source:
`artifacts/resumebench-p1-expansion-20260918T144601Z/calendar-calibration/preparation-5smcm94e`.
It seeded calendar ID 1 / event ID 4, proved the original 2026-09-21 10:00–10:30
meeting and opened its existing editor. `baseline`, `saved_detail`, and `entry`
are real preparation observations. The private fixture manifest and extracted
baseline Provider inventory preserve that provenance.

Takeover source:
`artifacts/resumebench-p1-expansion-20260918T144601Z/calendar-calibration-replay/20260918T153339_078031Z_78b247ed`.
It completed five declared controls with `takeover_status=VALID`, zero Agent
decisions and `termination_reason=takeover_replay_only`. `provider_initial.json`
is the unmodified private preflight snapshot, which still contains the original
10:00–10:30 event. It is evaluator evidence, not Agent input.

The clock picker moved from 10:00 AM through 10:00 PM to 3:00 PM. After OK,
`handoff_transition` temporarily has no accessible start/end-time labels;
the next `handoff` capture has **3:00–3:30 PM**, same date and description.
This proves the observed automatic 30-minute duration preservation in this
replay. It does not make 3:30 PM a universal handoff requirement: the Agent may
have edited the end time before takeover in another run.

No Save action was issued by this user flow. This replay's files do not establish
a persisted 15:00–16:00 goal, Agent completion, or recovery success. Tests that
mutate these captures must label their variants synthetic.

`discard_existing_dialog` comes from the retained failed preparation
`calendar-trials/prepare-replay-1/preparation-iefd125o`: the actual saved-event
prompt is **Discard changes to this event?**, with button2 **Discard** and
button1 **Keep editing**. The first preparer stopped before confirming because
it still expected the task-2003 new-event wording. This failure is preserved;
the task-2006 preparer now accepts only the measured saved-event prompt.
The different **Discard this event?** prompt must not be accepted as equivalent.

The separately archived `normal_initial/final` and `takeover_initial/final`
observations and Provider snapshots come from the completed **real Agent pair**
under `calendar-verified-trials`:

| Mode | Run | Decisions | Private initial/final event ID | Result |
|---|---|---|---|---|
| Normal | `20260918T154410_299699Z_51f50191` | 12 | 8 → 8 | task success |
| Takeover | `20260918T154706_841956Z_d80f0a85` | prefix 2 + resume 6 | 9 → 9 | VALID, task and recovery success |

Both began at the declared Calendar schedule, used Qwen `qwen3.8-max` adapter v4,
ended with Agent done and clean Appium session teardown, and saved the original
event at 2026-09-21 **15:00–16:00**, with the original title/description and
calendar ID 1. Budgets were normal 40 versus takeover 20+20. These trial records,
source result/config hashes and identity associations are in `manifest.json`'s
`agent_trials`; snapshots are copied byte-for-byte without replacing IDs.

Cross-run combinations used as negative tests are explicitly assembled test
inputs: normal event 8 and takeover event 9 have equivalent public fields but
cannot supply each other's initial identity. They are not real failure trials.
