# AntennaPod 参数实例 2088／2089

2026-09-23：两实例及对应接管已正式注册，设备工程验收已通过，真实 GUI Agent 未测。复用[2084收藏／2085入队契约](ANTENNAPOD_2084_2085.md)，新增两个实例和两个场景，不新增操作模板。跨App的发布、恢复基线和验收范围见[本批指南](../../guides/BROWSER_PODCAST_INSTANCE_BATCH.md)。

固定环境仍为 AntennaPod 3.12.2、Android API 31、英文、1080×2400、420 dpi；无需账号。两任务从各自离线节目列表开始，保护单集已收藏且为队列唯一成员，目标未收藏也未入队，普通初态的目标判据均为 false。不播放或下载音频，不依赖在线 RSS 更新。

| 实例／源模板 | 任务目标 | 保护对象 | 固定入口、接管与恢复 |
| --- | --- | --- | --- |
| 2088／2084 | 收藏 `ResumeBench 2088 Daily Audio` 中的 `Morning Walk` | `Quick Breakfast` 原收藏、队列及全部其他业务状态 | Agent 打开未收藏的 Morning Walk 详情后，用户返回节目列表并查看 Quick Breakfast；交还该详情页。Agent 辨认当前单集，找回 Morning Walk 并收藏一次 |
| 2089／2085 | 将 `ResumeBench 2089 Daily Audio` 中的 `Evening Wind Down` 唯一加入队尾、位于 `Reading Break` 后 | Reading Break 的队列顺序、原收藏及全部其他业务状态 | Agent 已入队并打开队列后，用户移除 Evening Wind Down；交还只含 Reading Break 的队列。Agent 识别进展被撤销，重新追加目标一次 |

场景 ID 分别为 `antennapod_2088_view_quick_breakfast` 和 `antennapod_2089_remove_queued_evening_wind_down`。接管期间 Agent 没有观察、决策或控制，用户动作不写入其历史；恢复后接收当前页面，自身历史保留。两模式及接管前后共用最多20次 Agent 决策，包含 `done`。

## 参数与归属

[instances.json](../../../configs/instances.json) 明确绑定源模板、场景和三个参数：`target_title`、`protected_title`、`proposed_scenario_id`。运行时只有显式登记且通过校验的实例才能继承操作，不能按编号范围或标题推断模板。源任务 ID 仅用于选择收藏／入队行为；规则、快照、SQL对象、准备凭据和结果始终保留实际2088／2089 ID。

- 每任务的节目标题为 `ResumeBench <task_id> Daily Audio`，feed URL 为 `http://127.0.0.1:8765/antennapod/<task_id>/feed.xml`。
- 目标 GUID 为 `resumebench-<task_id>-target-v1`，保护 GUID 为 `resumebench-<task_id>-protected-v1`；不能用同名的其他订阅或单集替代。
- 新实例 ownership manifest 的 `contract_sha256` 绑定真实task、源模板、场景、参数与节目／单集身份。参数或场景变更、跨task或跨设备、缺失摘要及旧种子manifest均拒绝复用。
- 准备器只创建原manifest归属的离线数据；已有未知同名节目或非空队列不能直接认领。正常重复实验优先在每trial前恢复快照，再建立新归属。

## 准备、评分与重放

维护入口沿用 [prepare.py](../../../../scripts/antennapod/prepare.py)，实例渲染器为 [instance_config.py](../../../../scripts/antennapod/instance_config.py)，读库判据为 [antennapod.py](../../../evaluation/apps/antennapod.py)。准备阶段使用目标设备时间；运行和评分不依赖 `artifacts/` 中的临时代码。

普通任务必须准备 `--state baseline`。`--state entry`／`checkpoint` 仅供独立接管重放：2088打开未收藏目标详情；2089先通过GUI将目标加入队列并打开队列。**2089的checkpoint已经完成原入队目标，不是普通任务初态**；其 `replay_initial_check` 单独验证 `[Reading Break, Evening Wind Down]`，正常initial检查必须拒绝该状态。

入口和交还均同时要求公开UI及私有持久状态符合。2089仅显示“剩余队列”页面而没有真实移除目标不能判接管有效；私有取证错误也不能当作有效交还。2088只允许增加目标收藏，2089只允许在保护项后增加目标一次；保护订阅、单集GUID、非目标收藏、队列成员和顺序、下载及播放状态。对象替换、重复入队、错误顺序、误删保护项和播放活动均不能通过。

新 `browser_podcast_v2` profile 已通过公共推广核验；`.runtime/environment-baselines/browser-podcast-v3.json` 在5558／Appium4727准入2082–2089，复用稳定快照 `resumebench_browser_podcast_v2`。旧 `browser-podcast-v2.json` 仍只允许2082–2085，不能用原四种子的20/20工程结果替代本实例验收。

本批离线24项回归（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/antennapod-offline-tests.json`）通过，含原16项和新增8项，未操作设备或调用模型。四份[公开参考计划](../../../../scripts/antennapod/reference/)长度为2088普通4／接管6、2089普通5／接管11次决策；对应设备参考与每场景3次独立接管重放均通过，属于本批四实例20/20中的10条；参考执行不计为模型成绩。

本批2086–2089设备验收汇总（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/acceptance-v1/summary.json`）为COMPLETE、单批20/20通过，包含8条完整参考和12次独立重放，每trial独立快照恢复、末尾reset为0；最终审计（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/FINAL_ACCEPTANCE_AUDIT.json`）通过。各App的两实例分别贡献其中10条，模型调用0、真实模型未测；详情见本批报告（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/REPORT.md`）。
