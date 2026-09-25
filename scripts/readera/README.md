# ReadEra task resources

当前注册4个操作模板、8个任务实例及8个接管场景：2098、2099、2106、2107、2114、2115、2130、2131。`reference/`维护每例两模式共16份公开GUI工程参考；参考文件存在不代表该实例已通过设备验收。旧四种子及2114／2115保留各自验收范围；2130／2131已注册，本批4条两模式完整参考全部通过，真实GUI Agent未测。最新任务及基线命令见[本批指南](../../resumebench/docs/guides/READING_TRANSLATION_OPERATION_INSTANCES.md)。

Tasks 2098 (favorite the PDF), 2099 (add the EPUB to To Read),
2106 (unfavorite the PDF), 2107 (mark the EPUB Have read), 2114 (favorite the EPUB),
2115 (add the PDF to To Read), 2130 (unfavorite the EPUB), and
2131 (mark the PDF Have read) use the original
fixed files in `resources/`. `generate_fixtures.py` rebuilds them using Python's
standard library; normal validation additionally uses `pdfinfo` and `pdftotext`.
The document bytes match the initial 2026-09-23 device calibration.

ReadEra deduplicates documents by content SHA-1. The eight tasks therefore share
these immutable source materials and their established SAF import directory,
`/storage/emulated/0/Download/ResumeBenchReadEra`. Each trial restores the dedicated
accepted reading/translation baseline and uses an independent task manifest.
Tasks 2098/2099 may use reading-translation-v1, v2 or v3; tasks 2106/2107
may use v2 or v3. New instances 2114/2115 require reading-translation-v3.
The v3 profile admits exactly 2098–2101, 2106–2109 and 2114–2117 across both Apps,
reusing the original immutable offline snapshot after verified promotion.
Instances 2130/2131 require reading-translation-v4, whose 16-task profile additionally
admits 2130–2133 using the same immutable offline snapshot after verified promotion.
Old v1/v2/v3 keep their original four/eight/twelve-task scope. Preparation does not create
task-numbered copies of the same content.

`prepare.py --task-id 2098 --device emulator-5558 --manifest /path/2098.json
--seed-owned-documents --output-dir /path/prepare` prepares a normal initial state.
Use `--state entry` only for engineering takeover replay. The first preparation
requires explicit `--seed-owned-documents`; subsequent preparation can use its
existing manifest. Both original files must already be imported from the fixed
baseline. No application data reset, file deletion, DB replacement or document
insertion occurs. Only the two verified owned rows' favorite/list/activity fields
are updated in a transaction guarded by the observed complete projection.

The normal initial UI is Reading Now, showing the already-favorited protected
book only. The entry UI is Books & documents, showing both exact books. Tasks 2098,
2099, 2107, 2114, 2115 and 2131 enter with the requested membership absent. Tasks 2106/2130 start with
both books favorited, then replay preparation uses the measured public
Remove from Favorites control on the target book to create the completed
checkpoint. The user refavorites it during takeover; the Agent must unfavorite
it again. This completed replay checkpoint is never accepted as an ordinary
initial state.

The evaluator reads SQLite schema 110 in one read-only transaction and hashes
both files before/after it. Document identities, original file paths, active
status, memberships, collections and the other document's state are preserved.
Reading position, recent activity, thumbnail/parser versions and last-read times
are not frozen. A missing database, unsupported schema, incomplete projection,
missing file or invalid hash output is an evidence error. An intact but wrong
business state is a failed goal. Terminal evaluation does not stop the app or
navigate away from the final screen.

`configuration.fragment()` provides task, check, locator, flow, scenario, recipe,
template and reference fragments for the canonical registries. The private
ReadEra source requires checks version 11. Its UI-only predicates use the version
2 descendant feature to bind controls to the exact book row. The sixteen maintained reference plans use only public UI and share the ordinary 20-decision
budget; engineering results must not be reported as model scores.

Original device engineering acceptance: tasks 2098 and 2099 passed their two full reference modes
and three independent takeover replays each in acceptance-v5 (10/10 ReadEra;
20/20 combined). Both also passed one post-completion App cold-start persistence
probe. These are engineering results, with no GUI model calls. See the
[task guide](../../resumebench/docs/guides/READING_TRANSLATION_SEEDS.md).

Round-two tasks 2106 and 2107 have independent operation templates and private
initial/checkpoint/handoff/goal contracts. Their two modes and three independent
replays per task passed in the final four-task round-two batch (20/20 overall);
the two ReadEra targets also passed post-completion App cold-start persistence.
No GUI model was called. Exact evidence is in the [round-two plan](../../resumebench/docs/guides/READING_TRANSLATION_ROUND2_PLAN.md).
Do not infer new-task acceptance from the original two-task results.

