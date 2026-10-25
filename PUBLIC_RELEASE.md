# Public distribution boundary

This policy separates reusable research software from a maintainer's local workspace.
It applies to Git commits, source archives, website builds, workflow artifacts and
attachments. It does not publish anything or modify running experiments.

## Included after review

- Benchmark definitions, task instances, takeover flows, preparation and scoring code.
- GUI model adapters, their native protocol implementations and runtime prompt templates.
- A blank `.env.example`, public installation and development guides, and offline tests.
- Necessary synthetic task materials with documented provenance. Recorded test inputs
  require individual review; placement in `tests/` does not automatically make data public.
- Public-boundary tooling, CI definitions and existing project notices.

The private evaluator boundary isolates evidence from an Agent. It is not permission
to distribute a real user's records, database extracts or device screenshots.

## Kept local

- Real credentials, environment overrides, account details and private deployment settings.
- Personal experiment results, screenshots, raw model responses, receipts and evaluator captures.
- Android/Appium installations, devices, snapshots, APKs, model weights and downloaded caches.
- Codex/assistant instructions and skills, including `AGENTS.md`, `HANDOFF_CODEX*`,
  assistant configuration directories and the host environment inventory.
- Editor state, unpublished research notes, proposals and experiment source copies.

Runtime Planner and GUI prompts are software inputs and remain eligible for publication.
They are distinct from instructions for an assistant maintaining this repository.

## Candidate file check

The versioned [policy](.public-release.json) lists allowed roots and explicit exclusions.
From the repository root, using Python 3.10 or newer:

```sh
python tools/check_public_boundary.py --root .
python -m unittest discover -s tools/tests -p 'test_*.py'
```

The checker reports paths and reason codes, never matching text or credential values.
It does not open excluded files. In a Git checkout it checks tracked plus non-ignored
files, so an already tracked `AGENTS.md` is still rejected after adding an ignore rule.
In an exported candidate it checks actual files without following symlinks.

- `include`: eligible under the file policy; not a guarantee of complete data clearance.
- `exclude`: must not enter a public distribution.
- `review`: requires a decision before release, such as a personal path, experiment
  reference, unknown root, binary material or recorded test fixture.

Exit status is zero only when there are no exclusions or review items. A report with
private paths stays local. This check does not replace full credential, Git history,
data provenance or documentation review. No blanket exemption applies to tests.

The public-boundary workflow runs these checks without credentials or uploads. Its
failure blocks that check, not Git itself: files must be reviewed locally before push.
It is expected to fail on a development tree that still tracks excluded local files.

## Publication workflow

1. Preserve the development workspace and its local instructions and evidence.
2. Review the intended file list, including uncommitted maintained code. A clean export
   of an old commit may omit current functionality.
3. Resolve exclusions and review items in an isolated candidate. Replace maintainer
   diary entries with portable user documentation; retain runtime prompts and interfaces.
4. Verify documentation links, configuration, offline tests and the installation path
   in that candidate. Website jobs package only their explicit public build directory.
5. Audit the proposed Git history and other remote surfaces separately before upload.

Ignore rules do not remove previously tracked files or historical copies. Removing a
file from a candidate leaves the local original in place. Updating an existing public
history is a separate migration; this policy does not rewrite it or change visibility.

The current development tree is not claimed to be a publication-ready candidate.

## Reviewed test assets

The review manifest `.public-release-reviews.json` records exact SHA-256 hashes,
reason codes and provenance for controlled offline fixtures and synthetic media.
A changed or new fixture requires a new review. The manifest cannot override
credential findings, host paths, symlinks or excluded files. Recorded inputs are
limited regression examples from synthetic tasks, not personal experiment outputs.
