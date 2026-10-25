# Known offline validation issues

**English** | [简体中文](KNOWN_ISSUES.zh-CN.md) · [Collaborator setup](COLLABORATION.md)

This is a collaborative development snapshot, not an all-green test release. During packaging, an unchanged-source partial baseline discovered existing failures. The full 3,649-case regression was not completed. A serial recheck of nine observed failing methods reproduced failures in eight; the shared-deadline test passed serially without changing its timeout or tolerance.

| Area / test module | Observed discrepancy |
| --- | --- |
| `tests.agents.test_resumebench_deepseek` (two methods) | Wire tests expect 2048 output tokens; the current configuration sends 4096. |
| `tests.agents.test_resumebench_generic_gui` | A wire assertion rejects response_format currently present in the request. |
| `tests.agents.test_resumebench_gui_owl_compatibility` | Descriptor test expects adapter version 3; the current adapter reports 4. |
| `tests.agents.test_resumebench_ui_voyager_device` | Legacy invalid-keyevent cases reach the subprocess mock, producing errors and an unexpected-call failure. |
| `tests.apps.gallery.test_resumebench_gallery_round2_contract` | A test Agent descriptor is rejected as an unsupported public protocol version. |
| `tests.apps.readera.test_resumebench_reading_translation_integration` | A task-result assertion observes True instead of False. |
| `tests.cli.test_resumebench_batch` | A guard test expects BatchError where none is raised. |

These tests and their expected values are preserved. The table is an observation, not a claim that every failure is harmless or that changing expectations is the right fix. Review the intended protocol/defaults and callers before proposing repairs. No model, budget, parsing or scoring behavior was changed to make this source snapshot pass.

Packaging checks cover the public file boundary, content-bound synthetic fixtures, documentation links, configuration plans and clean CPU dependency installation. The paired Harness's 248 unit/integration tests passed, and 179 standalone unit tests passed without a Benchmark checkout. These checks are separate from the incomplete Benchmark full regression and from GPU/Android acceptance on a new server.

Run both-mode single-task smoke with independent scoring before formal experiments. Separate setup/API/device/scoring errors from ordinary task failures; preserve failed records. See [offline test commands](../../../tests/README.md).
