# HandoffBench

**English** | [简体中文](README.zh-CN.md)

An Android GUI benchmark for evaluating agents before and after a user takes control.

**18 apps · 200 task instances · 5 types of user takeover**

## 🧭 Choose your experiment

| Goal | Project / mode |
| --- | --- |
| Run an agent on the original task | HandoffBench: `no_takeover` |
| Test how the same agent continues after user intervention | HandoffBench: `takeover` |
| Add recovery assistance after user intervention | [HandoffHarness](https://github.com/Rich-King395/HandoffRecovery) |

Both HandoffBench modes are baselines without recovery assistance. The default budget is **30 GUI decisions**, configurable per trial; user takeover actions do not consume it.

New server or collaborator? Start with the [collaborator setup guide](resumebench/docs/guides/COLLABORATION.md).

## 🚀 Get started

Use Linux x86_64 and Python 3.10–3.12 for the supplied runtime.

```bash
git clone https://github.com/Rich-King395/ResumeBench.git
cd ResumeBench
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
python main.py --mode no_takeover --start-id 2 --end-id 2 --validate-only
```

This checks one task configuration offline. To run on Android, follow the [setup and first-run guide](resumebench/docs/guides/CLEAN_INSTALL.md), then the [experiment guide](resumebench/docs/guides/BATCH.md).

You supply the Android SDK, emulator, required app versions and initial data, plus API credentials or a local model service. These assets are separate from the source checkout. The full dependency installation includes PyTorch and vLLM.

<a id="qwen-configuration"></a>

## 📱 Apps and agents

| Area | Apps |
| --- | --- |
| Daily tools | Clock, Contacts, Google Calendar, Tasks.org, Markor, Fossify File Manager |
| Media and reading | Fossify Gallery, VLC, Wikipedia, AntennaPod, ReadEra |
| Web and online services | Chrome, Google Maps, Amazon Shopping, YouTube, Google Translate |
| Habits and weather | Loop Habit Tracker, Breezy Weather |

| Agent family | `--agent` choices |
| --- | --- |
| Commercial | `qwen`, `deepseek`, `openai`, `claude` |
| Specialized GUI agents | `phonebuddy`, `holo`, `gui_owl`, `ui_voyager`, `ui_venus`, `openmobile`, `mai_gym` |
| General local vision models | `qwen35`, `lfm25_vl` |

UI-Venus-2-9B (`ui_venus`), OpenMobile-2-9B (`openmobile`) and MAI-Gym-9B (`mai_gym`) are registered in both projects with their native protocols. Use native completion, disabled condition updates and disabled completion checks. OpenMobile and MAI-Gym require an explicit output token limit. Configure your own compatible model endpoint and run a single-task smoke before a full experiment. LFM2.5-VL remains experimental.

<a id="任务接管与验收记录"></a>

## 🛠 Extend the benchmark

- Add task instances or takeover scenarios using existing templates.
- Connect another agent while retaining its native model interface.
- Start with offline tests, then test both modes on one task before scaling up.

See [development and validation](resumebench/docs/guides/BATCH.md#development-and-validation) for entry points and checks.

## Documentation

[Setup & first run](resumebench/docs/guides/CLEAN_INSTALL.md) · [Experiments & development](resumebench/docs/guides/BATCH.md) · [Public distribution boundary](PUBLIC_RELEASE.md) · [HandoffHarness](https://github.com/Rich-King395/HandoffRecovery)

[Known validation issues](resumebench/docs/guides/KNOWN_ISSUES.md). This is a development snapshot; run smoke on your own environment.
