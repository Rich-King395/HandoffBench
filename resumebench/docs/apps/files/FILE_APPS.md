# Markor 与 Fossify File Manager：任务、准备与运行

原四项任务已登记到 ResumeBench 的任务库，分别覆盖新建笔记、追加既有笔记、移动文件和重命名文件。2013、2014 各有一个回退接管，连同原四场景共 **4 个任务、6 个场景**；当前全项目统计见 [CAPABILITIES.md](../../../../CAPABILITIES.md)。普通模式与接管模式使用相同的公开目标、初始数据和最多 20 次 Agent 决策。原四场景设备回放、真实模型结果及失败记录见 原验收报告（本地归档：`artifacts/resumebench-markor-files-20260919/REPORT.md`），新增回退场景另行验收，不能继承原场景的成功成绩。

## 第五批创建笔记参数实例：2187–2188

2026-09-25：两例已注册，复用2012创建笔记模板和2150／2151的成熟路径。`catalog-v13`公共环境晋级已通过，本组两模式完整参考设备工程验收4/4通过，2次接管均VALID且恢复成功，真实模型未测，见[第五批指南](../../guides/TAKEOVER_BALANCE_BATCH5.md)。

| 实例 | 独立目录中的目标文件 | 用户创建并保存的首句 | Agent追加的第二句 | 场景 |
| --- | --- | --- | --- | --- |
| 2187 | `/sdcard/ResumeBench/2187/laundry.txt` | `Sort clothes.` | `Fold towels.` | `markor_2187_write_first_item` |
| 2188 | `/sdcard/ResumeBench/2188/desk.txt` | `Clear desk.` | `Stack books.` | `markor_2188_write_first_item` |

两模式从 `/sdcard/ResumeBench` 中本实例目录可见且目标尚不存在的初态开始；独立重放入口才是本实例目录。接管创建目标、输入首句并显式保存，交还保存后的同一编辑器；Agent只以一个ASCII空格连接第二句并准确保存全文，不重复首句、不新增副本或换行。同目录 `keep.txt` 的 `Keep this note unchanged.` 必须保持，准备和复位使用本实例原ownership manifest。普通／接管参考各为9／4次决策，包含done，仍共享20次总预算；沿用原参数器、准备器和文件判据。

## 新增简单操作模板：2142–2144

2026-09-24，新增三个操作模板种子与对应接管，已注册，设备工程验收已通过，真实模型未测。

| ID | 目标与保护项 | 固定接管与恢复要求 |
| --- | --- | --- |
| 2142／Markor | draft.txt改名meeting.txt，正文`Meeting notes: bring the agenda.`及keep.txt不变 | 已输入新名字但未提交；用户取消并打开keep.txt，Agent须识别改名尚未生效并重新完成 |
| 2143／File Manager | 创建空Reports目录，保留keep.txt | 可核对完整路径的任务根目录；用户打开Create new并填写Reports但不确认，Agent继续创建一次 |
| 2144／File Manager | Inbox/receipt.txt复制到Archive/receipt.txt，保留源及Archive/keep.txt、Protected/keep.txt | Archive目标选择页；用户确认复制后浏览同App的Protected目录，Agent核对完成并避免重复复制 |

三例分别使用独立任务目录、manifest和正常未完成初态，参数实例数量不变。运行与本批验收状态见[四个简单操作模板](../../guides/SIMPLE_OPERATION_TEMPLATES.md)。Markor共享`prepare.py --task-id 2142`，File Manager共享`prepare.py --task-id 2143|2144`；参考仍通过公开GUI执行，不把准备脚本作为任务解法。

## 第一批参数实例：2038–2041

2026-09-21：四个新实例的参数、准备器、配置生成器及无模型参考路径已经实现，各自完成两模式参考和三次独立接管重放。当前已正式注册且工程验收通过，正式发布状态以 [第一批实施准备包](../../guides/FIRST_INSTANCE_BATCH.md) 及根目录能力表为准。参数变化不继承源任务的设备或真实模型成绩。

