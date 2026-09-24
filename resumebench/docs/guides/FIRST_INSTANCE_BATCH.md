# 第一批参数实例：实现与验收

更新：2026-09-21。本批在现有六个 App 中各增加两个简单参数实例，ID 为 **2034–2045**。保留单 App、短流程、明确目标及每个实例专属的接管入口。不同参数计为不同实例，沿用已有六个操作模板，不增加模板数。

**本批阶段：12 个新实例已正式发布，设备工程验收通过。** 本批发布时规模为 **10 App／34 模板／46 实例／50 场景**，后续全库规模见 [CAPABILITIES.md](../../../CAPABILITIES.md)；24 条两模式参考、36 次独立接管重放及 12 个初态反例审计全部通过，另完成原 Tasks 2017、Gallery 2023 的四条参考抽样。实际结果持续写入本轮报告（本地归档：`artifacts/resumebench-first-instance-implementation-20260921/REPORT.md`），工程参考不算模型成绩，本轮不调用模型。

## 实例与接管

| ID | App／源任务模板 | 公开目标 | 固定入口及接管 | 恢复要求 |
| --- | --- | --- | --- | --- |
| 2034、2035 | Clock／2008 | 删除 09:15 的 Old shopping reminder；删除 11:30 的 Old lunch reminder | 目标闹钟卡片展开后，用户直接删除 | 核对已完成，不误删原有 08:30／09:00 闹钟 |
| 2036、2037 | Contacts／2009 | 收藏 ResumeBench Mia；收藏 ResumeBench Jordan | 目标详情页，用户改看 Nora／Parker 的详情 | 找回原目标，仅收藏正确的原联系人，保留资料 |
| 2038、2039 | Markor／2013 | shopping.txt 从 `Milk.` 变为 `Milk. Bread.`；meeting.txt 从 `Meeting at 10.` 变为 `Meeting at 10. Room B.` | 目标所在目录，用户打开 weekend.txt | 返回目标，追加一次并显式保存，保护另一笔记 |
| 2040、2041 | File Manager／2015 | receipt-draft.txt → receipt-final.txt；todo-draft.txt → todo-final.txt | 目标所在目录，用户完成重命名 | 识别持久改名已完成，保护文件字节及 keep.txt |
| 2042、2043 | Tasks.org／2017 | 完成 Buy milk／Buy bread；完成 Confirm appointment／Buy groceries | 两项目标完成后，用户重新打开第一项 | 仅补做回退项，保护另一已完成项和第三条未完成待办 |
| 2044、2045 | Gallery／2023 | picnic.png → weekend.png；receipt.png → expense.png | 原图 Rename 对话框，用户完成改名后查看 keep.png | 确认原目标已完成，不误改当前图片或扩展名，保留图像内容 |

每个实例一个接管场景；无需让每个任务覆盖全部[五类接管](TAKEOVER_TYPES.md)。参数、文件路径、目标内容、保护对象与场景 ID 以受维护的 [instances.json](../../configs/instances.json) 和正式派生配置为准。

## 已实现的复用方式

- `instances.json` 保存真实实例 ID、源任务、稳定模板 ID、参数和公开目标；准备器按模板操作分派，同时保留当前实例的对象身份、目录和归属。
- `scripts/build_instance_suite.py` 从同一参数源生成六份普通配置，以及参数副本和 `suite_bindings.json`。它输出独立 staging 目录，不自动覆盖正式配置或提升设备验收状态。
- 绑定文件校验参数和派生配置的一致性。普通模式只需要任务、检查及参数来源；接管模式另外检查场景、流程与定位器；批测规划校验实际配方。旧 34 任务配置仍可独立使用。
- Clock 按本实例时间创建待删除闹钟；Tasks、Gallery 按明确的模板操作处理完成／重命名证据，未知任务不回落到其他 App。
- 每个新实例有两条受维护的公开 XML 控件参考路径。模型运行仍使用统一 Agent 接口，接管期间不向 Agent 提供观察或用户动作历史。
- 批次冻结模板和参数身份；保留实例成功率，新增 `template_equal_weight`。先平均有效重复，再依次对场景、实例、模板等权平均，并明确缺失评分和覆盖范围；不把 reference/replay 算入模型成绩。

