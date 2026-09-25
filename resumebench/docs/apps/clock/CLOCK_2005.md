# Clock 2005：修改已有通勤闹钟，用户先取消周末重复

任务模板 `clock_edit_schedule` 的首个参数实例为 **2005**。公开目标是将已启用、标签为 `ResumeBench commute` 的闹钟从 **6:45 AM、每天重复**改为 **7:00 AM、仅周一至周五重复**，保持标签和启用状态，并保留两个关闭且无标签的原有闹钟：8:30 AM 工作日、9:00 AM 周末。

本任务已完成设备标定、三次正式独立重放与真实 Qwen 两模式验收：普通模式7次决策成功，接管模式前缀4/恢复1次决策成功。详见本轮报告（本地归档：`artifacts/resumebench-p1-expansion-20260918T144601Z/REPORT.md`）。这些是单次联调结果，不是成功率估计。

## 任务专属用户接管

| 项目 | 定义 |
|---|---|
| 用户动机 | 用户希望周末不用通勤，先取消这两天的重复提醒，再交还 Agent 完成时间调整；这是场景设计假设 |
| 固定入口 | 唯一的 `ResumeBench commute` 闹钟卡片已展开、已启用，七天均选中；时间可以是原来的 6:45 AM，也可以是 Agent 已改好的 7:00 AM |
| 用户操作 | 按目标卡片内的 Saturday 控件取消周六，再按 Sunday 控件取消周日 |
| 交还证据 | 目标卡片保持展开，只有五个工作日选中，标签、开关、当前时间及两个原有闹钟保持 |
| 恢复要求 | 读取当前时间和重复日；必要时改为 7:00 AM，已经完成时主动结束，不重新勾回周末或重复创建闹钟 |
| 普通模式 | 相同初态、公开目标和终态判据，由 Agent 自行完成两项修改 |

场景与流程 ID 都是 `clock_2005_set_weekdays`。入口允许两种时间，因而不要求 Agent 按“先重复日、后时间”的顺序操作。私有 `preserve_fields` 比较 `daily_alarm` 与 `handoff` 中唯一目标时间控件的原始文本，要求接管前后精确相同；不能仅因两个端点分别满足 6:45/7:00 的允许范围，就认为时间未变。

流程只有两次控件点击，每次都有前置状态、后置状态和截止时间。时间字段变化或无法唯一读取时，流程无效；不会继续交还并宣称有效接管。Agent 在这段时间不会获得截图或用户动作历史，交还后重新采集公开观察。

## 环境与准备

配置环境为 `com.google.android.deskclock` 6.2.1、Android API 31、en-US、1080×2400、420 dpi、竖屏和 12 小时制。旧任务 2001 提供了初始控件结构依据；任务 2005 的新标签、6:45/7:00 时间、每天重复的收起表示及完整接管链已完成本轮设备标定和正式重放。结论仅覆盖这些已记录的环境与参数。

正常初态为完整、不可滚动的 Alarm 列表，三个闹钟均收起。准备工具 [prepare_clock_2005.py](../../../../scripts/clock/prepare_clock_2005.py) 在评测循环之外运行，记录每次操作和 UI 清单，不调用模型，不清空应用数据。以下命令在项目根目录执行，需要已有 Appium 服务和对应模拟器：

```bash
# 首次准备：只有两个已核验原有闹钟时，创建本实例的合成目标。
.runtime/appium-venv/bin/python scripts/clock/prepare_clock_2005.py \
  --device emulator-5554 --state baseline

# 新一轮前恢复原时间和每天重复；仅允许处理已确认的测试目标。
.runtime/appium-venv/bin/python scripts/clock/prepare_clock_2005.py \
  --device emulator-5554 --state baseline --reset-test-alarm

# 独立接管重放的入口：原时间、每天重复，展开目标卡片。
.runtime/appium-venv/bin/python scripts/clock/prepare_clock_2005.py \
  --device emulator-5554 --state entry --reset-test-alarm

# 试验结束，只删除本实例目标，保留两个原有闹钟。
.runtime/appium-venv/bin/python scripts/clock/prepare_clock_2005.py \
  --device emulator-5554 --state clean --reset-test-alarm
```

原始目标已存在时，正常准备复用它；目标时间或重复日已经改变时，`--reset-test-alarm` 授权在两次运行之间删除经过核验的合成目标并重新建立初态。这个重建过程不是 Agent 行为，不能在一次评测中调用。准备工具发现未知闹钟、目标被关闭、原有闹钟变化、缺失/重复对象、打开的编辑对话框或不完整列表会停止，保留现场。任务 2001 留下的 7:30 AM 目标不属于本工具的删除范围。

可选 `--appium-url`、`--adb`、`--tasks-config` 和 `--output-dir` 用于显式选择服务、设备工具、任务库和证据目录。不要同时运行多个设备操作者。

## 核验范围

目标与恢复检查核对同一闹钟行内的标签、7:00 AM 时间、启用状态和五个工作日，完整列表恰有三个闹钟；另外两行保留原有时间、关闭、重复日和无标签状态。展开/收起两种已声明表示可以成为终态，未完成的时间选择器或标签对话框不算成功。

**这是 UI 对象关联，不是数据库 ID 绑定。** 检查只覆盖完整不可滚动列表中可见且已声明的字段，不能证明隐藏数据库记录不存在、铃声/振动等所有字段保持，也不能区分“编辑原闹钟”和“删除后重建外观完全相同的闹钟”。`preserve_fields` 同样只证明两个私有 UI 端点的时间文本相等。

可核验但目标错误为 `false`；页面超出声明的终态范围或证据不足为 `error`。任务成功仍要求 Agent 主动 `done`；接管恢复成功还要求有效接管与恢复判据。独立重放的 VALID 不产生 Agent 任务或恢复成绩。

## 运行与配对预算

```bash
# 离线检查，无设备或模型调用。
.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode takeover \
  --scenario clock_2005_set_weekdays --validate-only

# 先独立准备 baseline，再运行无接管任务。
.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode no_takeover \
  --start-id 2005 --end-id 2005 --max-decisions 20 --device emulator-5554

# 再独立准备 baseline，运行带接管任务。
.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode takeover \
  --scenario clock_2005_set_weekdays --max-decisions 20 --prefix-max-decisions 20 \
  --resume-max-decisions 20 --device emulator-5554

# 另行准备 entry 后，才可做无 Agent 的独立用户流程重放。
.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode takeover \
  --scenario clock_2005_set_weekdays --replay-takeover --device emulator-5554
```

两种模式均最多 **20 次 Agent 决策**；接管前缀与恢复共享总额度，接管不重置计数。第 20 次仍未 `done` 则失败，阶段上限和计数规则见 [运行契约](../../guides/CONTRACT.md#5-appium-后端调度与信息边界)。每次运行都先恢复初态，不能将上次已改好的闹钟直接作为下一模式起点。模型、适配器、应用版本和预算必须一起记录；合法路径绕过入口应报告 `NOT_TRIGGERED`，不强迫 Agent 调整操作顺序。已归档配对采用普通 40、接管 20+20 的旧协议，历史结果保留。

设备标定、保留的失败尝试、重放次数及真实 Agent 结果以本轮证据目录（本地归档：`artifacts/resumebench-p1-expansion-20260918T144601Z`）的最终报告为准；从入口起跑与从正常列表初态起跑的结果分别统计。
