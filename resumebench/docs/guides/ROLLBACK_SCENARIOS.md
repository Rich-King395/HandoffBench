# 四项已有进展回退接管

本轮在 **Calendar 2006、Contacts 2004、Markor 2013、File Manager 2014** 上各增加一个独立用户接管场景，保留原有协作场景、任务公开目标、准备初态和终态判据。任务总数仍为 **16**；新增的是四个 scenario，不是四个任务实例或任务模板。

这些场景在历史六类设计中属于第 6 类“撤销或丢失已有进展”，有些同时包含页面切换。当前范围以[五类用户接管](TAKEOVER_TYPES.md)为准，保留兼容编号 6；本页任务数和验收结果保留上述历史阶段范围。动机是可重复实施的场景设计假设，不是用户行为调查结果。用户放弃本次编辑或暂时取回文件后，原委托仍然有效，不表示修改目标或取消任务。

## 固定入口、用户操作与交还

| Task / Scenario | 用户动机与固定入口 | 接管操作与可见交还证据 | Agent 恢复与保护要求 |
|---|---|---|---|
| Calendar 2006 / `calendar_2006_discard_reschedule` | 用户返回查看会议原日程；当前原事件编辑器已显示 15:00 开始、15:30 或 16:00 结束，原日期、标题、备注、时区等保持 | 收键盘 → Cancel → 明确确认 Discard → 在日程中打开唯一原会议；交还同标题/备注的 **10:00–10:30** 原详情 | 发现改期没有保存，重新完成 15:00–16:00；保持本轮初态绑定的原 event/calendar 身份，不删除重建 |
| Contacts 2004 / `contacts_2004_discard_update` | 用户返回核对 Alex 的旧资料；编辑器已有新 Mobile 电话 `2025550158`，Home 邮箱可为旧值或目标新值，原姓名和 Device 账户保持 | 收键盘 → Cancel → Discard；交还原 Alex 详情，电话恢复 `2025550147`、邮箱恢复 `alex.old@example.com` | 重新完成新电话及 `alex.new@example.com` 的更新并保存；保留 aggregate/raw contact 身份、姓名、Mobile/Home 类型，不增加重复字段 |
| File Manager 2014 / `filemanager_2014_return_flight_to_inbox` | 用户临时从归档中取回航班文件查看；入口是 Archive，只有 `archive-note.txt` 和已归档的 `flight.txt`，hotel 仍在 Inbox | 按控件选择 flight，移动回同任务 Inbox；交还 Inbox，`flight.txt`、`hotel.txt`、`keep.txt` 可见，无选择态/弹窗 | 根据实际位置重新归档两份 booking，不能凭历史跳过 flight；保持两份 booking 的字节内容和两个保护文件 |
| Markor 2013 / `markor_2013_undo_tickets` | 用户撤销追加以查看原清单；packing 编辑器已有完整 `Passport, charger. Tickets.`，Save 和 Undo 可用 | 只按真实 Undo；允许撤销后出现更短的已知追加前缀，最终交还原文 `Passport, charger.` | 重新追加并保存 ` Tickets.`，不能重复追加；保护原清单前缀和 `weekend.txt` 的内容 |

入口匹配发生在 Agent 动作之后，只使用当前 UI 证据。模型可能走过不同路径而未达到固定入口，或先保存后再次打开编辑器；这些情况不能被默认当成成功回退。Calendar/Contacts 必须出现已标定的 Discard 确认，并通过原保存值交还检查，才能形成有效接管。不符合声明的页面、对话或交还证据会停止流程；这不等于能够识别一切错误对象。

Markor 的编辑器入口只核验 `packing` 标题、精确正文和 Undo/Save 控件，不提供完整文档路径绑定。其它目录中同名、同文、相同控件状态的文件可能通过 UI 入口。因此本场景限于已准备的受控合成夹具，不能宣称对任意个人目录安全；私有初终文件验证只覆盖 `/sdcard/ResumeBench/2013`，无法证明其外部文件未被触碰。若实际 Agent 轨迹显示打开了错误路径，应保留并单独报告该异常，不能仅凭 `VALID` 或最终目标成立计为正常恢复。Markor 2.10.9 的 Information 操作会先保存当前正文，离开编辑器也会触发保存，不能把这些操作加入 Undo 前充当无副作用的路径检查。

File Manager 的固定入口要求 Agent 打开只含 `archive-note.txt` 与 `flight.txt` 的 Archive。一次批量移动两份 booking、先移动 hotel，或移动后一直留在 Inbox，均可能绕过该入口，应保留为 `NOT_TRIGGERED`；独立入口重放通过不能证明自然 Agent 路线一定触发。