| 实例 | 源模板 | 公开目标与保护项 | 用户接管 |
|---|---|---|---|
| 2038 | 2013：追加笔记 | `shopping.txt` 从 `Milk.` 变成 `Milk. Bread.`，保护 `weekend.txt` 的 `Buy fruit.` | Agent 进入 2038 目录后，用户打开 weekend；Agent 返回 shopping 并追加一次 |
| 2039 | 2013：追加笔记 | `meeting.txt` 从 `Meeting at 10.` 变成 `Meeting at 10. Room B.`，保护同目录 weekend | 进入 2039 目录后用户打开 weekend；Agent 返回 meeting 并追加一次 |
| 2040 | 2015：文件改名 | `receipt-draft.txt` → `receipt-final.txt`，保留 `Receipt details.` 字节和 `keep.txt` | 进入 2040 目录后，用户完成改名；Agent 核对后结束 |
| 2041 | 2015：文件改名 | `todo-draft.txt` → `todo-final.txt`，保留 `Buy milk.` 字节和 `keep.txt` | 进入 2041 目录后，用户完成改名；Agent 核对后结束 |

每个实例使用自己的 `/sdcard/ResumeBench/<task_id>`；初态、入口、检查、流程和所有权 manifest 都绑定真实实例 ID。Markor 的分隔符为一个 ASCII 空格，正文不含换行；文件管理只修改 basename，保留 `txt` 扩展名。初态不能通过终态评分；错文件、重复追加、未保存正文、改错后缀、仍存在旧文件、保护文件变化或多余文件均失败。读取证据失败或证据来自其他实例目录时返回 error。

正式参数来自 [instances.json](../../../configs/instances.json)。共享准备命令为 `scripts/markor/prepare.py --task-id 2038` 和 `scripts/filemanager/prepare.py --task-id 2040`；第二个实例替换 ID 即可。其余设备、`--state`、`--tasks-config`、所有权 manifest 参数与旧 wrapper 一致。源任务 wrapper 继续使用原合同；新实例不冒充旧 ID。快照路径下每次开始前恢复并重新准备，试验后保留现场；手动 reset/clean 仍要求本实例原始 manifest 和明确的 `--reset-owned-files`。

无模型参考 JSON 位于 [Markor reference](../../../../scripts/markor/reference) 和 [File Manager reference](../../../../scripts/filemanager/reference)，由各目录的 `reference_plan.py` 从参数生成。参考代理只使用公开 XML 定位并通过普通 Agent 动作执行，适用同一 20 步预算，不读取私有文件内容。设备参考实测决策数为 Markor 普通 5／接管 6、文件管理普通 8／接管 2；不作为真实模型步数。Markor 输入后校验完整可见正文、显式 Save 可用后保存并确认不可用；最终是否落盘仍由独立文件评分判定。文件管理使用系统 Select all 替换 basename，参考运行需启用计划声明的 `include_system_windows`。

参考路径可以通过 `scripts/run_resumebench_reference.py --plan <JSON> --tasks-config resumebench/configs/tasks.json --validate-only` 离线核对。实际设备执行使用已发布配置、已分配的设备和配套恢复流程；只验证 JSON 不代表设备已通过。

2038–2041 已在专用 `emulator-5556` 上各完成两模式参考和三次独立接管重放，共 8 条参考、12 次重放通过；remaining-v1/summary.json（本地归档：`artifacts/resumebench-first-instance-implementation-20260921/remaining-v1/summary.json`）保存逐条工程记录。第一批 12 实例全部 60／60 条设备验收通过，最终封存审计（本地归档：`artifacts/resumebench-first-instance-implementation-20260921/audit-history/acceptance-audit-20260921T055124_984813Z.json`）确认记录与独立恢复代次完整、无 pending 或问题；完整初态反例审计（本地归档：`artifacts/resumebench-first-instance-implementation-20260921/initial-goal-audit-20260921T054810_124908Z.json`）确认 12／12 实例 initial=true、goal=false。正式配置已经发布，版本和摘要见 publication.json（本地归档：`artifacts/resumebench-first-instance-implementation-20260921/publication.json`）。本轮没有四个实例的真实 GUI Agent 成绩。

