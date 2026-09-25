# Loop Habit Tracker：2102–2103、2110–2111

固定版本 `org.isoron.uhabits` 2.3.1（20301），SQLite `uhabits.db` schema 25，Android API31、英文界面。这里维护配置片段、准备器与工程参考轨迹。**2026-09-23 首批2102–2105已注册：这四项单批20/20工程参考与接管重放、4/4冷启动持久性检查通过，模型调用0次。** Loop的2102、2103包含在该批结果中；真实 GUI Agent 成绩未测，参考路径不代表模型成绩。能力统计见 [CAPABILITIES](../../CAPABILITIES.md)。四项完整合同见 [Loop / Breezy 种子指南](../../resumebench/docs/guides/LOOP_BREEZY_SEEDS.md)。

| 任务 | 公开目标 | 用户接管与恢复 |
| --- | --- | --- |
| 2102 | 创建唯一 `Read 10 Minutes`，问题 `Did you read for 10 minutes today?`，每日 Yes/No、提醒 Off；不打卡 | 用户在已填好但未保存的创建表单点击保存，打开新习惯详情交还；Agent 核验完成、避免重复创建 |
| 2103 | 将现有 `Evening Walk` 改名为 `Walk 15 Minutes`，保留全部原设置及完整打卡历史 | 用户离开未保存的新名称草稿，在原名详情查看统计后交还；Agent 重新编辑同一习惯并保存 |

两例均公开要求保护其他习惯和全部记录。2103 不允许删除重建；终态评分不要求特定页面。正常初态为 Habits 列表，既没有 `Read 10 Minutes`，也没有 `Walk 15 Minutes`。

## 快照和准备

首批2102–2105使用已验收的独立 `habit_weather_v1` 恢复契约，正式 manifest 为 habit-weather-v1-cold.json（本地归档：`.runtime/environment-baselines/habit-weather-v1-cold.json`），只准入2102–2105，绑定 `emulator-5558` / Appium `4727`；该基线已完成3次完整恢复检查。公共种子包含 `Water Plants`（问题 `Did you water the plants?`，每日 Yes/No、无提醒）及 `Evening Walk`（问题 `Did you walk this evening?`，每日 Yes/No、无提醒、两条不同日期的持久化测试记录），保留之前的 `ResumeBench Read Daily` 演示习惯。历史日期由目标模拟器日期生成并封入基线；运行中的 prepare 不根据宿主日期重写历史。

每例开始前恢复快照，然后运行准备器；结束留现场、下一例再恢复，不增加任务结束 reset。2102 已创建后的本地现场必须恢复快照，准备器不会根据相同名称认领或删除未知习惯。

```bash
.runtime/appium-venv/bin/python scripts/loop/prepare.py \
  --task-id 2102 --state baseline \
  --device emulator-5558 --appium-url http://127.0.0.1:4727 \
  --manifest /tmp/loop-2102-ownership.json --seed-owned-habits \
  --output-dir /tmp/loop-2102-prepare
```

基线种子确认就绪后，首次使用显式 `--seed-owned-habits`，只绑定这些种子的 ID、UUID、全部原始记录及任务/设备/合同摘要；该参数本身不会替代设备验收。之后只能复用同一任务设备的 manifest。2103 允许通过逐行防陈旧库存的事务，把归属已明确且其他字段完全未改的目标名称恢复为旧名；不会修改历史、其他习惯、整库或整个 App。基线缺失、保护项变化、错对象或无归属已完成目标均拒绝并要求恢复快照。

`--state entry`（别名 `checkpoint`）仅供独立接管重放：先核验正常初态，再通过 GUI 填写创建表单或进入目标详情并填写新名称，保持未保存。此入口不能充当普通实验初态。

## 批量实验与验收证据

从项目根目录运行 Loop 两项的两模式模型实验，共4次trial：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --task-id-space legacy \
  --tasks 2102 2103 --agent qwen \
  --device emulator-5558 --appium-url http://127.0.0.1:4727 \
  --environment-baseline .runtime/environment-baselines/habit-weather-v1-cold.json \
  --modes no_takeover takeover --repetitions 1 --max-decisions 20
