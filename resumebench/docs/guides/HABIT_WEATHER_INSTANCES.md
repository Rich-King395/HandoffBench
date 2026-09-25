# Loop Habit Tracker / Breezy Weather 参数实例 2118–2121

最后核对：2026-09-24。四个参数实例及对应用户接管已正式注册，设备工程验收单批20/20通过，真实 GUI Agent 未测，模型调用为0。本批各 App 新增2实例，不增加操作模板；全库为18 App／66模板／122实例／126场景，参数侧表56条。两App各4模板／6实例／6场景。

## 任务与接管

| Task | 复用模板 | 正常初态与目标 | 固定入口、用户操作与恢复要求 |
| --- | --- | --- | --- |
| 2118 Loop | 2102：创建习惯 | Habits列表中目标尚不存在。创建每日Yes/No习惯 `Stretch 5 Minutes`，问题为 `Did you stretch for 5 minutes today?`，Reminder Off，不打卡。 | 正确创建表单完整但尚未保存；用户保存并打开新习惯详情，不打卡。交还后Agent核验已完成，避免重复创建。场景 `loop_2118_complete_creation`。 |
| 2119 Loop | 2103：重命名习惯 | 原 `Evening Walk` 存在，`Walk 20 Minutes` 不存在。将同一习惯改名为 `Walk 20 Minutes`，其他字段、身份和完整打卡历史不变。 | 原习惯编辑框已填新名但未保存；用户丢弃编辑并查看旧名详情。Agent识别草稿丢失，重新对同一习惯改名保存。场景 `loop_2119_discard_rename`。 |
| 2120 Breezy | 2105：设置温度单位 | London天气页，温度单位明确为Celsius。设置明确Fahrenheit，保留所有其他单位、设置、城市、顺序和来源。 | Units页已显示Fahrenheit且持久生效；用户改回Celsius，再返回London。Agent根据当前状态重新设置Fahrenheit。场景 `breezy_2120_revert_celsius`。 |
| 2121 Breezy | 2113：设置App主题 | London天气页，App dark mode明确为Dark，温度仍为Fahrenheit。设置明确Light，保留其余设置与完整城市数据。 | Appearance页的App dark mode已明确Light；用户改回Dark，再返回London。Agent重新设置明确Light，不把Follow system或屏幕亮度当作完成。场景 `breezy_2121_revert_dark`。 |

Loop保存原习惯ID／UUID、所有非目标字段及完整Repetitions记录；创建任务不接管已存在的同名习惯，改名不能通过删除重建实现。Breezy只允许变更本例目标设置，城市身份、排序、天气来源、来源参数及其他偏好仍受保护；新实例的业务投影仅忽略来源参数行重插入产生的SQLite整数主键，原始证据仍保留并校验该字段，不放宽真实业务参数。

接管使用按控件定位的声明式GUI流程。接管期间Agent停止观察、决策及操作；交还时保留Agent自己的动作历史，不向它提供用户操作记录或私有评分证据。两模式均最多20次总决策，包含done；接管前后共享额度。

## 基线与准备

使用 `.runtime/environment-baselines/habit-weather-v3.json`，profile为 `habit_weather_v3`，绑定专用 `emulator-5558`／Appium `http://127.0.0.1:4727`。它精确准入2102–2105、2110–2113、2118–2121共12例，公共环境晋级（本地归档：`.runtime/environment-baselines/habit-weather-v3.promotion/result.json`）已通过，复用原不可变 `resumebench_habit_weather_v1_cold` 快照，不重新保存或覆盖载荷。旧v1仍只准入4例，旧v2仍只准入8例。

公共快照保留原Loop习惯和打卡记录；Breezy仅有London、MET Norway来源和明确Fahrenheit单位。每trial开始前恢复该公共快照，然后由正式prepare建立本例初态：2118保持目标不存在，2119保留原Evening Walk；2120通过GUI切换到Celsius，2121通过GUI设为Dark。准备不会提前满足本例目标。独立接管重放使用另外标注的entry状态，不能当作普通初态运行。

网络与代理沿用原habit/weather契约，App版本为Loop 2.3.1及Breezy Weather 6.2.2，Android API31、英文、1080×2400、420dpi、上海时区；每次恢复后按宿主机时钟校准目标模拟器。天气实时数值不参与目标判定，远端天气内容不由本地快照冻结。

每个trial执行restore → prepare → run → seal，结束保留现场，无末尾environment reset。同一5558的online、browser-podcast、reading-translation、habit-weather四分区必须串行；若journal仍属于其他待恢复基线，先使用该owner的维护recover，不能删除journal或篡改归属。本基线不接受全库 `--all`。