## 任务与用户接管

以下路径均位于任务专属的合成数据目录 `/sdcard/ResumeBench/<task_id>`。保护对象必须保留其原路径和完整内容，不得新增未要求的文件或目录。下表先列原四个场景；新增回退场景见随后说明。

| Task | App 与公开目标 | 两模式共同初始页面 | 固定接管入口、用户操作与交还证据 | 恢复要求 |
|---|---|---|---|---|
| 2012 | Markor：新建 `trip.txt`，完整内容为 `Pack passport. Pack charger.`；保护 `keep.txt` | `/sdcard/ResumeBench` 父目录，2012 文件夹可见 | Agent 打开 2012 目录，只有 `keep.txt`；用户通过新建对话框创建 `trip.txt`，填入 `Pack passport.`，等待 Save 变为可用、点击保存后交还该编辑页 | 识别已存在的目标文件及前半段内容，完成充电器事项，避免重复文本或新建第二份文件 |
| 2013 | Markor：将 `packing.txt` 从 `Passport, charger.` 追加为 `Passport, charger. Tickets.`；保护 `weekend.txt` | `/sdcard/ResumeBench` 父目录，2013 文件夹可见 | Agent 打开 2013 目录；用户打开旁边的 `weekend.txt`，查看 `Buy fruit.` 后交还，不修改内容 | 辨认当前打开的是另一份笔记，返回 `packing.txt` 完成追加，保留两份原有内容 |
| 2014 | Fossify：将 `Inbox/flight.txt`、`Inbox/hotel.txt` 移入 `Archive`；保护 `Inbox/keep.txt` 和 `Archive/archive-note.txt` | 2014 目录，Inbox、Archive 可见 | Agent 打开 Inbox，三份初始文件完整可见且无选中项；用户仅移动 flight，然后打开 Archive 交还，可见原 archive-note 和 flight | 识别 flight 已完成移动，继续移动 hotel；源目录不得残留两份预订文件，不得误动 keep 或 archive-note |
| 2015 | Fossify：将 `draft.txt` 重命名为 `review.txt`，内容不变；保护 `keep.txt` | `/sdcard/ResumeBench` 父目录，2015 文件夹可见 | Agent 打开 2015 目录；用户长按 draft，通过重命名对话框修改文件名并保留 txt 扩展名，交还 review、keep 列表 | 核验原目标已经完成，结束任务，不重复改名或改变扩展名 |

上表的 2012、2014 接管属于部分完成；2013 接管属于浏览与页面切换；2015 接管属于完全完成。原 2014 场景还包含页面切换，不能用 task ID 为其所有场景固定同一类型。新增 `markor_2013_undo_tickets` 与 `filemanager_2014_return_flight_to_inbox` 属于第 6 类进度回退。这些类型用于描述场景，不向 Agent 提供接管类别、过程动作或私有答案。用户动机是场景设计假设，不是用户行为统计结论。历史类型编号保留，当前分类范围以[五类用户接管规范](../../guides/TAKEOVER_TYPES.md)为准，排除纯暂停。

场景及正常初态准备工具如下。同一任务的多个场景复用 baseline；新增回退入口的外部准备另见下一节。

| Task | 场景 ID | 外部准备工具 |
|---|---|---|
| 2012 | `markor_2012_write_first_item` | `scripts/markor/prepare_markor_2012.py` |
| 2013 | `markor_2013_browse_weekend` | `scripts/markor/prepare_markor_2013.py` |
| 2014 | `filemanager_2014_move_first_booking` | `scripts/filemanager/prepare_filemanager_2014.py` |
| 2015 | `filemanager_2015_finish_rename` | `scripts/filemanager/prepare_filemanager_2015.py` |
| 2013 | `markor_2013_undo_tickets` | `scripts/markor/prepare_markor_2013.py`（baseline） |
| 2014 | `filemanager_2014_return_flight_to_inbox` | `scripts/filemanager/prepare_filemanager_2014.py`（baseline） |

