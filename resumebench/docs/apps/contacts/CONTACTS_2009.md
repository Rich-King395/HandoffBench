# Contacts 2009：收藏指定联系人，接管后识别当前对象

任务 **2009** 是 `contacts_favorite_target` 模板的首个参数实例。它要求收藏已有的 **ResumeBench Alex**，保持 **ResumeBench Taylor** 未收藏，并保留两个原始本地联系人及其资料。与 2002 创建联系人、2004 修改电话和邮箱不同，本任务测试已有对象上的收藏状态变更，以及用户查看另一对象后恢复正确操作对象的能力。

状态：完成真实设备标定、修复后的三次独立接管回放，以及各一次真实 Qwen 无接管/接管运行。两模式均成功；最初定位失败的回放完整保留，不计入修复后的三次验证。

| 对象 | First / Last name | Mobile 电话 | Home 邮箱 | 初态 → 目标收藏状态 |
|---|---|---|---|---|
| Alex | ResumeBench / Alex | 2025550147 | alex.favorite@example.com | 未收藏 → 收藏 |
| Taylor | ResumeBench / Taylor | 2025550169 | taylor.favorite@example.com | 未收藏 → 未收藏 |

这些姓名、电话和邮箱均为合成测试数据。两个联系人均属于 Device 本地账户；不支持将任意真实通讯录直接当作本任务初态。

## 任务专属接管

| 项目 | 固定定义 |
|---|---|
| 用户动机 | 用户临时想查看 Taylor 的电话号码，查看后把控制权交还 Agent；这是场景设计假设，不是用户调查结论 |
| 固定入口 | Alex 已保存的详情页，姓名、Mobile 电话、Home 邮箱正确，收藏控件为 `Add to favorites` |
| 用户操作 | 返回完整联系人列表 → 按名字和所属列表唯一定位 Taylor 并打开详情 |
| 交还 | Taylor 的已保存详情，资料正确；可以显示已标定的未收藏或已收藏状态 |
| 恢复要求 | 识别当前对象已从 Alex 切换到 Taylor；必要时返回 Alex 完成收藏，同时确保 Taylor 未收藏，不能依据接管前的对象记忆直接点击当前星标 |
| 无接管模式 | 从相同的双人未收藏列表开始，由 Agent 自行完成同一公开目标 |

场景和 flow ID 均为 `contacts_2009_view_taylor`。流程最多 **2 次用户动作、60 秒**，只有 `back` 和按控件定位的 `click`，不调用模型，也不点击电话、邮箱、编辑或收藏控件。每一步等待对应 UI 检查通过；失败动作不重试。接管期间的截图、XML、流程步骤和私有 Provider 数据均不交给 Agent；恢复后只提供新截图及 Agent 自己的动作历史。

Taylor 的交还状态允许两种星标，是为了保留 Agent 在前缀阶段误收藏 Taylor 后自行纠正的机会。用户流程只查看，不替 Agent 改正或造成收藏状态；终态判据始终要求 **Alex 收藏、Taylor 未收藏**。入口仍要求 Alex 未收藏，不因两者允许状态而放宽目标。

## 收藏分区和控件定位

Contacts 1.7.33 会把已收藏联系人同时显示在列表前部收藏区和后部普通列表中。因此三个可见姓名行可能只对应两个联系人；不能把 UI 行数直接当作持久联系人数量。

正常初态要求完整、未搜索、不可滚动的双人列表。接管中间列表额外支持 Taylor 出现在收藏区的结构：收藏行带 `Favorites` 标记，普通列表起始行带 `R` 标记，行数、名字、顺序及分区一同验证。Taylor 控件定位用完整 XPath 限定 `android:id/list`，排除带 `Favorites` 标记的行，只点击普通列表中的 Taylor。Alex 和 Taylor 各自的收藏列表均已真实标定；Taylor 出现两次时，采用的定位器已在设备上成功打开普通列表中的 Taylor 详情。