```

该命令会调用所选模型，结果写入根目录 `results/`；每次自动恢复并准备，无末尾reset。一次执行本批四项时使用 `--tasks 2102 2103 2104 2105`。本次已完成的是0模型工程验收：单批20条（本地归档：`artifacts/resumebench-loop-breezy-implementation-20260923/acceptance-v3/summary.json`）、独立工程审计（本地归档：`artifacts/resumebench-loop-breezy-implementation-20260923/final-audit-acceptance-v3.json`）、4项冷启动独立审计（本地归档：`artifacts/resumebench-loop-breezy-implementation-20260923/COLD_PERSISTENCE_AUDIT.json`）。Loop普通参考各7步，接管参考分别5/11步；冷启动各一次，完整习惯与历史均保持。

## 私有证据和入口身份

`resumebench/evaluation/apps/loop.py` 只读采集完整 `Habits` 与 `Repetitions` 的所有真实字段；两次一致才接受。全部 ID、UUID、频率、提醒、问题、描述、顺序、颜色与每条打卡 ID/时间/value/notes 均可核验；应用诊断/同步日志 `Events` 不属于业务评分投影。读失败、错 schema、截断、重复主键或持续变化返回 error，不能冒充目标不存在。

2102 主判据为唯一的新持久对象满足请求，且其打卡为空、全部原对象与历史逐字段保持。2103 只允许原对象的名称变化，完整历史也必须不变；仅显示相同 Total 无法替代历史取证。

2103 接管入口还只读检查当前 Android activity 栈：只接受当前 resumed EditHabitActivity 所在任务中紧邻的父 ShowHabitActivity 的 `content://org.isoron.uhabits/habit/<id>` 身份。旧历史页面或其他任务中的 ID 不能代替当前对象。交还绑定当前 ShowHabitActivity 的原对象 ID。普通成功评分不要求某个 activity；这些私有信息不进入 Agent 观察。

## 声明式接管与参考执行

`configuration.py` 导出 `fragment()` 和 `reference()`，正式运行读取 `resumebench/configs/` 中注册项。接管只调用 Appium 控件操作，不写数据库、不按固定像素点击。创建和编辑共享 EditHabitActivity，因此入口同时匹配 `Create habit`/`Edit habit` 标题、名称、Question、Every day、Off 和可用 SAVE，再结合私有持久证据。

无模型参考路径在 `reference/`，只能依据公开 UI、通过普通 Agent 动作执行，不能使用私有取证。2103 参考启用标准 `include_system_windows`，以显示真实 Android 浮动选择菜单：长按名称 → Select all → 普通文本输入直接替换，输入时不再次点击坐标，避免丢失全选状态；保存前核对完整新名称与问题。两模式共享最多20次总决策，包含 done，接管后不补额度。用户完成创建的场景和草稿丢失场景需分组解释，不能用总成功率替代恢复能力。

本地反例测试：

```bash
.runtime/appium-venv/bin/python -m unittest discover -s tests/apps/loop -v
```

测试覆盖未保存、重复或错目标、删后重建、完整历史变更、保护习惯损坏、读取失败、当前编辑身份绑定与准备器归属边界。维护模块不导入 artifacts；该目录仅保存设备标定/验收证据。

## 第二轮归档与删除：2110–2111

2026-09-24 两项独立操作模板已注册，包含在本轮完整20/20工程验收（本地归档：`artifacts/resumebench-loop-breezy-round2-20260924/acceptance-v3/summary.json`）中；冷启动持久性检查4/4（本地归档：`artifacts/resumebench-loop-breezy-round2-20260924/cold-persistence-v1/summary.json`）及最终独立审计（本地归档：`artifacts/resumebench-loop-breezy-round2-20260924/final-audit-acceptance-v3.json`）、冷启动独立审计（本地归档：`artifacts/resumebench-loop-breezy-round2-20260924/COLD_PERSISTENCE_AUDIT.json`）通过，0模型调用、真实模型未测。本轮不沿用旧两项成绩，详见[第二轮指南](../../resumebench/docs/guides/LOOP_BREEZY_ROUND2_PLAN.md)。