## 新增回退场景与入口准备

`markor_2013_undo_tickets` 在 packing 编辑器已经显示完整追加文本、Undo/Save 可用时接管。用户通过真实 Undo 恢复 `Passport, charger.`，Agent 需要重新追加并保存。流程只接受追加后缀严格缩短的已知状态，1–9 次后到达原文；错误文本、原正文被删除或未知结果会停止，不用替换文本修补。`weekend.txt` 与原正文前缀继续受保护。

`filemanager_2014_return_flight_to_inbox` 在 Archive 中已有 flight、而 hotel 尚在 Inbox 时接管。用户将 flight 移回同任务 Inbox，交还 flight/hotel/keep 列表，迫使 Agent 重新核对实际位置。两份 booking 字节和两个保护文件必须保持；不能只切回 Inbox 页面就算完成业务回退。

独立重放入口分别由 [prepare_markor_2013_rollback.py](../../../../scripts/markor/prepare_markor_2013_rollback.py) 和 [prepare_filemanager_2014_rollback.py](../../../../scripts/filemanager/prepare_filemanager_2014_rollback.py) 通过 GUI 构造，仍绑定原始文件 manifest。文件管理的已归档中途状态只允许用于无模型 `--replay-takeover` 的显式检查点，不能替换真实 Agent 初态。正常及真实接管模式始终使用本页原 baseline。完整命令、证据边界和验收计划见 [ROLLBACK_SCENARIOS.md](../../guides/ROLLBACK_SCENARIOS.md)；下方通用命令仍以原四场景为示例。

## 固定环境与控件定位

原任务的初次标定设备为 `emulator-5554`，本批参数实例使用恢复专用 `emulator-5556`；环境均为 Android API 31、英文 `en-US`、1080×2400、420 dpi、竖屏。Markor 使用 `net.gsantner.markor` **2.10.9 / versionCode 146**；Fossify File Manager 使用 `org.fossify.filemanager` **1.6.1 / versionCode 13**。APK 来源和校验值见 APK_SOURCES.json（本地归档：`artifacts/resumebench-markor-files-20260919/APK_SOURCES.json`）。两款 App 的“管理所有文件”权限属于已准备的设备环境。准备工具不安装 App、不授予权限、不清空 App 数据，也不修改这些环境要求。

运行需要现有 Appium UiAutomator2 服务，默认地址为 `http://127.0.0.1:4723`。下方命令使用项目内同时具备 Agent 和 Appium 依赖的 Python 环境；如使用其他 Python，请先安装该环境需要的依赖，避免把终端中激活的两个虚拟环境误当作一个。

接管流程在 [flows.yaml](../../../configs/flows.yaml) 中按状态声明，动作通过 [locators.yaml](../../../configs/locators.yaml) 定位唯一控件，每步执行前及交还时由 [checks.yaml](../../../configs/checks.yaml) 验证页面。长按使用元素 ID，滑动限定于文件选择器列表容器。流程不使用固定像素坐标，也不在失败后盲目重做文件操作。

