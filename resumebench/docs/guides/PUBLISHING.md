# Maintaining a distributable source tree

[Home](../../../README.md) · [Public boundary](../../../PUBLIC_RELEASE.md) · [Collaborator setup](COLLABORATION.md)

Publish maintained code, task definitions, runtime prompts, empty configuration templates, usage documentation, offline tests and reviewed synthetic assets. Keep credentials, local deployment settings, experiment results, APKs, weights, SDKs, AVDs, snapshots and assistant instructions outside Git. Existing third-party notices are retained; this guide does not choose a new project license.

Run from a clean checkout without the maintainer's runtime:

```bash
python tools/check_public_boundary.py --root .
python -m unittest discover -s tools/tests -p 'test_*.py'
python scripts/check_release_tree.py --root .
python main.py --mode no_takeover --validate-only
python main.py --mode takeover --scenario clock_2001_label_alarm --validate-only
python -m unittest discover -s tests -t . -p 'test_resumebench_*.py'
```

The reviewed-asset manifest is content-addressed. New or modified fixtures need provenance review and a new SHA-256 entry; it cannot approve secrets or excluded files. Never change test expectations or tolerances merely to make release checks pass. Offline regression does not replace GPU/Android smoke on a new server.

Before pushing, inspect the proposed tree and commits. Ignore rules do not remove already tracked or historical files. Remove local-only files from the proposed current tree while preserving their local originals; historical migration is a separate operation. Use normal fast-forward pushes and coordinate remote changes with collaborators instead of force-pushing shared history.

Paired Benchmark/Harness snapshots use the same release tag. Record exact commits and effective environment/model settings in each experiment's local metadata. See [offline CI](../../../.github/workflows/offline.yml) and [tests](../../../tests/README.md).