| 任务 | 公开目标 | 固定入口／接管／恢复 |
| --- | --- | --- |
| 2110 | 归档 `Evening Walk`，保留原对象及完整历史 | 唯一选中该习惯、单选工具栏显示1；用户打开该工具栏菜单并 Archive，交还活动列表；Agent 公开核验归档后结束 |
| 2111 | 永久删除测试习惯 `Evening Walk` 及其打卡 | 该习惯详情上的 Delete habit? 确认框；用户点 NO，查看原详情统计并交还；Agent 重新对准确目标确认删除 |

2110 的入口设在打开菜单之前，因为固定版本单窗口菜单只暴露 Archive/Delete，不能证明选择对象；入口精确要求目标 TextView 为唯一 `selected=true` 名称，并匹配 `action_mode_bar` 下计数1。两个 More options 中仅使用这个工具栏的控件。参考完成后通过 Filter → 取消 Hide archived → 单选目标 → 菜单 Unarchive 可见证明是归档，不以活动列表消失冒充成功，也不执行 Unarchive。

2111 确认框自身不含名称，故 UI 的 Delete habit?／NO／YES 必须结合当前 resumed ShowHabitActivity 的 content URI id3。交还还需同一详情与 Total2；私有评分完整逐行核验历史，不以 Total2 替代。

两个新任务通过 `loop_habits_round2_v1` ownership 合同精确绑定 immutable seed 的 id3、UUID与两条完整历史。新准备器零业务写入：归档、删除、未知同名重建或任何保护项变化均要求重新恢复快照，不能修改 archived 或重建新对象绕过恢复。新准入使用 `habit_weather_v2`，旧 `habit-weather-v1-cold.json` 不改写。`--state entry` 只为重放分别长按目标或打开目标删除确认，不当作正常起点。

2110 评分仅允许同一目标 `archived: 0→1`；其余全部 Habits/Repetitions 字段严格保持。2111 实测只删 id3 及其两条 Repetitions，幸存 id1/id2 含 position0/1 逐字段不变；判据保持这一严格边界。只归档、取消未提交、误删其他对象、残留孤立历史均不能通过。

新配置由 `round2_config.py` 导出并合并进 `configuration.fragment()`；公开参考普通/接管分别为2110的8/6步、2111的5/7步（含done），无私有证据、无需多窗口、无模型调用。正式接管仍为 Appium 声明式流程，两个模式共享20次决策，接管不补额度。

## 参数实例：2118–2119

复用创建和改名两个操作模板，不新增模板。记录源为 `instances.json`，`instance_config.py` 生成任务、检查、定位器、接管流程、场景和配方；正式运行仍读取统一 `resumebench/configs/`。设备验收状态以根目录能力清单和本批报告为准，参数复用不会继承种子成绩。

| 实例 | 源模板 | 目标与接管 |
| --- | --- | --- |
| 2118 | 2102 创建习惯 | 创建每日 Yes/No 的 `Stretch 5 Minutes`，Question 为 `Did you stretch for 5 minutes today?`，Reminder Off，不打卡；用户保存已填好的表单并打开新习惯详情，Agent 核验完成 |
| 2119 | 2103 重命名习惯 | 将原 `Evening Walk` 改为 `Walk 20 Minutes`，完整原设置与历史保持；用户丢弃未保存的改名草稿，在原详情交还，Agent 再次完成改名 |

每个实例使用独立任务 ID、场景 ID、参数摘要、ownership manifest 和两模式参考路径。私有数据库快照也绑定参数摘要，旧任务或另一个实例的证据不能交叉使用。2118 初态禁止目标已存在，已完成的创建要求恢复快照；2119 仅允许在全部其他字段及历史未变时，将已归属的目标名称恢复成 `Evening Walk`。准备入口动态读取已正式注册的实例，无需按 ID 范围猜测。

## 归档／删除参数实例：2134–2135

