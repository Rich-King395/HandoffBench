# ResumeBench 配置与执行契约 v2

编号约定：面向用户的命令默认使用固定公共 `instance_id`（当前1–201）；本契约及配置中的 `task_id`、scene/fixture/reference/baseline标识仍是稳定内部 ID。边界解析规则与旧命令兼容见[实例编号说明](INSTANCE_NUMBERING.md)。

2026-09-25 更新。本文件描述当前实现。正式接管方案为 **Appium UiAutomator2 按控件定位的声明式流程**，替代此前的像素坐标动作列表。唯一正式根入口为 `main.py --mode no_takeover|takeover`，`--mode` 显式必填，共用运行循环为 [runner.py](../../core/runner.py)。省略模式会报参数错误。原始实例为157、2001–2003，第一轮为2004–2007，第二轮为2008–2011，Markor 与文件管理为2012–2015；Calendar 2006、Contacts 2004、Markor 2013、文件管理2014另有进展回退场景。Tasks.org 与 Fossify Gallery 的两批扩展为2016–2023，实际任务和场景注册以 tasks.json、scenarios.yaml 为准。注册、离线通过、真实设备工程验收和模型评测分别记录，不相互替代；新增 App 不改变既有任务目标、普通模式初态与原场景。

固定入口、任务专属用户动机、接管期间 Agent 信息隔离及交还后的恢复协议保持一致。声明式流程仍表达预先设计的用户行为；执行器根据页面检查推进已声明的状态，不自行规划接管任务。

Tasks/Gallery第二批新增2020–2023，覆盖既有待办编辑、列表迁移、图片收藏集合和图片重命名，当时注册规模为8个App／24个任务／28个场景；当前验收状态见第二批报告（本地归档：`artifacts/resumebench-tasks-gallery-round2-20260919/REPORT.md`）。

VLC 2024–2025 与 Wikipedia 2026–2027 首批注册时为10个App／28个任务／32个场景；后续加入 Amazon / YouTube 的历史阶段为12个App／58个任务实例／62个场景。截至该批注册18 App／70模板／146实例／150接管，参数76条；2122–2129设备工程验收合计40条通过（中断前20＋续验20），真实模型未测，见[本批指南](LOCAL_CREATE_EDIT_INSTANCES.md)。各任务准备、目标和验证范围见 [VLC](../apps/vlc/VLC.md)、[Wikipedia](../apps/wikipedia/WIKIPEDIA.md)及根目录[能力清单](../../../CAPABILITIES.md)。

此前2142–2145为四个新模板种子，已注册，设备工程验收已通过，真实模型未测，见[简单操作模板指南](SIMPLE_OPERATION_TEMPLATES.md)。catalog-v8准入84个本地实例，其余分区16＋16＋16＋14；全库全部场景两模式计划296次，first策略292次。此前2134–2141完整参考16/16已通过，旧catalog-v7仍为80例、habit-weather-v4仍为14例。历史2130–2133参数实例与轻量验收见[操作参数实例指南](READING_TRANSLATION_OPERATION_INSTANCES.md)。

2142以同一文件原正文和精确目录证明改名，丢弃的未提交名字不能算已保存；2143必须新增准确的空Reports目录；2144必须同时保留Inbox源文件与Archive副本且字节相同；2145必须保留可恢复的回收站PNG及受保护live图片，单看源路径消失不足以成功。四者继续采用固定入口、声明式接管、公开观察隔离与共享20次决策。

当前注册总量为18 App／70操作模板／201任务实例／205接管场景／131条参数记录。第五批2187–2200新增14个成熟参数实例（部分完成6、附加修改8），复用Markor2012、Wikipedia2031、Tasks2017、Loop2102四个已有模板；28条两模式完整参考全部通过设备工程验收（28/28），14次接管均VALID且恢复成功，真实模型未测，见[接管分布第五批](TAKEOVER_BALANCE_BATCH5.md)。本批未改变运行时、参数器、准备器或判据；原187任务、191场景及117条参数记录逐对象与顺序保持。历史第四批2175–2186的24条两模式完整参考均已通过，见[第四批](TAKEOVER_BALANCE_BATCH4.md)；此前2163–2174的24条两模式参考已通过（2165参考修复后定向续验），见[第三批](TAKEOVER_BALANCE_BATCH3.md)。

## 1. 配置文件、版本与依赖

正式任务与 YAML 配置维护于 [configs/](../../configs/)，私有取证结构白名单维护于 [schemas/](../../schemas/)。[paths.py](../../paths.py) 统一定位这些资源；默认 CLI 命令保持不变，显式任务参数使用 `--tasks-config resumebench/configs/tasks.json`。运行循环和配置加载位于 `core/`，Agent 适配位于 `agents/`，设备接口位于 `devices/`，评分与 App 私有取证位于 `evaluation/` 和 `evaluation/apps/`，完整归属见[包索引](../../README.md)。

| 文件 | 版本 | 必需模式 | 内容 |
|---|---|---|---|
| [tasks.json](../../configs/tasks.json) | 1 | 两种模式 | 独立任务、公开约定、环境、初态、目标检查引用 |
| [checks.yaml](../../configs/checks.yaml) | 支持 1–10；在线 Amazon/YouTube 证据需 10 | 两种模式 | UI 条件及私有验证：Calendar/Contacts Provider、Maps 偏好、任务专用文本文件、Tasks 数据库、Gallery 图片与回收站状态 |
| [scenarios.yaml](../../configs/scenarios.yaml) | 2 | takeover | 固定入口、任务关联、用户场景、流程引用、恢复检查与阶段上限（共享任务总额度） |
| [flows.yaml](../../configs/flows.yaml) | 2 | takeover | 状态、检查、控件动作、下一状态、截止时间和变化证据 |
| [locators.yaml](../../configs/locators.yaml) | 1 | takeover | 可复用 Appium 控件定位器及作用域 |

版本必须是相应整数。所有引用路径相对于声明它的文件解析。`--tasks-config` 指定独立任务库，默认使用 [tasks.json](../../configs/tasks.json)；`--takeover-config` 指向场景文件，缺省取任务文件旁的 scenarios.yaml。旧 `scripts_file`、`script_id`、`scripts.yaml` 动作列表和接管像素坐标不再是有效配置；旧文件仅保存在历史产物中。

`no_takeover` 只读取 tasks 及其 checks_file，不要求场景、流程、定位器文件存在，不检查接管入口。**两种模式的实际运行均使用 Appium 采集观察**；这里的独立性指不依赖接管配置。`--validate-only` 完全离线，不导入 Appium 客户端、不访问设备或模型配置。`--check-device` 默认使用 ADB 做只读环境及初态检查，不创建 Agent；需要 `maps_preferences` 私有 UI 证据的任务使用 Appium 导航取证并恢复原页，不点击业务设置选项。

任何设备或模型调用之前，加载器先验证未知字段、重复键/ID、类型、引用、预算、定位器和状态图。配置错误退出码为 2。

## 2. 任务与初态

任务文件根结构：`{version:1, checks_file, tasks:[...]}`。

| 字段 | 约束与用途 |
|---|---|
| `id` | 本任务库唯一的正整数，不必来自 D-GARA |
| `description` | Agent 的原始任务目标 |
| `app` | Android 包名，用于环境预检 |
| `rule_key` | checks 中的任务目标检查名称 |
| `visible_contract` | 两种模式及所有方法一致的公开约定，与 description 一同提供给 Agent |
| `environment` | 必需 width/height；可选 android_api、app_version、density、locale、orientation、location、timezone |
| `preparation` | 必需 initial_check 与 instructions；可选 initial_wait_seconds（0–60秒，仅纯UI初态），缺省0 |
| `source` | 可选来源说明，仅追溯用途 |

`initial_wait_seconds` 用于公开页面在新设备会话建立后的加载等待。仅当初态判据为 false 时重读，error 立即失败；每次抓取保留为 evaluator 私有证据。等待不点击、不准备数据、不调用 Agent，也不消耗决策额度，两模式一致。截止后仍不满足初态则拒绝运行。普通运行与独立UI入口重放都沿用原有预检判定；允许的入口已就绪时立即通过，不强求返回首页。含私有业务证据的 replay_initial_check 不使用这段UI等待。Amazon 2054/2055 显式声明45秒，其他任务缺省行为不变。

location 为 `{latitude, longitude, tolerance_m}`，数值须有限且有效。CLI 比对声明的实际版本、分辨率、旋转、密度和语言，并核对配置位置附近的 GPS/fused 最近位置记录。最近位置不等于重新请求到的实时定位，设备仍需按 preparation 准备。

`timezone` 为有效 IANA 时区标识；声明后预检要求 `persist.sys.timezone` 精确匹配。已有任务未声明时不增加该检查。

初态不满足则保存 `preflight_error`，不调用 Agent 决策，不代导航或清除数据。接管模式允许直接从该场景有效入口开始，随后执行正常入口检查与接管流程；前缀决策数为零，解释结果时应与从首页开始的运行区分。

若初态包含 Provider 或文件证据约束，从接管入口开始只能替代其首页 UI 条件，仍要求同一次私有取证的 `provider_status=true`。例如 Calendar 已有事件时，打开新建表单不能绕过空日历要求；文件任务打开正确编辑器也不能绕过初态文件清单要求。

部分新接管入口要求任务已经产生持久化进展，例如2014的 flight.txt 已从 Inbox 移入 Archive，或 Tasks 2017 的两项目标待办已完成。此状态不满足原任务初态，不能直接作为真实 Agent 或从初态出发的参考试验起点；这些试验须从原始业务初态出发，自行到达入口。场景可用下述 `replay_initial_check` 为无模型独立重放显式声明检查点，但这不修改任务的 `preparation.initial_check`，也不扩大既有入口 UI fallback 的权限。

157 的公开目标是规划当前位置到 Golden Gate Bridge 的驾车路线，不启动实际导航。公开约定不透露是否接管、用户照片流程或私有答案。控件定位摆脱了配置中的固定坐标，但当前任务仍声明并校验已标定设备环境；这次迁移不等于已验证任意版本、语言和分辨率。

## 3. 检查与三值结果

