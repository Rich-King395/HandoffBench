# Commercial 30-step parallel batch

The prepared mapping is in `commercial_30_parallel_manifest.json`. Each of the
eight entries has its own emulator, Appium port, and full environment baseline.
The two modes of one model therefore do not share a device or Appium session.

The commented launch commands are in `commercial_30_parallel_commands.sh`.
Uncomment one `run ...` line per tmux window. Every command uses the shared
30-decision budget and `--scenario-policy first`.

The configured and API-verified models are:

- `qwen3.8-max` through `--agent qwen`
- `gpt-5.6-luna` through `--agent openai`
- `claude-opus-5` through `--agent claude`
- `deepseek-flash` through `--agent deepseek`

The endpoint also advertises `deepseek-v4-pro`, but it is text-only and is not
used here because HandoffBench sends a screenshot on every GUI decision.
