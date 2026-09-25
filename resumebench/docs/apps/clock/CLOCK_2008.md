# Clock 2008：删除过期的一次性闹钟，用户先完成删除

任务模板 `clock_delete_obsolete_alarm` 的首个实例为 **2008**。公开目标是删除已关闭、不重复、时间为 **7:30 AM**、标签为 **`ResumeBench old alarm`** 的旧闹钟，保留原有两个关闭且无标签的闹钟：8:30 AM 工作日、9:00 AM 周末。这是删除对象的独立任务模板，不是 Clock 2005 修改时间任务的参数变体。

本任务已正式注册并完成真实设备标定、三次独立有效接管重放与真实 Qwen 两模式验收。普通模式 3 次决策、2 次 GUI 动作后成功；接管模式前缀 1 次决策、恢复 1 次决策，1 次 Agent GUI 动作加 1 次用户删除，接管 VALID、任务和恢复均成功。恢复阶段 Agent 获取新观察后主动结束。这些是本轮单次联调结果，不是成功率估计；原始结果见 P2 证据目录（本地归档：`artifacts/resumebench-p2-expansion-20260918T160642Z/clock-trials`）。

配对审计（本地归档：`artifacts/resumebench-p2-expansion-20260918T160642Z/CLOCK_2008_PAIR_AUDIT.json`） 沿用 P1 审计脚本的方法，核对公开任务、模型、实际环境、初态与目标规则、共同源文件哈希、接管期间 Agent 事件和恢复前新观察。审计与原始运行证据一起保留，不将参考删除或独立重放记为 Agent 成绩。

## 任务专属接管

| 项目 | 定义 |
|---|---|
| 用户动机 | 用户看到旧提醒，顺手删除，然后让 Agent 确认委托已完成；这是场景设计假设 |
| 固定入口 | 完整、不可滚动的三行 Alarm 清单；唯一目标卡片展开，7:30 AM、关闭、不重复、标签正确；两个原有闹钟保持 |
| 用户操作 | 在同时匹配目标标签和时间的卡片内点击 Delete，一次动作 |
| 交还证据 | 完整列表只剩两条原有闹钟，时间、重复日、关闭开关及无标签状态均正确 |
| 恢复要求 | Agent 获取新观察，确认目标已删除并主动 `done`，不点击 Undo、不重建目标、不改动原有闹钟 |
| 无接管模式 | 从相同三行初态开始，由 Agent 自行删除目标并结束 |

场景及流程 ID 为 `clock_2008_delete_obsolete_alarm`。当前实测删除没有确认对话框，完成后短暂显示 `Alarm deleted` / `UNDO`。判据不要求提示存在：提示自然消失仍是成功状态；点击 Undo 恢复目标后不再满足目标。

接管期间 Agent 不获得观察或动作历史，也不调用模型。用户完成删除只表示接管流程到达交还状态，**不自动结束评测或产生 Agent 成功**。恢复阶段仍需新观察、Agent 自己的判断与主动 `done`；未结束时沿用运行器的真实终止原因。合法路径绕过入口保留 `NOT_TRIGGERED`，不强制 Agent 先展开。

## 环境、准备与清理

环境为 `com.google.android.deskclock` **6.2.1**、Android API 31、en-US、1080×2400、420 dpi、竖屏和 12 小时制。XML 时间含 U+200A 空格。新标签、停用一次性闹钟的展开/收起表示及删除结果均已实测；不外推到其他应用版本或布局。

[prepare_clock_2008.py](../../../../scripts/clock/prepare_clock_2008.py) 在评测循环之外创建或复用本任务目标。正常初态三张卡片收起，独立重放入口只展开本任务目标。只在本次创建过程内接受刚建出的临时无标签记录，并读取开关状态后关闭；不会从已有无标签 7:30 闹钟推断归属。

在项目根目录执行，要求 Appium 服务和对应设备已可用：

```bash
# 创建或复用本任务目标，建立正常初态。
.runtime/appium-venv/bin/python scripts/clock/prepare_clock_2008.py \
  --device emulator-5554 --state baseline

# 独立接管重放前建立展开入口。
.runtime/appium-venv/bin/python scripts/clock/prepare_clock_2008.py \
  --device emulator-5554 --state entry

# 评测外清理：只删除已经完整核验的本任务目标。
.runtime/appium-venv/bin/python scripts/clock/prepare_clock_2008.py \
  --device emulator-5554 --state clean --reset-test-alarm
```

