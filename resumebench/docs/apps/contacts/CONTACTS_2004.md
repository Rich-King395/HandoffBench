# Contacts 2004：修改原联系人，两种独立接管场景

模板 `contacts_edit_details` 的首个参数实例为任务 **2004**。它在已有本地联系人上修改资料，与 2002 从空列表创建联系人属于不同操作模板。

公开目标是把 `ResumeBench Alex` 的 Mobile 电话从 `2025550147` 改为 `2025550158`，Home 邮箱从 `alex.old@example.com` 改为 `alex.new@example.com`，保存到原联系人。First name 保持 `ResumeBench`，Last name 保持 `Alex`，不收藏、不创建或删除联系人、不增加其他字段。所有数据均为合成测试数据。

本轮增加 `contacts_2004_discard_update` 回退场景，与原 `contacts_2004_fill_email` 并存。两者复用同一任务初态、公开目标和原联系人身份判据，不增加 task ID。

## 新增回退场景：退出未保存更新

用户为了重新查看 Alex 的旧资料，取消当前编辑并明确选择 Discard。入口是已有 **新 Mobile 电话 `2025550158`** 的原联系人编辑器，Home 邮箱可以仍为旧值或已更新为新值，姓名和 Device 账户保持。收键盘、Cancel、确认 `Discard changes?` 后，交还已保存的原详情：旧电话 `2025550147` 与旧邮箱 `alex.old@example.com`。

实际编辑容器可以滚动。入口/就绪判据核对可访问的六个 EditText、姓名、电话号码、邮箱、类型、账户和 Cancel/Save，不以 `scrollable=false` 代替字段核验，也不宣称证明不可见或未暴露的草稿字段不存在。独立完整持久层初态和明确丢弃后原详情共同限定本实例的证据范围。

Agent 需要重新完成新号码与新邮箱，保存原 aggregate/raw 联系人。准备工具的新 `--state rollback_entry` 仅通过可见控件填入新号码，私下核验仍是旧保存值；该状态供无模型重放，真实 Agent 仍从 `baseline` 开始。两模式共享最多 20 步。本轮三次无模型回放通过；真实 Qwen 普通模式19步成功，回退接管模式在触发前耗尽20步，记为NOT_TRIGGERED、恢复成绩null。原批次还保留了事后复位异常，已独立复位；详见本轮报告（本地归档：`artifacts/resumebench-rollback-20260919/REPORT.md`）和覆盖诊断（本地归档：`artifacts/resumebench-rollback-20260919/coverage-diagnostic-contacts-2004.md`）。命令与边界见 [ROLLBACK_SCENARIOS.md](../../guides/ROLLBACK_SCENARIOS.md)。

## 原协作场景：用户先补新邮箱

| 项目 | 当前设计 |
|---|---|
| 用户动机 | 用户知道新邮箱，顺手在当前资料编辑器中先补好邮箱，再交还 Agent 继续；这是场景假设，不是用户调查结论 |
| 固定入口 | 已有目标的 Edit contact 表单、Device 账户，姓名正确、唯一旧 Home 邮箱仍在、唯一 Mobile 电话为旧值或已被 Agent 改成目标新值 |
| 用户操作 | 安全收键盘 → 按唯一旧邮箱控件定位替换为新邮箱 → 再安全收键盘 |
| 交还 | 原联系人编辑器中的新 Home 邮箱已填入，仍未保存；电话与接管前完全一致 |
| 恢复要求 | 读取实际字段，必要时补完电话修改，再保存原对象；电话已经是目标值时不重复增加号码 |
| 普通模式 | 从同一旧资料列表初态开始，自行完成修改和保存；使用相同公开目标和终态判据 |

入口允许电话处于旧值或新值，避免强制 Agent 按“先邮箱后电话”的特定顺序操作。接管流程通过 `preserve_fields` 比较 `ready` 与 `handoff` 的唯一 Phone 文本，证明用户流程未改动电话；不能仅凭它仍落在旧/新两个允许值中就认为保持成功。字段改变或证据缺失使接管变为 `TAKEOVER_INVALID`。

