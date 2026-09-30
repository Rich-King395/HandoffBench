# ResumeBench 维护约定

用户要求根目录的 [CAPABILITIES.md](CAPABILITIES.md) 持续记录项目实际支持的 App、任务、用户接管场景、商业模型与专用 GUI Agent。

- 每次新增、删除或修改上述能力及其验收状态，在同一次工作中同步更新 `CAPABILITIES.md` 的相关条目、统计、证据链接和最后核对日期，并同步 README 中受影响的摘要。
- 任务与场景以 `resumebench/configs/tasks.json`、`scenarios.yaml`、`flows.yaml`、`checks.yaml` 为事实来源；模型以 `resumebench/cli.py`、`agents/`、`models/` 的当前实现为准。精确核对 task/scenario ID 及归属。
- 正式注册、设备工程验收和真实 Agent 成绩分别表述；只安装的 App 留在候选区，无模型参考执行不算模型成绩。参数实例、操作模板和接管场景分别计数。
- 不将 API 密钥写入能力文档；模型表记录代码默认值和配置方式，实际运行配置以相应日志为准。历史报告和失败记录保留原样。
- 仅改变目录或文档链接时更新受影响路径，不据此提升能力状态。具体维护字段见 `CAPABILITIES.md` 的“持续维护规则”。
- 后续 App 范围固定为当前18个，用户已明确不再新增 App；在这些 App 上增加简单、规则明确的任务实例，允许同一模板改变参数；分别统计模板和实例，100+ 任务目标按实例规划。优先单 App、单一主要目标、短流程，不为增加模板数量而组合复杂操作。每个实例仍须同步准备数据、固定接管入口、操作、成功判据与恢复配方；参数变化不自动继承设备验收。当前计划见 `resumebench/docs/guides/EXISTING_APP_TASK_PLAN.md`，历史批次见 `resumebench/docs/guides/EXPANSION_PLAN.md`。
- 当前用户接管范围为五类：浏览与页面切换、部分完成任务、完全完成任务、补充或修改其他信息、撤销或丢失已有进展。纯暂停不作为正式类型，改变目标或取消委托亦不纳入。既有配置与历史结果中的编号 2–6 及 `3_or_4_progress_assistance` 保留为兼容标识，不因文档列出五类而重编号。分类以 `resumebench/docs/guides/TAKEOVER_TYPES.md` 为准。
- 后续复用成熟模板的参数实例采用[轻量验收](resumebench/docs/guides/TASK_ACCEPTANCE.md)：复用参数生成器、准备器、接管流程、判据和参考路径，默认每个实例做普通／接管模式完整无模型参考各一次，不机械追加三次独立接管重放或真实模型测试。新增／改变流程、参数导致新页面或出现不稳定时按影响补验，公共代码改变才扩大回归。配置冻结后统一验收；失败定位后只重跑受影响部分，保留仍有效的证据与来源版本。发布检查集中于发布候选阶段，历史结果不改写。
- 源码发布只纳入维护代码、文档及必要的测试/任务素材；`.env`、`.runtime`、原始 `artifacts`/`results`/`LOGFINAL` 和个人研究文档留本地。新增离线测试输入须放在维护的 tests fixtures，不能重新依赖历史实验归档。发布前运行 `scripts/check_release_tree.py`，并在不含本机运行环境的副本验证配置与离线测试；项目许可状态见 `LICENSING.md`。

- 后续正式批测默认使用 `--scenario-policy first`，按每个 recipe 的首个场景执行：当前177个有效实例的 `no_takeover` 与 `takeover` 各177次，两模式一轮354次、两轮708次；四个单模式全库批次各177次、总708次。181个场景仍全部注册，其中4个额外场景默认不执行；仅显式 `--scenario-policy all` 或 `--scenarios` 选择时执行，不删除配置或改写历史结果。场景列表见[批测指南](resumebench/docs/guides/BATCH.md#任务场景与次数)。

- 公共实例编号采用 `resumebench/configs/instance_ids.json` 的固定映射，固定历史映射1–201、当前177个有效实例；24个退役身份记录在`retired_instances.json`，保留空缺且不复活；新增实例从202在末尾追加，不重排既有编号。CLI默认公共编号，历史命令显式 `--task-id-space legacy`；底层 task_id、场景名、fixture与历史证据保留稳定身份。能力清单使用公共编号并保留稳定ID列。