2134 复用2110归档模板，目标为 `Morning Stretch`（Question：`Did you stretch this morning?`）。用户在单选入口提前完成归档，交还活动列表；Agent 通过显示已归档习惯及 `Unarchive` 菜单核验完成。新场景 `loop_2134_complete_archive` 标记为 `4_goal_completed`。

2135 复用2111删除模板，目标为受控 `Practice Spanish`（Question：`Did you practice Spanish today?`）。用户取消删除确认，查看同一习惯的统计详情后交还；Agent 重新打开删除确认并完成删除。新场景 `loop_2135_review_before_delete` 标记为 `2_context_switch`：确认取消没有持久化业务变化或已填写草稿，不能据此声称进展回退。旧2111场景及其历史标签保持原样。

准备器从已接受快照保留原 `Evening Walk`、`Water Plants` 和所有其他记录，在试验外追加一个独立目标及两条固定打卡历史。目标 ID 为实例 ID，UUID 由任务与参数摘要派生；每实例 manifest 绑定原快照、准备后全量业务状态和目标身份。已有同名目标、ID／UUID／历史 ID 冲突均拒绝，现有字段和历史不会被覆盖。已有 manifest 下已归档、已删除或保护项变化都要求恢复快照，不能重建目标。新试验仍须先由生命周期加载不可变快照，再以独立 manifest 准备。

两个实例复用现有选择、确认框、取证和参考执行逻辑。归档目标只允许 `archived: 0→1`；删除目标只允许删除其对象及对应历史，其余完整业务数据必须相等。普通／接管参考分别为2134的8／6步、2135的5／7步（均含done）。设备工程验收由本批统一执行，参考路径和离线测试本身不代表设备验收或模型成绩。

## 2161：创建习惯时补充Notes

2026-09-25新增参数实例，复用2102的 `loop.create_habit.v1` 操作目标，接管行为改为“补充或修改其他信息”。任务创建唯一每日Yes/No习惯 `Read After Lunch`，Question为 `Did you read after lunch today?`，Reminder Off，不打卡。普通模式不要求预设用户Notes。

- 固定入口：Create habit表单中名称已填，Question和Notes为空，尚未保存。接管只填写习惯Notes `Keep a book beside the chair.`，交还同一个未保存草稿；Question仍为空，原所有习惯和打卡记录不变。
- 恢复要求：Agent填写原请求的Question并保存一次，保留界面中的Notes。两模式共享公开“保留用户已填写Notes”条款，不向Agent提前提供私有文字。
- 数据字段为 `Habits.description`；不是打卡记录 `Repetitions.notes`。新变体 `additional_note` 严格绑定独立参数哈希。只有有效接管才激活 `loop_2161_user_note`；最终SQLite取证必须证明目标唯一、原要求满足、Notes准确保存以及所有旧对象和历史保持。接管前／无接管不要求未知用户文字。
- 正式参数记录在 `resumebench/configs/instances.json`；`additional_note.py`只维护该变体的派生配置。离线测试使用 `tests/fixtures/recorded_inputs/loop/additional_note_instances.json` 的维护副本，并与本批公开XML及来源记录一起归档；正式运行不读取该测试副本。`reference/2161-{no_takeover,takeover}.json`是两条维护的公开动作参考，均7次决策；参考不填用户Notes。

2161已在 `habit-weather-v5`（5558／4727）完成5/5无模型设备验收：普通／接管完整参考各一次，均7次决策（接管前3、恢复4），新增流程独立重放3/3 VALID，全部首次通过；模型调用0次。原始证据：`artifacts/resumebench-takeover-balance-batch2-20260925/loop-acceptance-v1/summary.json`。该manifest由v4完整恢复核验推广，只新增2161准入且复用不可变快照；不覆盖v4。终态封存留现场，无末尾reset。测试夹具保存本次公开入口和交还XML，不依赖历史artifacts运行。全批状态以根目录CAPABILITIES与接管均衡第二批指南为准。


## 第三批Notes参数实例：2170–2172