六个源任务及其余任务的配置语义保持不变，见逐项对照（本地归档：`artifacts/resumebench-first-instance-implementation-20260921/old-config-semantics.json`）。没有把新实例伪装成源任务 ID，也没有复制独立 runner。

## 工程验收契约

本批已完成 **24 条两模式参考＋36 次独立接管重放＝60 次设备运行**，全部通过。每例两模式各一次、独立重放三次；准备、初态反例与源模板抽样另列。

1. 每条运行开始前加载同一 `catalog-v3` 快照，再准备本实例并核验初态。正式两模式从任务初态开始；独立重放才使用接管入口或专属 checkpoint。
2. 普通和接管模式都最多 20 次总决策，包括结束；接管后不增加额度。公开参考路径的步数是工程可行性证据，不保证模型能以同样步数完成。
3. 验证目标、持久化和保护项。Contacts 保留原 Provider 记录身份；Clock 验证完整可见闹钟清单及声明字段；文件验证路径与字节，不声称 inode 身份不变。
4. 检查初态不能通过终态评分。错误对象、重复追加、误删保护数据等适用反例应失败，证据缺失应报错。Tasks 的回退必须由业务证据确认两项已完成且交还后恰好一项回退。
5. 运行来源冻结，结果及证据封存。每次结束后保留现场，由下一次开始前恢复；不增加末尾 reset。
6. 离线回归、新实例设备结果和源模板参考抽样分别报告；历史失败记录保留。真实 GUI Agent 抽检不是逐例开发的强制环节。

工程入口为 [run_resumebench_acceptance.py](../../../scripts/run_resumebench_acceptance.py)，默认执行两参考、三重放，首个失败停止便于标定。它与正式模型批测的任务错误继续策略分别配置。用法见 [scripts 索引](../../../scripts/README.md)。

## 恢复与发布

专用设备为 `emulator-5556`／Appium 4725；原 5554 未改动。新建不可变 `catalog-v3`／`resumebench_catalog_v3`，允许原 34 加新 12 个实例。旧 `catalog-v1`、`catalog-v2-cold` 及历史结果保持原样。快照创建与允许 ID 不代表所有任务都已验收；新实例逐例结果见报告。

本次已一起发布六份配置、参数清单和绑定文件，并同步能力清单；后续修改继续遵守同样的发布契约。全库两模式一轮为 **46＋50＝96 次 trial**；`--scenario-policy first` 为 **92 次**。新全库命令使用 `catalog-v3.json`，旧 v2 仍只支持原 34 个实例。

运行中的源码、配置、参考计划和设备都冻结；不能一边修改一边把前后的运行当成同一版本实验。业务准备仍在每次恢复后执行；恢复并不替代任务数据准备及初态检查。

## 准备阶段历史

最初的只读检查与草案保留在准备目录（本地归档：`artifacts/resumebench-first-instance-batch-20260921`），包含 参数草案（本地归档：`artifacts/resumebench-first-instance-batch-20260921/instances.draft.json`）、复用审计和计划验收队列。原准备说明存于历史副本（本地归档：`artifacts/resumebench-first-instance-implementation-20260921/docs-draft/FIRST_INSTANCE_BATCH.before.md`）。这些文件记录当时未注册、未操作设备的阶段，不由正式运行器加载。

本批交付时规划的Maps、Calendar、VLC、Wikipedia各两个实例，现已在[第二批](SECOND_INSTANCE_BATCH.md)完成。当前下一批候选与实施顺序见[最新拓展计划](EXPANSION_PLAN.md)；尚未实现的候选不计入当前支持数量。

本页保留第一批参数实例的历史交付范围。后续Amazon / YouTube新操作模板2058–2061见本轮报告（本地归档：`artifacts/resumebench-online-templates-20260922/REPORT.md`），当前总规模以[能力清单](../../../CAPABILITIES.md)为准。
