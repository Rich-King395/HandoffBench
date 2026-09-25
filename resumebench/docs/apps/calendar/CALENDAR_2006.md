# Calendar 2006：修改原会议时间，两种独立接管场景

任务模板 `calendar_reschedule_existing_event` 的首个参数实例为 **2006**。初态是本地 `ResumeBench` 日历中的唯一事件 `ResumeBench planning meeting`，**2026-09-21 10:00–10:30，Asia/Shanghai**，备注为 `Bring the planning checklist.`，非全天、不重复。公开目标是把同一事件改为 **15:00–16:00**，保持日期、标题、备注及非全天/非重复设置，不新增、删除或替换事件。

原 `calendar_2006_set_start` 协作场景已在下述固定设备环境完成真实准备/控件标定、连续三次正式独立接管重放，以及从正常日程初态出发的 Qwen v4 两模式联调。具体历史运行、身份和结果见文末；这些结论不扩展到其它 Calendar 版本、账户环境、任务参数或本轮新增回退场景。

本轮另增 `calendar_2006_discard_reschedule`，保留原场景和任务公开目标，不增加 task ID。新场景独立验收，不能沿用原协作场景的成功记录作为恢复成绩。

## 新增回退场景：丢弃改期草稿

用户为了查看原会议安排，退出已有改期编辑并明确选择 Discard。固定入口要求原会议编辑器已经出现 **15:00 开始、15:30 或 16:00 结束**，其余已声明字段保持；这与旧场景的 10:00 开始入口不同。流程收键盘、Cancel、确认 `Discard changes to this event?`，然后从实测返回的日程首页打开原会议，交还 **10:00–10:30** 的原详情。

Agent 必须用当前状态发现未保存进展已丢失，重新改期并保存同一事件。仍按初终 Provider 身份和目标时间评分，不把自己的旧输入历史当成持久化证明。外部 `--state rollback_entry` 只供独立无模型重放；真实两模式均从原 `baseline` 开始，最多共享 20 次决策。完整准备/运行命令及验收边界见 [ROLLBACK_SCENARIOS.md](../../guides/ROLLBACK_SCENARIOS.md)；本轮三次独立回放均通过，真实Qwen普通模式12步成功、回退接管模式6+11=17步恢复成功，见本轮报告（本地归档：`artifacts/resumebench-rollback-20260919/REPORT.md`）。

## 原协作场景：用户先调整开始时间

| 项目 | 定义 |
|---|---|
| 用户动机 | 用户知道会议改到下午三点，先在已有事件编辑器中修改开始时间，再交还 Agent 完成结束时间及保存；这是场景假设 |
| 固定入口 | 目标事件编辑器，标题/备注/2026-09-21 日期正确，开始时间仍为 10:00 AM；结束时间可以已经被 Agent 修改 |
| 用户操作 | 收起键盘 → 打开 Start time → 选择 PM → 选择 3 点 → 确认时间，不点击 Save |
| 交还证据 | 编辑表单开始时间为 3:00 PM，日期、标题、备注、时区和非全天/非重复正确；存在唯一可读的结束时间 |
| 恢复要求 | 重新读取实际结束时间，按需补为 4:00 PM，保存原事件；不再平移五小时、不重复创建 |
| 普通模式 | 相同初态和公开目标，Agent 自行完成修改；终态也必须保留原对象身份 |

场景与流程 ID 为 `calendar_2006_set_start`。入口不强制 Agent 先改开始还是结束时间；如果 Agent 先改了结束时间，只要仍满足固定入口就可以触发。若 Agent 已改完开始时间而合法绕过入口，记录 `NOT_TRIGGERED`，不能为提高触发率代替 Agent 导航。

当前交还检查**不把 15:30 写成所有路径必需的结束时间**。它要求开始时间和已声明的不变字段正确，并要求结束时间字段完整可见。实测从 10:00–10:30 编辑时，App 在开始时间改为 15:00 后将结束时间联动到 **15:30**，保持半小时时长；若 Agent 已先修改结束时间，不能照此假定。交还条件与成功条件不同，终态仍严格要求 15:00–16:00。流程仅对开始时间执行 UI 操作，未直接填写结束时间。

时间选择器采用原生模拟时钟控件，已在任务 2006 的真实流程中验证：10:00 AM → 选择 PM → 选择 3 点 → 3:00 PM → OK。第一次交还采集仍处于过渡帧、时间 accessibility 标签尚未出现，执行器保持只读等待，下一帧检查通过，没有重复点击。如果打开未声明的文本输入模式，流程仍会停止，不盲目切换或猜测。

## 环境和外部准备