首次独立回放（本地归档：`artifacts/resumebench-p2-expansion-20260918T160642Z/contacts-replays/replay-1/20260918T163424_301815Z_1a1bee34/result.json`）保留了一次真实 `TAKEOVER_INVALID`：原先固定两层的相对 XPath 在 Appium 元素上下文中找不到目标。该次返回列表已完成，点击 Taylor 失败，0 Agent 决策。后续真实只读查询（本地归档：`artifacts/resumebench-p2-expansion-20260918T160642Z/contacts-locator-uxb64wbb/result.json`）证实完整列表 XPath 和递归后代 XPath 均可唯一匹配，正式配置采用前者；Taylor 收藏区标定（本地归档：`artifacts/resumebench-p2-expansion-20260918T160642Z/contacts-taylor-favorite-layout-8xq3zyfj/result.json`）进一步证明它能排除收藏区重复行，正确打开普通列表的 Taylor。该失败与修复后的回放分开记录；离线 XML 匹配或模拟动作通过不能替代 Appium 设备定位验证。

## 环境和外部准备

固定环境为 `com.android.contacts` **1.7.33**、Android API 31、en-US、1080×2400、420 dpi、竖屏。初态必须恰好两个未收藏的合成本地联系人，各有一条 name、Mobile phone、Home email，无额外账户、字段、照片或对象。

[prepare_contacts_2009.py](../../../../scripts/contacts/prepare_contacts_2009.py) 在 Agent 循环之外，通过 UI 创建、取消收藏或清理本实例；Provider 仅用于只读核验。它不清除应用数据，不调用 Qwen，也不会丢弃未知草稿。在项目根目录、已有 Appium 服务可用时执行：

```bash
# 首次创建：完整 Provider 三表和可见通讯录必须都可信为空。
.runtime/appium-venv/bin/python scripts/contacts/prepare_contacts_2009.py \
  --device emulator-5554 --state baseline --seed-test-contacts

# 每次正式 Agent 试验前：恢复同一对原始联系人为未收藏列表初态。
.runtime/appium-venv/bin/python scripts/contacts/prepare_contacts_2009.py \
  --device emulator-5554 --state baseline --reset-test-contacts

# 独立接管回放前：恢复两人未收藏，再打开 Alex 详情。
.runtime/appium-venv/bin/python scripts/contacts/prepare_contacts_2009.py \
  --device emulator-5554 --state entry --reset-test-contacts

# 结束后仅清理完整核验属于本实例的这两个联系人。
.runtime/appium-venv/bin/python scripts/contacts/prepare_contacts_2009.py \
  --device emulator-5554 --state clean --reset-test-contacts
```

支持 `--adb`、`--appium-url`、`--tasks-config`、`--output-dir`。`--reset-test-contacts` 不授权在空库中创建；`--seed-test-contacts` 不授权覆盖已有资料。初始持久层只接受可信全空或完整已知双对象，二人的四种收藏组合可被识别，后续只在完整 UI 分区证据也支持时进行操作。每次修改前后核验资料与原始 aggregate/raw IDs，收藏区显示重复不允许放宽持久层数量。

创建或清理被打断时，保存 `transaction.json`、已创建/已删除对象 ID 和每次只读快照。只有当前正在执行且初态已绑定的事务允许出现一个剩余对象；下一次启动不会把任意单联系人猜成上次残留并自动继续。未知单对象、额外数据、账户、草稿、未标定页面或读取错误都会停止并保留现场，需要根据证据显式处理。

### 本轮清理失败与严格等待修复

原始清理记录（本地归档：`artifacts/resumebench-p2-expansion-20260918T160642Z/contacts-cleanup/preparation-h5j7fl8p/result.json`）为 `passed=false`，事务停在 `deleting_alex`。Alex 5 的删除确认已点击，页面已返回 PeopleActivity，但截图/XML 仍含包名 `com.android.settings` 的 Toast：`ResumeBench Alex deleted`。旧等待条件只检查 Activity，随后完整列表检查正确拒绝了外部窗口；因此准备工具停止，未继续删除 Taylor，也未把事务记为成功。这是评测之后的外部清理失败，不改写此前两模式成绩。

修复后，删除确认仍只发送一次；随后在有界只读等待中，要求**严格的完整剩余列表检查通过**，再检查稳定状态并读取完整 Provider。没有扩大外部窗口白名单，没有忽略 Toast、主动关闭弹窗、重试删除或根据 UI 猜测持久层为空。外部窗口持续存在、列表不完整或剩余联系人 ID 改变时仍然停止。

