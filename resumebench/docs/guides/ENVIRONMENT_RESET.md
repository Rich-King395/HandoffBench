# Device-local baseline management

[Home](../../../README.md) · [Setup](CLEAN_INSTALL.md) · [Parallel environments](INDEPENDENT_EXPERIMENTS.md)

A baseline binds an emulator/AVD, a named snapshot, fixed app versions and verified public business state. It contains no per-task solution. New servers must build their own baselines; copying a JSON manifest does not copy or validate the referenced snapshot.

## Choose a profile

- `pilot_v1`: prepare the specified public Clock, Contacts and Markor states before creation. Suitable for an initial Clock smoke, not `--all`.
- `full_suite_v6`: all 18 apps and 200 active instances. It combines versioned catalog, online, browser/podcast, reading/translation and habit/weather components. Initialize each component according to its [app guide](../apps/) before creating the baseline.
- Legacy versioned subset profiles: admit only their recorded task scope. Do not edit an existing manifest to expand its scope or change snapshot identity.

The authoritative public-state contracts are in [baseline.py](../../environments/baseline.py), [component verification](../../environments/) and [suite bindings](../../configs/suite_bindings.json). [Task definitions](../../configs/tasks.json) specify the app versions, screen settings and task-specific preparation. These contracts are readable configuration, not a download of the maintainer's app data.

## Create and verify

After apps and public states are ready, set `DEVICE`, `ADB_PATH`, `APPIUM_URL`, `AVD_DIR` and `ANDROID_SDK_ROOT` to your installation:

```bash
export BASELINE="$PWD/.runtime/environment-baselines/demo.json"
python scripts/manage_resumebench_environment.py create   --device "$DEVICE" --adb "$ADB_PATH" --appium-url "$APPIUM_URL"   --profile pilot_v1 --baseline-id demo-v1 --snapshot-name demo_v1   --avd-dir "$AVD_DIR" --emulator "$ANDROID_SDK_ROOT/emulator/emulator"   --output "$BASELINE"
```

For full-suite creation select `--profile full_suite_v6` with new baseline, snapshot and output names. Creation verifies existing app state and snapshot identity; missing data must be prepared first. Inspect command help for recovery and verification options:

```bash
python scripts/manage_resumebench_environment.py --help
python scripts/manage_resumebench_environment.py create --help
python scripts/manage_resumebench_environment.py recover --help
```

`full_suite_v6` normalizes time and network by task component. Date-bound catalog tasks retain their fixed task dates; Maps/Wikipedia and online components need current host-aligned time. Reading/translation runs with Android offline to protect local translation data. Do not impose one global online/offline or clock policy on every component. Model API connectivity on the host is separate from Android task networking.

## Experiment lifecycle

Each trial uses normal baseline restore, task preparation, agent run, scoring and evidence sealing. Light restore verifies runtime readiness for the selected task; full verification covers the component business contracts. Neither proves a model will solve all tasks. User takeover actions do not consume the shared GUI budget.

Keep journals, result seals and failure evidence. If a process is interrupted, use the supported recovery lifecycle and investigate the recorded state; do not delete journals or reuse a busy device to bypass checks. Completed results are not automatically rerun, and a resumed attempt must retain explicit provenance and budget accounting. See [batch experiments](BATCH.md).