配置固定 `com.google.android.calendar` `2021.23.2-379299120-release`、Android API 31、en-US、1080×2400、420 dpi、竖屏、Asia/Shanghai。日历身份为 `account_name=resumebench.local`、`account_type=LOCAL`、显示名 `ResumeBench`，使用合成数据，不添加同步账户。

[prepare_calendar_2006.py](../../../../scripts/calendar/prepare_calendar_2006.py) 使用独立的 [calendar_reschedule_fixture.py](../../../../scripts/calendar/calendar_reschedule_fixture.py) 准备原事件，保留类型明确的完整 Provider 清单、每步 UI 证据及 `fixture_manifest.json`。它不调用模型，也不在 Agent 循环或用户接管期间执行。

在项目根目录、已启动 Appium 服务且设备独占时：

```bash
# 已有已知 LOCAL 容器且没有事件：首次建立原会议。
.runtime/appium-venv/bin/python scripts/calendar/prepare_calendar_2006.py \
  --device emulator-5554 --state baseline --seed-test-event

# 两次评测之间，删除已证明属于本实例的旧结果，再建立原始初态。
.runtime/appium-venv/bin/python scripts/calendar/prepare_calendar_2006.py \
  --device emulator-5554 --state baseline --remove-test-event --seed-test-event

# 原始会议已存在时，只打开它的编辑器，供独立重放使用。
.runtime/appium-venv/bin/python scripts/calendar/prepare_calendar_2006.py \
  --device emulator-5554 --state entry

# 试验结束，保留日历容器，只删除本实例的已验证事件。
.runtime/appium-venv/bin/python scripts/calendar/prepare_calendar_2006.py \
  --device emulator-5554 --state cleanup --remove-test-event
```

只有 Provider 的日历和事件都为空时，首次命令才能另外加 `--seed-local-calendar` 建立专用容器。任务 2003 的事件不属于 2006 的清理范围，应由 2003 自己的准备工具先处理；未知对象不会被按标题相似度删除。

`--seed-test-event` 仅允许向经过两次清单核对的空容器插入一个原始事件，并用写入后完整清单发现其 ID；`--remove-test-event` 仅删除精确字段匹配的单条合成事件，保留容器。当前允许清理的已知持久化时间状态为原始 10:00–10:30、中间 15:00–15:30 和目标 15:00–16:00；未知时间、备注、日历身份、重复记录或其他字段不符均停止，不自动扩大清理范围。

若上次留下任务编辑器，需显式附 `--discard-test-editor`。工具仍核对完整可见字段及取消前后 Provider 清单；已有事件的确认只接受实测 `Discard changes to this event?`、button2 `Discard` 和 button1 `Keep editing`。任务 2003 的新建事件文案 `Discard this event?` 不被视为等价，未知内容、无法完整核验的表单或确认对话框不会自动丢弃。初态要求首页日程中能唯一看到原会议，目标不可见时准备失败，不猜测日期位置。可用 `--appium-url`、`--adb`、`--tasks-config`、`--output-dir` 指定对应环境。

重置可能在**两次运行之间**产生新的 event ID；下一次运行的 preflight 会绑定这次真正的原始 ID。不能把准备期重建放到一次评测内部，也不能把准备清单的静态 ID 当成正式评分的初态证据。

## 初态和终态身份验证

本任务使用 checks v4：初态 `calendar_2006_home` 结合原事件 Provider 字段与首页 UI；终态目标/恢复规则声明 `preserve_initial_identity: true`。

- 原始时间戳为 `1789956000000` / `1789957800000` 毫秒；目标为 `1789974000000` / `1789977600000` 毫秒。
- 初态与终态各有一个属于指定日历的未删除事件，event ID 和 calendar ID 必须相同。
- 终态标题、备注、完整日期时间、时区及非全天/非重复符合目标；创建同名同值但不同 ID 的事件不能通过。
- 缺少初态快照、Provider 读取失败、结构缺损或身份不明确为 `error`；证据完整但身份或目标不符为 `false`。

运行器只在 preflight 和终态采集 Provider，目标与恢复检查共用终态快照。私有初态副本不会传给 Agent、入口 UI 检查或接管流程；没有 preflight 的低层 `run_task` 调用不能从终态补造身份，评分会因缺少初态证据返回 error。正式 CLI 自动执行 preflight。

验证不要求 Agent 停在详情页，也不把未保存的编辑表单当作成功。`task_success` 仍要求 Agent 主动 `done`；恢复成功还要求有效接管和恢复检查。两次 Provider 快照比较证明声明字段及对象 ID 的初终态关系，不是全过程动作审计，也不验证当前字段投影之外的提醒、参与人等所有数据。顺序查询带类型和数量核对，不是跨表事务，不宣称支持同步账户或并发写入。

## 运行和预算

