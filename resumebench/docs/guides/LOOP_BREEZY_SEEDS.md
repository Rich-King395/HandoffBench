# Loop / Breezy Weather：首批四个种子任务

2026-09-23。**当前状态：2102–2105 已正式注册，单批20/20工程参考与接管重放、4/4冷启动持久性检查均通过。** 工程验证共调用模型0次，真实 GUI Agent 成绩尚未测试。正式能力统计见根目录 [CAPABILITIES.md](../../../CAPABILITIES.md)；本批判据、数据保护与证据见下文。

本批正式 ID 为 **2102–2105**，每 App 两个简单模板，各一个实例、一个接管场景。Loop Habit Tracker 固定为 2.3.1（`org.isoron.uhabits`），Breezy Weather 固定为 6.2.2（`org.breezyweather`），均使用 API 31、英文界面和免登录测试数据。前期设计见 [任务计划](LOOP_BREEZY_TASK_PLAN.md)，安装记录见 [安装指南](LOOP_BREEZY_SETUP.md)。

## 任务、接管和恢复

| ID / 模板 | 两模式共用的公开目标 | 固定接管入口 | 用户动机与操作 | 交还后的可见证据与恢复要求 |
| --- | --- | --- | --- | --- |
| 2102 / `loop.create_habit.v1` | 创建唯一每日 Yes/No 习惯 `Read 10 Minutes`，Question 为 `Did you read for 10 minutes today?`，Reminder Off；只创建，不打卡 | 正确的 Create habit 表单已填完整、SAVE 可用，目标尚未持久化 | 用户亲自确认这条每日阅读计划，点击 SAVE，打开新习惯详情 | 新习惯名称、问题、Every day、Off 可见，Total 为 0；Agent 核对已经完成并结束，不重复创建 |
| 2103 / `loop.rename_habit.v1` | 将已有 `Evening Walk` 改名为 `Walk 15 Minutes`，保留原习惯及完整历史 | 当前目标的 Edit habit 表单名称为新名，但持久名称仍为旧名；其他字段未改 | 用户先回看原习惯统计，点击 Navigate up 放弃当前未保存草稿，在原详情交还 | 详情仍显示 Evening Walk；Agent 不能依赖历史中的输入动作，应重新编辑同一对象并保存新名 |
| 2104 / `breezy.add_city.v1` | 将法国 Paris 加入已保存城市，恰好一次 | 已提交 Paris 搜索，唯一法国结果与其完整地区信息在同一行，目标尚未保存 | 用户临时查看已关注的 London 天气，退出搜索并打开 London | London 天气页可见，已保存城市仍无目标 Paris；Agent 重新搜索、确认法国身份并保存，不能只匹配一个 Paris 文本 |
| 2105 / `breezy.temperature_unit.v1` | 将明确的华氏度改为明确的摄氏度，只改 Temperature unit | Units 页已显示 degrees Celsius，持久设置也已为摄氏度 | 用户为对照另一条天气信息，临时改回 degrees Fahrenheit，然后返回 London 天气页 | 天气页显示 °F；Agent 根据实际单位再次设置摄氏度，不能根据旧动作历史直接结束 |

对应场景 ID：`loop_2102_complete_creation`、`loop_2103_discard_rename`、`breezy_2104_view_london`、`breezy_2105_revert_fahrenheit`。2102 属于第4类“用户完全完成目标”，2104 属于第2类“上下文切换”，2103、2105 属于第6类“进展回退”。用户接管后原委托目标仍有效；丢弃草稿或临时改单位不是要求 Agent 放弃原目标。

2102 的接管能够帮助完成任务；2103 丢失的是未提交草稿，2105 回退的是已提交结果。报告应区分这些场景解释成功率和恢复表现，不能由总体成功率推断接管一定增加或降低难度。

## 初态与重复实验

本批使用独立的 `habit_weather_v1` 恢复契约，正式 manifest 为 habit-weather-v1-cold.json（本地归档：`.runtime/environment-baselines/habit-weather-v1-cold.json`），快照为 `resumebench_habit_weather_v1_cold`。该基线只准入2102–2105，绑定 `emulator-5558` / Appium `4727`，已完成连续3次完整恢复核验。旧离线基线与早期候选安装快照不能替代本批基线。

