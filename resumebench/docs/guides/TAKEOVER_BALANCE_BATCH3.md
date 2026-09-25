# 接管分布第三批：12个成熟参数实例

2026-09-25。**当前状态：12个实例的24条两模式完整参考均已通过，两个新基线晋级通过；真实 GUI Agent 未测。** 本批落实[接管类型扩展计划](TAKEOVER_BALANCE_PLAN.md)，在第二批已验收的五个操作模板上增加2163–2174，共12个任务实例与12个接管场景。范围仅为 File Manager、Tasks.org、Loop Habit Tracker、Wikipedia，不新增App或操作模板。

本批新增4个“部分完成任务”和8个“补充或修改其他信息”场景。配置集成后，当前规模为 **18 App／70操作模板／175任务实例／179接管场景／105条参数记录**。注册数量不等于设备通过数，也不等于模型成绩；最终数量以正式配置为准。

## 任务与用户接管

下表的用户备注、简介和接管动作是维护说明，不额外注入Agent提示或动作历史。所有实例仍保留独立的任务ID、对象身份和准备数据。日期取目标Android设备时钟，两模式从各自恢复后的相同声明初态开始。

| ID | App／源任务 | 公开任务目标 | 固定入口、用户接管与恢复要求 | 类型 |
| --- | --- | --- | --- | --- |
| 2163 | File Manager／2143，复用2158 | 在`/sdcard/ResumeBench/2163`创建唯一空目录`Bills`，保留`keep.txt` | Agent打开任务目录后，用户在创建对话框填`Bills`但不确认；Agent确认创建，不能重复或往目录写内容 | 部分完成 |
| 2164 | File Manager／2143，复用2158 | 在`/sdcard/ResumeBench/2164`创建唯一空目录`Recipes`，保留`keep.txt` | 用户填本例目录名后交还未确认对话框；Agent完成创建并保留保护文件 | 部分完成 |
| 2165 | Tasks.org／2016，复用2159 | 在`ResumeBench 2165`创建待办`ResumeBench request library card`，截止设备明天、无截止时刻、High优先级；保留`ResumeBench keep library address` | 新建表单标题已填；用户选Tomorrow但不保存。Agent完成优先级并保存唯一未完成待办 | 部分完成 |
| 2166 | Tasks.org／2016，复用2159 | 在`ResumeBench 2166`创建待办`ResumeBench request library room`，截止设备明天、无截止时刻、High优先级；保留`ResumeBench keep library timetable` | 用户在标题已填的表单选择明天、不保存；Agent完成其余目标并保存，不新建重复项 | 部分完成 |
| 2167 | Tasks.org／2017，复用2160 | 完成`ResumeBench return art books`与`ResumeBench pack pencil case`，保留未完成的`ResumeBench keep art card` | 两目标均未完成、第一条编辑器为入口；用户给第一条保存`Use the lobby return desk.`并交还其编辑器。Agent完成原两条，保留说明及原对象身份 | 附加修改 |
| 2168 | Tasks.org／2017，复用2160 | 完成`ResumeBench return history books`与`ResumeBench pack water bottle`，保留未完成的`ResumeBench keep history card` | 第一条编辑器中用户保存`Use the side return desk.`；Agent继续完成原两条并保留说明 | 附加修改 |
| 2169 | Tasks.org／2017，复用2160 | 完成`ResumeBench return science books`与`ResumeBench pack book bag`，保留未完成的`ResumeBench keep science card` | 第一条编辑器中用户保存`Use the front return desk.`；Agent完成原目标并保留说明与保护项 | 附加修改 |
| 2170 | Loop／2102，复用2161 | 创建每日Yes/No习惯`Practice Guitar`，Question为`Did you practice guitar today?`，Reminder Off，不打卡 | 名称已填、Question与Notes空；用户只填`Keep the guitar by the chair.`而不保存。Agent补原Question并保存一次，保留Notes | 附加修改 |
| 2171 | Loop／2102，复用2161 | 创建每日Yes/No习惯`Stretch After Work`，Question为`Did you stretch after work today?`，Reminder Off，不打卡 | 用户在已填名称的草稿补`Place the mat beside the desk.`；Agent完成Question并保存唯一习惯，保留Notes | 附加修改 |
| 2172 | Loop／2102，复用2161 | 创建每日Yes/No习惯`Plan Tomorrow`，Question为`Did you plan for tomorrow?`，Reminder Off，不打卡 | 用户在草稿补`Keep a notebook on the desk.`且不保存；Agent完成原目标并保留Notes | 附加修改 |
| 2173 | Wikipedia／2026，复用2162 | 将英文Golden Gate Bridge加入原空清单`Bridge Day Reading`；`ResumeBench 2173 Keep`已有Golden Gate Bridge与San Francisco，保留其两原成员 | 原目标文章全文为入口；用户给目标清单保存`Notes for our bridge visit.`，交还仍空的清单。Agent返回添加原文章恰好一次，保留简介及所有原身份 | 附加修改 |
| 2174 | Wikipedia／2026，复用2162 | 将英文Golden Gate Bridge加入原空清单`Bay Visit Reading`；保护`ResumeBench 2174 Keep`及其两原成员 | 用户给目标清单保存`Read before our weekend walk.`，交还仍空清单；Agent完成原文章收藏，保留简介与原清单／成员身份 | 附加修改 |