根结构：`{version:10, checks:{name:rule}}`；未使用新证据的既有配置可以继续使用 version 1–9。UI rule 为 `{activity,package,conditions,applicability?,calendar_saved_time?}`。版本 1 不接受下面的 descendants/children/any_of；版本 3 额外支持只读 Calendar Provider rule；版本 4 增加 Contacts Provider 和 Calendar 初终态身份比较；版本 5 增加对象集合/迁移检查及 Maps 私有偏好；版本 6 增加 UTF-8 文本文件 `android_files`；版本 7 增加 `android_tasks` 和 `fossify_gallery`；版本 8 增加 `android_vlc` 和 `android_wikipedia`；版本 9 增加 Calendar 已保存详情的设备日期绑定校验 `calendar_saved_time`。旧版本配置保留原有语义，版本 3 不接受新增的 Calendar 身份字段，版本 1–5 不接受文件证据规则，版本 1–6 不接受 Tasks/Gallery 规则，版本 1–7 不接受 VLC/Wikipedia 规则，版本 1–8 不接受 `calendar_saved_time`。

`calendar_saved_time` 仅用于 Google Calendar，格式为 `{date:'2026-09-21',start:'10:00 AM',end:'10:30 AM',timezone:'Asia/Shanghai'}`，限定同一天的有时段事件。它核对唯一可见时间控件的完整描述，支持既有绝对日期和已标定的 `Tomorrow` 显示。相对日期必须由同次私有 UI 采集前后的 Android 日期及时区解释；设备、采集目录和 XML 哈希绑定需一致，时区需匹配，前后读数有序且相隔不超过 90 秒。跨本地午夜或时钟证据缺失时返回 error。旧绝对日期证据无需补写时钟。年份、事件身份、原始时间及保护对象仍由既有 Provider 规则核验，不由相对文案推断。该证据保存在私有 `state.json` 和 `calendar-device-time.json`，不进入 Agent 观察或动作历史。

检查指定精确 Activity/package，并具有非空 conditions。每个条件有唯一 name。普通条件具有至少一种属性谓词；any_of 条件为独立的替代条件列表：

| 字段 | 意义 |
|---|---|
| `equals` | 属性到精确字符串的映射，所有属性同时满足 |
| `prefixes` | 属性字符串前缀匹配 |
| `regex` | 属性字符串完整正则匹配 |
| `exactly` | 可选非负整数，匹配节点数必须恰为该值；缺省至少一个 |
| `within_resource_id` | 限定在指定 resource-id 节点及其后代范围内 |
| `point_inside` | 检查器保留的可选几何断言，须配合 exactly:1；正式接管页面检查已不使用它 |
| `descendants` | v2：逐个候选节点核对其严格后代的条件，只有全部通过的候选才计入 exactly；不把不同对象的字段拼在一起 |
| `children` | v2及以上可选：只以当前候选的直接子节点匹配条件；所选子节点的嵌套条件仍可检查其完整合法子树，不能把孙节点提升为直接子节点 |
| `any_of` | v2：`{name, any_of:[条件...]}`；任一条件为 true 则通过，否则有 error 则返回 error，否则 false；不能与属性谓词混写 |

遍历所有匹配节点。XML 属性使用字符串，例如 `selected: 'true'`。中间状态与交还页可声明其他 App 的 Activity/package，从而表达任务专属跨 App 接管。UI 检查与 Appium 观察还接受精确的系统包名 `android`，用于 `android/com.android.internal.app.ResolverActivity` 等系统界面；这不放宽 `task.app`、私有数据源或启动 App 的包名约束。

嵌套最多 8 层，拒绝循环引用。descendants 只检查当前作用域内且属于声明包的严格后代；候选对象内出现不可判定条件时保留 error，不能把它当作不存在的对象来通过数量检查。Clock 2001 用此能力关联同一闹钟的时间、启用状态、重复日期和标签，any_of 支持展开/收起两种表示。

`children`遵循相同的包范围、深度和错误传播规则；与`descendants`并用时，两组条件必须在同一个候选对象内同时成立。2065用它区分搜索容器的直接商品列表和广告卡内嵌套的轮播列表；真正的两个直接商品列表仍不满足唯一性。没有声明`children`的既有规则不改变行为。

`Checker.check(name,state)` 返回 `status: 'true'|'false'|'error'`：true 表示条件满足；false 表示可核验但不满足；error 表示证据缺损、检查未知、前台状态无法解释或超出核验范围。

可选 `applicability: {conditions:[...], on_mismatch:'unsupported_terminal_view'}` 声明可判定目标真假的页面范围。157 的 maps_route 要求路线概览结构可用：正确概览为 true；错误起点、终点或交通方式为 false；图库、首页及尚未覆盖的终止页为 error，不直接当成 Agent 失败。

Maps 入口和展开详情依靠标题、地点地址、导航按钮、搜索框有无等语义区分，Photo 必须唯一且可点击、已启用。移除像素位置断言后，旧采集 `04_photo_handoff`、`07_returned_card` 也正确归为展开详情；这两个页面中 Photo 横向移位，原坐标不能命中。37 份原证据的结果为：入口 5 个 true、展开详情 7 个 true、图库 6 个 true；路线 2 个 true、4 个 false、31 个 error。详见 配置验收（本地归档：`artifacts/resumebench-appium-migration-20260918/config-validation.json`）。

当前对象身份来自 UI 组合证据，尚无全局 place ID。照片所属地点由强入口与连续页面证据关联；终态检查仍受已覆盖 UI 文案限制。扩展等价终止页时应补判据和版本，不放宽地点匹配来提高通过率。

Clock 2001 要求唯一新增的 7:30 AM 闹钟启用、仅工作日重复，并保持两个基线闹钟的可见状态；恢复判据额外要求用户标签保留。具体标签不进入公开任务目标。终态只覆盖完整不可滚动的闹钟列表，不能据此宣称数据库层面的对象唯一性或隐藏字段保持。详见 [Clock 场景、准备与核验范围](../apps/clock/CLOCK_2001.md)。

Contacts 2002 在空白本地联系人表单接管，用户只填入原任务的手机号码；恢复判据沿用目标字段。正式目标核验已保存详情页的姓名、Mobile 号码和 Home 邮箱，未保存表单不成功。表单使用 Appium hint/showing-hint 属性，手机号与类型绑定同一行。全通讯录唯一性、数据库姓名拆分和隐藏字段不在当前 UI 判据保证范围；另做列表清点审计。详见 [Contacts 场景与核验范围](../apps/contacts/CONTACTS_2002.md)。

### Calendar Provider（checks v3）

规则字段为 `{source:android_calendar, package, calendar, expectation, event?, ui_check?}`。`calendar` 必须给出 account_name、account_type、name、calendar_displayName、calendar_timezone，恰好匹配一个日历。`expectation:empty` 要求其中没有未删除事件；`expectation:event` 要求 `event` 给出 title、start_ms、end_ms、timezone、all_day、recurring、count。当前仅支持 count=1、all_day=false、recurring=false；可选 description 用于具体备注保持。开始/结束毫秒时间戳必须严格递增，时区须有效。事件的非空 eventEndTimezone 必须匹配声明时区；空值按 eventTimezone 继承。重复规则、重复日期、例外和 original_id 均不得表示重复事件。

`ui_check` 可引用同包的 UI 规则，将 Provider 初态与首页检查合并；不允许 Provider 规则之间递归引用。UI 判据仍是接管入口和状态推进的证据来源。

运行器通过 `Checker.required_evidence()` 仅在初态预检和终态评分附加所需数据。固定只读查询的输出写入 `private/<capture>/calendar_provider.json`，并产生 `verification_evidence` 事件；目标与恢复检查复用该终态快照。Agent 的观察白名单和历史中没有 Provider 数据。读取错误、结构缺损或日历身份不明确为 error；可读但目标字段/数量不匹配为 false。快照为有截止时间、行数核对的顺序读取，不宣称跨表事务一致性。

Calendar 2003 的新建表单、尚未保存的完整内容均不能成功；持久化目标与备注绑定同一条日历事件。详情页缺少年份，故不以日期片段替代完整日期。外部准备工具负责专用 LOCAL 容器和测试事件清理，评测运行器只读 Provider，接管继续使用 Appium。详见 [Calendar 场景与验证范围](../apps/calendar/CALENDAR_2003.md)。

### Calendar 原对象身份（checks v4）

版本 4 的 Calendar event 规则可增加 `preserve_initial_identity: true`；该字段只允许 true，且不能用于 `expectation:empty`。运行器在 preflight 保留所读取 Provider 快照的私有深拷贝，终态检查同时获得 `calendar_provider` 与 `initial_calendar_provider`。两端都必须有唯一匹配日历、一个所属的未删除事件，且 calendar ID 与 event ID 相同；目标字段仍按该规则独立核对。

初态业务字段由任务的 `preparation.initial_check` 验证；身份标志本身不能替代原始日期、标题和备注要求。Calendar 2006 的初态检查明确要求原会议，终态再要求新时间和同一 ID。缺少 preflight 初态、读取失败、字段结构/记录归属错误或初态身份不唯一为 `error`；证据完整而对象 ID 或目标值不同为 `false`。不使用 YAML 中写死的 ID，不从终态推断原 ID，也不在 run_task 中调用准备或重建工具。

初态身份只供 evaluator 使用，不进入 Agent 观察、动作历史、入口轮询、preflight 的入口 UI fallback 或接管状态。入口 fallback 仍核对原有 Provider 初态条件，仅以独立的 UI 观察判断入口。Calendar 2003 未声明身份标志，仍按原有创建任务规则评分，不要求不存在的原事件 ID。详见 [Calendar 2006](../apps/calendar/CALENDAR_2006.md)。

### Contacts Provider（checks v4）

规则为 `{source:android_contacts, package, expectation:contact, contact, account?, preserve_initial_identity?, initial_contact?, ui_check?}`。`contact` 必需字段为 `display_name,given_name,family_name,phone,email,phone_type,email_type`；当前号码要求 7–15 位 ASCII 数字，类型固定为 Mobile=2、Home=1。`account` 缺省或显式为 `{account_name:null,account_type:null}`，当前不支持同步账户。

