# Contributing / 参与开发

> **Documentation preview:** this branch contains documentation only. Guides describe the forthcoming source release; current code is on [main](https://github.com/Rich-King395/ResumeBench/tree/main).

- **English:** follow [development and validation](resumebench/docs/guides/BATCH.md#development-and-validation).
- **简体中文：** 请阅读[开发与验证](resumebench/docs/guides/BATCH.zh-CN.md#开发与验证)。

Describe the change, affected tasks/models and validation performed in your pull request. Start with the affected offline tests, then test both modes on one task before expanding device runs. Preserve existing IDs, default behavior, budget accounting and scoring.

提交时说明改动、影响的任务／模型和实际验证范围。先运行受影响的离线测试，再做单任务两模式验证，最后扩大实机范围。保留已有编号、默认行为、预算记账和评分口径。

<a id="隔离副本与归档"></a>

Keep credentials, local models, device snapshots, personal guidance and experiment outputs out of source contributions. See [public distribution boundary](PUBLIC_RELEASE.md).

凭据、本地模型、设备快照、个人指导文件及实验输出留在本机；详见[公开分发边界](PUBLIC_RELEASE.md)。