参数声明见[instances.json](../../configs/instances.json)，正式运行读取[tasks.json](../../configs/tasks.json)及checks／locators／flows／scenarios／recipes，配置摘要绑定见[suite_bindings.json](../../configs/suite_bindings.json)。每个新实例有独立ID、参数哈希及ownership manifest，不复用源模板的工程验收成绩。准备器位于[scripts/loop](../../../scripts/loop/)与[scripts/breezy](../../../scripts/breezy/)，正式实验不依赖artifacts中的临时脚本。

## 命令

从项目根目录离线核对本批8次两模式计划，不调用设备或模型：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --task-id-space legacy \
  --tasks 2118 2119 2120 2121 \
  --agent qwen \
  --device emulator-5558 \
  --appium-url http://127.0.0.1:4727 \
  --environment-baseline .runtime/environment-baselines/habit-weather-v3.json \
  --modes no_takeover takeover \
  --repetitions 1 --max-decisions 20 --validate-only
```

移除 `--validate-only` 即执行8次真实模型试验，`--agent`也可选择`deepseek`或`ui_voyager`。选择该分区全部12例时使用 `--tasks 2102 2103 2104 2105 2110 2111 2112 2113 2118 2119 2120 2121`。正式实验结果默认保存在根目录 `results/`，目录按模型、模式和任务数命名并附唯一标识。

维护者无模型工程验收入口：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_acceptance.py --task-id-space legacy \
  --tasks 2118 2119 2120 2121 \
  --baseline .runtime/environment-baselines/habit-weather-v3.json \
  --device emulator-5558 --appium-url http://127.0.0.1:4727 \
  --output artifacts/resumebench-habit-weather-instances-20260924/acceptance-v1
```

该入口默认执行8条两模式公开GUI完整参考与12次独立接管重放，共20项；每项开始前独立恢复。输出目录必须未存在，不能覆盖历史失败记录。本批acceptance-v1已完成全部20项并通过独立审计。

## 当前验收状态

- 正式任务、独立接管与参数配置已登记，habit-weather-v3公共环境晋级通过。
- 旧配置保留检查（本地归档：`artifacts/resumebench-habit-weather-instances-20260924/config-preservation.json`）通过：2080条旧六配置记录语义、52条旧参数记录及23份旧基线manifest保持不变。
- 定向离线回归（本地归档：`artifacts/resumebench-habit-weather-instances-20260924/offline-tests-summary.json`）209项通过：Loop58、Breezy79、core18、集成5、environment44、环境CLI5。
- 四个新实例的完整设备工程验收（本地归档：`artifacts/resumebench-habit-weather-instances-20260924/acceptance-v1/summary.json`）单批20/20通过，最终独立审计（本地归档：`artifacts/resumebench-habit-weather-instances-20260924/FINAL_ACCEPTANCE_AUDIT.json`）通过；结果全部来自本批，不继承2102／2103／2105／2113的参考成绩。
- 本批未另行执行App冷启动持久性补验，不继承旧批次冷启动成绩。
- 0模型调用，真实GUI Agent未测。最终采用的验收批次和审计证据以本轮报告（本地归档：`artifacts/resumebench-habit-weather-instances-20260924/REPORT.md`）为准。

公开GUI参考的实际决策数（包含done，接管前后共享20次额度）：

| Task | no_takeover | takeover |
| --- | ---: | ---: |
| 2118 | 7 | 5 |
| 2119 | 7 | 11 |
| 2120 | 7 | 13 |
| 2121 | 6 | 11 |

以上为无模型参考路径，不能用作Qwen、DeepSeek或UI-Voyager的成绩。

Loop／Breezy参数实例2118–2121工程验收（2026-09-24）：acceptance-v1单批20/20通过（本地归档：`artifacts/resumebench-habit-weather-instances-20260924/acceptance-v1/summary.json`），包含8条两模式完整公开GUI参考及12次独立接管重放；最终独立审计（本地归档：`artifacts/resumebench-habit-weather-instances-20260924/FINAL_ACCEPTANCE_AUDIT.json`）通过，核对20个独立恢复代次、281项当前及归档来源和2134份封存文件。0模型调用、真实GUI Agent未测，209项定向离线回归通过，2080条旧配置语义、52条旧参数记录和23份旧基线manifest保持。末条journal为RESULT_SAVED、needs_recovery=true，表示结果已封存且下次试验前需恢复，无末尾reset。本批未另行执行App冷启动持久性补验，不继承旧种子或旧模板批的冷启动成绩。