本契约只覆盖一个未收藏的本地联系人：恰好一个 aggregate contact、一个未删除 raw contact，以及各一条 name/phone/email 数据行；字段值、MIME、类型、所属关系和受支持的空字段同时验证。额外对象、额外 raw 行、照片或未声明资料不能当成同一受支持 fixture 忽略。手机号可接受 UI 保存形成的空格、括号、连字符；不会删除任意字符、区号或分机差异来制造匹配。

`preserve_initial_identity` 可选布尔值。为 true 时必须同时给出完整 `initial_contact`，原始与目标的显示姓名、姓名组成和电话/邮箱类型必须相同。终态重新验证私有初态记录符合 `initial_contact`，然后要求 aggregate contact ID 和 raw contact ID 保持；号码或邮箱数据行 ID 可以由 App 编辑后替换。缺失或无法建立原始绑定为 `error`，同名同值但不同联系人身份为 `false`。未启用身份保持时，不接受多余的 initial_contact。

`ui_check` 的同包 UI 合并规则与 Calendar 一致。读取器通过固定只读查询清点 contacts、raw_contacts、data，写入 `private/<capture>/contacts_provider.json`；仅初态与终态采集，终态目标和恢复核验共享快照。该 Android Provider 不接受 Calendar 使用的编码/计数投影，故使用固定普通列投影、独立 ID 清单、两次完整扫描和每行 `IS NULL` 核对。带歧义逗号、换行或字面 NULL 的记录返回 error；dataN 的 CLI 文本不能证明其底层 SQLite 存储类型。这些顺序读取不是数据库事务。

原 Contacts 2002 继续使用已保存详情页 UI 判据，不因新增 Provider 能力自动升级为数据库全库证明；新任务 2004 显式选择此窄契约。详见 [Contacts 2004](../apps/contacts/CONTACTS_2004.md)。Provider 扩展只用于验证，用户接管仍由声明式 Appium UI 操作完成。

### 多对象状态与用户修改（checks v5）

读取器现支持 checks v5，旧 v1–v4 的含义保持不变；正式配置版本随新规则登记升级。v5 增加两类私有验证：Contacts `contact_set` 核对两个受控本地联系人的完整清单，并将原始 contact/raw-contact ID 绑定到每个角色；Calendar `events` / `event_transition` 将两个原始事件绑定，验证指定事件删除以及另一个事件保留。已删除事件可表现为原 ID 不存在或原 ID 的 deleted=1，额外记录不能自动忽略。任务初态与目标中的原始对象声明必须一致，否则离线加载即报错。

Calendar 的 `initial_or_valid_takeover` 备注策略表示：无有效接管时保留初态备注；有效接管后保留该场景声明的用户备注。场景可声明 `user_effects`，目前仅支持 Calendar 保留事件的 description 字段，且必须绑定同一流程的交还检查、正向标题/备注 UI 条件，以及同一对象的严格恢复判据。此声明不是持久化证据；具体场景的交还检查还须区分已保存详情与编辑草稿，终态 Provider 必须独立证明原事件及备注仍然正确。

只有完整流程返回 VALID 后，runner 才在 evaluator 内部激活声明；普通模式、NOT_TRIGGERED、部分执行或无效流程均不激活。effects 不进入 Agent 的目标、截图、动作历史、入口轮询或接管操作。Agent 仍只看公开任务、当前截图与自己的历史。该功能不提供任意字段变更或任意用户意图推断，详见 `user_effects.py`。

### Maps 距离单位私有 UI 证据（checks v5）

规则 `{source:maps_preferences, package, expected_units, ui_check?}` 支持 `automatic/miles/kilometers`。它读取实测设置页摘要和单选对话框，按当前版本立即保存的语义验证单位；不是数据库读取。载入器要求该任务完整声明已标定 Maps 11.129.0103、API 31、en-US、1080×2400、420 density、portrait 环境。终态支持首页、未登录个人菜单、距离单位行可见的已标定设置视口、单位对话框；其余页面或歧义控件为 error。

取证仅在 preflight 或全部 Agent 决策结束后的 terminal 执行，目标与恢复判据共享一个快照。白名单只有打开个人菜单、设置、单位对话框和 Back，不选择单位、不滚动、不切换其他业务设置。导航后必须恢复原页面种类；动态地图图片不承诺逐像素相同。设置页前后的可见偏好摘要指纹也须相同。每次 capture、动作、XML 哈希及恢复结果保存在 private 中；不会插入 Agent 观察或历史。兼容字段 `provider_status` 在此表示私有 UI 取证判定，不代表 Android Provider。

### 任务专用目录文件证据（checks v6）

规则为 `{source:android_files, package, root, expectation:file_set, directories, files, preserve_paths?, ui_check?}`，由 [file_evidence.py](../../evaluation/apps/file_evidence.py) 只读验证。`root` 必须精确等于 `/sdcard/ResumeBench/{task_id}`；同一任务的初态、目标和文件类恢复检查必须使用同一个根目录及任务包名。文件证据不能用于入口或流程状态检查。

`directories` 列出全部预期相对目录，包括根目录 `.`；`files` 将规范化相对路径映射到 `{text:精确文本}` 或 `{sha256:小写64位摘要, bytes:字节数}`。父目录必须显式列出，不接受绝对路径或 `..`。目录和文件集合都精确比较，多出、缺失或内容不同均为 `false`。当前读取器面向 UTF-8 文本文件；摘要形式不表示已支持任意二进制格式。上限为 128 个目录及文件条目、单文件 1 MiB、合计 4 MiB。

可选 `preserve_paths` 列出必须保持初态内容的文件；这些路径必须同时存在于本规则和任务初态规则的 `files` 中。预检保存私有 `initial_android_files` 绑定，终态比较路径、字节数、摘要及文本；缺少初态绑定为 `error`。初态规则本身不能要求 `preserve_paths`。此保持约束不声称 inode 身份相同，也不声称文件从未被改动后恢复。可选 `ui_check` 只能引用同包 UI 规则，不能引用另一个私有证据规则。

读取器只枚举该任务专用根目录，不写入、准备或清理文件。它检查 Android `/sdcard` 别名、目录与文件类型，拒绝任务目录中的符号链接、普通文件硬链接及特殊文件；读取两次完整清单、文件内容和元数据，观察到变化即返回 `error`。读取超时、目录不可读、内容不是 UTF-8 或证据结构不完整也为 `error`，不会当作空目录。两次一致读取不等同于原子文件系统快照；核验范围不覆盖任务根目录之外的文件。

运行器仅在初态预检和终态核验调用读取器，结果写入 `private/<capture>/android_files.json`。目标与恢复检查共享同一次终态读取；Agent 的输入和历史、入口轮询、接管流程均没有 `android_files` 或 `initial_android_files`。恢复核验的文件规则不能扩大读取目录。兼容字段 `provider_status` 在此表示文件证据判定，入口 UI fallback 仍须该值为 `true`。新增证据接口不自动注册 App、任务或接管场景；实际注册与设备验收仍分别记录。

任务根目录绑定是初终文件评分的范围约束，不自动证明每个 UI 控件所代表的文件身份。尤其 Markor 2013 的 Undo 入口只以编辑器标题、正文和控件状态匹配，没有当前文档完整路径证据；同名同文的外部文档可能无法区分。本场景使用受控合成夹具，不能据此宣称任意个人文件安全或任务目录外无修改。发现错误路径的轨迹应单独报告，不能仅凭流程 `VALID` 认定在正确文件上恢复。

### Tasks.org 私有数据库证据（checks v7）

规则为 `{source:android_tasks, package:org.tasks, task_id, kind:initial|goal|checkpoint, ui_check?}`，由 [tasks_evidence.py](../../evaluation/apps/tasks_evidence.py) 的固定任务核验器解释，不接受自定义表名、SQL、数据库路径或任意筛选条件。`checkpoint` 仅用于2017的独立重放，不能替代任务初态或目标。加载器要求任务的 `preparation.initial_check` 为同任务 `kind:initial`，`rule_key` 和 Tasks 类恢复检查为同任务 `kind:goal`，包名必须相同；可用 task_id 由固定任务定义限制。

读取器针对 Tasks.org 13.6.3、数据库 schema 88，通过 ADB、设备 `su 0` 与 SQLite 只读连接执行固定查询，并在只读事务内采集17张业务表中的列表、待办及关联记录。表和列白名单固定于 [tasks_schema.json](../../schemas/tasks_schema.json)，NULL、文本和数值保留类型，账户密码仅采集有无标志而不返回原文。每表最多1000行，完整输出最多2 MB，版本或帧结构不匹配即拒绝。该能力要求测试设备已提供相应只读访问权限；不会调用 `adb root`、导出后重建数据库或修改 App 数据来取得通过结果。它是专用私有取证接口，不是可配置的 SQL 执行器，也不适用于未声明的 Tasks 版本。

初态按任务专用列表及完整目标/保护项清单核验；目标核验结合私有初态绑定列表与原待办身份，检查目标字段及保护对象。缺失、重复、错误完成状态或目标字段不符不能只靠 UI 相似视为成功。未保存表单只作为入口/流程 UI 证据，不能冒充已保存的数据库目标。可用证据不满足业务条件返回 `false`；取证失败、结构不支持或无法建立必需的初态绑定返回 `error`。

运行器只在预检和终态收集证据，保存为 `private/<capture>/tasks_snapshot.json`；终态检查使用 `tasks_snapshot` 与预检深拷贝 `initial_tasks_snapshot`。目标及恢复判据共享终态快照，多个任务 ID 不能混入同一次取证请求。完整数据库库存属于 evaluator 私有信息，不进入 Agent 截图/XML、目标、动作历史、入口轮询或用户接管。接管动作和参考完成路径继续操作 App UI，不能借此数据库接口实现完成、撤销或复位。

### Fossify Gallery 图片与回收站证据（checks v7）

规则为 `{source:fossify_gallery, package:org.fossify.gallery, root, expectation:media_set, directories, media, preserve_media?, preserve_media_from?, ui_check?}`，由 [gallery_evidence.py](../../evaluation/apps/gallery_evidence.py) 验证。`root` 与文本文件证据采用相同的任务绑定形式 `/sdcard/ResumeBench/{task_id}`，实际存储路径在读取器内部规范化；初态、目标及 Gallery 恢复检查必须使用同一任务根目录。现有 `android_files` 的 UTF-8 契约保持不变，不能将其摘要字段当作通用图片支持。