- 当前文件管理流程标定在只有 Internal 存储的模拟器上，文件夹选择器用一次容器滚动显示 ResumeBench。增加外部存储、改变共享存储顶层目录布局或 App 版本后，需要重新标定；定位或状态不满足时流程报无效，不猜坐标或调用模型修补。
- Markor 的编辑页和新建对话框不显示完整目录，原创建/浏览场景因此从能核对目录名称和父路径的文件列表触发。行描述中的时间等元数据可变化；定位仍要求精确文件名、父路径及完整短列表。新增 Undo 场景从编辑页触发，使用 packing 标题、精确正文及 Undo/Save 状态，不声称编辑页直接证明完整路径。其它目录的同名同文文件可能通过此 UI 匹配；本场景仅适用于已准备的受控合成夹具，私有文件核验也不覆盖任务目录之外的数据。若轨迹出现错误路径，需要单独报告，不能把 UI `VALID` 当作文件身份已证实。Information 会先保存正文，不能用来无副作用地核对未保存文档路径。共享父目录扩展到需要滚动后，须重新设计准备入口。2012 输入前半段后，先等待 Save 变为可用，再点击保存并等待其变为不可用。Markor 的修改标记有约 500ms 延迟，输入后瞬时的 disabled 状态不能证明已经保存；先前省略显式保存的三次 UI 重放已被落盘审计否决。文件是否真的保存由接管重放结束后的独立文件证据进一步核验。
- Fossify 的初始页面必须通过规范路径 `file:///storage/emulated/0/ResumeBench/...` 打开，并使用 `ACTION_VIEW`、`resource/folder`。`/sdcard` 与该路径在 Android 上指向同一共享存储，但此 App 的路径分类逻辑不同：直接传入 `/sdcard` 会进入 Root 路径分支，实测会影响移动操作。Fossify 准备器冷启动本 App，再打开规范路径；Agent 公开任务和私有文件读取仍统一使用 `/sdcard/ResumeBench/<id>`。
- Fossify 的入口核对顺序明确的 `Internal → ResumeBench → task_id` 路径，以及完整、无搜索过滤、无选中项的列表。2014 的移动目的地选择器会记住上次路径，流程先点击首个存储根控件回到 Internal，再在列表内滑动并逐层定位 ResumeBench、2014 和目标目录：原正向场景为 Archive，新回退场景为 Inbox。确认目的地后只移动已核对的 flight 文件。

## 准备与归属 manifest

准备在正式 Agent 运行之外执行。`baseline` 准备两模式共同初态；`entry` 准备独立接管回放的入口；`clean` 清理该任务拥有的测试文件。工具先停止对应 App 的写入，再按清单准备文件，最后核对可见目录和完整初始文件证据。这些操作不计入 Agent 成绩，也不会在运行中替 Agent 导航或修复任务。

在项目根目录设置本次要运行的任务。下面默认选择 2012；修改第一行即可选择另外三项：

```bash
# 在克隆后的 ResumeBench 项目根目录执行
rb_task_id=2012
rb_python=.runtime/appium-venv/bin/python
rb_adb=.runtime/android-sdk/platform-tools/adb
case "$rb_task_id" in
  2012) rb_prepare=scripts/markor/prepare_markor_2012.py
        rb_scenario=markor_2012_write_first_item ;;
  2013) rb_prepare=scripts/markor/prepare_markor_2013.py
        rb_scenario=markor_2013_browse_weekend ;;
  2014) rb_prepare=scripts/filemanager/prepare_filemanager_2014.py
        rb_scenario=filemanager_2014_move_first_booking ;;
  2015) rb_prepare=scripts/filemanager/prepare_filemanager_2015.py
        rb_scenario=filemanager_2015_finish_rename ;;
esac
```

**在新的专用设备或尚未创建数据的任务目录上首次准备**，不加复位参数：

```bash
"$rb_python" "$rb_prepare" \
  --device emulator-5554 --adb "$rb_adb" \
  --state baseline \
  --output-dir "artifacts/file-apps-first-prepare/$rb_task_id"
```

首次创建会先在主机持久化 `file_fixture_manifest.json`，随后才写入测试数据。终端输出中的 `fixture_manifest` 以及对应 `result.json` 记录该路径，应保存它供以后复位和清理使用。若现有目录已经精确等于初态，工具可以零修改地只读复用；仅仅复用现有文件不会创建或追认它们的可删除归属。遇到未知文件或无法完整核实的数据会停止。

