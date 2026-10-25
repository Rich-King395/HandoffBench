# Supported Benchmark configuration

[Home](README.md) · [中文首页](README.zh-CN.md) · [Collaborator setup](resumebench/docs/guides/COLLABORATION.md)

The maintained catalog defines **18 apps, 70 task templates, 200 active instances and 204 takeover scenarios**. Public instance identities are stable with retired gaps; definitions and compatibility IDs are not renumbered. Use [instance numbering](resumebench/docs/guides/INSTANCE_NUMBERING.md) when selecting tasks.

| Android package | Active instances | App version |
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

The authoritative catalog is [tasks.json](resumebench/configs/tasks.json), [instance definitions](resumebench/configs/instances.json), [public IDs](resumebench/configs/instance_ids.json), [scenarios](resumebench/configs/scenarios.yaml), [flows](resumebench/configs/flows.yaml) and [checks](resumebench/configs/checks.yaml).

Five takeover categories cover browsing/page switching, partial completion, complete completion, additional edits and lost/reverted progress. Existing tags and the two conditional progress-assistance instances retain their compatibility semantics; see [taxonomy](resumebench/docs/guides/TAKEOVER_TYPES.md). Labels may overlap. Default `--scenario-policy first` runs one scenario per active instance: 200 trials per mode, 400 across no_takeover/takeover. Selecting all registered scenarios is an explicit different experiment.

Commercial adapters: `qwen`, `deepseek`, `openai`, `claude`. Dedicated GUI adapters: `phonebuddy`, `holo`, `gui_owl`, `ui_voyager`, `ui_venus`, `openmobile`, `mai_gym`. General local VLM adapters: `qwen35`, `lfm25_vl` (experimental). Consult [agent guides](resumebench/docs/agents/) for native protocols, required model assets and validation limits; registration is not a full-suite performance claim.

Last protocol review: **2026-10-25**. Claude adapter v5 removes an explicit `type: json_object` transport field after strict parsing, while preserving unknown-field and duplicate-key rejection. Qwen/DeepSeek descriptors now report their existing 4096-token default before configuration is loaded; OpenAI/Claude retain 2048. Offline protocol checks cover these corrections; they are not new GPU/Android acceptance results. See [validation notes](resumebench/docs/guides/KNOWN_ISSUES.md).

The GUI decision budget defaults to 30 and accepts a positive runtime value. Original, resumed and recovery stages share it; takeover actions do not consume or refill it. Benchmark task scoring and Harness recovery metrics remain independent. Native model termination alone is not proof of task success.

Build `full_suite_v6` baselines on your own devices using [setup](resumebench/docs/guides/CLEAN_INSTALL.md). The checkout includes no private deployment inventory, model credentials, experiment results or emulator snapshots. Maintainer scores and receipts are not part of this capability catalog.
