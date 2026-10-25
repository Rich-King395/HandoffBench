# UI-Venus-2-9B

**English** | [简体中文](UI_VENUS.zh-CN.md)

Status: registered in HandoffBench and HandoffRecovery. Offline regression is covered; live validation scope is listed below. This is not a full-suite score.

## Configure

Prepare a separate Qwen3.5-compatible model serving environment with reasoning enabled. Do not reuse an occupied model endpoint. The service must accept three images per prompt and enough context for the full reasoning history; context sizing is part of the later serving smoke. The model card's intended server configuration itself requires deployment validation; this change installs or upgrades no dependencies.

```dotenv
UI_VENUS_BASE_URL=http://127.0.0.1:8012/v1
UI_VENUS_MODEL=UI-Venus-2-9B
UI_VENUS_API_KEY=
UI_VENUS_TIMEOUT_SECONDS=120
UI_VENUS_MAX_TOKENS=16384
```

Port 8012 is an example; configure the service you deploy. Keep credentials in your local environment. Require Appium for focused-field replacement, continuous drag and timed double tap. An ADB-only device rejects these capabilities explicitly.

## Check offline, then smoke

From HandoffBench:

```bash
python main.py --mode no_takeover --start-id 2 --end-id 2 --agent ui_venus --validate-only
python -m unittest tests.agents.test_resumebench_ui_venus tests.devices.test_resumebench_ui_venus_actions tests.cli.test_resumebench_ui_venus_cli
```

After a dedicated model service and an idle aligned Android environment are ready, use the standard batch entry for one instance in both modes:

```bash
python scripts/run_resumebench_batch.py --tasks 2 --agent ui_venus \
  --modes no_takeover takeover --max-decisions 30 \
  --device "$DEVICE" --adb "$ADB_PATH" --appium-url "$APPIUM_URL" \
  --environment-baseline "$BASELINE" --dry-run
```

Remove `--dry-run` only for the later real smoke. Validate an actual takeover and independent final scoring before expanding to `--all`. No model-specific preparation or evaluator is added.

## Fixed protocol profile

| Item | Adapter behavior |
| --- | --- |
| Request | OpenAI-compatible Chat Completions, one request, SDK retries 0 |
| Output | Native `<think>…</think><action>Click(point=(x,y))</action>` function text; no JSON/tool schema substitution |
| Images | Original PNG; no client resize or overlays; model's vision processor on the server |
| Coordinates | Numbers `0 <= c < 1000`; `int(c / 1000 * axis_size)` |
| History | Every valid own reasoning/action response; the two most recent past images plus current image; reset per task |
| Sampling | Agentic temperature 1.0; repetition penalty 1.05; frequency penalty 0.3; output limit 16384, configurable |
| Completion | `Finished` → done; `CallUser`/`Answer` → fail/native stop; independent Benchmark scoring |
| Recovery | Same request/parser/mapper via Executor; isolated history; native completion; conditions disabled; no completion check |
| Budget | Same shared 30 GUI decisions; takeover operations free; invalid outputs cost one decision |

The temperature follows the model card's agentic recommendation. Reference clients differ (0.0/0.1/0.6); penalties come from the mobile example and two-image history from its launch script. This is an explicit profile, not an assertion that all official clients use identical defaults. No extra response-format call or reasoning service is introduced.

## Native actions and execution differences

All 16 prompt actions are mapped. `Click`, `DoubleClick`, `LongPress`, `Swipe`, `Drag`, `Type`, `LaunchApp`, `Wait`, `GetScreenshot`, four system buttons, `CallUser`, `Answer` and `Finished` retain separate meanings.

- `Drag` uses one continuous Appium touch (600 ms hold + 1000 ms movement). The reference driver collapses Drag to ADB swipe; the adapter implements the prompt's hold-and-drag intent.
- `Type` clears the focused input before entering the exact string, including Unicode, empty text and punctuation, using Appium. It does not copy the reference client's fullwidth punctuation rewrites or install/switch an IME. Existing agents' `text` action still appends.
- `GetScreenshot` saves a new PNG under `/sdcard/DCIM/Camera` and requests media scanning. It is not an observation-only no-op.
- `LaunchApp` accepts public Benchmark app aliases or an explicit Android package; there is no additional model-based app resolver.
- `CallUser`/`Answer` stop the episode as in the reference host. They do not automatically trigger a new scripted takeover or fabricate user input.
- Strict parsing accepts one literal keyword call. Literal line breaks in string arguments follow the reference parser’s escaping rule. Malformed/multiple calls are not guessed or repaired. Native parsing/mapping failures consume one GUI decision; request, integration and device failures are separate errors. There are no internal retries.

Appium focused-element clearing, Unicode input, media visibility and drag reachability remain **mock-verified only**. Server context overflow is an explicit request failure; no silent reasoning-history truncation is applied.

## Sources and development

- [Pinned mobile example](https://github.com/inclusionAI/UI-Venus/blob/1ffbaf653fb3d5d08e9ea14b013865496d68408e/models/mobile/mobile_example.py)
- [Pinned model card](https://huggingface.co/inclusionAI/UI-Venus-2-9B/blob/90d6dfe13ece735f82793635b69bcc10c710e2ab/README.md)
- Vendored prompt and profile: `models/prompts/ui_venus_2_system.txt`, `ui_venus_2_source.json` relative to `resumebench/`.
- Adapter / transport: `resumebench/agents/ui_venus.py`, `resumebench/models/api_method_ui_venus.py`.

From HandoffRecovery:

```bash
HANDOFFBENCH_ROOT=/path/to/ResumeBench PYTHONPATH=src \
  python -m unittest tests.integration.test_ui_venus
```

For future Recovery runs, select `--local-agent ui_venus --executor-adapter ui_venus --configuration-source handoffbench_provider_validate_configuration --completion-policy native --condition-updates disabled --disable-completion-check --recovery-history-mode isolated`. Use the normal Planner and device setup; this adapter changes neither Coordinator nor scoring. Direct `ExecutorSpec` callers must supply their intended `max_tokens` explicitly (16384 for this profile); the generic spec's existing defaults are unchanged.

Host timing follows the existing Runner settling policy in both baseline and Recovery; the adapter does not force a zero delay.

## Validation scope

The registered entry points, native request/response transport and action mapping are connected. Maintained [protocol and Runner tests](../../../tests/agents/test_resumebench_ui_venus.py) cover offline behavior; a native model endpoint has been exercised. Run smoke tests against your own endpoint and device. Device records and task scores stay local; small functional checks do not establish full-suite capability or official performance reproduction.
