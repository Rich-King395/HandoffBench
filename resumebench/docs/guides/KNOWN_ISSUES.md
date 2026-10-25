# Offline validation notes

**English** | [简体中文](KNOWN_ISSUES.zh-CN.md) · [Collaborator setup](COLLABORATION.md)

Use the checks attached to your exact commit in [GitHub Actions](https://github.com/Rich-King395/HandoffBench/actions). Passing offline checks does not establish GPU/Android readiness or model performance on another server.

## Corrections reviewed on 2026-10-25

| Area | Correction and retained checks |
| --- | --- |
| Decision budgets | Boundary fixtures explicitly request 20 decisions rather than relying on the former default. Their original action counts, exhaustion and scoring assertions remain. Default 30 and positive configurable totals have separate coverage; takeover never refills the total. |
| Public Agent lifecycle | Ordinary mock Agents declare their `decide` interface instead of synthesizing an unsupported lifecycle version. Production protocol validation remains strict. |
| Catalog and baselines | Keep the original 177-instance seed and 181 scenarios checked, and verify the 23 registered additions and their bindings separately. An immutable v2 manifest still covers its original 179 active tasks and must reject `--all` after later additions. |
| Commercial protocols | Preserve Qwen v7 bare-JSON parsing and compatible-route JSON mode, GUI-Owl v4 key support, and explicit 2048-token request fixtures. Test the existing 4096-token Qwen/DeepSeek defaults separately. |
| Claude response parsing | Adapter v5 removes only the explicit JSON transport field after strict parsing. Unknown fields, duplicate keys and invalid actions remain rejected without extra requests. |
| Configuration descriptions | Unconfigured Qwen/DeepSeek descriptors report the actual existing 4096-token default. No request default or sampling parameter changes. |
| DeepSeek deadlines | Initialize SDK resources before subsecond request-cancellation fixtures, and check cold initialization against the same total deadline in a separate test. Original timeouts and socket-closure assertions remain. |

The regression workflow partitions the complete discovered test list into eight non-overlapping shards; it does not exclude failing modules. [Test commands](../../../tests/README.md) also support a complete local run. No test is skipped to clear the original failures.

## Original release record

The `collab-20261025` tag remains the original snapshot. Its initial incomplete local regression reproduced eight failing methods. The later complete GitHub run executed 3,649 tests and recorded 34 failures plus 18 errors, including subtests across 29 distinct methods. These are historical results; the counts must not be presented as the status of a different commit. Both original short-deadline cases passed in a warmed serial run; cold-process reproduction exposed SDK initialization sensitivity.

The paired Harness's original 248 unit/integration tests passed in a shared CPU dependency environment. Its standalone CI initially missed PyYAML and has a separate workflow dependency fix. Neither result replaces device smoke or real model validation.

Before formal experiments, run both-mode single-task smoke with independent scoring. Keep setup, API, device and scoring errors separate from ordinary task failures, preserve failed records, and record the exact source/configuration versions.