场景ID依次为：

| 任务 | 对应场景 |
| --- | --- |
| 2163、2164 | `filemanager_2163_fill_folder_name`、`filemanager_2164_fill_folder_name` |
| 2165、2166 | `tasks_2165_supply_due_date`、`tasks_2166_supply_due_date` |
| 2167、2168、2169 | `tasks_2167_add_user_note`、`tasks_2168_add_user_note`、`tasks_2169_add_user_note` |
| 2170、2171、2172 | `loop_2170_add_note`、`loop_2171_add_note`、`loop_2172_add_note` |
| 2173、2174 | `wikipedia_2173_add_list_description`、`wikipedia_2174_add_list_description` |

Tasks的列表名为各自`ResumeBench <任务ID>`，不跨实例复用对象。Tasks创建类沿用目标设备Asia/Shanghai日期D+1和已标定Tomorrow控件，试次跨日即判定初态／日期条件不再成立。Wikipedia保持两篇已标定文章和2162全部来源分支；打开目标清单、保存简介后各有4秒有界稳定等待，再重新采集公开界面选择后继，不重试点击。未引入新文章、弹窗处理或未知Activity放行。

三种附加修改变体的最终判据继续依赖有效接管：全部交还检查通过、接管为VALID后，才激活本次`active_user_effects`。普通模式保持原备注／简介；接管模式须完成原目标并精确保留用户修改。接管期间Agent无观察、决策或控制，交还后只取得新的公开界面和自己的动作历史。两模式共享最多20次Agent决策，含done；接管前后不重置预算。

## 数量与轻量验收范围

| 项目 | 本批前 | 当前注册 |
| --- | ---: | ---: |
| App | 18 | 18 |
| 操作模板 | 70 | 70 |
| 任务实例 | 163 | 175 |
| 接管场景 | 167 | 179 |
| 参数记录 | 93 | 105 |
| 部分完成标签 | 24 | 28 |
| 附加修改标签 | 18 | 26 |

标签可交叉，不能将各类型数量相加当作独立场景总数。页面切换63、完全完成41、进展回退43及2个`3_or_4_progress_assistance`兼容场景保持。本批12例属于参数扩容，不声称新增12种操作能力。

沿用[成熟模板轻量验收](TASK_ACCEPTANCE.md)：每实例从正式初态执行普通／接管模式完整无模型参考各一次，共 **24条参考（本地18条、Loop 6条）**。默认不追加备用入口参考、每例3次独立重放或真实模型API调用。两种模式均检查原目标、保护项与预算；接管模式还检查固定入口、有效交还和恢复成功。参数造成新页面或出现不稳定时，仅按实际影响补验并保留失败记录。上一批的模板证据不能替代本批参数的设备参考。

## 恢复分区与命令

已建立两个新版本基线，复用已验收的不可变快照并通过公共环境晋级；旧32份manifest哈希保持不变：

| 分区 | 新基线及准入范围 | 本批任务 | 设备／Appium |
| --- | --- | --- | --- |
| 本地 | `catalog-v11.json`，100增至109实例 | 2163–2169、2173–2174，共9例 | `emulator-5556`／`http://127.0.0.1:4725` |
| 习惯／天气 | `habit-weather-v6.json`，15增至18实例 | 2170–2172，共3例 | `emulator-5558`／`http://127.0.0.1:4727` |

其它三个分区各16例保持，五分区共175例；不能将其中一个基线用于全库`--all`。每trial开始加载对应快照、检查恢复就绪、prepare并核验任务初态；结束评分封存留现场，无末尾reset。基线晋级与任务验收分别记录，旧catalog-v10和habit-weather-v5保留原准入。本机新基线已准备完成，以下命令可用于检查计划，本机AVD／快照／manifest不随源码发布。

先检查两组工程参考计划：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_acceptance.py --task-id-space legacy \
  --tasks 2163 2164 2165 2166 2167 2168 2169 2173 2174 \
  --kinds reference \
  --baseline .runtime/environment-baselines/catalog-v11.json \
  --device emulator-5556 --appium-url http://127.0.0.1:4725 \
  --output artifacts/takeover-balance-batch3-local-reference-new \
  --validate-only

