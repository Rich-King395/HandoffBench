# Setup and first run

**English** | [简体中文](CLEAN_INSTALL.zh-CN.md) · [Home](../../../README.md) · [Experiments](BATCH.md)

> **Documentation preview:** this branch contains documentation only. Guides describe the forthcoming source release; current code is on [main](https://github.com/Rich-King395/ResumeBench/tree/main).

## 1. Install the Python environment

Run the [README installation commands](../../../README.md#-get-started) first. All commands below run from the HandoffBench repository root with that Python environment activated.

| Requirement | What to prepare |
| --- | --- |
| Host | Linux x86_64, Python 3.10–3.12, JDK, Bash, curl, tar/xz and unzip |
| Android | Android SDK with platform-tools, emulator and a compatible system image; an AVD with snapshot support |
| Apps | The versions, permissions and initial data required by your selected tasks |
| Agent | A compatible commercial API or a separately deployed local model service |
| Local model serving | Sufficient GPU memory and the model-specific serving environment |

The current task profiles use **Android API 31, 1080 × 2400, 420 dpi, en-US, portrait, Asia/Shanghai**. Match these settings when creating your emulator.

Use a dedicated test emulator. Some task checks require access to private app data; an ordinary unmodified personal phone is not an equivalent environment.

## 2. Start Android and Appium

Install the Android SDK and create your AVD first. Set these values to your installation and AVD name:

```bash
export ANDROID_SDK_ROOT=/path/to/android-sdk
export AVD_NAME=benchmark_demo
export ADB_PATH="$ANDROID_SDK_ROOT/platform-tools/adb"
export DEVICE=emulator-5554
export APPIUM_URL=http://127.0.0.1:4723

RESUMEBENCH_PYTHON="$(command -v python)" \
RESUMEBENCH_ANDROID_SDK="$ANDROID_SDK_ROOT" \
  bash scripts/setup_appium.sh
```

The setup script installs project-local Appium and UiAutomator2. It reuses your SDK; it does not create an AVD, install all apps or prepare their data.

Start the emulator in a separate terminal with the same SDK and AVD variables:

```bash
"$ANDROID_SDK_ROOT/emulator/emulator" -avd "$AVD_NAME" -port 5554 \
  -no-window -no-audio -gpu lavapipe -no-snapshot-load -no-snapshot-save
```

Start Appium in another terminal, from the repository root:

```bash
APPIUM_PORT=4723 APPIUM_SYSTEM_PORT=8210 \
APPIUM_DEVICE_UDID=emulator-5554 APPIUM_SESSION_DISCOVERY=1 \
  bash scripts/start_appium.sh
```

Back in the task terminal, check both services:

```bash
"$ADB_PATH" devices -l
curl --fail "$APPIUM_URL/status"
```

Use the server root URL, without `/wd/hub`. A ready Appium server does not confirm that app versions or task data are correct.

## 3. Prepare apps and save a baseline

For a first trial, use **Clock public instance `2` / stable task ID `2001`**. Follow its [app version and initial-state requirements](https://github.com/Rich-King395/ResumeBench/blob/main/resumebench/docs/apps/clock/CLOCK_2001.md#%E6%A0%87%E5%AE%9A%E8%8C%83%E5%9B%B4%E4%B8%8E%E5%88%9D%E6%80%81): English portrait UI, the specified Clock version, and the two protected original alarms.

Other tasks require their own app data. Consult the [task catalog](https://github.com/Rich-King395/ResumeBench/blob/main/resumebench/configs/tasks.json), [app guides](https://github.com/Rich-King395/ResumeBench/tree/main/resumebench/docs/apps) and [preparation tools](https://github.com/Rich-King395/ResumeBench/blob/main/scripts/README.md). There is no single script that installs and initializes all 18 apps.

After preparing the apps required by your chosen profile, create a baseline on **your own emulator**:

```bash
export AVD_DIR=/path/to/benchmark_demo.avd
export BASELINE="$PWD/.runtime/environment-baselines/demo.json"

python scripts/manage_resumebench_environment.py create \
  --device "$DEVICE" --adb "$ADB_PATH" --appium-url "$APPIUM_URL" \
  --profile pilot_v1 --baseline-id demo-v1 --snapshot-name demo_v1 \
  --avd-dir "$AVD_DIR" --emulator "$ANDROID_SDK_ROOT/emulator/emulator" \
  --output "$BASELINE"
```

`pilot_v1` requires the Clock, Contacts and Markor initial states, even when the first selected task is Clock. For the full 200-instance suite, initialize all required apps and create a separate baseline using `--profile full_suite_v6` and new baseline/snapshot names. Baseline creation verifies existing state; it does not initialize missing app data.

A baseline is tied to its device, AVD and snapshot. Create one for each experiment environment. More profile requirements and recovery commands are in the [environment reference](https://github.com/Rich-King395/ResumeBench/blob/main/resumebench/docs/guides/ENVIRONMENT_RESET.md).

## 4. Configure an agent

Create a local configuration without overwriting an existing one:

```bash
cp -n .env.example .env
```

Edit `.env` with your own values. Existing shell environment variables take precedence over `.env` for model configuration.

| `--agent` | Configuration fields | Setup reference |
| --- | --- | --- |
| `qwen` | `DASHSCOPE_API_KEY`, `QWEN_MODEL`, `QWEN_BASE_URL` | [.env.example](https://github.com/Rich-King395/ResumeBench/blob/main/.env.example) |
| `deepseek` | `DEEPSEEK_API_KEY`, `DEEPSEEK_MODEL`, `DEEPSEEK_BASE_URL` | [DeepSeek](https://github.com/Rich-King395/ResumeBench/blob/main/resumebench/docs/agents/DEEPSEEK.md) |
| `openai` | `OPENAI_API_KEY`, `OPENAI_MODEL`, `OPENAI_BASE_URL` | [OpenAI / Claude](https://github.com/Rich-King395/ResumeBench/blob/main/resumebench/docs/agents/OPENAI_CLAUDE.md) |
| `claude` | `ANTHROPIC_API_KEY`, `CLAUDE_MODEL`, `CLAUDE_BASE_URL` | [OpenAI / Claude](https://github.com/Rich-King395/ResumeBench/blob/main/resumebench/docs/agents/OPENAI_CLAUDE.md) |
| `phonebuddy` | `PHONEBUDDY_BASE_URL`, `PHONEBUDDY_MODEL`, optional `PHONEBUDDY_PROMPT_PATH` | [PhoneBuddy](https://github.com/Rich-King395/ResumeBench/blob/main/resumebench/docs/agents/PHONEBUDDY.md) |
| `holo` | `HOLO_BASE_URL`, `HOLO_MODEL` | [Holo](https://github.com/Rich-King395/ResumeBench/blob/main/resumebench/docs/agents/HOLO_LOCAL.md) |
| `gui_owl` | `GUI_OWL_BASE_URL`, `GUI_OWL_MODEL` | [GUI-Owl](https://github.com/Rich-King395/ResumeBench/blob/main/resumebench/docs/agents/GUI_OWL.md) |
| `ui_voyager` | `UI_VOYAGER_BASE_URL`, `UI_VOYAGER_MODEL` | [UI-Voyager](https://github.com/Rich-King395/ResumeBench/blob/main/resumebench/docs/agents/UI_VOYAGER.md) |
| `qwen35` | `QWEN35_BASE_URL`, `QWEN35_MODEL` | General local VLMs (available with the source release: `resumebench/docs/agents/GENERAL_LOCAL_VLM.md`) |
| `lfm25_vl` | `LFM25_VL_BASE_URL`, `LFM25_VL_MODEL` | General local VLMs (available with the source release: `resumebench/docs/agents/GENERAL_LOCAL_VLM.md`) |

Local services also accept their provider-specific API key if authentication is enabled. The served model name must match the configured model ID. PhoneBuddy additionally requires its downloaded, pinned upstream prompt. Model-specific serving dependencies may need a separate environment.

Use the endpoint format required by the selected adapter: local SDK clients generally take a `/v1` base URL; Claude takes a complete Messages endpoint. Choose a vision-capable model and verify your provider supports the required image interface. Weights and credentials stay local.

## 5. Run a task in both modes

First generate an offline plan; this does not contact Android or a model:

```bash
python scripts/run_resumebench_batch.py \
  --tasks 2 --agent qwen --modes no_takeover takeover \
  --scenario-policy first --repetitions 1 --max-decisions 30 \
  --device "$DEVICE" --dry-run
```

Then run the two real trials using your verified baseline:

```bash
python scripts/run_resumebench_batch.py \
  --tasks 2 --agent qwen --modes no_takeover takeover \
  --scenario-policy first --repetitions 1 --max-decisions 30 \
  --device "$DEVICE" --adb "$ADB_PATH" --appium-url "$APPIUM_URL" \
  --environment-baseline "$BASELINE" --environment-verification light \
  --on-task-error stop --output-dir results/clock-first-run
```

Replace `qwen` to select another configured agent. Use a new output directory for each run. Inspect `report.md` and `summary.json`; confirm that the takeover trial actually reports `VALID` before treating it as a recovery observation.

Continue with [batch experiments, outputs and development](BATCH.md).