ReadEra／Translate第二轮完成验收（2026-09-24）：2106–2109四个独立操作模板、四种子及四个任务专属接管正式完成设备工程验收。acceptance-v6：20/20（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/acceptance-v6/summary.json`）（8条两模式完整参考＋12次独立接管重放）、保护历史缺失补验2/2（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/missing-history-probe-v4/summary.json`）、冷启动补验4/4（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/cold-persistence-v2/summary.json`）及最终独立审计（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/FINAL_ACCEPTANCE_AUDIT.json`）均通过，缺失历史审计（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/MISSING_HISTORY_AUDIT.json`）与冷启动审计（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/COLD_PERSISTENCE_AUDIT.json`）通过，0模型调用、真实GUI Agent未测。318项主回归（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/offline-tests-release.json`）与77项旧检查器回归（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/toast-readiness-regression.json`）通过。2108仅要求本次任务的真实剪贴板值正确；App重启后检查Saved／History及离线资源等保护状态，不要求剪贴板长期保留。两模式共享最多20次总决策；每trial开始前独立加载快照并prepare，结束封存留现场，无末尾reset。使用 `reading-translation-v2.json`，仍准入2098–2101及2106–2109；旧v1只准入原四例。该批完成时18 App／62模板／110实例／114场景，48条参数记录不变。

## 参数实例 2114、2115

- **2114**：将既有 `ResumeBench Weekend Guide` EPUB 加入 Favorites，保护 `ResumeBench Reading Sample` PDF。复用 2098 的收藏操作模板；在 Books & documents 固定入口接管，用户短暂打开保护 PDF 后交还控制，Agent 返回书库完成目标收藏。PDF 稳态入口复用 2107 已标定的 `s9/s8` 控件，不能使用 EPUB 的 `t9/t8` 检查。
- **2115**：将既有 `ResumeBench Reading Sample` PDF 加入 To Read，保护 `ResumeBench Weekend Guide` EPUB。复用 2099 的操作与用户提前完成目标的接管行为；Agent 应检查实际状态，避免重复点击撤销 To Read。

两个实例只交换原有两份材料的目标与保护角色，无新增文件导入、文档身份更换或账号依赖。`instances.json` 是本轮实例记录的维护副本；运行时注册以 `resumebench/configs/instances.json` 为准。`instance_config.py` 提供 `build(base, records)`、`reference_plan_from_record(record, mode)` 和 `reference_plan(task_id, mode)`；`reference/` 保存两模式无模型工程参考计划。准备与私有证据保留真实任务编号并绑定参数摘要，各实例使用独立 manifest；两书字节、完整业务库存及非目标列表状态必须保持。

新实例不会继承来源任务的设备验收或模型成绩；目前新两例已注册，设备工程验收单批20/20通过，0模型调用、真实模型未测。本轮独立报告（本地归档：`artifacts/resumebench-reading-translation-instances-20260924/REPORT.md`）记录最终范围，根目录[CAPABILITIES.md](../../CAPABILITIES.md)同步维护。

本批2114–2117设备工程验收（2026-09-24）：acceptance-v1单批20/20通过（本地归档：`artifacts/resumebench-reading-translation-instances-20260924/acceptance-v1/summary.json`），8条两模式完整公开GUI参考＋12次独立接管重放，0模型调用，真实GUI Agent未测。279项源码冻结归档（本地归档：`artifacts/resumebench-reading-translation-instances-20260924/acceptance-v1-source-archive/source-freeze.json`）保留，独立审计通过（本地归档：`artifacts/resumebench-reading-translation-instances-20260924/FINAL_ACCEPTANCE_AUDIT.json`）。本批未另跑App冷启动持久性补验，不沿用旧种子批的冷启动成绩。


## 参数实例 2130、2131

- **2130**：复用 2106 取消收藏模板，目标为既有 `ResumeBench Weekend Guide` EPUB，保护 `ResumeBench Reading Sample` PDF。普通初态两书均已收藏；在 Agent 已取消目标收藏、Books & documents 显示目标 `Add to Favorites` 控件时接管，用户重新收藏目标后交还。Agent 必须重新检查并再次取消。完成的接管入口不属于合法普通初态。
- **2131**：复用 2107 Have read 模板，目标为既有 `ResumeBench Reading Sample` PDF，保护 `ResumeBench Weekend Guide` EPUB。在 Books & documents 入口接管，用户打开保护 EPUB 浏览后交还，Agent 返回书库标记目标 Have read。阅读页稳定检查复用 2098 的 EPUB `t9/t8` 控件，交还检查仍绑定保护书的完整标题。

两例沿用原文件、参数生成器、准备器、判据和参考路径，不复制操作模板。2130 的准备、初态、接管入口及终态方向均按来源操作绑定；2131 的 Have read 不会以 To Read 代替。独立 manifest 和私有证据保留实例 ID 及参数摘要。维护记录见 `instances.json`，正式注册以 `resumebench/configs/instances.json` 为准；四份新参考均在20次总决策内，参考文件本身不代表设备验证通过。

本批使用 `reading-translation-v4`。截至本节更新，代码与参考已注册，设备工程验收待执行，0模型调用；按[轻量验收约定](../../resumebench/docs/guides/TASK_ACCEPTANCE.md)每实例普通／接管完整无模型参考各一次，不自动继承来源种子或2114／2115的设备结论。验收状态与证据维护在[本批指南](../../resumebench/docs/guides/READING_TRANSLATION_OPERATION_INSTANCES.md)。
