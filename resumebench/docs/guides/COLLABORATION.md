# Collaborator setup

**English** | [简体中文](COLLABORATION.zh-CN.md) · [Home](../../../README.md)

## 1. Clone the paired projects

```bash
mkdir -p handoff-workspace
cd handoff-workspace
git clone https://github.com/Rich-King395/ResumeBench.git
git clone https://github.com/Rich-King395/HandoffRecovery.git
```

Use `main` for collaborative development. The paired `collab-20261025` tags identify this source snapshot; select that tag in both repositories when reproducing it. Access to a private repository requires the owner's collaborator invitation and your own GitHub authentication.

```text
handoff-workspace/
├── ResumeBench/       # requirements.txt and main.py are at this root
└── HandoffRecovery/   # pyproject.toml and scripts/ are at this root
```

Do not create another HandoffBench nesting level when cloning ResumeBench. The repository name and the Benchmark product name differ.

## 2. Install and configure

Follow [Setup and first run](CLEAN_INSTALL.md) in order. The controller environment supports Linux x86_64 and Python 3.10–3.12. Appium setup pins Node 22.23.2, Appium 3.7.0 and UiAutomator2 8.7.0. Local model serving may require a separate Python environment; do not replace the controller's dependency versions to satisfy a different model server.

```bash
cd ResumeBench
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
cp -n .env.example .env
python main.py --mode no_takeover --start-id 2 --end-id 2 --validate-only
cd ../HandoffRecovery
python -m pip install -e '.[cloud-agents]'
cp -n .env.example .env
```

Edit each local `.env`: Benchmark GUI model settings belong to ResumeBench, Planner settings to HandoffRecovery. The source includes templates and model protocols, not the maintainer's credentials, endpoints or model weights. Use your own vision-capable service and check the matching [model guide](../agents/). OpenMobile and MAI-Gym need an explicit positive output-token limit. Preserve native prompts, sampling, image processing and coordinate conventions when comparing baseline and recovery.

## 3. Build your Android environment

Use a dedicated, root-capable Android API 31 emulator with snapshot support; Google Play user images are not equivalent to the required data access. Configure 1080×2400, 420 dpi, en-US, portrait and Asia/Shanghai. Android SDK packages can be installed with your SDK manager:

```bash
sdkmanager "platform-tools" "emulator" "platforms;android-31"   "system-images;android-31;google_apis;x86_64"
avdmanager create avd --name handoff_demo   --package "system-images;android-31;google_apis;x86_64" --device pixel_6
```