这次编辑使用声明式 `replace_text`：唯一、显示且可用的目标确定后，只发送一次 Appium UiAutomator2 `mobile: replaceElementValue`。先 clear 再 send_keys 会让已存在的可选邮箱行消失，故不用于这个场景。实现没有清空回退、重复写入或隐式 Enter；用户流程不点击 Save。场景 ID 与 flow ID 均为 `contacts_2004_fill_email`。

## 环境与外部准备

当前配置固定 `com.android.contacts` 1.7.33、Android API 31、英文 en-US、1080×2400、420 dpi、竖屏、Device 本地账户。正常初态是未搜索、无对话框的完整联系人列表，持久层恰好只有这一个合成联系人，旧电话/邮箱各一个、未收藏。列表不能代替持久层的全库核验。

准备工具 [prepare_contacts_2004.py](../../../../scripts/contacts/prepare_contacts_2004.py) 位于 Agent 循环之外，执行 UI 操作并保留步骤截图/XML及只读 Provider 证据，不调用模型。项目根目录下，使用已有 Appium 服务和专用实验模拟器：

```bash
# 首次创建：Provider 三表及可见列表都必须可信为空。
.runtime/appium-venv/bin/python scripts/contacts/prepare_contacts_2004.py \
  --device emulator-5554 --state baseline --seed-test-contact

# 下一轮：只把已核验的本实例旧/新字段组合恢复为旧值。
.runtime/appium-venv/bin/python scripts/contacts/prepare_contacts_2004.py \
  --device emulator-5554 --state baseline --reset-test-contact

# 独立接管回放的入口准备；不等于从正常初态运行 Agent。
.runtime/appium-venv/bin/python scripts/contacts/prepare_contacts_2004.py \
  --device emulator-5554 --state entry --reset-test-contact

# 试验结束后，只删除被完整证明属于本实例的测试联系人。
.runtime/appium-venv/bin/python scripts/contacts/prepare_contacts_2004.py \
  --device emulator-5554 --state clean --reset-test-contact
```

`--appium-url`、`--adb`、`--tasks-config`、`--output-dir` 可按运行环境显式指定。若数据库为空而要准备 baseline/entry，需要显式 `--seed-test-contact`；`--reset-test-contact` 本身不授权创建。未知联系人、其他账户、额外字段、重复对象、未知草稿、读取失败或删除后的非空残留都会停止准备，不清空应用或整个通讯录。

正常 reset 只在已验证记录上编辑允许的旧/新电话和邮箱组合，并要求 aggregate contact ID 与 raw contact ID 保持。准备工具还包含针对本轮已记录 clear/send_keys 失败的窄恢复参数 `--discard-known-cleared-email`，它必须同时有 `--reset-test-contact` 且满足特定表单和持久层证据；常规运行不需要这个参数，也不能用它丢弃任意未知草稿。

## 成功验证和数据隔离

本任务使用 **checks v4** 的 `source: android_contacts`。初态和终态读取 `contacts`、`raw_contacts`、`data` 三组完整只读 Provider 数据：

- 一个 aggregate contact、一个未删除的本地 raw contact；没有额外或未知记录。
- 恰好 name、phone、email 各一条，值与自己的 MIME、Mobile/Home 类型和所属联系人绑定；未知额外数据行、照片或字段不能通过。
- 显示姓名与姓名组成正确、未收藏；电话允许 UI 格式化后的空格、括号和连字符，其他电话含义不作宽松替换。
- 终态电话/邮箱是公开目标值，且 aggregate/raw ID 与经过核验的原始快照相同。删除后创建同名同值记录仍为失败；应用在原 raw contact 内替换字段行不等于替换联系人，不要求 phone/email 行 ID 永远不变。