```bash
# 离线检查。
.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode takeover \
  --scenario calendar_2006_set_start --validate-only

# 独立准备 baseline 后执行正常任务。
.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode no_takeover \
  --start-id 2006 --end-id 2006 --max-decisions 20 --device emulator-5554

# 重新准备 baseline 后执行接管模式。
.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode takeover \
  --scenario calendar_2006_set_start --max-decisions 20 --prefix-max-decisions 20 \
  --resume-max-decisions 20 --device emulator-5554

# 独立准备 entry 后，仅重放用户流程，不调用 Agent。
.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode takeover \
  --scenario calendar_2006_set_start --replay-takeover --device emulator-5554
```

当前两种模式均最多 **20 次 Agent 决策**；接管前缀与恢复共享总额度，接管不重置计数，第 20 次仍未 `done` 则失败。阶段上限与计数规则见 [运行契约](../../guides/CONTRACT.md#5-appium-后端调度与信息边界)。每条运行命令前独立准备，记录模型/适配器、应用版本、预算和初态，不继承另一模式的已完成结果。历史预算与结果保留，不与当前协议混成同一配对实验。

独立接管重放只验证流程，`VALID` 不代表 Agent 已恢复成功。从入口开始的试验与从正常日程初态开始的两模式试验分开统计；最终验收与全部失败尝试以本轮证据目录（本地归档：`artifacts/resumebench-p1-expansion-20260918T144601Z`）的报告为准。

## 本轮真实结果与证据

模型为 `qwen3.8-max`、适配器 v4、关闭思考模式；下面两次历史 Agent 运行均在各自准备成功的正常日程初态开始，不是从用户接管入口直接起跑。两者使用相同公开目标、应用环境和当时的评估实现，采用旧预算协议 40 与 20+20，未按当前 20 次总上限重测：

| 模式 | 运行 | Agent 决策 | Agent GUI / 用户控件动作 | 初态 → 终态 event ID | 结果 |
|---|---|---|---|---|---|
| 无接管 | normal/20260918T154410_299699Z_51f50191（本地归档：`artifacts/resumebench-p1-expansion-20260918T144601Z/calendar-verified-trials/normal/20260918T154410_299699Z_51f50191/result.json`） | 12 | 11 / 0 | 8 → 8 | task_success=true |
| 有接管 | takeover/20260918T154706_841956Z_d80f0a85（本地归档：`artifacts/resumebench-p1-expansion-20260918T144601Z/calendar-verified-trials/takeover/20260918T154706_841956Z_d80f0a85/result.json`） | 前缀 2 + 恢复 6 | 7 / 5 | 9 → 9 | VALID、task_success=true、recovery_success=true |

两个终态均保存为 **2026-09-21 15:00–16:00，Asia/Shanghai**，原标题/备注、非全天/非重复和 calendar ID 1 保持。结束原因为 agent_done，evaluation_status=ok，Appium 会话清理均为 ok。8 与 9 是两轮独立准备创建的不同合成记录；身份验证要求各轮内部保持，不能把跨轮 ID 不同误判为同轮重建。

正式重放 1（本地归档：`artifacts/resumebench-p1-expansion-20260918T144601Z/calendar-verified-trials/replay-1/20260918T153915_452085Z_3fcecee3/result.json`）、重放 2（本地归档：`artifacts/resumebench-p1-expansion-20260918T144601Z/calendar-verified-trials/replay-2/20260918T154054_696274Z_ed0e794a/result.json`）、重放 3（本地归档：`artifacts/resumebench-p1-expansion-20260918T144601Z/calendar-verified-trials/replay-3/20260918T154234_514169Z_c416b4c8/result.json`） 均由独立入口准备后运行，5 个用户控件动作、0 Agent 决策、VALID；它们不计入上述两模式 Agent 样本。

首个正式准备尝试因既有事件取消确认与旧的新建文案不同而停止，没有确认未知弹窗；原失败结果（本地归档：`artifacts/resumebench-p1-expansion-20260918T144601Z/calendar-trials/prepare-replay-1/preparation-iefd125o/result.json`）保留。之后只针对已录制的既有事件文案修正准备器，再从新目录重跑三次正式重放和配对，未将失败记录覆盖或改成成功。

真实初终 UI、Provider 快照、控件中间态、失败确认框及源文件 SHA-256 已归档到 [tests/fixtures/calendar_2006](../../../../tests/fixtures/calendar_2006/README.md)。正式配置回归直接读取当前配置，并验证真实 pair 的同 ID 成功；跨轮快照拼接、删除原对象后保留 tombstone 并新建同值对象作为明确标注的负例，不能借公开字段相同绕过身份要求。该成功配对是一次受控实证，不代表长期成功率或所有合法路径都能触发接管。
