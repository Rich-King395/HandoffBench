# Local engineering artifacts

This directory stores local calibration runs, acceptance evidence, failure reports, source snapshots and preparation receipts. Only this README is included in the Git source distribution. Existing files remain on the maintainer's machine; publication preparation does not delete or relocate them.

Ordinary Agent experiments default to [results/](../results/README.md). Maintained runtime code is in `resumebench/` and `scripts/`; reusable offline-test inputs are kept under [tests/fixtures](../tests/fixtures/) and App-specific test fixtures.

Documentation marks omitted evidence as “本地归档” or “本地记录” with a repository-relative path. These are provenance references for maintainers, not downloadable files shipped by a fresh clone and not claims of independently reproduced model results. Current registered capabilities and engineering/model distinctions remain in [CAPABILITIES.md](../CAPABILITIES.md).

Do not delete active evidence merely because Git ignores it. A local `.runtime/environment-state/` journal may bind a result seal, ownership manifest and file hashes inside an old run. Such records must remain unchanged until the owning environment's recovery procedure releases them. The same applies to `results/` and legacy `LOGFINAL/` records.

Raw artifacts can contain device state, screenshots, model histories, downloaded APKs, large logs and private research material. Share only deliberately selected, reviewed and appropriately licensed evidence. Source preparation does not publish this directory's contents.

See [publishing preparation](../resumebench/docs/guides/PUBLISHING.md) for the source boundary and [licensing status](../LICENSING.md) for the unresolved project-wide license.