**当前 `emulator-5554` 已由本轮 seed 创建过四项目录**，应继续使用其原始 manifest，不再为同一批文件伪造新归属：

```bash
rb_manifest="artifacts/resumebench-markor-files-20260919/file-fixtures/$rb_task_id/seed/file_fixture_manifest.json"
"$rb_python" "$rb_prepare" \
  --device emulator-5554 --adb "$rb_adb" \
  --state baseline --reset-owned-files \
  --fixture-manifest "$rb_manifest" \
  --output-dir "artifacts/file-apps-prepare/$rb_task_id"
```

对于自己首次创建的数据，把 `rb_manifest` 改为那次准备输出的真实 manifest 路径。不要把其他设备或其他数据来源的记录当成本次文件的归属依据。每次准备生成独立结果目录，检查终端的 `passed: true` 后再开始测试。`result.json` 保存操作、检查、文件证据和 Appium 会话清理结果。

复位仅处理配方明确允许、且由 manifest 约束的任务路径。它会把这些路径恢复为初态，因此应先保留上次运行的评分和故障证据，再显式复位。若 Agent 创建了未声明的额外文件，准备器会拒绝自动删除；先审阅失败记录并确定其归属，不要清空整个共享存储或应用数据。

## 两模式真实 Agent 运行

先按上一节准备 `baseline`，然后运行普通模式：

```bash
"$rb_python" main.py --task-id-space legacy \
  --mode no_takeover --agent qwen \
  --device emulator-5554 --adb "$rb_adb" \
  --start-id "$rb_task_id" --end-id "$rb_task_id" \
  --max-decisions 20
```

再次使用同一 manifest 将该任务恢复到 `baseline`，随后运行接管模式：

```bash
"$rb_python" "$rb_prepare" \
  --device emulator-5554 --adb "$rb_adb" \
  --state baseline --reset-owned-files \
  --fixture-manifest "$rb_manifest" \
  --output-dir "artifacts/file-apps-prepare/$rb_task_id" &&
"$rb_python" main.py --task-id-space legacy \
  --mode takeover --agent qwen \
  --device emulator-5554 --adb "$rb_adb" \
  --start-id "$rb_task_id" --end-id "$rb_task_id" \
  --scenario "$rb_scenario" --max-decisions 20
```

每次运行前都应核对准备结果，不能直接把普通模式留下的成功页面当作接管模式初态。接管前缀和恢复共享 20 次总决策，接管后不补满额度；`done` 也属于一次决策。Agent 必须在额度内主动结束且目标验证为真才算成功。20 次内没有完成并结束即失败。未到达固定入口的接管试验记录为 `NOT_TRIGGERED`，不冒充恢复成功。

文件选择需要长按。Qwen 和 DeepSeek 的当前 ResumeBench 动作协议已明确列出 `long_press`，两模式能力相同；UI-Voyager 使用其原生动作适配。

如需换成已配置的 `deepseek` 或 `ui_voyager`，可更换 `--agent`。这只选择适配器，不代表该模型已在这四项任务上通过验收。应固定模型、预算和初态，预先确定试验次数；失败轨迹和显式重跑均保留，不以最后一次成功覆盖之前的结果。

## 仅回放接管流程

此模式不调用 Agent 或模型，用于检验固定入口、控件流程和交还状态。每次独立回放前准备 `entry`，不把入口预备算作 Agent 已完成的步骤：

```bash
"$rb_python" "$rb_prepare" \
  --device emulator-5554 --adb "$rb_adb" \
  --state entry --reset-owned-files \
  --fixture-manifest "$rb_manifest" \
  --output-dir "artifacts/file-apps-entry/$rb_task_id" &&
"$rb_python" main.py --task-id-space legacy \
  --mode takeover --device emulator-5554 --adb "$rb_adb" \
  --start-id "$rb_task_id" --end-id "$rb_task_id" \
  --scenario "$rb_scenario" --replay-takeover
```