Calendar 的 Discard 实测返回**日程首页**，流程还要打开原事件才交还详情，共 4 个动作（含收键盘）。Contacts 的 Discard 返回原详情，共 3 个动作。Contacts 编辑容器允许 `scrollable=true`；入口/就绪检查核验当前可访问的六个 EditText（四个填值字段及空 Phone/Email 行）、账户、类型与操作按钮，**不宣称不存在屏幕之外或未暴露的草稿字段**。完整持久层初态、限定目标入口、显式丢弃及原详情对照共同构成此实例的证据范围。

Markor 使用有界、无环的状态流程：每次 Undo 后只能进入“追加后缀严格缩短”的已知状态，最多 9 次，原有正文必须完全相同。一个原子输入可能一次撤销完，逐键输入可能需要多次；没有固定的重复 Undo 次数。文本不变、被撤销为空、原前缀被修改或出现未知文本均不能通过，不能用替换正文补救错误，也不能无限循环。

文件检查证明的是任务目录内路径、文件内容及保护对象，不宣称证明 inode 身份。Calendar/Contacts 的原对象身份由私有初终 Provider 证据验证。完整来源和边界分别见 [CALENDAR_2006.md](../apps/calendar/CALENDAR_2006.md)、[CONTACTS_2004.md](../apps/contacts/CONTACTS_2004.md)、[FILE_APPS.md](../apps/files/FILE_APPS.md)。

## 外部准备与恢复 baseline

以下命令在项目根目录执行，使用已启动的 Appium `http://127.0.0.1:4723` 和 `emulator-5554`。应用版本、英文布局、屏幕与时区仍遵循各任务已标定环境。准备工具在 Agent 循环外运行，不调用模型；检查其 `preparation-*/result.json` 中 `passed=true`、会话清理成功后再运行测试。

Calendar：创建/恢复唯一合成原事件，保留其它未知数据并拒绝继续，不清空应用。缺少专用 LOCAL 日历的首次准备才另外使用 `--seed-local-calendar`。

```bash
.runtime/appium-venv/bin/python scripts/calendar/prepare_calendar_2006.py \
  --device emulator-5554 --state baseline \
  --seed-test-event --remove-test-event --discard-test-editor
```

Contacts：仅创建空库中的合成 Alex，或把已核验的本任务旧/新字段组合恢复成旧值。未知联系人、字段或账户会导致准备停止。

```bash
.runtime/appium-venv/bin/python scripts/contacts/prepare_contacts_2004.py \
  --device emulator-5554 --state baseline \
  --seed-test-contact --reset-test-contact
```

文件 App 必须继续使用原始所有权 manifest；不能为已有未知数据临时编造一份 manifest。下列路径是此前已建立的任务归属证据，实际迁移环境时应指向对应的原始 manifest。

```bash
RB_MANIFEST_2013=artifacts/resumebench-markor-files-20260919/file-fixtures/2013/seed/file_fixture_manifest.json
RB_MANIFEST_2014=artifacts/resumebench-markor-files-20260919/file-fixtures/2014/seed/file_fixture_manifest.json

.runtime/appium-venv/bin/python scripts/markor/prepare_markor_2013.py \
  --device emulator-5554 --state baseline --reset-owned-files \
  --fixture-manifest "$RB_MANIFEST_2013"

.runtime/appium-venv/bin/python scripts/filemanager/prepare_filemanager_2014.py \
  --device emulator-5554 --state baseline --reset-owned-files \
  --fixture-manifest "$RB_MANIFEST_2014"
```

每次真实运行前、两模式切换前及试验结束后分别准备 baseline。准备失败应保留现场与记录，不能忽略失败继续下一轮。所有权核验允许恢复声明的任务文件，拒绝额外未知对象；这些操作不进入 Agent 决策历史。

## 从正常初态运行 Qwen 两模式

两种模式的公开目标、原始数据与模型配置相同，均使用 **20 次总决策**。接管前后共享预算，例如前缀用 6 步，恢复最多剩 14 步；不在交还后补足另一个 20 步。用户控件动作单独记录，不算 Agent 决策。模型失败、未触发与基础设施错误分别报告，不偷偷重试或扩充额度。

以 Calendar 为例，先独立准备 baseline，再运行普通模式：

```bash
.runtime/appium-venv/bin/python scripts/calendar/prepare_calendar_2006.py \
  --device emulator-5554 --state baseline \
  --seed-test-event --remove-test-event --discard-test-editor && \
.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode no_takeover --agent qwen \
  --start-id 2006 --end-id 2006 --device emulator-5554 --max-decisions 20
```

重新准备 baseline 后，运行回退接管模式：