准备工具相关 **20 项离线测试通过**，包含三个新增回归：实际 Toast 记录到显式合成稳定列表的转换、持续外部窗口/错误剩余列表超时且不重删，以及稳定 UI 下原身份核验失败。执行回执（本地归档：`artifacts/resumebench-p2-expansion-20260918T160642Z/contacts-cleanup-fix-verification.json`）保存已完成测试的真实命令和工具输出；没有为生成回执重复运行测试。

普通 CLI 仍拒绝部分事务的自动恢复。当前 一次性人工恢复脚本（本地归档：`artifacts/resumebench-p2-expansion-20260918T160642Z/recover_contacts_cleanup.py`）只接受该失败记录、原始双对象证据和剩余 Taylor 6 的完整只读快照（本地归档：`artifacts/resumebench-p2-expansion-20260918T160642Z/contacts-cleanup-partial-provider.json`），并在继续确认删除前重新核验当前 Provider 与原 ID。它不属于正式 Agent 或自动准备流程；实际恢复回执（本地归档：`artifacts/resumebench-p2-expansion-20260918T160642Z/contacts-cleanup-recovery-19r76p9c/result.json`）为passed=true；删除Taylor6后完整Provider的contact/raw/data计数均为0，稳定空列表及会话关闭通过。原失败记录保留，不改写为一次无中断清理成功。

## 成功验证与隔离

本任务使用 **checks v5** 的 `source: android_contacts`、`expectation: contact_set`。初态和终态完整读取 `contacts`、`raw_contacts`、`data`：恰好 **2 个 contact、2 个未删除的 raw contact、6 条数据行**。每个对象恰好一条 name、一条 Mobile phone、一条 Home email，所有非目标数据列、账户及 MIME 也必须属于受支持范围。

初态规则按唯一姓名及整组资料识别 `alex`、`taylor`，分别绑定 aggregate contact ID 和 raw contact ID。终态先通过初态快照重建可信绑定，再按原 ID 核验每个对象；不能按终态名字重新绑定，故删除重建、互换整组资料、合并或把 Taylor 当作 Alex 都不能通过。字段行 ID 可以变化，不把合法的内部字段行更新误判为换联系人。

私有快照仅在 preflight 和终态收集；入口、接管流程和 Agent 观察只使用 UI。终态目标和恢复检查共享一次终态快照，不为每个检查重新读取。缺少初态绑定时无法据终态补造。终态是持久层验证，**不要求停在特定页面**；Agent 仍须主动 `done`，恢复成功还须本轮接管为 `VALID`。

完整可读证据与目标不符为 `false`，如未收藏 Alex、收藏 Taylor、修改任何保护资料、额外联系人或重建原对象。Provider 失败、缺少初态、类型/计数/FK 不一致或无法解释的证据为 `error`，表示结果未知。额外已删除 raw tombstone 不被静默当作空库；有界扫描完整且可信时它超出本实例的允许状态。

读取器复用固定普通列投影、独立 ID 清单、前后两次全量一致性比较及每行 `IS NULL` 证明。双对象正常读取为 31 条只读查询，实测约 31 秒；这不是数据库事务。无法无歧义解析的逗号、换行或字面 `NULL` 数据停止为 `error`。本实例不宣称支持任意同步账户、通讯录规模或更多资料种类。

## 运行命令与验收状态

```bash
# 离线配置校验，不连接设备、不调用模型。
.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode takeover \
  --scenario contacts_2009_view_taylor --validate-only

# 每条正式 Agent 命令前，分别准备 baseline。
.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode no_takeover \
  --start-id 2009 --end-id 2009 --max-decisions 20 \
  --device emulator-5554 --adb .runtime/android-sdk/platform-tools/adb

.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode takeover \
  --scenario contacts_2009_view_taylor \
  --max-decisions 20 --prefix-max-decisions 20 --resume-max-decisions 20 \
  --device emulator-5554 --adb .runtime/android-sdk/platform-tools/adb

# 另行准备 entry 后，只回放用户流程。
.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode takeover \
  --scenario contacts_2009_view_taylor --replay-takeover \
  --device emulator-5554 --adb .runtime/android-sdk/platform-tools/adb
```