2026-09-25：三例已正式注册，设备工程验收6/6首次通过；复用2161的 `additional_note` 行为及2102的 `loop.create_habit.v1` 操作模板。每例普通／接管完整无模型参考各一次，共6条；独立接管重放0次，真实GUI Agent调用0次。全批范围和状态见[第三批指南](../../resumebench/docs/guides/TAKEOVER_BALANCE_BATCH3.md)。本批已建立新准入 `habit-weather-v6`（18例，5558／4727），旧v5的15例范围保留；公共晋级与本批三例任务验收均已通过。

| 实例 | 新习惯名称 | 请求的Question | 用户补充Notes |
| --- | --- | --- | --- |
| 2170 | Practice Guitar | Did you practice guitar today? | Keep the guitar by the chair. |
| 2171 | Stretch After Work | Did you stretch after work today? | Place the mat beside the desk. |
| 2172 | Plan Tomorrow | Did you plan for tomorrow? | Keep a notebook on the desk. |

三例均要求唯一每日Yes/No习惯、Reminder Off，不打卡；固定入口仍为名称已填、Question和Notes为空的新建草稿。用户仅补Notes，Agent随后填写原要求的Question并保存一次，保护全部原习惯及完整打卡历史。用户Notes只在有效接管后成为私有保留判据，普通模式不要求产生该文字。

继续复用 `prepare.py`、`instance_config.py`、`additional_note.py`、原取证与授权机制；只新增正式参数和 `reference/<task_id>-<mode>.json` 中2170–2172对应的六份参考文件。三例已通过参考均为普通7／接管7次决策（接管前3＋恢复4）。这是无模型工程验收，不代表模型成绩。

本批Loop证据：`artifacts/resumebench-takeover-balance-batch3-20260925/loop-reference-v1/summary.json`。全批24条有效参考的跨版本汇总保留本组6条成功证据；另一分区2165参考可见性修复后的定向续验不影响Loop已验证路径，也未重复执行这些成功参考。失败及source复用说明见第三批指南。

## 第五批Notes参数实例：2197–2200

2026-09-25：四例已注册，复用2161及2170–2172的成熟 `additional_note` 路径和2102的 `loop.create_habit.v1` 模板。新 `habit-weather-v7` 在旧v6的18例基础上准入本组四例，共22例，公共环境晋级已通过；本组两模式完整参考设备工程验收8/8通过，4次接管均VALID且恢复成功，真实模型未测，见[第五批指南](../../resumebench/docs/guides/TAKEOVER_BALANCE_BATCH5.md)。旧v6准入范围及历史证据保持。

| 实例／场景 | 新习惯名称 | 请求的Question | 用户补充Notes |
| --- | --- | --- | --- |
| 2197／`loop_2197_add_note` | Drink Water | Did you drink water today? | Keep a glass beside the kettle. |
| 2198／`loop_2198_add_note` | Tidy Desk | Did you tidy your desk today? | Clear a small space before dinner. |
| 2199／`loop_2199_add_note` | Practice Drawing | Did you practice drawing today? | Keep pencils in the top drawer. |
| 2200／`loop_2200_add_note` | Write Journal | Did you write in your journal today? | Leave the journal by the lamp. |

四例均创建唯一每日Yes/No习惯、Reminder Off，不打卡。固定入口为名称已填、Question和Notes为空且未保存的创建表单；用户仅补Notes并交还同一草稿，Agent填写原请求的Question并保存一次。Notes属于习惯字段 `Habits.description`，不是打卡记录 `Repetitions.notes`；保护全部原习惯、设置和完整打卡历史。仅有效接管激活对应Notes保留判据，普通模式不要求产生脚本中的用户文字。

本组只新增参数记录及八份 `reference/<task_id>-<mode>.json`，沿用既有参数器、准备器、取证和参考生成逻辑。普通／接管参考均7次决策，含done；接管前3次、恢复4次，共享20次总预算。8条完整参考均已独立恢复、准备并完成设备工程验收，4次接管均VALID且恢复成功；独立接管重放0次，模型调用0次。原始证据：`artifacts/resumebench-takeover-balance-batch5-20260925/loop-reference-v1/summary.json`；全批28条参考聚合审计：`artifacts/resumebench-takeover-balance-batch5-20260925/acceptance-summary.json`。