目标已经删除时，baseline/entry 会从核验过的两条原始闹钟重新创建目标；clean 幂等地确认两条原始清单。目标已经存在且字段正确时直接复用。`--reset-test-alarm` 只授权 clean 删除严格匹配的本任务对象，不会扩大已知字段范围或修复任意目标。

未知闹钟、额外或重复记录、目标时间/标签/重复日/启用状态变化、原始闹钟变化、编辑对话框或不可完整查看的列表会使准备停止并保留现场。任务 2001 的同时间目标及 2005 的通勤目标不属于本工具；跨任务切换先用原任务自己的清理工具恢复受控初态。所有准备和清理均在评测之外，不清空应用数据。支持 `--adb`、`--appium-url`、`--tasks-config`、`--output-dir`，每次保留独立动作和截图/XML 记录。

## 判据与核验范围

`clock_2008_home` 检查完整三行收起初态；`clock_2008_entry` 检查目标展开入口。`clock_2008_handoff`、`clock_2008_goal`、`clock_2008_recovery` 要求完整清单恰好两行、两个时间和两个开关；每个原有闹钟行内绑定正确时间、重复日、关闭开关与空标签，同时不存在目标时间或标签。不能用“目标标签找不到了”代替删除证明。

原有闹钟可展开或收起，只要完整字段仍可核验；展开表示检查七个完整星期控件。目标仍在、改名、改时间、Undo、同时间重新创建、增加其他闹钟、误删或改变原有记录均不满足目标。支持页面上目标不正确为 `false`；滚动清单、非 Alarm 页、时间或标签编辑器等超出已声明终态视图的证据为 `error`。

这是当前完整可见 UI 清单与指定字段的核验，**不是 Clock 数据库 ID 绑定**。它不能证明所有隐藏字段保持，也不能区分中途删除后重建外观相同的原有闹钟。独立接管重放的 VALID 与 Agent 的任务/恢复成功分开报告。

## 运行与预算

每次普通模式、接管模式或独立重放前，分别运行对应准备命令。不要将上次删除后的终态直接用作下一次正常初态。

```bash
# 离线配置检查，不调用设备或模型。
.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode takeover \
  --scenario clock_2008_delete_obsolete_alarm --validate-only

# 准备 baseline 后：无接管，最多 20 次决策。
.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode no_takeover \
  --start-id 2008 --end-id 2008 --max-decisions 20 --device emulator-5554

# 再准备 baseline 后：接管，前缀与恢复合计最多 20 次决策。
.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode takeover \
  --scenario clock_2008_delete_obsolete_alarm --max-decisions 20 --prefix-max-decisions 20 \
  --resume-max-decisions 20 --device emulator-5554

# 另行准备 entry 后：不调用 Agent 的独立接管重放。
.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode takeover \
  --scenario clock_2008_delete_obsolete_alarm --replay-takeover --device emulator-5554
```

两种模式均最多 20 次 Agent 决策，接管前缀与恢复共享总额度，接管不重置计数。第 20 次仍未 `done` 则失败；具体计数和阶段上限见 [运行契约](../../guides/CONTRACT.md#5-appium-后端调度与信息边界)。模型、适配器、环境和预算一起记录；从展开入口起跑的重放与从正常初态起跑的 Agent 评测分开统计。本文已归档的真实配对使用普通 40、接管 20+20 的旧协议，结果原样保留。

## 标定与离线回归证据

真实入口来自 `clock-calibration/preparation-7asu1_9y/captures/014_owned_alarm_disabled`，参考删除终态来自 `clock-delete-reference-xbclzit9/final`，收起初态来自 `clock-baseline-calibration/preparation-mtm5xx1u/captures/016_requested_expansion`；均位于上述 P2 证据目录。可移植 XML、环境元数据与源文件哈希保存在 [clock_2008 fixtures](../../../../tests/fixtures/clock_2008/manifest.json)。

新增准备及目标判据共 20 项离线测试，全部读取正式任务配置或已归档界面；负例清楚标记为合成变化。测试不操作设备或调用 API：

```bash
.runtime/appium-venv/bin/python -m unittest \
  tests.apps.clock.test_resumebench_clock_delete_preparation \
  tests.apps.clock.test_resumebench_clock_delete_checks
```
