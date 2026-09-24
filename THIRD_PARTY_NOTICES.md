# Third-party provenance and notices

| Component | Source and revision | Included material / status |
| --- | --- | --- |
| D-GARA | [sen0609/D-GARA](https://github.com/sen0609/D-GARA), base `eba46e0cc06ba0228f35cb4aae7264844a93d7bb`; [project and paper](https://sen0609.github.io/D-GARA/) | Project ancestry and retained/derived implementation. Upstream license not established; see [licensing status](LICENSING.md). Attribution does not substitute for permission. |
| UI-Voyager | [ui-voyager/UI-Voyager](https://github.com/ui-voyager/UI-Voyager), prompt revision `67b65e2be093753ecaa2964f48739339b870813e` | Pinned prompt in [models/prompts](resumebench/models/prompts/ui_voyager_qwen3vl_instruct.md), [MIT notice](resumebench/models/prompts/UI_VOYAGER_LICENSE), and [source/hash record](resumebench/models/prompts/ui_voyager_source.json) retained. Model weights are excluded. |
| Python / Appium / Android tooling | Dependencies identified in [requirements.txt](requirements.txt) and setup scripts | Installed separately. Their own licenses and distribution terms continue to apply; this notice does not bundle or relicense them. |

Maintained task materials include the controlled HTML/RSS/audio in `scripts/browser_podcast_assets`, video/subtitle material in `scripts/vlc/assets`, and original small PDF/EPUB material in `scripts/readera/resources`. Their content and hashes are part of task identity; preserve the accompanying manifests. The [ReadEra material manifest](scripts/readera/resources/fixture_manifest.json) records its original synthetic wording and provenance. These small task materials are distinct from application installers and model downloads.

Recorded test fixtures may contain Android accessibility labels, task-generated business records, and upstream configuration fragments. Their provenance is documented under [tests](tests/README.md). Keep fixtures minimal, review them for personal data, and do not interpret inclusion as a project-wide license grant.

Experimental screenshots, raw private evaluator captures, results, APK downloads and emulator snapshots remain local and are excluded from this source tree. They must be separately reviewed before any future evidence/data publication.