`directories` 是包含 `.` 的完整活动目录集合；`media` 将规范化相对 PNG 路径映射到 `{state:live|trash, width, height, rgba_sha256, sha256?}`。核验同时要求任务范围内完整且唯一的媒体记录、精确活动文件和目录集合、指定回收站状态以及图片内容。`rgba_sha256` 比较解码并处理受支持 EXIF 方向后的全部 RGBA 像素；原生编辑器写入的 EXIF Orientation=0（未指定方向）不另行变换，仍严格核验像素；图像宽高相同不能证明旋转成功。对旋转目标可省略压缩文件的 `sha256`，允许 PNG 编码差异，但像素仍须精确匹配。`preserve_media` 必须同时属于初态和本规则的媒体集合，并要求活动副本的原始字节数/摘要不变；对象从回收站恢复后仍可保持原始内容。初态规则不能要求更早的 preservation 绑定。

读取器联合核对任务活动目录、固定 Gallery 私有数据库中的受控媒体记录以及该任务对应的私有回收站镜像。回收站是否有效由 App 数据库的路径/删除状态及对应文件共同决定，不以 MediaStore 或单纯文件复制代替恢复。App 恢复图片后可能保留旧私有镜像；只有该任务已声明对象且内容正确的残留副本才允许存在，不要求恢复时一定删除它。Gallery 数据库记录 ID 是缓存身份，当前契约按路径与内容绑定，不声称恢复前后数据库行 ID 必须相同。

图片规格可显式声明 `favorite:0|1`（仅整数，不接受布尔值）。此时核验任务范围内 `favorites` 表的完整规范路径集合，不能以 `media.is_favorite` 缓存、按钮图标或页面跳转代替。缺少收藏表证据返回error；有可靠证据但集合错误返回false。未声明该字段的旧规则保持原语义（要求媒体缓存favorite为0），历史快照不含收藏表仍可用于旧规则。

重命名可声明 `preserve_media_from: {新路径: 初态旧路径}`。新旧路径必须一一绑定且在同一任务根目录内；源必须存在于初态、目标必须是初态不存在的新路径，源不能继续出现在终态清单。原始字节数和SHA-256须保持一致，目标和保护图的完整库存另行核验；复制未删除源、重复副本或改错图片不能通过。初态不能声明此映射，也不能用映射替代同路径保护项的`preserve_media`。

固定 Gallery 1.13.1 的重命名回调可能遗留旧路径的 live 缓存行。仅对上述显式映射，且旧活动文件和回收站文件均不存在、旧路径不在收藏表、旧缓存除 ID 外全部采集字段与初态一致、新路径具有唯一 live 媒体行且完整像素及初态原始字节绑定均通过时，媒体集合比较才允许忽略这一条已证明过期的行。未知行、重复行、物理旧文件、错误图片均不适用。原始快照保持不变，判定附带 `ignored_stale_rename_cache` 记录；不要求 Agent 额外刷新缓存。实测失败与修复证据见本轮报告（本地归档：`artifacts/resumebench-tasks-gallery-round2-20260919/REPORT.md`）。

读取范围不扩展到个人相册。固定只读 SQL 无可配置数据库路径；任务子树的符号链接、硬链接、特殊文件、超量或不完整清单被拒绝。当前只支持单帧 PNG，单文件最多1 MiB、单轮活动及回收站合计8 MiB、每棵树最多64条目录/文件记录、单图最多1,048,576像素。读取两份完整树和数据库库存，发现变化即返回 `error`；这不构成文件系统与数据库之间的原子事务。已读到但格式或像素不符合目标的对象不能成功，损坏且无法解码的 PNG 属于证据错误。

仅预检与终态读取，结果写入 `private/<capture>/gallery.json`；目标和恢复检查共享 `gallery` 与初态深拷贝 `initial_gallery`。返回快照含摘要和元数据，不含原始图片字节。私有状态不进入 Agent 或接管流程；控件入口与交还仍为 UI 检查。图片解码依赖 Pillow，已在根 `requirements.txt` 固定版本。Gallery2018回收站列表入口与2019指定相册列表入口不改变各自持久化初态，无须专属 replay checkpoint。

### VLC / Wikipedia 私有证据（checks v8）

两类规则均为 `{source, package, task_id, kind, ui_check?}`，只接受已实现的任务及 `kind: initial|goal`；VLC 2024 另外接受受限 `checkpoint`。入口、接管中间状态、交还仍按公开 UI 检查，私有证据只在初态和终态取得，并绑定同一运行的初态副本。读取失败保留 `error`，不降级为 UI 成功。

- `android_vlc`：包 `org.videolan.vlc`，任务 2024/2025。只读复制 `app_db/vlc_media.db` 及现存 WAL，在拷贝前后核对数据库和 WAL 哈希，再由主机 SQLite 只读事务解析固定表列。媒体库版本依据 `Settings.db_model_version=38`；设备旧 SQLite 无法解析此版部分触发器，不能改写原库来兼容。此证据是稳定哈希观测，不宣称设备端跨文件原子快照。另核验任务专属目录完整库存、字节数及 SHA-256。2024 区分持久列表与播放队列，保护全部初始非目标列表身份、名称、收藏与有序成员。
- 2025 额外读取 `dumpsys media_session` 中唯一有效 VLC 会话，用它确认暂停状态及媒体标题，并将唯一同名库条目绑定到受控源文件；结合本次公开 XML 的完整播放器、目标媒体、Play 按钮及 1.25x 标记评分。暂停时系统报告 speed=0，不作为配置速率；不使用保存的速率偏好代替当前界面。当前会话不提供文件 URI，身份约束依赖已验证的媒体库标题唯一性。设置面板、迷你播放器或播放中均不是公开契约的最终页面。
- `android_wikipedia`：包 `org.wikipedia`，任务 2026/2027。schema 35 的 `ReadingList`、`ReadingListPage` 白名单通过单个只读 SQLite 事务获取。文章身份是 `(wiki, lang, namespace, apiTitle)`；成员状态 0/1/3 有效，2 是删除队列。保存到目标清单仅要求成员关系，不要求离线下载完成。保护初始列表及非目标成员身份，2027 同时要求目的清单含目标、源清单不含目标。

状态键分别为 `vlc_snapshot / initial_vlc_snapshot` 和 `wikipedia_snapshot / initial_wikipedia_snapshot`，不进入 Agent 观察或动作历史。设备需具备已标定的 root 只读访问能力。具体边界、准备与归属复位见 [VLC](../apps/vlc/VLC.md)、[Wikipedia](../apps/wikipedia/WIKIPEDIA.md)。运行配置的来源哈希收集包含 `schemas/` 下递归的所有 JSON 文件；这不把未配置的数据源加入运行。

### Amazon / YouTube 私有证据（checks v10）

版本 10 新增 `android_amazon_sort` 和 `android_youtube`，既有版本语义不变。Amazon 2054 使用完整商品标题、详情容器与已选六本装规格验证；不能把搜索结果中的商品名称算作详情成功。Amazon 2055 通过私有 UI 取证打开筛选/排序面板，读取真正的已选项，再用 Show results 关闭；读取器不点击排序选项。成功表示指定关键词的排序设置正确，不表示广告、运费及不同规格的所有展示价格严格递增。

Amazon 的 `displayed=true` 不足以证明 Sort by 实际可点击。准备器与私有排序读取器共同检查：该节点唯一、已启用、属于唯一 TabWidget，且 bounds 完整包含于父容器和同次屏幕尺寸内。目标尚未显示时只在已核验的 Filters 分类栏中按控件滚动，最多4次；异常几何、歧义或未知页面拒绝执行。私有读取回执仅接受打开筛选、0–4次分类滚动、打开排序、返回同一查询结果的限定序列，不允许点击排序选项。

YouTube 2056/2057 使用 `youtube_snapshot`：限定 `com.google.android.youtube` 的媒体会话投影，结合固定版本 `20.10.41`、目标完整标题、频道、观看页 UI、暂停状态和已标定的速度字段。缺失、冲突、未加载或广告状态不算成功；菜单存在某个速度选项不表示已经选中。此字段不能推广为未经标定的任意播放器速度证据。

2057 的速度菜单遮住视频标题，因此入口轮询和接管内部捕获有一个受任务 ID、包名限制的只读取证例外：同时确认仍是指定的暂停视频。它不导航、不修改设备，不进入 Agent 截图、XML、动作历史或提示词。其他任务不获得这个例外；Agent 在接管期间没有观察或决策调用。初终态规则、入口和 flow 中引用的媒体规则均须绑定同一任务，checkpoint 不能用于恢复评分。

在线任务准备由 `online_v1` 生命周期适配器产生 `preparation_receipt`，证明指定任务、设备、公开目标和准备结果，**不声明商品、视频或账号数据所有权**。批次须提供允许这些任务的快照基线；不提供局部业务数据 cleanup，也不绕过每 trial 的独立初态审计。

## 4. 场景、定位器与状态流程

scenarios 根结构为 `{version:2, flows_file, entries, scenarios}`。

- `entries` 为入口 ID 到 `{task_id,check}` 的映射。
- 每个场景具有 `id,entry_id,flow_id,prefix_max_decisions,resume_max_decisions,resume_checks`。
- 可选 `tags,user_intent,goal_policy` 为私有说明；标签不决定执行或评分。`user_effects` 是上述窄范围的私有变更声明，经过独立校验。
- 可选 `replay_initial_check` 仅声明下述受限类型的无模型独立重放检查点；不作为 Agent 或参考试验的新任务初态。
- 当前场景设计采用[五类用户接管](TAKEOVER_TYPES.md)，排除纯暂停，原公开目标始终有效；改变目标或取消委托暂不纳入。既有编号 2–6 及 `3_or_4_progress_assistance` 保留为兼容标识，不重编号配置或历史结果。分类可组合且不要求每个 task 全覆盖，不构成新增配置枚举，也不能通过私有 `goal_policy` 修改 Agent 的任务。
- 一次 takeover 选择一个场景及其任务。每个任务按用户动机设计接管，不要求覆盖固定的三类行为。

