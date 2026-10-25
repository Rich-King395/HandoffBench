# Experiment and preparation tools

[Home](../README.md) · [Collaborator setup](../resumebench/docs/guides/COLLABORATION.md) · [Batch guide](../resumebench/docs/guides/BATCH.md)

The registered catalog has 18 apps, 200 active instances and 204 scenarios. The default first-scenario policy runs 200 trials per mode. The shared GUI budget defaults to 30; takeover actions are counted separately. Task IDs and public instance IDs are different: consult [numbering](../resumebench/docs/guides/INSTANCE_NUMBERING.md).

| Tool | Purpose |
| --- | --- |
| `setup_appium.sh`, `start_appium.sh` | Install and start project-local Appium/UiAutomator2 against your SDK |
| `start_resumebench_emulator.sh` | Start an existing AVD; inspect variables before use |
| `manage_resumebench_environment.py` | Create, recover and verify your device-bound baseline |
| `run_resumebench_batch.py` | Offline plans or real two-mode model batches |
| `run_resumebench_reference.py` | Explicit deterministic engineering references, separate from model scores |
| `serve_browser_podcast_assets.py` | Read-only controlled Chrome/AntennaPod content |
| App subdirectories | Task fixture preparation, verification and scoped repair tools |
| Model setup/download tools | Separate model-specific serving environments; weights remain local |
| `check_release_tree.py` | Check source distribution boundaries and documentation links |

Run each Python tool with `--help`. App setup requirements are in the [app guides](../resumebench/docs/apps/); model requirements are in [agent guides](../resumebench/docs/agents/). Prepare a dedicated emulator and verify its public baseline before launching trials. Preparation tools operate on task-owned data and are not a general installer for all apps.

For full-suite setup use the versioned `full_suite_v6` profile. Legacy subset baselines admit only their own task IDs. Create an independent AVD, Appium/systemPort, baseline and output directory per parallel job. No private snapshots, APKs, credentials or experiment archives are shipped.

Retired IDs and their reference plans are retained for compatibility and offline edge cases; do not re-register retired tasks. The authoritative task, scenario and fixture configuration is under [resumebench/configs](../resumebench/configs/). See [tests](../tests/README.md) before changing preparation or evaluation behavior.