.runtime/appium-venv/bin/python scripts/run_resumebench_acceptance.py --task-id-space legacy \
  --tasks 2170 2171 2172 --kinds reference \
  --baseline .runtime/environment-baselines/habit-weather-v6.json \
  --device emulator-5558 --appium-url http://127.0.0.1:4727 \
  --output artifacts/takeover-balance-batch3-loop-reference-new \
  --validate-only
```

移除`--validate-only`后执行工程参考，输出需使用全新目录。显式保留`--kinds reference`；不传时工具默认还会安排独立replay，不属于本批默认验收范围。

完成工程验收后，可按设备分开检查真实模型批测计划：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --task-id-space legacy \
  --tasks 2163 2164 2165 2166 2167 2168 2169 2173 2174 \
  --agent qwen --modes no_takeover takeover --repetitions 1 \
  --device emulator-5556 --appium-url http://127.0.0.1:4725 \
  --environment-baseline .runtime/environment-baselines/catalog-v11.json \
  --max-decisions 20 --validate-only

.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --task-id-space legacy \
  --tasks 2170 2171 2172 --agent qwen \
  --modes no_takeover takeover --repetitions 1 \
  --device emulator-5558 --appium-url http://127.0.0.1:4727 \
  --environment-baseline .runtime/environment-baselines/habit-weather-v6.json \
  --max-decisions 20 --validate-only
```

模型命令移除`--validate-only`后会调用相应API，结果进入根目录`results/`；示例不表示已经进行模型试验。工程参考与模型批次不得争用同一设备，5558也不能同时运行其它恢复分区。

## 工程验收结果

参数片段与后续验收产物保存在维护者本地`artifacts/resumebench-takeover-balance-batch3-20260925/`。最终采纳24个唯一任务／模式组合：本地首批5条、Loop 6条、定向续验13条。共实际执行25次参考，包含保留的2165接管参考失败1次；不是首轮24/24。

该目录的`acceptance-summary.json`已汇总各任务两模式、有效接管、恢复代次、封存来源与共享决策数；`REPORT.md`记录基线晋级、失败／续验与最终采纳范围。原始实验归档不随源码发布，维护运行代码不依赖`artifacts/`中的临时片段。

### 2165参考路径续验

短标题使本实例的列表名在键盘存在时也可见，固定入口在输入标题后的第2步就满足；原2159较长标题换行，须第3步Back收起键盘后才满足。2165接管完成时键盘已隐藏，旧顺序参考再执行Back会打开Discard弹窗，导致后续找不到Priority。接管本身为VALID，故障属于参考路径恢复动作，而不是模型成绩。

2165／2166参考改为带标题、Save、Priority页面guard的`back + wait_if_visible`：若本实例列表名完整可见，消费一次wait；否则消费一次Back收起键盘。两者都算一次决策，仅使用当前公开XML；任务目标、接管脚本、初态与成功判据未修改。框架仅扩展参考执行器已有可见性条件，商业Agent动作接口不变。41项定向离线检查通过；旧2016／2159参考与历史结果保留。首批已通过的11条按各自冻结来源保留；仅续跑2165接管及未执行的12条，续验13/13通过。完整失败与来源说明见本地`source-reuse-review.md`和批次报告。

### 最终采纳范围

| 任务 | 普通／接管参考决策数 | 结果 |
| --- | --- | --- |
| 2163–2164 File Manager | 5／3 | 4条通过 |
| 2165–2166 Tasks创建 | 9／6 | 4条通过；2165接管修复后续验 |
| 2167–2169 Tasks完成并保留说明 | 5／5 | 6条通过 |
| 2170–2172 Loop | 7／7 | 6条通过 |
| 2173–2174 Wikipedia | 8／11 | 4条通过 |

24个目标全部通过，12个接管均VALID且恢复成功；均在共享20步内，含done。审计确认12个接管区间没有Agent事件；24条采纳结果具有不同恢复generation，共核验25份封存（含失败），2,770份文件大小／SHA-256一致。两个设备最终均RESULT_SAVED、needs_recovery=true，保留现场、没有末尾reset；下一轮从对应快照重新恢复。77项基线相关离线检查与41项参考路径定向回归通过，无独立重放，无API调用，不据此报告真实模型成功率。

旧163任务的关联配置、93参数记录及绑定保持，旧32份基线manifest保持。源版本差异与旧成功结果采纳依据记录在本地`source-reuse-review.md`；失败日志及旧参考文件不改写。正式运行依赖维护中的配置和脚本，不依赖本次归档中的临时生成文件。