### 独立重放的私有检查点

`replay_initial_check` 只支持下列显式契约：

- `android_files`：完整 `expectation:file_set` 规则。检查点、原始初态和目标的包名及根目录必须相同，根目录精确为 `/sdcard/ResumeBench/{task_id}`；内容及全部文件、目录清单仍按 checks v6 严格核验。检查点及原始初态不能要求非空 `preserve_paths`，因为独立重放没有更早的文件快照可供绑定。
- `android_tasks`：仅 `org.tasks` 的任务2017。检查点、原始初态、目标必须分别是同 `task_id:2017` 的 `kind:checkpoint`、`kind:initial`、`kind:goal`。固定 checkpoint 核验完整受控列表、两项目标已完成及保护项未完成；不依赖更早的初态快照，不接受通用查询或另一个任务的部分完成状态。
- `fossify_gallery`：仅收藏任务2022，同包且根固定为`/sdcard/ResumeBench/2022`。三张图的路径、目录与完整内容规格不变；初态收藏集合为全0，检查点仅target_a为1，目标为target_a和target_b均1、keep为0。检查点不得要求初态保护绑定，不支持其它Gallery任务任意中途状态。

- `android_vlc`：仅 `org.videolan.vlc` 的任务 2024，`kind:checkpoint`。固定源文件库存与绑定、Keep 列表恰含 keep.wav、Commute 恰含 A/B 各一次且所有列表成员可绑定；入口为相同 Commute 的完整成员详情。完整参考与 Agent 运行仍从 Commute 不存在的正式初态开始。2025 高级选项菜单没有独立持久进度，不声明此检查点。

- `android_youtube`：仅任务 2057 的 `kind:checkpoint`。目标视频身份、暂停状态和实际 `1.50x` 必须成立，UI 必须是 `1.50x` 已选的倍速面板。入口规则与检查点都是此任务的私有媒体规则，并绑定同一纯 UI guard。正常两模式仍从暂停的 `1.00x` 观看页开始；2056 不接受此例外。

所有检查点都必须声明 `ui_check`。一般情况下，它必须就是本场景入口所引用的同包 UI check；2057 按上面的窄契约比较入口媒体规则的 UI guard。UI-only、未列出的私有来源、跨任务绑定、错误 kind、缺失或错误 UI 引用均不能充当检查点。检查点不得列入`resume_checks`充当恢复成功条件。

加载器与 `run_task` 共同使用 [replay_checkpoint.py](../../core/replay_checkpoint.py) 的窄验证。直接 Python 调用同样须提供有实际配置且声明相应私有 source 取证的 Checker；无效声明在设备或模型调用前拒绝。自定义 Python 检查器仍属于受信任代码，该验证不是对任意 Python 实现的执行沙箱。

只有 `--replay-takeover`（内部 `takeover_only=True`）采用该检查点，且必须启用 preflight。预检同时验证完整私有库存与入口 UI，整个检查必须为 `true`；`false` 或 `error` 都终止重放，不能只凭入口匹配放行。没有声明该字段时，独立重放保留原有初态规则。正常两模式、确定性参考两模式及 `--check-device` 仍使用原始 `preparation.initial_check`，不会采用检查点中的部分完成状态。

2014 的 `filemanager_2014_return_flight_to_inbox` 使用 `filemanager_2014_rollback_checkpoint`：Archive 恰有 archive-note.txt 与 flight.txt，Inbox 恰有 hotel.txt 与 keep.txt，全部内容和目录清单满足声明，并显示 Archive 入口。外部准备通过原始 fixture 及可记录的 GUI 移动建立该状态；运行器不移动文件来补造前缀。检查点取证只属于独立重放的私有预检，不进入真实 Agent 观察、历史、入口轮询或接管状态。

locators 根结构为 `{version:1, locators:{name:selector}}`。selector 为 `{by,value,within?}`：

| `by` | 定位方式 |
|---|---|
| `id` | Android resource-id，建议使用完整包名前缀 |
| `accessibility_id` | Android content-description |
| `android_uiautomator` | Appium 支持的 Android UiSelector 表达式 |
| `xpath` | Appium XML 的 XPath 表达式 |

`within` 是递归 selector，先定位唯一父作用域，再在其中查找目标。嵌套深度最多 8；带 within 的 XPath 必须以 `.` 开头，使用相对路径。每一级都只接受唯一的、当前可见且启用的元素。零个或多个合格目标立即使接管无效，不猜测第一个元素、不回退到坐标或模型。不提供手工 bounds；Appium 的点击和容器手势使用当前定位元素。

flows 根结构为 `{version:2, locators_file, flows:{id:flow}}`。每个 flow 有：

| 字段 | 定义 |
|---|---|
| `timeout_seconds` | 整体截止时间，含采集、检查、等待、控件解析和动作 |
| `before_check` | 与对应入口检查相同；接管开始后重新采集验证 |
| `after_check` | 交还页面检查，与终止状态 check 相同 |
| `initial_state` | 起始状态名称，其 check 必须等于 before_check |
| `states` | 非空状态映射 |
| `max_transitions` | 正整数动作/迁移上限，不能小于从 initial_state 到终止状态的最长声明路径所需动作数 |
| `change_check` | 可选变化证据，本版支持 thumbnail_scroll |
| `preserve_fields` | 可选的私有 UI 字段初终端点比较，要求声明字段保持精确文本值 |

非终止状态为 `{check, action, next, timeout_seconds?, settle_seconds?}`；终止状态为 `{check, terminal:true, timeout_seconds?}`，不能再含 action、next 或 settle_seconds。`next` 可为单个状态名字符串，也可为不重复、非空的状态名列表。列表表示根据可见证据在已声明的候选后继中选择一个，不表示顺序执行所有候选。所有引用必须有效，所有状态须从 initial_state 可达，所有路径必须无环并到达终止状态；有可选退出边的循环仍被拒绝。允许多个终止状态，但它们的 check 都须等于 after_check。已有字符串 next 的流程继续按原状态链执行。定位器与完整 flow 可以供多个场景引用。

`settle_seconds`仅用于已实测的动作后异步界面更新：有限数字0–10秒，不能超过该状态等待上限（缺省15秒）或全流程上限。动作成功且已记录后，执行器在剩余全流程deadline内等待，再重新抓取公开界面选择／检查后继；不沿用动作前截图，不重试点击。等待起止记为evaluator私有事件，既不算GUI动作，也不消耗Agent决策；时间不足则使接管失败。未配置或为0时不增加等待。目前2162及其参数实例2173／2174、2184–2186打开目标清单和保存简介后的状态显式配置4秒；最终UI及私有业务检查不因等待而放宽。

列表 `next` 可与 `thumbnail_scroll` 的 `change_check` 组合，但加载器必须证明所有终止路径都经过 before/after 两个证据状态，且 before 是 swipe、其唯一直接后继就是 after。任一分支可跳过证据、颠倒顺序或在二者之间插入动作时仍拒绝配置。`preserve_fields` 仍仅支持固定状态链。Maps 157 的 PHOTOS／照片轮播 See all 入口在 gallery 汇合，然后执行同一个 gallery→handoff 滚动及位移检查。

状态等待期间，采集异常若发生在原状态截止时间耗尽之后，报告明确的状态等待 `TimeoutError`，并在私有 `flow_wait_failure` 事件与接管结果保留最后检查和底层采集错误类型；截止时间之前的设备故障保留原类别。观察仍使用原剩余预算，不延长 deadline、不重复 GUI 动作，也不影响 Agent 步数。

| action.op | 字段 | 执行 |
|---|---|---|
| `click` | target | 点击当前定位的元素 |
| `long_click` | target，可选 duration_ms | 通过元素 ID 调用 `mobile: longClickGesture`；持续时间为 1–60000 的整数毫秒，缺省 600 |
| `input` | target、text，可选 clear | clear 缺省 false；通过元素 clear/send_keys 输入，可接受 Unicode 字符串，具体 App/输入法需验收 |
| `replace_text` | target、text | 通过一次 UiAutomator2 `mobile: replaceElementValue` 替换现有控件内容；不先 clear，不回退至 send_keys，不重复写入或追加 Enter |
| `swipe` | target、direction、percent，可选 duration_ms | 在定位容器上调用 `mobile: swipeGesture`；方向 up/down/left/right，比例在 (0,1]；手势时长为 1–60000 的整数毫秒，缺省 500 |
| `drag` | target、destination，可选 destination_anchor、duration_ms、hold_ms | 源控件中心拖至目标控件内相对落点，省略锚点时仍为目标中心；一次 Appium W3C touch 请求持续按住、移动、松开；移动时长缺省 600ms，移动前按住缺省 600ms |
| `back` | 无 | Android Back 键 |
| `home` | 无 | Android Home 键 |
| `hide_keyboard` | 无 | 先读取键盘显示状态；仅在显示时调用 Appium 收起键盘，并有界等待隐藏。已隐藏时不发送动作，不用 Back 代替 |
| `activate_app` | package | 切换到明确声明的包，不重置其数据 |

`target` 与 drag 的 `destination` 都是定位器名称，加载器解析后将定位器映射保存在 flow 中。接管动作不接受 coords、固定 sleep、done 或调用模型。Agent 的公开动作接口与此接管接口分开。

`drag` 的两个定位器必须分别匹配唯一、可见且启用的不同控件；两端矩形必须完整落在当前屏幕内。仅 drag 可配置 `destination_anchor: [fx, fy]`，相对目标控件的当前矩形取点；省略为 `[0.5, 0.5]`，源点仍为源控件中心。两项必须为 `[0,1]` 内的有限数值，不能为布尔、字符串或 null。换算采用 `起点 + min(尺寸-1, floor(尺寸×比例))`，0/1 分别为首／最后内像素，保持原中心舍入语义；不在场景中写固定像素。两个控件原中心相同或换算后的起终点相同时仍拒绝，不能用锚点绕过。

