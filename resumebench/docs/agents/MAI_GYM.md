# MAI-Gym-9B

**English** | [简体中文](MAI_GYM.zh-CN.md)

Status: registered in HandoffBench and HandoffRecovery. See the validation scope below; full-suite evaluation remains separate.

## Configure

Use the matching HandoffBench and HandoffRecovery revisions. Deploy a separate compatible model service; installing the adapters does not start one.

```dotenv
MAI_GYM_MODEL=MAI-Gym-9B
MAI_GYM_BASE_URL=http://127.0.0.1:8014/v1
MAI_GYM_API_KEY=EMPTY
MAI_GYM_TIMEOUT_SECONDS=600
MAI_GYM_MAX_TOKENS=8192
MAI_GYM_TEMPERATURE=0
MAI_GYM_TOP_P=1
```

The endpoint is an example; configure the service you deploy. The output limit is required; 8192 and the 0/1 sampling profile are explicit experiment choices, not claimed official evaluation defaults. Configure adequate service context length for the task, accumulated text and up to ten images. Do not reuse another model's three-image limit or disable thinking to fit a shorter context.

When using a Transformers-based server, honor the tokenizer’s native chat EOS as well as the configured text EOS. This checkpoint has no separate generation_config.json; stopping only at the text EOS can generate imaginary follow-up turns. Verify one native call per response; do not hide this error by taking the first call.

The checkpoint uses Qwen3.5 architecture. Its checked-in processor and chat template must remain authoritative. Verify serving-runtime compatibility in an isolated environment, preserving current experiment dependencies. Serve raw native text without automatic tool-call extraction or a substituted chat template. Template defaults enable thinking and do not preserve older thinking; the adapter reconstructs separated reasoning fields as the official client does.

For the Benchmark, use `--agent mai_gym` with the existing `no_takeover` or `takeover` command. Start with offline configuration checks, then one device smoke in each mode before a full batch. See [installation](../guides/CLEAN_INSTALL.md).

For Recovery, use the paired Executor:

```bash
--local-agent mai_gym --executor-adapter mai_gym \
--configuration-source handoffbench_provider_validate_configuration \
--completion-policy native --condition-updates disabled \
--disable-completion-check --recovery-history-mode isolated \
--recovery-constraints disabled --recovery-uncertain disabled \
--max-decisions 30
```

Provider mode reads the same Benchmark model, endpoint, output limit, temperature and top_p. Direct `ExecutorSpec` callers must set max_tokens deliberately; its generic inherited default is not an MAI-Gym recommendation. Explicit-spec CLI mode requires `--local-max-output-tokens` and uses the experiment sampling profile 0/1. Python configuration also accepts explicit temperature/top_p.

## Native contract

| Item | Behavior |
| --- | --- |
| Reference | [Official agent sources](https://github.com/Tongyi-MAI/MAI-Gym/tree/dc279a3735f0d59f9b9b9806f1fc8cd99c28e6f9/src/mai_gym/agents), commit `dc279a3735f0d59f9b9b9806f1fc8cd99c28e6f9` |
| Weights | `Tongyi-MAI/MAI-Gym-9B`, revision `176656ae6a034a0ebf57e8fa67e73015b6e2d98a` |
| Output | Native `<think>` and one `<tool_call>` containing mobile_use JSON with action_type |
| Input | Original public PNG, system prompt, one task query, user screenshot / assistant reply history |
| History | Official windows_wise W=10, overlap=2; older screenshots become `<image_collapsed>`, text remains |
| Invalid reply | One counted decision, retain its observation/window position, omit the invalid assistant reply |
| Coordinates | `int(float(c)/999*axis_size)`, with the exact 999 edge clamped to the last pixel |
| Termination | Native terminate/answer signals; the Benchmark independently determines task success |

The prompt contains only public app identities. No task fixtures, evaluator evidence, XML or takeover scripts are sent to the model. Native task-start reset uses the existing public lifecycle callback, without inference or control-return prompt injection. Recovery reuses the same parser/mapper and freezes each scope's task query. Isolated scope history does not reset the task GUI budget. No Last Action Feedback is inserted.

## Execution differences and pending acceptance

- No SDK or parse retries, JSON repair, multi-action execution, MCP tools or hidden app-name model calls. Unsupported/malformed output is recorded rather than silently replaced with a wait.
- Pinned parser quirks are retained: menu maps to Home; terminate with a non-null answer becomes an answer before status handling. These are explicit compatibility choices.
- Appium `append_text` sends the exact string to the focused field, without clearing or an implicit Enter. Empty input is a no-op. ADB-only execution rejects nonempty input before mutation. This is a host execution profile; official public agent files do not establish the complete device input backend.
- Native drag uses the existing continuous Appium W3C gesture, 600 ms hold and 600 ms movement. Double-click and long-press reuse existing checked actions. These timings require device validation; no independent swipe tool is added.
- Wait honors finite nonnegative waiting_time; an omitted value uses the host's explicit one-second default. Existing action deadlines still apply.
- ask_user stops with reason `requires_user_input`; no synthetic user answer or extra Planner call is invented. This interaction limit must be separated from model reasoning failures when interpreting results.
- Strict argument validation and the 999 edge correction differ from the permissive reference parser. Both baseline modes and Recovery use the same adaptations. The template is archived unchanged; its rendered app list is adapted to the eighteen Benchmark apps.

Source hashes and differences are recorded in [mai_gym_source.json](../../models/prompts/mai_gym_source.json). Offline request/action/window tests do not establish official performance reproduction. The native ten-image window has been exercised with a real model endpoint. Unicode/newline input, rolling/held drag and VLC reachability still require device validation.

Host timing follows the existing Runner settling policy in both baseline and Recovery; the adapter does not force a zero delay.

## Validation scope

The registered entry points, native request/response transport and action mapping are connected. Maintained [protocol and Runner tests](../../../tests/agents/test_resumebench_mai_gym.py) cover offline behavior; a native model endpoint has been exercised. Run smoke tests against your own endpoint and device. Device records and task scores stay local; small functional checks do not establish full-suite capability or official performance reproduction.