```bash
.runtime/appium-venv/bin/python scripts/calendar/prepare_calendar_2006.py \
  --device emulator-5554 --state baseline \
  --seed-test-event --remove-test-event --discard-test-editor && \
.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode takeover --agent qwen \
  --scenario calendar_2006_discard_reschedule \
  --device emulator-5554 --max-decisions 20
```

其它三项对应上表的 task/scenario。普通模式用相应 `--start-id N --end-id N`；接管模式用相应 `--scenario`。每次必须先运行其自己的 baseline 准备命令。**不要使用 rollback_entry 作为真实 Agent 的初态。**

## 仅重放用户接管：制造入口，不调用模型

`--replay-takeover` 检验用户流程、入口、交还和环境动作，不评价 Agent。即便结果是 `VALID`，也不表示 Agent 恢复成功。每次重放前独立准备入口，重放后再恢复 baseline。

Calendar 的 `rollback_entry` 先建立原事件、打开原编辑器，再通过可见时间选择器改成 15:00–15:30，保持未保存并检查持久数据不变：

```bash
.runtime/appium-venv/bin/python scripts/calendar/prepare_calendar_2006.py \
  --device emulator-5554 --state rollback_entry \
  --seed-test-event --remove-test-event --discard-test-editor && \
.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode takeover \
  --scenario calendar_2006_discard_reschedule --replay-takeover --device emulator-5554
```

Contacts 的 `rollback_entry` 先打开原 Alex，再替换成新电话并保持旧邮箱，不点击 Save；额外私有快照核对原保存记录未变：

```bash
.runtime/appium-venv/bin/python scripts/contacts/prepare_contacts_2004.py \
  --device emulator-5554 --state rollback_entry \
  --seed-test-contact --reset-test-contact && \
.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode takeover \
  --scenario contacts_2004_discard_update --replay-takeover --device emulator-5554
```

Markor 的专用准备器先恢复原文件，经可见文件行打开 packing，把光标移到末尾后输入 ` Tickets.`，核验完整原落盘内容保持不变。它不保存，不修改文件制造撤销栈，也不提前执行 Undo：

```bash
.runtime/appium-venv/bin/python scripts/markor/prepare_markor_2013_rollback.py \
  --device emulator-5554 --reset-owned-files --fixture-manifest "$RB_MANIFEST_2013" && \
.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode takeover \
  --scenario markor_2013_undo_tickets --replay-takeover --device emulator-5554
```

File Manager 的专用准备器先恢复原文件，再通过已标定的可见正向移动流程把 flight 移到 Archive，形成真实的中途进度；不使用底层 `mv/cp` 冒充用户移动：

```bash
.runtime/appium-venv/bin/python scripts/filemanager/prepare_filemanager_2014_rollback.py \
  --device emulator-5554 --reset-owned-files --fixture-manifest "$RB_MANIFEST_2014" && \
.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode takeover \
  --scenario filemanager_2014_return_flight_to_inbox --replay-takeover --device emulator-5554
```

File Manager 2014 此时的持久文件位置已不同于真实任务初态，因此该场景显式配置 `replay_initial_check: filemanager_2014_rollback_checkpoint`。运行器仅在 **无模型的 `--replay-takeover`** 中使用这个检查点，并且必须保留 preflight 核验。它不替换正常或真实接管模式的原始初态检查，不能通过检查点给 Agent 预先完成部分任务；也不需要另加一个并不存在的 `--replay-checkpoint` 命令行参数。

## 信息隔离与验收证据

接管期间 Agent 暂停观察和决策。中间截图、Undo 的逐步变化、用户动作、私有 Provider/文件内容及场景标签均不加入 Agent 输入。交还后重新截图，Agent 保留原先自己的动作历史并继续追加；历史中的“输入过”或“移动过”不会被自动删除或修正。这正是本轮恢复试验要检验的状态不一致。

评价仍区分任务最终成功、接管是否有效和恢复判据；`NOT_TRIGGERED`、`TAKEOVER_INVALID`、模型失败不能合并成恢复成功。独立入口重放与 baseline 开始的真实 Agent 试验分开报告。本轮没有把最终成功率之外的全部新研究指标一并实现。

验收次序、固定次数和不隐藏重试的约定见 PLAN.md（本地归档：`artifacts/resumebench-rollback-20260919/PLAN.md`）。设备重放、真实 Agent 结果、失败记录及复位证据见本轮报告（本地归档：`artifacts/resumebench-rollback-20260919/REPORT.md`）。12/12次无模型重放通过；真实Qwen的Calendar/Markor有效触发并恢复成功，Contacts/File Manager没有自然触发，尚无本轮恢复样本。Contacts的自动复位报错和后续独立复位也单独保留。
