# Experiments and development

**English** | [简体中文](BATCH.zh-CN.md) · [Home](../../../README.md) · [Setup](CLEAN_INSTALL.md)

> **Documentation preview:** this branch contains documentation only. Guides describe the forthcoming source release; current code is on [main](https://github.com/Rich-King395/ResumeBench/tree/main).

Complete a [two-mode single-task run](CLEAN_INSTALL.md#5-run-a-task-in-both-modes) before a batch. Commands run from the repository root; `DEVICE`, `ADB_PATH`, `APPIUM_URL` and `BASELINE` refer to your verified environment.

<a id="任务场景与次数"></a>

## Task selection and run counts

| Selection | Meaning |
| --- | --- |
| `--tasks 2` | Public instance number; Clock example |
| `--task-id-space legacy --tasks 2001` | The same instance using its stable task ID |
| `--all` | All 200 active task instances |
| `--modes no_takeover` | Original task without user takeover |
| `--modes takeover` | User takeover followed by the original agent, without Harness assistance |
| `--scenario-policy first` | First registered takeover scenario per task; default |
| `--scenario-policy all` | Include all registered takeover scenarios |
| `--repetitions N` | Repeat each selected trial N times |

There are **200 active instances and 204 registered takeover scenarios** across 18 apps. Public numbers span 1–224 with 24 retired entries; numbering gaps are intentional.

| Full-suite selection, one repetition | Trials |
| --- | ---: |
| `no_takeover` only | 200 |
| `takeover`, first scenario | 200 |
| Both modes, first scenario | 400 |
| Both modes, all scenarios | 404 |

Takeover categories are browsing/page navigation, partial completion, full completion, additional edits, and progress rollback. A scenario may have more than one label; category totals need not equal the number of unique scenarios.

<a id="按基线选择任务"></a>

## Run a full baseline

Use a baseline you created and verified with **`full_suite_v6`**. Keep `--dry-run` for plan inspection, then remove it to execute:

```bash
python scripts/run_resumebench_batch.py \
  --all --agent phonebuddy --modes no_takeover takeover \
  --scenario-policy first --repetitions 1 --max-decisions 30 \
  --device "$DEVICE" --adb "$ADB_PATH" --appium-url "$APPIUM_URL" \
  --environment-baseline "$BASELINE" --environment-verification light \
  --on-task-error continue --output-dir results/phonebuddy-baseline \
  --dry-run
```

Change `--agent` and the output directory for another model. `--max-decisions N` accepts a positive integer; the default is 30. The budget is shared before and after takeover. User takeover actions do not consume or reset it.

With a baseline, `--on-task-error continue` records a safely sealed task error and moves to the next trial; `stop` stops the batch. Neither option retries the failed trial. Online app content and API availability can change independently of snapshots.

## Run experiments in parallel

Allocate a separate row of resources to every worker:

| Resource | Isolation required |
| --- | --- |
| Emulator | Separate AVD data directory and device serial |
| Appium | Separate server port and UiAutomator2 `systemPort`, pinned to that device |
| Baseline | Manifest and snapshot belonging to that worker |
| Local model service | Separate endpoint/process when independent inference is required; reserve GPU memory before starting |
| Output | Unique directory and terminal or tmux session |

Use the same app versions, task data, display settings, language, time policies and baseline profile across comparison workers. Check device locks and active sessions before reusing a worker. Separate API clients may still share a provider quota.

For a long run, open `tmux new -s baseline-demo`, run the validated batch command inside it, detach with `Ctrl-b d`, and return with `tmux attach -t baseline-demo`. Allocate resources before launching additional sessions.

## Read results

| File | Use |
| --- | --- |
| `report.md` | Human-readable progress and metrics |
| `summary.json` | Per-trial outcomes and batch state |
| `metrics.json` | Aggregated benchmark metrics |
| `plan.json` | Task selection, settings and source fingerprints |

Default outputs are under `results/`; `--output-dir` chooses a new location. Add `--save-details` when you need detailed per-trial evidence. Keep result directories and raw screenshots local.

Check task outcome, takeover validity, preparation/API/device errors and scoring status separately. A takeover that never triggers is not a valid recovery trial; an unscorable outcome is not evidence of model failure. Keep original records when reporting filtered subsets.

## Development and validation

| Change | Start here |
| --- | --- |
| Task instances / takeover scenarios | [Task configurations](https://github.com/Rich-King395/ResumeBench/tree/main/resumebench/configs), [task acceptance guide](https://github.com/Rich-King395/ResumeBench/blob/main/resumebench/docs/guides/TASK_ACCEPTANCE.md) |
| App setup and fixtures | [App preparation scripts](https://github.com/Rich-King395/ResumeBench/blob/main/scripts/README.md), [app guides](https://github.com/Rich-King395/ResumeBench/tree/main/resumebench/docs/apps) |
| Agent adapter | [Agent adapters](https://github.com/Rich-King395/ResumeBench/tree/main/resumebench/agents), [model clients](https://github.com/Rich-King395/ResumeBench/tree/main/resumebench/models) |
| Recovery methods | The separate [HandoffHarness repository](https://github.com/Rich-King395/HandoffRecovery/tree/docs-preview) |

For task changes, retain stable IDs, append public IDs without reusing retired numbers, and provide preparation, takeover, scoring and reference coverage. For model changes, document request/image/coordinate formats, parsing, errors and history; retain native protocols where required.

Validate in order: **offline tests → single-task smoke in both modes → a small batch → full suite**. Run the affected tests during development; use the full offline suite before a release:

```bash
python main.py --mode no_takeover --start-id 2 --end-id 2 --validate-only
python main.py --mode takeover --scenario clock_2001_label_alarm --validate-only
python -m unittest discover -s tests -t . -p 'test_resumebench_*.py'
```

Preserve shared budget accounting and keep Benchmark scoring independent from Harness metrics. Put shareable test inputs in the maintained test directories. Credentials, downloaded models, personal guidance and experiment artifacts remain outside public source changes; see [public distribution boundary](../../../PUBLIC_RELEASE.md).
