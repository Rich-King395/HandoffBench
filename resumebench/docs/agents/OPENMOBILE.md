# OpenMobile-2-9B

**English** | [简体中文](OPENMOBILE.zh-CN.md)

Status: registered in HandoffBench and HandoffRecovery. This GUI-only adapter uses the pinned AndroidWorld `qwen35_thought_session` reference. See the validation scope below before a full experiment.

## Configure

```dotenv
OPENMOBILE_BASE_URL=http://127.0.0.1:8013/v1
OPENMOBILE_MODEL=OpenMobile-2-9B
OPENMOBILE_API_KEY=
OPENMOBILE_TIMEOUT_SECONDS=300
OPENMOBILE_MAX_TOKENS=8192
```

**8192 is an example experiment value, not an official default.** The official backend omits max_tokens, so this adapter requires an explicit positive output limit instead of inheriting another model's budget. Use the same value for baseline and Recovery. Port 8013 is an example; configure the service you deploy. OPENMOBILE_MODEL must match the identifier actually served by your endpoint; the short name above is not a claim about a server default.

The checkpoint needs a separate Qwen3.5-compatible serving environment. The pinned model card lists vLLM 0.19.1 / SGLang 0.5.10.post1 and a 65536-context TP=2 example. These are reference settings, not proof of compatibility or resource availability on this host. Do not upgrade environments used by active experiments. Your service smoke must verify three image slots and native tool-role observations.

## Protocol

| Item | Adapter behavior |
| --- | --- |
| Native response | Thought: paragraph followed by one XML mobile_use call; official JSON/native-SDK envelope compatibility is accepted |
| Thinking / sampling | enable_thinking=false, temperature=0, timeout=300 seconds; output limit explicit |
| Request | Chat Completions; tool schema remains inside system text; no tools= or forced JSON response format |
| Session | First user message contains the task and PNG; later observations are tool messages, with native call IDs |
| History | All valid own Thought/action text; newest three image slots including current, older slots retain the exact collapse placeholder |
| Image | Original PNG, no resize/overlay; server uses checkpoint vision processor |
| Coordinates | 0 <= c < 1000; int(c / 1000 * axis_size), matching the AndroidWorld execution path |
| Terminal | terminate success/failure and answer stop the episode; answer content/kind retained; independent evaluator decides task success |
| Budget | Shared 30 GUI decisions by default, configurable; takeover free; one request per decision |

The task query is frozen at each Recovery scope's first turn. Original and fallback retain the original scope query; isolated VERIFY and EXECUTE start fresh histories. The existing original_snapshot mode is retained as an explicit alternative. Recovery guidance uses the existing host helper. Native tool screenshot messages contain observations, not an added Last Action Feedback summary.

## Actions and explicit differences

- Native click, long_press, swipe, type, system_button, wait, answer and terminate are mapped. Existing upstream aliases open/open_app, left_click and key are handled without exposing app-native tools.
- Type appends without clearing, treats embedded newlines as Enter, then presses Enter after nonempty text, following the AndroidWorld host. Empty type does nothing. Appium sends exact text rather than the reference's word splitting. XML framing whitespace is stripped as in the reference; quoted JSON string parameters can preserve leading/trailing spaces. Other agents' text and replace_text behavior is unchanged.
- Menu and key execute actual key events instead of the reference driver's no-op wait. The declared time field is honored for long_press/wait; the reference transform ignores it. These execution differences are explicit in the source descriptor.
- No SDK, empty-response, missing-Thought or formatting retries. A complete action without Thought is accepted by the final native parser and does not trigger another request. Invalid output consumes one decision and is not appended as a valid history turn. Unknown/malformed actions are rejected instead of guessing coordinates or silently waiting.
- The native prompt has **no independent continuous drag tool**. Native swipe remains swipe. VLC queue reordering must be checked on a real device before formal all-task experiments; no drag extension is silently added and no tasks are silently removed.
- Appium is required for nonempty type-and-Enter input. ADB-only execution fails explicitly before input. Unicode, newline/Enter side effects and physical swipe/drag reachability remain mock-verified only.

## Validate offline, then smoke

From HandoffBench:

```bash
python -m unittest tests.agents.test_resumebench_openmobile tests.devices.test_resumebench_openmobile_actions tests.cli.test_resumebench_openmobile_cli
python main.py --agent openmobile --mode no_takeover --start-id 2 --end-id 2 --validate-only
```

After an independent model endpoint and an idle, aligned Android environment are ready:

```bash
python scripts/run_resumebench_batch.py --tasks 2 --agent openmobile \
  --modes no_takeover takeover --max-decisions 30 \
  --device "$DEVICE" --adb "$ADB_PATH" --appium-url "$APPIUM_URL" \
  --environment-baseline "$BASELINE" --dry-run
```

This only constructs a plan. Remove dry-run for a later authorized real smoke. Verify a valid takeover and independent terminal scoring before scaling up. Offline 200x2 plan generation does not establish all-task action reachability.

From HandoffRecovery:

```bash
HANDOFFBENCH_ROOT=/path/to/ResumeBench PYTHONPATH=src \
  python -m unittest tests.integration.test_openmobile
```

Use `--local-agent openmobile --executor-adapter openmobile --configuration-source handoffbench_provider_validate_configuration --completion-policy native --condition-updates disabled --disable-completion-check --recovery-history-mode isolated --max-decisions 30`. Constraints/uncertain injection stays disabled. Model settings come from the Benchmark configuration; explicit CLI mode requires an output-limit flag. No Coordinator, Planner or scoring change is required.

## Sources

- [Pinned native backend](https://github.com/OpenMobile2/OpenMobile2-Code/blob/06e8beda67cc888fd5a47c4d27380ae05fc11db7/AndroidWorld/android_world/agents/session/backends/qwen_thought.py)
- [Pinned session runtime](https://github.com/OpenMobile2/OpenMobile2-Code/blob/06e8beda67cc888fd5a47c4d27380ae05fc11db7/AndroidWorld/android_world/agents/session/agent.py)
- [Pinned action transform](https://github.com/OpenMobile2/OpenMobile2-Code/blob/06e8beda67cc888fd5a47c4d27380ae05fc11db7/AndroidWorld/android_world/agents/utils.py)
- [Pinned model card](https://huggingface.co/OpenMobile-2/OpenMobile-2-9B/blob/68ebbac4d5bdf725103a22d076122b8aa883a0f2/README.md)

Maintained entry points: agents/openmobile.py, models/api_method_openmobile.py and models/prompts/openmobile_2_* under resumebench, plus executor/openmobile.py in Recovery. Upstream commits, prompt SHA and execution differences are frozen in openmobile_2_source.json.

Host timing follows the existing Runner settling policy in both baseline and Recovery; the adapter does not force a zero delay.

## Validation scope

The registered entry points, native request/response transport and action mapping are connected. Maintained [protocol and Runner tests](../../../tests/agents/test_resumebench_openmobile.py) cover offline behavior; a native model endpoint has been exercised. Run smoke tests against your own endpoint and device. Device records and task scores stay local; small functional checks do not establish full-suite capability or official performance reproduction.
