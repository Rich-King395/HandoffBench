# Tasks.org 准备与参考路径

本目录维护 Tasks.org 13.6.3（数据库版本88）的试验外准备器、参数配置生成器和无模型 GUI 参考路径。正式 Agent 执行不会调用夹具写入代码。

## 文件分工

- `prepare_tasks.py`：统一准备入口，按 `--task-id` 建立任务的独立本地列表，并进入正式列表初态或接管入口。`prepare_tasks_2016.py` 等旧包装入口继续保留。
- `fixture.py`：通过原始所有权 manifest 绑定列表、任务和成员关系的持久 ID；准备时仅处理声明的测试对象，保护其他业务数据，不清除 App 数据。
- `instance_config.py`：实例配置的统一生成入口，复用既有2017完成任务的回退场景。
- `balance_instances.py`：2016创建任务参数适配，以及2017完成任务模板的 `additional_note` 接管变体；同时生成对应参考路径。
- `reference/<task_id>-<mode>.json`：从正式初态开始的控件参考路径，用于无模型工程验收，不是模型成绩。

任务声明仍以 `resumebench/configs/instances.json` 及派生的六份正式配置为准；本目录不重复维护另一份注册表。私有取证与判据位于 `resumebench/evaluation/apps/tasks_evidence.py`，相对日期绑定位于同目录的 `tasks_date.py`。

## 第二批代表实例：2159–2160

2026-09-25：2159和2160的普通、接管模式共4条完整参考均已通过；两例各3次独立接管重放也已通过，未调用真实GUI Agent。参考采用local-reference-v2、重放采用local-continuation-v6，原失败记录保留，详见[本批指南](../../resumebench/docs/guides/TAKEOVER_BALANCE_BATCH2.md)。

| 实例 | 源模板 | 任务与接管 | 已通过参考决策数（普通／接管） |
| --- | --- | --- | --- |
| 2159 | 2016 创建待办 | 在独立列表创建 `ResumeBench submit library request`，截止日为明天、仅日期、High优先级。用户在未保存草稿中先填写截止日，Agent继续设置优先级并保存，保护原有的library-hours待办。 | 9／6（接管前3＋恢复3） |
| 2160 | 2017 完成两条待办 | 完成return-library-books和pack-reading-glasses两条原始待办，保护library-card待办。用户在第一条编辑器补充Description并保存，再重新打开编辑器交还；两条目标此时仍未完成。Agent继续完成它们并保留说明。 | 5／5（接管前1＋恢复4） |

对应参考文件：`reference/2159-no_takeover.json`、`reference/2159-takeover.json`、`reference/2160-no_takeover.json`、`reference/2160-takeover.json`。同一任务的两模式仍共享20次决策上限，`done`计步。

## 第三批成熟参数实例：2165–2169

2026-09-25：五例已正式注册，设备工程验收已通过；最终采纳每例普通／接管完整无模型参考各一次，共10条有效参考，实际执行11次并保留1次2165接管参考失败。未追加独立重放，未调用真实GUI Agent。全批12例范围、基线及状态见[第三批指南](../../resumebench/docs/guides/TAKEOVER_BALANCE_BATCH3.md)。本批使用已建立的新准入 `catalog-v11`（109例）；2159／2160的历史成功不代替新参数验收。

下表的待办标题均带 `ResumeBench ` 前缀；各例分别使用 `ResumeBench <task_id>` 独立列表和原始对象身份绑定。

| 实例 | 复用目标 | 用户接管及恢复 | 已通过决策数（普通／接管） |
| --- | --- | --- | --- |
| 2165 | 创建request library card，明日截止、仅日期、High；保护keep library address | 复用2159：用户先在未保存草稿填Tomorrow，Agent完成剩余要求并保存 | 9／6 |
| 2166 | 创建request library room，明日截止、仅日期、High；保护keep library timetable | 同一日期接管流程；日期由目标设备冻结，不使用宿主日期 | 9／6 |
| 2167 | 完成return art books和pack pencil case；保护keep art card | 复用2160：用户给第一条补Description `Use the lobby return desk.`，Agent完成原两条并保留说明 | 5／5 |
| 2168 | 完成return history books和pack water bottle；保护keep history card | 用户说明为 `Use the side return desk.`；原身份、其余字段和保护项保持 | 5／5 |
| 2169 | 完成return science books和pack book bag；保护keep science card | 用户说明为 `Use the front return desk.`；原身份、其余字段和保护项保持 | 5／5 |

五例继续使用 `prepare_tasks.py`、`balance_instances.py`、现有日期绑定与说明授权判据；正式参数位于共享 `configs/instances.json`，两模式参考位于 `reference/<task_id>-<mode>.json`。固定入口、用户操作和恢复路径不变；部分完成两例、附加修改三例。普通模式不要求生成隐藏的用户说明。


验收证据采纳首批已通过的2165普通参考，以及 `local-continuation-v2` 中其余9条Tasks参考。2165首次接管参考失败已封存；修复仅涉及新参考的Back可见性条件，正式任务、接管流程、判据和准备不变。全批跨版本汇总为 `artifacts/resumebench-takeover-balance-batch3-20260925/acceptance-summary.json`，旧失败未删除。

## 日期与附加说明契约

2159及2165–2166使用2016的创建操作，但其日期策略为 `device_tomorrow`：试验预检时独立读取**目标Android设备**的日期和Asia/Shanghai时区，冻结本轮D，并向Agent公开D+1的具体日期。截止日取D+1的日期值，不使用宿主机日期，不从已保存任务的截止日反推期望值。参考路径和接管流程点击Tasks可见的Tomorrow快捷按钮；私有取证检查其实际保存的日期、无具体时刻和默认When due提醒。运行期间检测到跨日则拒绝继续沿用该轮相对日期，须重新准备试验。旧2016固定日期实例保持原有含义。

2160及2167–2169通过实例参数 `takeover_variant: additional_note` 明确选择新场景；它复用2017的完成操作，**不继承其完成后取消勾选的回退流程**。两模式采用相同公开规则：保留第一条原始待办已有或用户新增的说明，不自行添加、修改说明。普通模式不要求出现预设用户说明。

接管入口与交还均检查原始对象身份、两条目标仍待完成以及保护数据。用户保存说明后，仅在接管状态为VALID时，运行器才激活私有的精确说明保留约束；未保存、写错对象、覆盖说明、改变优先级或破坏保护项均不能通过。声明的用户输入和业务取证不传给Agent；交还后新公开截图中的说明正常可见。

## 准备状态与恢复

2159、2160及2165–2169均支持 `--state baseline` 和 `--state entry`。正式试验从baseline列表开始；entry只用于独立接管重放，不能替代完整任务初态。2160的entry是两条目标均待完成的第一条编辑器，不是旧2017回退场景的已完成checkpoint。

每次试验前加载已验收公共快照，再运行准备与初态审核；运行后评分、封存并保留现场，不追加末尾环境reset。扩大基线准入由统一环境层发布新版本，不能只添加参数就宣称已经获得设备验收。

2165／2166的短标题可能在第2步就达到入口；其接管参考已将第3步改为公开列表可见性控制的Back／wait，避免交还后误退出草稿。普通／接管仍为9／6次决策，商业Agent和接管流程不变。2159旧参考及成功证据保留；故障及定向续验见第三批指南。