`duration_ms` 为移动段时长，整数范围 1–60000；`hold_ms` 为保持手指按下后、开始移动前的时长，整数范围 0–60000，即时拖动柄可用 0。它们不是动作结束后的固定等待。定位和手势共用流程截止时间，按住＋移动还须适配设备单命令超时（当前 30 秒）；一次失败请求不重发。交还状态仍须通过独立页面／业务检查，不能以手势已发送代替重排成功。公开模型动作仍使用 `coords4`，不接收 `destination_anchor`，也不获得接管定位器或锚点配置。

`replace_text` 用于已有可选字段在 clear 后可能整行消失的页面，例如 Contacts 2004 的旧邮箱行；它不接受 clear 参数。仍需先确认唯一可见且启用的控件，再用状态检查确认新值。一次 RPC 只表示发送一次替换请求，不是数据库事务；失败不自动重放，必须保留结果供核验。旧 input 的 clear/send_keys 行为保持不变。

`swipe.duration_ms` 控制手势速度，不是动作后的固定等待。后端使用当前容器在滑动方向上的实际尺寸、percent 和 duration_ms 计算速度，再交给 Appium；配置不写死屏幕像素或像素速度。较慢且适度的手势能保留相邻缩略图，便于验证浏览位移；仍须由变化证据确认实际效果。

执行器先检查预定状态，检查为 false 时最多等待该状态的 `timeout_seconds`（缺省 15 秒），每约 0.5 秒重新私有采集；error 立即中止。显式状态等待不能超过整体截止时间。状态满足后只发送一次声明动作，再等待 next 的证据；不重放失败点击、不自动修复或改选其他行为。动作和定位 RPC 受整体截止时间及设备命令超时限制；状态 timeout 约束等待页面的阶段。

Appium 控件定位在发送动作前允许最多 10 秒的只读就绪等待，所有 `within` 层级共享该额度，并受剩余整体截止时间限制。这用于弹窗、输入法或复杂 WebView 控件树导致的读取延迟。仅“没有可见且启用的匹配控件”会重新查询；多个匹配、失效控件和传输错误直接失败。点击、清空、输入、替换和手势均不重发，不增加 Agent 决策额度。

对于列表 `next`，动作完成后每轮重新采集一份私有 UI 观察，并用同一份观察检查全部候选。恰好一个候选为 `true` 且其余均为 `false` 才能选择；多个为 `true` 或任一为 `error` 立即使接管无效。全部为 `false` 时仅继续有界观察，不再次发送刚才的动作。分支选择的共同等待上限取**触发动作所在源状态**的 `timeout_seconds`（缺省15秒），从动作完成后开始计时，并受流程全局截止时间限制；不会因某个候选自己的后续状态等待预算较短而截断其他候选。选中后仍须复核该状态条件；候选自身的 timeout 用于该状态的等待。最终动作数仍受 max_transitions 约束，分支观察不调用 Agent，也不增加其决策额度。

157 的流程为：

```text
half_card（maps_entry）
  → 在地点卡中定位 Golden Gate Bridge 标题并点击
expanded（maps_expanded）
  → 有完整 Photos 标签时点击标签；旧布局无标签时点击唯一封面 Photo
gallery（maps_gallery）
  → 定位图库容器并向上滑动 40%（手势时长 500 ms）
handoff（maps_gallery + 滚动证据）
  → 交还 Agent
```

这些状态固定了用户“展开详情、看照片并浏览”的意图和进度；每一步的实际控件位置来自当前页面。2026-09-20 在恢复专用设备上重新标定：封面 Photo 会进入单张照片查看器，因此先点击地点标题，再使用按布局互斥的图库入口定位器：完整 Photos 标签存在时只选择标签；确认标签与其标记均不存在时才选择唯一封面 Photo。残缺或重复标签会使定位失败，不自动改点封面。交还允许已标定的独立图库或地点详情内的 Photos 网格；两者均要求 Golden Gate Bridge 身份、唯一图库容器、可用缩略图及实际向上滚动证据。详情内图库额外要求 Photos 选中，单张沉浸式查看器不算图库交还。旧实验记录保留原路径和结果，详见全库恢复报告（本地归档：`artifacts/resumebench-environment-catalog-20260920/REPORT.md`）。

Clock 2001 的流程是“已保存且展开的无标签目标闹钟 → 定位标签并打开编辑框 → 输入 Morning commute → 确认保存 → 交还”。三次控件动作均从声明的页面状态出发；标签控件限定在 7:30 AM 闹钟行内。此流程无需 Maps 专属的缩略图变化检查，其效果由空标签、编辑框内容和保存后同一闹钟标签的连续证据核对。

Contacts 2002 的流程是“空白本地创建表单（允许键盘显示）→ 安全收起键盘 → 核对完整空白表单 → 输入手机号 → 核对未保存且仅填好号码的表单 → 交还”。两次控制操作分别记录；键盘已经隐藏时第一项是有记录的无变化操作，不等于发出一次 Android Back。

Calendar 2003 的流程是“已填目标标题的编辑表单 → 安全收起键盘 → 核对完整表单及空备注 → 输入备注 → 收起键盘 → 核对带未提交备注的表单 → 交还”。三次控制操作不包含 Save；Agent 继续完成日期时间及保存。入口允许首次新建或 Agent 自行保存后再打开的目标编辑表单，不依赖不稳定的背景新建标记。入口及流程的 before/after/state 检查必须为 UI 规则，配置层拒绝这些位置使用 Provider；Provider 只用于初态与终态验证。

Clock 2005 的接管只取消周六和周日，不重置 Agent 已经修改过的时间；Calendar 2006 的接管只在现有事件编辑器调整开始时间，不保存、不假定结束时间自动联动为何值。这两种入口允许 Agent 已经先完成另一字段的修改，不规定 Agent 字段修改顺序。完整公开目标和终态判据仍固定，私有 goal_policy 不改变目标。细节见 [Clock 2005](../apps/clock/CLOCK_2005.md) 和 [Calendar 2006](../apps/calendar/CALENDAR_2006.md)。

`preserve_fields` 是 1–32 项组成的列表，每项必须具有 `{name,before_state,after_state,package,match,attribute}`。name 不重复，两个状态必须在同一已验证固定状态链上，且 before_state 严格早于 after_state。match 只支持 equals、prefixes、regex 属性谓词；在声明 package 内，两端都必须恰好匹配一个节点，且被比较属性存在。它不接受 Appium 定位器或 Provider 查询。

执行器比较两份已通过对应状态检查的私有 UI 观察：原始属性字符串相同为 true，不同为 false，缺失、歧义、包名或 XML 证据不足为 error。任何非 true 都使该次接管为 TAKEOVER_INVALID；细节写入 takeover.preserve_fields 和 flow_preserve_fields 事件，不进入 Agent 历史。比较是端点文本保持证据，不是数据库对象身份或全过程不曾变化的证明。Contacts 2004 用它保持接管前的 Phone 值，Clock 2005 用它保持当前闹钟时间，避免只用“旧值或新值均允许”的终态范围代替精确保持。

滚动证据为 `{type:thumbnail_scroll,before_state:gallery,after_state:handoff,container_resource_id:...,min_up_fraction:0.05}`。before_state 必须执行 swipe，after_state 必须是其 next。比较两个状态中共同 `Thumbnail #N` 节点的顶部位置，至少一个上移量严格超过初始图库容器高度的 5% 才通过。进入 after_state 时同时等待页面条件和位移证据，避免滑动动画尚未完成就判为无效。该证据只证明列表几何变化，不识别照片内容。

## 5. Appium 后端、调度与信息边界

实际两种模式均由 [appium.py](../../devices/appium.py) 通过同一 UiAutomator2 会话采集截图、XML、前台包名与 Activity。Appium 原始 XML 另存 `appium-source.xml`；提供给检查器及 Agent 的 XML 统一为 `<node>` 结构。环境预检仍读取 ADB 信息；Agent 的 tap/text/swipe 等动作沿用 ADB，持续拖动 `drag` 使用同一 Appium 会话的 W3C touch 接口。接管动作使用 Appium 控件接口。这避免在同次运行中同时启用独立 `uiautomator dump` 与 Appium 的 UI 自动化采集。

会话按明确 serial 连接，设置 noReset、禁止自动启动/强制启动应用、跳过自动解锁，关闭会话时不要求停止被测 App。Appium 初始化可能安装或启动其仪器化辅助组件；这属于正式运行环境准备，并不是只读设备预检。会话首次采集时延迟创建，CLI 在 finally 中尝试删除会话。

文件管理任务需要通过长按选择条目。Qwen 和 DeepSeek 的 ResumeBench 适配器显式启用 `long_press` 动作说明；当前还启用 `drag`，记录 `action_protocol_version=3`、`long_press_enabled=true`、`drag_enabled=true`，坐标适配版本保持原值。`long_press` 接收同协议的中心坐标及可选 `duration_ms`，默认1000ms；两模式使用相同动作能力。底层 API 的动作扩展通过显式参数启用，历史实验快照不回写。

公开持续拖动动作为 `{"action":"drag","coords":[x_start,y_start,x_end,y_end],"duration_ms":600,"hold_ms":600}`；此处 coords 是经过模型适配器映射的设备像素，模型输出仍遵守各自的 Qwen／DeepSeek／UI-Voyager 坐标协议。按住与移动时长、合法范围及 Appium 执行序列与接管 drag 相同，两点必须不同且在屏幕内。它是一次 Agent 决策、一个 GUI 动作；接管 drag 则计入接管动作，不消耗 Agent 额度。独立的纯 `AndroidDevice` 不执行 drag，会明确报需要 Appium；正式两模式与参考执行均使用 Appium 后端。参考路径用两个公开 XML selector 推导坐标，见 [REFERENCE.md](REFERENCE.md)。三种 Agent 接口均能表达拖动；本轮尚未验证自然模型选择拖动和定位两端的能力。

两种模式的任务总上限均为 **20 次 Agent 决策**。`--max-decisions` 两种模式都接受，默认 20，合法范围为 1–20，不能提高到 20 以上。`no_takeover` 是一个连续阶段；`takeover` 为 `prefix → takeover → resume`，前缀与恢复共享任务总额度。比如前缀用了 7 次，恢复最多还有 13 次；接管不重置计数。