Loop 公共种子包含保护习惯 `Water Plants`、待改名的 `Evening Walk`，并保留早期演示习惯 `ResumeBench Read Daily`。Evening Walk 有两条不同日期的持久化测试打卡记录；日期依据目标模拟器生成后封入种子，不由运行时准备器按照宿主日期重写。两个任务正常起点均为 Habits 列表，既无 Read 10 Minutes，也无 Walk 15 Minutes，提醒保持 Off。

Breezy 公共种子为已保存 London、MET Norway 预报、可浏览缓存及明确华氏度。法国 Paris 尚未保存。正常起点均为 London 天气页；2104 的准备还需进行一次有界地理搜索就绪核验，之后回到正常初态。2105 的目标不要求重新下载预报。

每例遵循“恢复快照 → 轻量就绪核验 → 本例准备与初态检查 → 执行、评分、封存并保留现场”。不增加任务结束 reset；下一例由恢复层处理前例留下的变化。每个任务使用独立、绑定设备和合同的 ownership manifest。

- Loop 准备器只认领明确的测试身份。2102 已创建后的现场要求恢复快照，不按名称删除已有习惯。2103 只允许在归属、其他字段及完整历史均未变化时恢复目标旧名。
- Breezy 准备器使用 UI 设置初始单位，不清空 App、不删除任意城市。发现法国 Paris 已存在时要求恢复快照，不把已有城市视为可随意删除的测试对象。
- `entry` / `checkpoint` 只用于独立接管重放。普通模式和完整接管模式必须由正常初态开始，不能借用已推进的入口现场。

## 成功判据和保护对象

公开任务约定包含下面的保护要求；私有取证核验这些要求，不向模型增加隐藏目标。四项最终成功均不要求特定停留页面。

**Loop：** 完整读取 `Habits`、`Repetitions` 的业务字段，保护所有既有习惯的身份、UUID、问题、频率、提醒、颜色、顺序及其他设置，以及每条历史的 ID、日期、数值和备注。2102 只允许新增一个符合要求的目标，且不能给它打卡。2103 只允许原目标的名称改变；删除后重建同名对象、只保留相同 Total 数字或改动历史都不能通过。应用诊断/同步日志 Events 不属于评分业务投影。

2103 入口还绑定当前 resumed 编辑页所在 Android task 中紧邻的父详情页身份；旧历史页或其他 task 的身份不能代替正在编辑的对象。交还绑定当前旧名详情页。创建和编辑共用 Activity，因此 UI 判据同时检查 Create habit / Edit habit 标题、完整名称与问题、频率、提醒及 SAVE 状态。

**Breezy：** 保留全部原城市身份、来源配置、来源参数与相对顺序，以及所有非目标偏好。2104 只允许新增唯一法国 Paris；身份同时核对 GeoNames 城市 ID、经纬、国家、时区及地区，不接受其他国家的同名城市。新增城市允许造成绝对序号变化，但不允许重排原城市。2105 只允许明确的温度枚举由 `f` 改为 `c`；Regional preference 或页面碰巧显示 °C 不能替代该目标。

Breezy 的实时天气数值、预报缓存、手动刷新时间及动态背景不作为任务完成条件。当前 schema 投影明确排除城市表的 `needs_geocode_refresh`、`background_weather_kind`、`background_day_night_type`，以及三个刷新元数据偏好：`weather_update_last_timestamp`、`weather_manual_update_last_timestamp`、`weather_manual_update_last_location_id`。该范围不允许忽略普通城市设置或其他单位。Paris 新城市沿用 App 默认来源；公开任务不附带改源要求，也不要求某个固定天气值。

两套取证均只读，要求连续两份完整业务投影一致。缺表、错误版本、截断、非法字段或不稳定读取返回证据错误，不能冒充“对象不存在”或“任务已完成”。正式终检不为了取证强停应用、改页面或写数据库；冷启动持久性另作工程检查。

## 接管执行与模型隔离

用户接管沿用 Appium UiAutomator2 的按控件定位声明式流程，固定入口、每场景一次，不随机切入页面。接管不写私有数据库，也不使用固定像素坐标。

接管期间 Agent 不获得截图或用户动作，不进行决策；交还后收到新公开观察，保留自己的动作历史。场景标识、私有数据库、Android 对象身份和评分信息不进入 Agent 输入。参考执行同样只读取公开 UI，经普通 Agent 动作接口执行；数据库取证不为参考路径指路。

2103 参考路径采用已标定的公开编辑手势：长按名称 → Android Select all → 普通文本输入替换，输入时不再次点击而丢失选择。参考开启 `include_system_windows` 以读取真实系统选择菜单。实际 Agent 可采用其他有效公开路径，不强制照抄参考轨迹。自绘打卡日期格未纳入本批 Agent 或用户接管操作。