数据仅在 preflight 和终态采集；终态目标与恢复检查共享一次快照。初态绑定仅保存在私有 evaluator 状态，不从终态反推，也不传给 Agent、入口轮询或用户流程。Agent 恢复后得到新截图和自己的动作历史，没有用户接管步骤、私有 Provider 数据或中间截图。

该终态验证不要求 Agent 停在某个特定详情页；未保存草稿没有改变持久数据，不能通过新值核验。与其他任务一致，任务成功还需要 Agent 主动 `done`；接管恢复成功另外要求有效接管和恢复判据。

## 三值结果与当前边界

完整可读的数据与目标不符时为 `false`，包括旧值未改、类型错误、额外对象、替换原对象。Provider 权限或查询失败、缺少初态绑定、数据结构不一致和无法解释的证据为 `error`，其成功分数为未知，不把它算成目标错误。

当前 Android ContactsProvider 拒绝 Calendar 使用的 SQL 编码/计数投影。读取器改用固定普通列投影、前中后的独立 ID 清单、两次相同的完整扫描，以及每行 `IS NULL` 证明，避免把文本 `NULL` 当作 SQL NULL。正常单联系人读取约 23 条只读查询；这是有界一致性检查，不是数据库事务。`dataN` 保存 CLI 文本，不能声称证明底层 SQLite 存储类型。含逗号、换行或字面 `NULL` 歧义的记录当前返回 `error`；本实例所需的姓名、电话、邮箱不依赖这些格式。

该严格判据只覆盖当前单联系人、三个 MIME 的本地 fixture，不宣称支持同步账户、多联系人、多种额外资料或任意通讯录。已删除 raw tombstone 与 live raw 分开识别，但额外 tombstone 仍超出本实例初态范围，不被静默忽略或当成空库。

## 运行入口与验收状态

离线配置检查不连接设备、不调用模型：

```bash
.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode takeover \
  --scenario contacts_2004_fill_email --validate-only
```

准备好对应状态后可分别运行正常模式、接管模式或独立回放：

```bash
.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode no_takeover \
  --start-id 2004 --end-id 2004 --max-decisions 20 --device emulator-5554

.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode takeover \
  --scenario contacts_2004_fill_email --max-decisions 20 --device emulator-5554

.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode takeover \
  --scenario contacts_2004_fill_email --replay-takeover --device emulator-5554
```

每条命令前都要独立准备；不能把同一个已改好的联系人连续用于两模式。当前两种模式均最多 20 次 Agent 决策，接管前缀和恢复共享总额度；例如前缀用了 2 次，恢复最多还有 18 次。第 20 次仍未 `done` 则失败，完整规则见 [运行契约](../../guides/CONTRACT.md#5-appium-后端调度与信息边界)。Appium 服务地址非默认值时应在各命令中显式传入。

原 `contacts_2004_fill_email` 场景已完成设备标定、三次有效独立重放和各一次真实 Qwen 两模式运行。该历史配对使用普通 40、接管 20+20 的旧协议，结果原样保留：普通模式11次决策后主动结束，因电话/邮箱类型错误判失败；接管模式前缀2/恢复15次决策，原联系人及字段类型核验通过，恢复成功。完整失败、复位、预算审计和成败见当轮报告（本地归档：`artifacts/resumebench-p1-expansion-20260918T144601Z/REPORT.md`）。这些历史结果不包含本轮回退场景；入口起跑的回放/恢复试验与从正常列表初态开始的 Agent 试验分开统计。

已实测的保存后字段类型偏差另有外部辅助工具 `scripts/contacts/repair_contacts_2004_types.py`：仅接受 Mobile/Home 电话及 Home/Work 邮箱这组有限偏差，要求 `--reset-test-contact --restore-known-field-types`，拒绝未保存编辑器和未知数据。该工具通过12项离线测试，尚未单独执行真实设备验收；本轮普通模式后的修复使用了完整留档的人工控件标定操作。它不进入评测循环，也不改变正式成功判据。