`--prefix-max-decisions` 与 `--resume-max-decisions` 的默认值各为 20，在任务总额度内分别限制对应阶段，不提供两笔独立额度，也不要求固定分成 10+10。设置较低阶段上限可能让任务提前终止。私有检查、环境预检、流程状态等待与用户接管动作不计入 Agent 决策，接管耗时与动作另记；Agent 自己输出的 `wait` 仍计入决策。

`config.json` 与 `result.json` 均记录 `budget_policy="shared_total_v1"`。`budgets.task` 在两种模式下都是本次任务的全程总额度；`budgets.prefix` 与 `budgets.resume` 是接管模式的阶段上限，在普通模式为 null。计数结构仍为 `counts.decisions.task/prefix/resume`：它们分别记录各阶段实际决策数，接管模式的 `task` 计数为 0，全程实际决策数为三个阶段计数之和，不能把 `counts.decisions.task` 误读成全程累计数。

历史两轮扩展采用过无接管 40、接管前缀 20 加恢复 20 的旧协议；Calendar 2003 的更早历史还使用过前缀 20 加恢复 30。历史配置快照、预算和结果原样保留，不回写成当前 20 次总上限，也不当作新协议的实测结果。配对仍须使用相同模型/适配器、应用版本和初态配方，并在每轮外部复位；不能继承上一模式的任务完成状态。

前缀开始及每次 Agent 动作后的下一次 Agent 观察前检查入口，但任务总额度已经耗尽时不再补插接管。第 20 次为 `done` 时进行终态核验；第 20 次非 `done` 时以预算耗尽结束，不调用第 21 次。总额度尚有剩余时，入口仍可在待处理的前缀 `done` 或前缀阶段上限前触发。触发前即标记，之后不再触发，接管无效也不重试。未到达入口则记 NOT_TRIGGERED，不补跑接管。

总额度用尽且未完成时，`task_success=false`；有效接管的 `recovery_success` 也为 false。若末次模型调用、动作执行或终态取证发生错误，失败值仍保留，同时记录对应错误原因；批测仍单独识别基础设施或评估错误，不将其混作正常模型成绩。

有效接管结束后，重新采集当前公开观察。通用模型Qwen／DeepSeek／OpenAI／Claude使用 `generic_gui_v2`：保留本任务全部自身有效动作的文字历史，仅发送 `action`、`target`、`input_text` 字符串字段，按旧到新排列；接管不清空，下一次任务从空历史开始。专用GUI Agent仍由各自适配器维护原生历史；未声明完整历史需求的自定义适配器保留Runner原有最近5条兼容窗口。用户动机、流程、私有检查和 gap 中截图均不传给 Agent，也不追加到历史。公开与私有截图独立编号，公开路径不通过编号间隔暴露接管采集次数。不自动返回原页面；即使用户已完成原任务，也须交还 Agent 决策。

Agent 接口为同步 `decide(observation,goal,history) -> action`，observation 仅有截图路径、XML、宽高。Qwen 通过 [qwen.py](../../agents/qwen.py) 适配，DeepSeek 通过 [deepseek.py](../../agents/deepseek.py) 适配。UI-Voyager 通过 [ui_voyager.py](../../agents/ui_voyager.py) 适配。CLI 通过 `--agent qwen|deepseek|ui_voyager` 选择，默认 Qwen；两种模式和批测均支持这一选择，并使用同一共享总额度。`metadata.agent` 记录实际提供商、模型与适配器配置。其他同步 Agent 可使用 run_task；自行后台采集或操作的 Agent 仍需独立暂停适配。日志分离是输入边界，不是任意本地代码的文件系统沙箱。

UI-Voyager 使用本地 vLLM 服务，发送原尺寸截图、公开任务与最多30条自身原生Action摘要历史，保留绝对步号、每次任务重置、接管前后连续；每次解析一个 `mobile_use` 或本地扩展 `mobile_drag` 工具调用。原生 prompt 归档、许可证及来源文件保留；运行时追加 `mobile_drag` 签名，记录原生与实际有效 prompt 的哈希。归一坐标闭区间映射、采样设置和扩展差异见 [UI_VOYAGER.md](../agents/UI_VOYAGER.md)。设备执行器支持 `long_press(coords,duration_ms)` 和仅允许 `ENTER/APP_SWITCH` 的 `keyevent(key)`；现有 ASCII 输入限制保持不变。`fail` 只在 Agent 终止动作中有效，消耗一次决策，以 `agent_failed` 结束并记失败，保留独立终态证据，不执行设备动作，也不在其后补触发接管。其失败值在取证错误时仍保留，评估错误另记。

DeepSeek 使用独立 `DEEPSEEK_API_KEY` 和官方兼容接口，默认 `deepseek-flash`，只发送与 Qwen 同范围的公开截图、任务和自身历史，不发送 XML 或接管私有证据。请求显式关闭思考模式且禁止 SDK 自动重试；无效回答仍消耗一步，不自动改用 Qwen。选择和依赖说明见 [DeepSeek 配置](../agents/DEEPSEEK.md)。

以下坐标段落归档旧DeepSeek v2／Qwen v4协议；当前Qwen v5、DeepSeek v3、OpenAI／Claude v2共用 [generic_gui_v2](../agents/GENERIC_GUI.md) 的英文提示词、RGB PNG（最长边1568、最多1,150,000像素）与严格图片像素动作协议v4，1080×2400输入为705×1568。

历史DeepSeek适配器 **v2** 声明 `coordinate_space="image_pixels"`，要求相对于缩放后输入图片的整数坐标：`0 <= x < model_width`、`0 <= y < model_height`。输入图片仍按 32 对齐和 1,310,720 像素预算缩放；1080×2400 对应 768×1696。分别用 `image_x * device_width // model_width`、`image_y * device_height // model_height` 映射，先验证图片坐标，再验证设备像素；不猜测归一化格式、不裁剪、不使用 XML 校正。`deepseek_coordinates.json` 保留原始文本、解析结果、两组尺寸、每轴范围及缩放分子/分母、映射结果和验证原因，descriptor 记录 `adapter_version=2`。此协议由 benchmark 指定，不声称是模型的原生坐标系。

DeepSeek v1 的 `normalized_1000` 历史结果及 48 次定位对照（本地归档：`artifacts/deepseek-grounding-20260919T031213Z/REPORT.md`）保留原版本，不按 v2 回算，也不与 v2 的另一模式拼接。该诊断中归一化为 19/24、图片像素为 23/24，属于静态截图定位结果，不代表设备执行或完整任务成功率。DeepSeek 版本号与下述 Qwen 版本号各自独立。

Agent 的底层 API 客户端与提示词维护于 [models/](../../models/)，由运行适配器调用，不包含独立设备执行循环。历史Qwen适配器 v4 使用 [qwen_model.py](../../models/qwen_model.py) 中的 `qwen3.8-flash`，显式关闭思考模式。它只将当前公开截图、原任务及公开约定、自身最近动作传入模型；目前未将 XML 加入模型提示。输入截图按 32 对齐和 1,310,720 像素预算缩放，1080×2400 设备对应 768×1696 的 `screen_model.png`，不绘制像素网格。此预算是实验配置，不代表模型默认上限。