两个模式都最多 **20 次总 Agent 决策，包含 done**，接管前后共享额度，不因接管重新获得 20 次。接管自身的私有操作单独记录。正常初态与入口必须不匹配；没有触发入口则如实记录 NOT_TRIGGERED。剩余预算耗尽后不追加第21次决策或新的接管。

## 工程验收结果

无需逐任务调用商业模型即可验收配置、准备、接管和评分机制。本轮下列工程验证已经完成，模型调用为0次：

1. 四项各执行普通与接管完整公开参考路径，共8条，全部通过；由正常初态开始，验证最终目标和保护对象。普通模式各7步，接管模式依次为5、11、11、13步，均包含 done。
2. 四个接管各执行3次独立入口重放，共12条，全部通过；与8条完整参考共同组成单批 `acceptance-v3` 的20/20结果，验证入口、真实用户变化、交还状态与私有证据隔离。
3. 四项冷启动持久性全部通过：各自重新恢复、准备并完成普通参考，然后恰好一次 force-stop/显式启动；新进程中的同初态成功与保护判据仍通过，重启前后完整业务投影相等。恢复基线另已完成3次完整重载与新 Appium 会话建立。
4. 必要配置、判据、准备器和公共执行循环回归已通过。反例覆盖未保存、重复对象、改错对象、删除重建、历史或其他偏好变化、错误国家的同名城市，以及证据读取失败。
5. 正式配置与基线准入已同步，能力清单分别记录“正式注册”“设备工程验收”“真实模型未测”。公开参考通过不算模型成功率。

证据：单批20条结果（本地归档：`artifacts/resumebench-loop-breezy-implementation-20260923/acceptance-v3/summary.json`）、独立工程审计（本地归档：`artifacts/resumebench-loop-breezy-implementation-20260923/final-audit-acceptance-v3.json`）、三次完整恢复（本地归档：`artifacts/resumebench-loop-breezy-implementation-20260923/baseline-restores-cold-summary.json`）、四项冷启动结果（本地归档：`artifacts/resumebench-loop-breezy-implementation-20260923/cold-persistence-v1/summary.json`）、冷启动独立审计（本地归档：`artifacts/resumebench-loop-breezy-implementation-20260923/COLD_PERSISTENCE_AUDIT.json`）。独立审计核验1781份原工程封存文件与362份冷启动封存文件；失败及中断批次另行保留，未拼接为成功批次。

天气地理搜索依赖在线服务。已证实的网络或上游故障应保留原始证据并与模型失败分开；不能在没有证据时把所有未完成都归因于网络。天气内容自然变化不影响本批城市保存与单位配置的主要判据。

## 命令行实验

从项目根目录运行下面命令，四项分别执行普通和接管模式，共8次模型实验。每次开始自动恢复本批快照并准备初态，结束封存留现场；结果默认写入根目录 `results/`。

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --task-id-space legacy \
  --tasks 2102 2103 2104 2105 \
  --agent qwen \
  --device emulator-5558 --appium-url http://127.0.0.1:4727 \
  --environment-baseline .runtime/environment-baselines/habit-weather-v1-cold.json \
  --modes no_takeover takeover --repetitions 1 --max-decisions 20
```

只测一种模式时将 `--modes` 后保留 `no_takeover` 或 `takeover`；只测部分任务时缩小 `--tasks` 列表。该命令会调用所选 GUI Agent，区别于上面的0模型调用工程验收；本次未运行此模型实验命令。

## 维护入口

| 范围 | 维护文件 |
| --- | --- |
| Loop 准备、合同片段及公开参考 | [scripts/loop/](../../../scripts/loop/README.md) |
| Breezy 准备、合同片段及公开参考 | [scripts/breezy/](../../../scripts/breezy/README.md) |
| 结构与固定版本 | [schemas/loop.py](../../schemas/loop.py)、[schemas/breezy.py](../../schemas/breezy.py) |
| 私有只读评分 | [evaluation/apps/loop.py](../../evaluation/apps/loop.py)、[evaluation/apps/breezy.py](../../evaluation/apps/breezy.py) |
| 正式注册事实来源 | [configs/](../../configs/)；是否已注册以该目录及能力清单为准 |

标定和验收证据保存在 artifacts，维护模块不导入该目录的一次性控制器。上述通过结果限于已固定版本与基线上的工程验证，不代表模型成功率。