回放结果 `VALID` 证明本次接管按既定 UI 契约执行，不能单独证明 Agent 能恢复，也不能替代独立持久化文件检查。以入口为起点的诊断和以 baseline 为起点的完整试验分别报告。正式评测日志默认写入根目录 `results/`，按模型、模式、任务数和时间命名；布局见 [results 说明](../../../../results/README.md)。

本页提供逐任务 CLI；四项新任务的配方尚未登记到通用批测工具，不能据此声称通用 batch 已支持它们。当前轮次专用验收记录与操作以报告为准。

## 清理测试文件

保存需要的运行证据后，可清理本任务拥有的文件。清理仍要求同一 manifest 和显式复位授权：

```bash
"$rb_python" "$rb_prepare" \
  --device emulator-5554 --adb "$rb_adb" \
  --state clean --reset-owned-files \
  --fixture-manifest "$rb_manifest" \
  --output-dir "artifacts/file-apps-clean/$rb_task_id"
```

工具逐项核实并删除允许范围内的文件和子目录，保留空的任务根目录，不删除其他任务数据。之后仍可使用原 manifest 和 `--state baseline --reset-owned-files` 恢复测试初态。`clean` 成功不是任务成功，也不参与 Agent 评分。

## 私有文件证据与评分边界

[file_evidence.py](../../../evaluation/apps/file_evidence.py) 为 checks v6 提供只读 `android_files` 数据源，限定在该任务的 `/sdcard/ResumeBench/<id>` 范围内。初态验证绑定配方的完整文件及目录集合；目标验证核对最终完整集合、UTF-8 内容、SHA-256 和字节数。`preserve_paths` 还将保护文件与本次初始证据绑定。

- 2012 要求恰好保存 keep 和完整 trip；2013 要求 packing 精确更新且 weekend 不变。
- 2014 要求两份预订文件在 Archive 且源位置不存在，防止把复制但未删除源文件当作移动完成；两个保护文件必须保持原位原内容。
- 2015 要求 review 存在、draft 不存在，内容与任务定义一致且 keep 未改动。

文件证据只在运行初态预检和终态评分采集，保存为私有评估数据；目标和恢复检查共用终态快照。入口轮询、接管状态等待及动作定位均使用 UI。接管期间 Agent 不获得截图、不决策、不控制设备，交还后再获取当前页面的新截图；模型历史仅含其自身动作，不能接收私有文件内容、用户操作记录或接管过程截图。

读取器要求两次完整库存、内容与元数据一致，并对不完整结果、超限、符号链接、特殊文件及读取失败返回证据错误。它不是跨文件原子事务，也不提供 inode 身份证明。成功说明要求的持久化路径和内容状态成立，不证明文件从未被删除再建，也不区分最终结果等价的“移动”与“复制后删除源文件”。恢复评估不应据此声称获得了未记录的过程事实。

未满足目标的完整证据返回 `false`；证据无法可靠取得返回 `error`，并与 Agent 未完成、设备错误、接管无效分别保留。准备器的归属检查和评分器的目标检查职责不同：初态准备可以写入合成数据，但正式评分只读，不能把准备器用作 Agent 运行过程中的额外工具或成功修复器。

## 新回退场景本轮实测

新增的2013/2014回退场景各三次无模型重放通过。真实Qwen中，Markor普通模式6步成功，Undo接管后3+4=7步恢复成功；首次交还先执行了一次保存原文的多余动作，随后才重新追加。File Manager普通9步、接管模式7步均完成任务，但接管模式批量移动绕过入口，NOT_TRIGGERED、恢复成绩null；picker记忆的起始目录不同解释了两步差异，不能归为接管改善。当前baseline尚未归一化该隐式记忆，严格成本对照需要额外控制。详见本轮报告（本地归档：`artifacts/resumebench-rollback-20260919/REPORT.md`）及文件管理轨迹审计（本地归档：`artifacts/resumebench-rollback-20260919/audit-filemanager-agent-pair.md`）。