Set screen, density, locale and timezone explicitly after AVD creation, then verify them against task profiles. Start Android and Appium using [the setup guide](CLEAN_INSTALL.md#2-start-android-and-appium). Verify `adb root` is supported on this dedicated test image before preparing app-private data. Do not use a personal device or a personal signed-in account.

### Required app versions

Versions below come from the registered task definitions; obtain compatible APKs from their official/distribution sources separately. APKs and signed-in accounts are not bundled.

| Android package | Active instances | Required app version |
| --- | ---: | --- |
| `com.amazon.mShop.android.shopping` | 8 | `32.17.0.100` |
| `com.android.chrome` | 12 | `91.0.4472.114` |
| `com.android.contacts` | 12 | `1.7.33` |
| `com.google.android.apps.maps` | 6 | `11.129.0103` |
| `com.google.android.apps.translate` | 7 | `10.36.61.982514042.1-release` |
| `com.google.android.calendar` | 14 | `2021.23.2-379299120-release` |
| `com.google.android.deskclock` | 12 | `6.2.1` |
| `com.google.android.youtube` | 8 | `20.10.41` |
| `de.danoeh.antennapod` | 7 | `3.12.2` |
| `net.gsantner.markor` | 10 | `2.10.9` |
| `org.breezyweather` | 13 | `6.2.2` |
| `org.fossify.filemanager` | 11 | `1.6.1` |
| `org.fossify.gallery` | 13 | `1.13.1` |
| `org.isoron.uhabits` | 16 | `2.3.1` |
| `org.readera` | 7 | `26.05.20+2300` |
| `org.tasks` | 19 | `13.6.3` |
| `org.videolan.vlc` | 8 | `3.7.1` |
| `org.wikipedia` | 17 | `50608-r-2026-09-15` |

The [app guides](../apps/) describe initial states and limitations. [Preparation tools](../../../scripts/README.md) establish task-specific fixtures. Baseline creation verifies an already prepared environment; it does not install apps or automatically initialize all 18 apps.

For a first run, prepare the Clock, Contacts and Markor public states required by `pilot_v1`, then create a device-local baseline. For the complete 200-instance suite, initialize all five components of `full_suite_v6` and create a separate baseline. Never copy another server's baseline JSON and assume its AVD paths, snapshot hashes or device identity apply to yours. See [baseline setup](ENVIRONMENT_RESET.md).

The controlled Chrome/AntennaPod service uses `python scripts/controlled_content.py --device "$DEVICE" --adb "$ADB_PATH"`. It verifies/starts the read-only host server on port 8765 and establishes the selected device's ADB reverse mapping for the declared localhost URLs. Inspect `--help` before use. Online tasks need network access; Translate/ReadEra profiles deliberately use offline Android state. Follow profile-specific time and network normalization instead of forcing one clock/network policy on all tasks.


### Full-suite network contract

The current full profile requires Android HTTP proxy `10.0.2.2:7890` for online components. This emulator-host alias/port is part of the versioned public environment contract. Supply your own reachable HTTP/CONNECT forwarding service and verify access to the online apps' sites; maintainer proxy credentials/subscriptions are not distributed. Direct connectivity from the host alone does not satisfy this profile. The normal lifecycle switches reading/translation components offline; host model API networking is independent.

## 4. Validate before full experiments

1. Generate an offline two-mode plan for public Clock instance `2`.
2. Run that instance in both modes on your verified baseline. Confirm the takeover trial really reports `VALID` and final scoring is available.
3. Run one recovery trial using stable task ID `2001` in [the Harness guide](https://github.com/Rich-King395/HandoffRecovery/blob/main/docs/USER_GUIDE.md).
4. Expand to a small task set, then the full suite only after setup/model errors are resolved.

Use the commands in [CLEAN_INSTALL.md](CLEAN_INSTALL.md) and [BATCH.md](BATCH.md). The default first-scenario plan is 200 no_takeover + 200 takeover trials per agent. Recovery is 200 takeover trials. Keep the shared budget at 30 decisions unless your experiment explicitly changes it; takeover actions consume no GUI allowance.

For local dedicated agents start with native completion, condition updates disabled, host completion check disabled and isolated recovery history. Keep constraints/uncertain injection disabled and condition authority `model_claim`. Record every switch explicitly; preserve GUI settings across the baseline/recovery pair.

## 5. Parallel experiments and maintenance

Each job needs its own AVD data, serial, Appium port/systemPort, baseline and result directory. Independent model inference needs separate endpoint/process allocations. The ADB daemon and a read-only content server can be shared. [Parallel setup](INDEPENDENT_EXPERIMENTS.md) provides example allocations.

Keep a tmux session per experiment. Redirected controller output is not displayed automatically: use `tail -F` on your chosen log in another window, or watch `report.md`/`summary.json`. Reports update at lifecycle events; one model request can remain quiet for a while. Do not move active result directories.

Before edits, run [offline tests](../../../tests/README.md); develop on a branch and submit a pull request. New models: mock protocol tests → single-task smoke → small batch → formal experiment. New task instances: reuse [existing templates and acceptance rules](TASK_ACCEPTANCE.md). Do not alter scoring or budgets to hide model/environment failures. Exporting a source snapshot does not establish successful deployment on another server.

## Validation status

This development snapshot has existing failing Benchmark tests; see [known issues](KNOWN_ISSUES.md) before diagnosing a new server. Full-suite offline and GPU/Android acceptance are not claimed.