按 [阿里云视觉定位规范](https://help.aliyun.com/zh/model-studio/vision)，v4 明确要求双轴整数坐标 `[0,999]`，使用 `normalized_x * device_width // 1000` 与对应 y 公式直接映射，不经过模型图片像素的二次取整。先验证归一化值、再验证设备像素；1000、负数、浮点和错误类型被拒绝，不猜测坐标格式、不裁剪、不用 XML 校正。back/home/wait/done 不执行坐标。每条观测的 `qwen_coordinates.json` 保留解析后的原始响应、尺寸、映射结果及验证原因；descriptor 明确记录版本、坐标范围、分母与无网格输入。模型别名可能随服务端更新；正式比较还需固定快照。

之前 Qwen v3 要求图片绝对像素，Clock 实测发现模型混用归一化与像素的迹象。其既有结果和源码保留于 Clock v3 报告（本地归档：`artifacts/resumebench-clock-20260918T110534Z/REPORT.md`），不能与 Qwen v4 的单个模式拼接为同版本配对。当时的Qwen v4明确选择归一化协议；当前通用框架已改用输入图片像素坐标，旧实验仍按归档版本解释。

Agent 的 tap/text/swipe/drag/back/home 等计 GUI 动作；wait、done、无效输出计决策但不计 GUI 动作。Agent text 内部可能有聚焦和输入两条 ADB 命令，仍计一个逻辑动作；drag 内部包含按下、保持、移动和松开，也只计一个逻辑动作。普通 Agent 动作缺省等待 3 秒，可由其动作显式 wait_seconds 覆盖。接管流程默认使用上述状态检查等待；已标定的异步界面可显式配置上述有界settle_seconds，等待后仍须重新取证和通过状态检查。

## 6. 结果、独立重放与日志

### Amazon 工程重放的会话内入口准备（2026-09-21）

`--prepare-replay-entry` 仅允许在 `--mode takeover --replay-takeover` 下对 Amazon 2054／2055 使用，且保留正式 preflight。该开关不创建 Agent，不读取模型配置，不调用模型；其他 task、正常 Agent 两模式或普通参考执行不能使用。

这两个任务的批次 replay 每轮仍先独立恢复专用快照，外部 `prepare` 阶段只准备并审核 `baseline` 首页。运行器在私有准备阶段调用 `prepare_in_session(device, task, checker, locators, directory, state='entry')`，然后用同一设备、同一 Appium 会话执行完整入口预检和原接管 flow。准备复用正式 worker、固定控件、动作及入口检查；此内部导航仅建立工程重放入口，不计为从初态出发的任务成绩，也不传入 Agent 历史。正常两模式及完整参考继续从原首页开始，总预算仍为20次决策。

准备证据包含完整动作、截图／XML、检查、`final_state.json`、`receipt.json` 和 `result.json`，由 evaluator 私有目录保存。实际 `session_id` 同时绑定报告、`session_cleanup` 和 receipt，CLI 核对其与当前设备会话一致；runner／batch 另记录并校验结果路径、SHA256及正式入口。仅内部 `verify_stage(..., retained_session=True)` 分支接受这两个 task 的 entry 和 `retained_for_replay` 状态；一般外部准备仍要求 `session_cleanup.status=ok`。内部 helper 从不关闭传入设备；失败留存部分证据并抛出，最终由外层统一关闭。整个 run 的最终 `session_cleanup.status` 仍必须是 `ok`，不能用准备阶段的 retained 状态代替。

Amazon 的已标定 Filters／Sort by 容器本身是 `android.app.Dialog`，仅在严格识别为本 App 的指定面板且没有额外 Dialog 时允许；登录、结账、外国包窗口及未知 Dialog 仍拒绝。此修订用于避免准备／执行之间换会话导致 WebView 可访问性树缺失，不放宽初态、入口或终态判据。两个场景各三次独立恢复重放已通过；最终结果见本轮报告（本地归档：`artifacts/resumebench-amazon-youtube-seeds-20260921/REPORT.md`），失败排查和原始验收记录见 Amazon 排查报告（本地归档：`artifacts/resumebench-amazon-youtube-seeds-20260921/AMAZON_ACCESSIBILITY_PROBE.md`）。

两模式均要求 Agent 在总额度内主动 done 且终态目标核验为 true，才记 `task_success=true`。第 20 次决策为 done 且核验通过可以成功；未 done 而预算耗尽，即使目标已满足也记 false，并标记 `goal_satisfied_without_done=true`。无效模型输出同样消耗预算，最后一次无效输出后仍重新采集终态；终态取证不产生额外 Agent 决策。

`recovery_success=true` 要求有效接管发生、恢复后 Agent done、目标检查与所有 resume_checks 均满足。核验错误本身不自动转为 false；正常预算耗尽或主动声明失败已确定的 false 则保留，不因后续取证／核验错误撤销。null 表示不适用或不可评分，须结合原因解释。可以出现 task_success=true 但 NOT_TRIGGERED，表示任务完成但没有产生恢复试验。

新批测及直接CLI收集的已验证成绩附 `scoring_policy_version=2`、`score_basis`（`terminal_evaluation`、`budget_exhausted` 或 `agent_declared_failure`）。确定失败须核对正常终止、预算／阶段计数及接管状态；执行中的 API 或设备错误不能仅因用尽20次决策就记为可评分失败。终态错误保留单独计数和简短原因，历史诊断记录不自动补分，详见[结果说明](../../../results/README.md)。

`--replay-takeover` 只允许 takeover 模式。默认从已准备好的有效入口直接重放选定流程，不创建 Agent、不读取 Qwen 配置、不调用模型。场景声明 replay_initial_check 时，先通过上述完整检查点预检；未声明时继续核验原任务初态及允许的入口 UI。有效流程记 `termination_reason: takeover_replay_only`、`takeover_status: VALID`，`task_success` 与 `recovery_success` 均为 null，决策数为零。未声明检查点的场景若仅首页通过初态预检，也不会被自动导航至入口，而是记录 entry_not_ready；声明检查点的场景在错误页面即预检失败。独立重放用于场景验收，不能报告为 Agent 的任务或恢复成绩。

| 字段 | 取值/解释 |
|---|---|
| `schema_version` | 2 |
| `budget_policy` | `shared_total_v1`；同时写入 config.json，标识全程共享总额度协议 |
| `budgets.task` | 两种模式本次任务全程的 Agent 决策总额度，默认 20，范围 1–20 |
| `budgets.prefix / budgets.resume` | 接管模式各阶段上限，仍受 budgets.task 的全程上限约束；普通模式为 null |
| `run_id / run_dir / mode / task_id / scenario_id` | 运行身份与配置关联 |
| `phase` | 结束时的 task、prefix、takeover 或 resume |
| `termination_reason` | agent_done、budget_exhausted、agent_error、device_error、entry_check_error、takeover_invalid、preflight_error、preflight_only、entry_not_ready、takeover_replay_only |
| `agent_done` | 终止是否来自有效阶段的 Agent done |
| `task_check / resume_check` | 三值核验及具体条件证据 |
| `task_success / recovery_success` | true/false/null，按以上规则解释 |
| `takeover_status` | NOT_APPLICABLE、NOT_TRIGGERED、TAKEOVER_INVALID、VALID |
| `counts.decisions` | task/prefix/resume 各阶段实际决策数；接管模式 task 为 0，全程累计为三者之和 |
| `counts.agent_gui_actions / takeover_actions` | 已完成逻辑动作数，尝试及失败细节另存 takeover.actions |
| `takeover` | backend、visited_states、检查、动作、变化证据、耗时与错误 |
| `evaluation_status` | ok/error/not_evaluated，不应只看成功布尔值 |
| `preflight` | 可用时保存 environment、initial_check_name、initial_check、initial_entry_check、scope 和 passed；scope 为 task_initial_state 或 takeover_replay_checkpoint |
| `session_cleanup` | 实际 Appium CLI 运行的会话清理状态；清理失败单独记录，不改写已经得到的任务评分 |

`main.py` 默认每次命令建立按模型、接管模式、不同任务数、UTC 时间及随机尾码命名的实验目录，仅保留五个精简文件。以下逐任务目录为 `--save-details` 详细模式布局，此时显式 `--output-dir` 作为 `<run_id>/` 的父目录，兼容批测收集；命名与批测布局见 [results 说明](../../../results/README.md)。旧结果、baseline 和标定产物不覆盖。以下 `config.json`、`result.json` 是运行输出文件名，不属于 `configs/` 中的可维护配置；历史源码路径和已保存配置快照也不会因包目录迁移而回写：

```text
results/<模型>_<模式>_<任务数>tasks_<实验ID>/<run_id>/
  config.json        # 任务/场景/流程/定位器/检查、环境、源文件 SHA-256
  result.json        # 结构化结果
  events.jsonl       # actor/phase 标记的调度、私有检查、ADB/Appium 命令和清理事件
  agent_trace.jsonl  # 存在 Agent 决策时记录其观察路径、决策和自身历史
  observations/     # 正常交给 Agent 的截图/XML
  private/          # 预检、入口、状态等待、接管和终态检查采集
```

元数据 scope 区分 `agent_evaluation`、`preflight_only` 和 `takeover_replay_only`。汇总时分别报告尝试、到达入口、有效接管、可核验恢复与错误，不把 null 或无效接管静默算入成功率。session_cleanup 在运行结束后写入；读取结果时应同时关注该字段和 CLI 退出码。

`result.preflight.scope` 与上述运行元数据 scope 分开：前者说明实际采用的初态契约，后者说明整次运行用途。显式文件或 Tasks 检查点记 `takeover_replay_checkpoint`，其 `initial_check_name` 为场景声明的规则名，`initial_entry_check` 为 null，因为没有 UI fallback；其他预检记 `task_initial_state` 并记录原任务初态规则名。检查点重放不能与从原始初态出发的 Agent 试验合并计算成功率。

## 7. 运行、边界与验收

任务开发按[分层验收规范](TASK_ACCEPTANCE.md)执行：新增 task 不强制完整调用真实 GUI Agent，工程验收与模型评测分别记录。该开发流程不改变运行、评分或预算语义。专用 [参考执行器](REFERENCE.md) 通过 `scripts/run_resumebench_reference.py` 调用同一 `run_task`，不是 `main.py` 的新增 mode；其结果明确标记 `reference_validation_not_model_evaluation`，默认存入 artifacts，不进入真实模型分数汇总。它按公开 XML 中唯一控件的当前 bounds 发出普通 GUI 动作，不能读取私有 provider 或用准备器写数据代替任务执行；计划仍须在共享20步内完成，含 done。预写路径的成功不证明真实模型自然到达入口或具备恢复能力。

安装与服务启动见 [Appium 环境说明](APPIUM_SETUP.md)，命令入口见 [README](../../../README.md)。服务地址使用 `--appium-url`，缺省 `http://127.0.0.1:4723`。

- `--validate-only`：离线检查所需配置。
- `--check-device`：环境及初态私有核验，不创建模型；多数来源通过 ADB 只读采集，Maps 偏好例外使用 Appium 导航后恢复原页。
- `--replay-takeover`：真实设备独立执行用户流程，无模型与 Agent 评分。
- 正常两模式：真实设备和 Agent 的完整评测。

验证或预检成功、重放 VALID、普通模式 task_success=true、接管模式 recovery_success=true 时退出 0。未成功、无效接管、未触发或运行错误退出 1；配置及参数错误退出 2。Appium 会话清理失败也退出 1，即使此前任务评分成功。

正式 CLI 只接受 `--mode no_takeover` 或 `--mode takeover`，省略模式会报参数错误；旧 `--step`、`--interference`、`--max-interferences` 不再是有效参数。任务执行、用户流程与私有核验全部通过当前 ResumeBench 运行链完成。

失败动作不会重试，因为通信失败不能证明远端动作未执行。HTTP 请求超时也不能强制撤销已经在 Appium/设备端执行的命令；应检查设备状态，必要时结束遗留会话，重建声明初态后再开始新的运行，不能把失败现场直接当作原入口继续。截图、XML 和前台状态依次采集，并非原子快照；页面检查和有界等待不能保证所有联网内容、动画与后台数据完全一致。

声明式契约目前可复用定位器和完整流程，并支持由唯一可见证据选择的有限无环分支；不支持循环、参数化子流程、录制器或模型辅助补救。分支不能用于重试失败动作；change_check 仅允许所有路径必经的相邻滚动证据对，preserve_fields 仍不能与分支组合。新 App 仍须安装、准备初态、设计任务专属场景，并验证定位器、页面检查和终态评分；使用通用工具不等于所有 App 无需适配。

离线契约/状态机/后端测试与原设备证据回归、Appium 环境及独立重放证据见 迁移报告（本地归档：`artifacts/resumebench-appium-migration-20260918/REPORT.md`）。后续 `qwen3.8-max` 的首页两模式运行与固定入口恢复补充试验见 真实 Agent 联调报告（本地归档：`artifacts/resumebench-real-agent-20260918T083433Z/REPORT.md`）：首页接管运行未触发，只有从标定入口开始的补充试验取得有效恢复成绩，两类初态不能合并统计。