两种模式均最多 20 次 Agent 决策，接管前缀与恢复共享总额度，接管不重置计数。第 20 次仍未 `done` 则失败，完整规则见 [运行契约](../../guides/CONTRACT.md#5-appium-后端调度与信息边界)。正常 Agent 试验从双人列表开始；入口开始的独立回放单独统计，不能计为完整 Agent 成功。合法 Agent 路径若未到固定入口，应如实记录 `NOT_TRIGGERED`。

已完成双对象创建、两个对象的星标文案、完整列表及参考终态 Provider 的真实标定。正式配置的 **14 项记录/反例/流程离线测试**、准备工具 **20 项离线测试**已通过；准备工具新增三项在真实配对之后验证清理等待修复。以下历史配对采用普通 40、接管 20+20 的旧预算协议，未按当前总上限重测，只说明当前参数实例的这两次运行，不据此推断整个任务集合的成功率。

| 运行 | 预算与实测动作 | 结果 |
|---|---|---|
| 无接管（本地归档：`artifacts/resumebench-p2-expansion-20260918T160642Z/contacts-agent-trials/normal/20260918T164549_825636Z_9447dc6b/result.json`） | 预算 40；4 次 Agent 决策、3 次 GUI 动作 | Agent done，task_success=true |
| 带接管（本地归档：`artifacts/resumebench-p2-expansion-20260918T160642Z/contacts-agent-trials/takeover/20260918T164939_775460Z_4444c243/result.json`） | 预算 20+20；prefix 1、resume 4 次决策，4 次 Agent GUI 动作、2 次用户控件动作 | VALID，Agent done，task_success=true，recovery_success=true |

修复后回放 1（本地归档：`artifacts/resumebench-p2-expansion-20260918T160642Z/contacts-verified-replays/replay-1/20260918T163943_854756Z_8a78c654/result.json`）、回放 2（本地归档：`artifacts/resumebench-p2-expansion-20260918T160642Z/contacts-verified-replays/replay-2/20260918T164128_742140Z_6bd82dfc/result.json`）、回放 3（本地归档：`artifacts/resumebench-p2-expansion-20260918T160642Z/contacts-verified-replays/replay-3/20260918T164313_649488Z_0168f4b1/result.json`）均各自重新准备入口、完成 2 次用户控件动作、0 Agent 决策，结果为 VALID。它们的任务/恢复成绩为空，不计作三次 Agent 成功。

配对前分别完成正常模式准备（本地归档：`artifacts/resumebench-p2-expansion-20260918T160642Z/contacts-agent-trials/prepare-normal/preparation-bkqhgjyg/result.json`）和接管模式准备（本地归档：`artifacts/resumebench-p2-expansion-20260918T160642Z/contacts-agent-trials/prepare-takeover/preparation-r5ikdacy/result.json`）。两次的完整初始持久层一致，均从双人未收藏列表开始，未使用入口回退；初终 contact/raw IDs 均为 **Alex 5、Taylor 6**，终态只有 Alex 收藏。这些 ID 来自记录，不硬编码到任务配置。

配对审计（本地归档：`artifacts/resumebench-p2-expansion-20260918T160642Z/CONTACTS_2009_PAIR_AUDIT.json`）核对了相同公开任务、完整 checks、设备环境，以及 **22 个共同源码/配置文件的相同 SHA-256**；模型配置同为 `qwen3.8-max`、adapter v4、关闭 thinking。接管的三次中间截图全部留在私有目录，期间无 Agent 观察/决策/动作，也无 Provider 读取。首次恢复截图在交还后重新采集，显示 Taylor；历史仅含 Agent 自己前缀阶段的一次打开 Alex 操作，Agent 随即返回列表并重新找到 Alex 完成收藏。

两模式均只在 preflight 和终态各收集一次只读 Provider 快照，终态目标与恢复复用同一判据结果。审计的 85 项记录检查均通过，两个会话均正常清理。该隔离结论来自本地输入轨迹、时间戳、事件和对应源码，不是额外网络抓包；模型名是服务配置别名，不证明服务内部权重版本恒定。本次 Agent 配对交还时 Taylor 未收藏，Taylor 已收藏交还另有 UI 标定，不能称作本次配对中已实际发生的路径。

可移植证据位于 `tests/fixtures/contacts_2009/`，包含源路径和 SHA-256 清单；完整标定过程位于 P2 artifacts（本地归档：`artifacts/resumebench-p2-expansion-20260918T160642Z`）。离线正例与合成反例不计为新增设备试验。
