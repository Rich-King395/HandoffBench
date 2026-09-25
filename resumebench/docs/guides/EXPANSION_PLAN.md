# ResumeBench：简单规则化任务与参数实例拓展计划

当前新增2130–2133为ReadEra／Translate各两个操作参数实例：全库18 App／66模板／134实例／138接管，设备工程验收单批8/8通过；使用轻量8条完整参考，真实模型未测。具体任务与命令见[本批指南](READING_TRANSLATION_OPERATION_INSTANCES.md)。以下历史批次保留原范围与成绩。

> **当前计划（2026-09-24）**：用户已决定固定现有18个App，后续只拓展任务。执行顺序与候选见 [固定App后的任务拓展计划](EXISTING_APP_TASK_PLAN.md)：首批8个创建／编辑参数实例2122–2129已注册、设备工程验收合计40条通过（中断前20＋续验20）、真实模型未测；第二批12例中的四例已注册，另外8例仍为候选，少量新模板另行标定。当前注册为134实例／66模板／138场景，参数记录68条；见[本批指南](LOCAL_CREATE_EDIT_INSTANCES.md)。下文保留历史批次与当时路线，其中新增App建议不再属于当前实施计划。

**历史批2118–2121四个参数实例已正式注册，设备工程验收单批20/20通过，真实模型未测。** Loop复用创建／改名习惯，Breezy Weather复用温度单位／App主题设置，各增加2实例及2个接管，模板数不增加。该批完成时18 App／66模板／122实例／126场景，参数记录56条；两App各4模板／6实例／6场景。新 `habit-weather-v3` 已通过公共环境晋级，准入2102–2105、2110–2113、2118–2121共12例，复用原不可变cold快照；旧v1/v2不扩容。2080条旧配置记录、52条旧参数记录及23份旧基线manifest保持，0模型调用。 见[本批任务与命令](HABIT_WEATHER_INSTANCES.md)及本轮报告（本地归档：`artifacts/resumebench-habit-weather-instances-20260924/REPORT.md`）。

**上一轮2110–2113（2026-09-24）：** Loop新增归档／删除习惯，Breezy新增移除城市／App深色模式，四个独立模板各配一例及专属接管，已注册、设备工程验收单批20/20通过，冷启动持久性检查4/4通过、真实模型未测、0模型调用。该批完成时18 App／66模板／114实例／118场景，参数记录48条不变；habit-weather-v2公共环境晋级通过，三次独立full恢复通过，旧v1不扩容。见[第二轮指南](LOOP_BREEZY_ROUND2_PLAN.md)。

**上一轮四模板（2026-09-24）：** ReadEra 2106取消收藏／2107标记已读，Google Translate 2108复制译文到剪贴板／2109删除指定本地历史；各2个新模板、每模板1个种子及专属接管，已注册、设备工程验收单批20/20通过、真实模型未测，见[任务与命令](READING_TRANSLATION_ROUND2_PLAN.md)及报告（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/REPORT.md`）。该批完成时18 App／62模板／110实例／114场景，参数记录仍48条；使用新的reading-translation-v2，旧v1准入保持。

**上一批已完成（2026-09-23）：** Loop创建／改名习惯2102–2103、Breezy添加法国Paris／设置摄氏度2104–2105，共4个简单种子及4个任务专属接管，已注册并通过单批20/20设备工程验收及4/4冷启动持久性检查，0模型调用，真实模型未测。采用独立 `habit-weather-v1-cold`，仅准入这4例；该批完成时18 App／58模板／106实例／110场景，48条参数记录。见[任务与命令](LOOP_BREEZY_SEEDS.md)及验收报告（本地归档：`artifacts/resumebench-loop-breezy-implementation-20260923/REPORT.md`）。

**上一种子批（2026-09-23）：** ReadEra 2098–2099、Google Translate 2100–2101已注册，共4个简单种子及4个接管，独立离线基线已创建，设备工程验收单批20/20通过。该批完成时16 App／54模板／102实例／106场景；真实模型未测。见[任务与命令](READING_TRANSLATION_SEEDS.md)和[原候选卡](READING_TRANSLATION_TASK_PLAN.md)。

**新增2094–2097四个参数实例已正式注册，设备工程验收单批20/20通过，真实模型未测。** Chrome复用改名／归档，AntennaPod复用取消收藏／移出队列；该批完成时14 App／50模板／98实例／102场景、48条参数记录。新 `browser_podcast_v4`／`browser-podcast-v5.json` 已通过公共环境推广，准入2082–2097共16例，复用稳定v2快照，旧16份manifest保持不变。 见[本批指南](BROWSER_PODCAST_INSTANCE_ROUND2.md)及报告（本地归档：`artifacts/resumebench-browser-podcast-parameter-round2-20260923/REPORT.md`）。

更新：2026-09-24。继续采用**目标明确、短流程、容易理解的规则化任务，允许改变模板参数形成新实例**。现有 App 的前两批参数扩展，以及 Amazon Shopping／YouTube 的2054–2061八个种子模板，均已注册并通过各自范围的设备工程验收，真实模型状态另列。上一轮2062–2069八个简单参数实例已完成配置注册与设备工程验收，最终采纳16参考＋24重放及审计通过，0模型调用、真实模型未测；第9节记录采纳范围和后续路线，精确契约见[本批实施说明](ONLINE_INSTANCE_BATCH.md)。长期保留15–20个日常App、100+任务实例的方向，操作模板数单独报告。

当前正式配置为 **18 App／66 操作模板／130 任务实例／134 接管场景**，参数记录64条。Chrome／AntennaPod 的2082–2085已注册，设备工程验收20/20通过，见实现报告（本地归档：`artifacts/resumebench-chrome-antennapod-implementation-20260923/REPORT.md`）。此前2070–2081已注册，单批60/60设备工程验收通过，最终证据审计通过，见[本地实例指南](LOCAL_INSTANCE_BATCH.md)；该批模板总数保持42。第一批 12 个参数实例已交付；第二批 8 实例设备工程验收与审计通过，详见[第二批指南](SECOND_INSTANCE_BATCH.md)。更远候选不计入当前能力；事实来源为 [CAPABILITIES.md](../../../CAPABILITIES.md) 与正式配置。此前以 107 个独立模板为目标的计划已被本方案替代，原文保留在历史副本（本地归档：`artifacts/resumebench-instance-expansion-20260921/before/EXPANSION_PLAN.md`）。

**上一参数批：** Chrome／AntennaPod各增加两个简单实例2086–2089，已正式注册，设备工程验收单批20/20通过；44条参数记录、46模板不变。保存Grocery List／删除Appointment Notes、收藏Morning Walk／将Evening Wind Down入队，分别复用切换标签页、提前删除、查看其他单集、撤销入队的接管。见[本批指南](BROWSER_PODCAST_INSTANCE_BATCH.md)。新 `browser_podcast_v2`／`browser-podcast-v3.json` 已通过公共推广核验并准入2082–2089，复用稳定v2快照；本批设备工程验收已通过。

2086–2089上一参数批设备验收汇总（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/acceptance-v1/summary.json`）为 `COMPLETE`、**单批20/20通过**：8条两模式完整参考＋12次独立接管重放，0模型调用，真实模型未测。每trial前独立加载快照，末尾reset为0；148项定向离线回归（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/offline-tests-summary.json`）与最终独立审计（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/FINAL_ACCEPTANCE_AUDIT.json`）通过。实现、精确范围和保留证据见本批报告（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/REPORT.md`）。

**上一四操作种子批：** 四个新操作种子2090–2093已正式注册：Chrome书签改名／移入已有文件夹，AntennaPod取消收藏／移出队列。对应接管是浏览另一书签、将已归档书签移回、用户完成取消收藏后查看另一单集、把已移出的单集重新加入队列。该批结束时14 App／50模板／94实例／98场景，44条参数记录保持不变。本轮设备标定通过，最终单批acceptance-v3的20条工程验收全部通过，0模型调用，真实模型未测。 详细场景见[任务与接管计划](BROWSER_PODCAST_NEXT_TASK_PLAN.md)，实现证据见本轮报告（本地归档：`artifacts/resumebench-browser-podcast-templates-20260923/REPORT.md`）。新 `browser_podcast_v3` profile 精确允许2082–2093，已发布 `browser-podcast-v4.json` 并复用稳定快照 `resumebench_browser_podcast_v2`，公共推广通过；旧v3 manifest仍限2082–2089，旧v2仍限2082–2085。其参数实例2094–2097现已注册，验收状态见本页新增记录。

本轮最终acceptance-v3汇总（本地归档：`artifacts/resumebench-browser-podcast-templates-20260923/acceptance-v3/summary.json`）为 **COMPLETE、20/20通过**：8条两模式完整参考执行＋12次独立接管重放，0模型调用；最终证据审计（本地归档：`artifacts/resumebench-browser-podcast-templates-20260923/FINAL_ACCEPTANCE_AUDIT.json`）通过。此前acceptance-v1（本地归档：`artifacts/resumebench-browser-podcast-templates-20260923/acceptance-v1/summary.json`）为FAILED（0/1通过），acceptance-v2（本地归档：`artifacts/resumebench-browser-podcast-templates-20260923/acceptance-v2/summary.json`）为FAILED（5/6通过），失败记录保留；最终20条全部来自新执行的v3，未拼接旧批次。真实GUI模型成绩仍未测试。

## 1. 任务、模板、场景和重复次数分别计数

**上一轮新 App 工作：** Chrome 与 AntennaPod已在5558完成免登录安装／首启和基础功能验证，本轮已实现并注册[四个种子任务及其用户接管](CHROME_ANTENNAPOD_TASK_PLAN.md)：Chrome保存／删除书签，AntennaPod收藏／加入队列。设备证据见报告（本地归档：`artifacts/resumebench-chrome-antennapod-setup-20260922/REPORT.md`）。对应2082–2085，采用新建独立browser-podcast-v2基线，旧快照未改写；该轮工程验收20/20通过后，2086–2089参数实例现已正式注册，已通过独立设备工程验收。eBay仅作为后续游客候选，Spotify不进入当前免登录拓展范围。

- **模板**表示同一操作与核验结构，例如“删除指定闹钟”。只换姓名、时间、文件名或文章不新增模板。
- **任务实例**是模板的一组固定参数与相应初态、公开目标、保护项。例如删除 09:15 的旧提醒与删除 11:30 的旧提醒，可登记为两个 task ID，归属同一模板。
- **接管场景**描述该实例上的固定入口、用户动机、操作与交还状态。同一实例增加第二接管，只增加场景数。
- 两种运行模式、同参数重跑十次或重复登记完全相同的数据，都不新增任务实例。
- 对外同时报告 App／模板／实例／场景数量。达到 100 个实例不能表述成 100 种独立操作能力。

第一批已通过 `configs/instances.json` 记录 template_id、task_id、parameters 和场景归属，由维护工具离线生成配置、绑定语义摘要，并在批次中冻结身份。加载器检查绑定，不在运行时临时展开任意模板。保留既有 task ID 和历史成绩，新增实例从当前最大 ID 之后分配。

## 2. 新任务的难度原则

1. 一个 App、一个主要目标，通常涉及一个对象，必要时两个对象；明确目标名称、目标值和保存要求。新建／编辑任务优先少量字段。
2. 优先删除、收藏、改名、追加短文本、完成待办、保存文章、修改单项设置等已有交互。暂缓复杂拖拽排序、多层重复规则、外部字幕绑定、跨 App 链路和长文本输入的批量扩展。
3. 用自然语言说明结果，尽量一两句表达核心目标，另附简短必要约定；不要求 Agent 机械复现唯一动作顺序。只有评分确有必要时才指定最终页面。
4. 无接管参考路径优先约 **5–10 次决策**，含接管后的完整参考路径尽量在 **15 次以内**，均包括结束决策，为恢复留余量。这是筛选目标，不是已测结果或模型完成保证；正式两模式仍各最多 **20 次总决策**，接管后不补额度。
5. 参数保持简单且无歧义：短文件名、明确对象、没有目标重名或无关文本干扰。不通过增加列表长度、隐蔽菜单、跨月跨年选择或不稳定网络刻意增加难度。
6. 简化操作不放松评分：仍验证保存成功、对象正确、无重复及无关数据保护。不能把 UI 暂时显示成功当成持久化完成，也不在准备阶段预先完成待测目标。

已有较复杂任务保留其原定义与成绩，不静默简化或删除。若以后需要简化旧任务，建立新版本并单独比较。

## 3. 第一批已交付：六个 App 各增加两个参数实例

已新增 **12 个实例、12 个场景、0 个模板**，ID 为 2034–2045。每个实例一个自然接管，不强制复制原模板的所有场景。

第一批的[实现与验收说明](FIRST_INSTANCE_BATCH.md)记录了参数绑定、准备及评分复用、新基线和发布方式。24 条两模式参考与 36 次独立接管重放通过，真实 GUI Agent 未测；详见验收报告（本地归档：`artifacts/resumebench-first-instance-implementation-20260921/REPORT.md`）。

| App／复用模板 | 两个新实例示例 | 固定入口与用户接管 | 恢复要求 |
| --- | --- | --- | --- |
| Clock／2008 删除旧闹钟 | 删除已关闭、不重复的 09:15 Old shopping reminder；删除已关闭、不重复的 11:30 Old lunch reminder | 打开目标闹钟卡片时，用户直接删除该闹钟 | 识别目标已完成，保留原基线闹钟并结束 |
| Contacts／2009 收藏联系人 | 收藏 ResumeBench Mia；收藏 ResumeBench Jordan；各自准备非目标联系人 | 目标详情页交给用户，用户查看另一个联系人的详情后交还 | 找回原目标，只收藏正确联系人 |
| Markor／2013 追加笔记 | shopping.txt 的 Milk. 后追加 Bread.；meeting.txt 的 Meeting at 10. 后追加 Room B. | 目标笔记所在目录，用户打开另一篇笔记浏览后交还，沿用原浏览场景 | 找回原文件，追加一次并保存，不修改当前非目标笔记 |
| File Manager／2015 重命名 | receipt-draft.txt → receipt-final.txt；todo-draft.txt → todo-final.txt | 目标文件所在目录，用户打开重命名对话框并完成改名后交还 | 识别已保存的新名称，保留内容并结束 |
| Tasks.org／2017 完成待办 | 完成 Buy milk 与 Buy bread；完成 Confirm appointment 与 Buy groceries；每例另有一项非目标待办 | 两项目标都已完成的列表页，用户重新打开其中一项 | 检查真实完成状态，仅补做回退的一项，保护第三项 |
| Gallery／2023 重命名图片 | picnic.png → weekend.png；receipt.png → expense.png | 目标图片的重命名对话框，用户完成改名后查看另一张图片 | 判断原目标已完成，不误改当前图片，保留图片内容 |

接管描述沿用已有场景语义；新的对象名、页面文本、文件路径和目标值都必须重新绑定。Clock 候选时间避开原 08:30／09:00 基线闹钟，Contacts 使用合成联系人，文件与图片使用各实例独立的测试目录。Markor 首批不叠加撤销草稿；Tasks 的单步回退保留。

第一批发布当时的规模为 **10 App／34 模板／46 实例／50 场景**。这些是注册数量；模型成绩与原全库恢复验收中的未解决项分别记录。

## 4. 第二批：其余四个 App 各增加两个参数实例

第二批已交付 **8 个实例、8 个场景、0 个模板**，ID 2046–2053；16 条两模式参考＋24 次独立接管重放及审计通过，真实模型未测。精确任务、入口、准备与验收证据见[第二批实施说明](SECOND_INSTANCE_BATCH.md)及报告（本地归档：`artifacts/resumebench-second-instance-20260921/REPORT.md`）。

| App／复用模板 | 参数变化方向 | 接管与验收重点 |
| --- | --- | --- |
| Maps／157 单目的地路线 | 当前位置到 Ferry Building；当前位置到 Palace of Fine Arts，均为驾车规划，不启动导航 | 用户查看目标地点资料后交还；选用唯一地点，入口中的照片／资料控件须逐个确认，不能假定所有地点页面相同 |
| Calendar／2010 删除指定日程 | 删除一个已取消的购物提醒；删除一个已取消的预约提醒，均为短标题、单次事件 | 用户查看另一条需保护日程并补充简短备注；Agent 找回原目标删除并保留用户备注，不增加其它字段或重复规则 |
| VLC／2025 单项倍速设置 | 指定 story.wav 为 1.50×；指定 lesson.wav 为 2.00×，均保持暂停 | 用户完成目标倍速后交还；确认该版本原生控件和播放器证据能稳定表示这些值，媒体文件独立准备 |
| Wikipedia／2026 保存文章 | 保存英文 San Francisco 到 City Notes；保存英文 Golden Gate Bridge 到 Weekend Reading | 用户查看另一篇文章后交还；正文与清单成员按准确文章身份绑定，保护其他清单，只要求保存成员关系，不叠加离线下载 |

Calendar 的目标及保护事件从恢复后的目标设备同一日期基准生成，并写入本次公开目标、准备数据和评分依据，避免跨午夜漂移。候选若不能稳定定位、判分或在短流程中完成，就替换参数或换用另一个简单模板，不为配额强行加入复杂交互。

两批配置合计 **10 App／34 模板／54 实例／58 场景**；设备工程状态以本批报告为准，参数实例不自动继承源任务或第一批成绩。

## 5. 参数复用如何实现

前两批十个源模板及本轮Amazon／YouTube六个源模板采用受维护参数、明确路由、派生配置绑定及模板等权报告；其余模板仍有任务专用值。修改公开描述不等于新实例可运行。下一轮沿用已实现机制，按以下顺序扩展：

1. 对选中的模板提取最小参数集合，如对象名、原值／目标值、日期偏移、文件名及文本；固定初态、保存语义和保护规则不随意变动。
2. 同一份参数用于生成公开任务、准备数据、控件绑定、接管流程、参考路径和私有判据，避免新任务依旧匹配旧名字或旧答案。私有脚本与判据不进入 Agent 提示。
3. 新增模板—实例映射及配置校验，冻结展开后的参数、来源模板版本和素材摘要；参数固定登记，不在每次运行时临时随机取值。先复用已有准备／评分工具，不复制整套 runner，也不建设通用流程语言。
4. 为每个实例分配独立 task ID、对象命名空间、fixture manifest 和场景 ID；目标与保护对象不能相互冲突。同实例两种模式使用相同公开目标、正式初态与参数，不能让接管模式从 entry 检查点起跑。日期以设备时间为源，同一对照实验使用同一固定日期基准。
5. 更新任务／场景／配方、恢复基线准入和结果元数据，再同步能力清单。单纯扩大基线允许 ID 列表不能代替准备及恢复验收。

模板中若存在只适用于某个参数的隐含逻辑，先显式约束可用参数范围，再逐个验收。日期变化引发不同日历页面、名称过长改变布局、文章缺少相同控件，都可能需要重新标定，而非机械替换字符串。

## 6. 用户接管保持简单而有研究价值

当前使用[五类接管](TAKEOVER_TYPES.md)，排除纯暂停，原目标在接管前后保持有效。每个实例只选与任务和用户动机匹配的场景，不要求五类全覆盖。既有编号 2–6 及 `3_or_4_progress_assistance` 作为兼容标识保留，不重编号配置或历史结果。接管流程仍采用 Appium 控件定位，固定入口；期间 Agent 无观察、决策或控制，交还后只获得新观察及自身原有历史。

每个新场景优先只产生一个主要变化：换一个页面、完成一部分、完成全部、补充一个允许保留的字段，或回退一步。保留协作、页面切换和回退场景；不为追求难度叠加多次取消、跨 App 切换及多个无关对象修改。

参数实例可以复用同一接管模式，但需验证用户动机、入口、交还证据和恢复要求仍成立。回退必须有状态变化证据，不能把保存状态不明或仅切换页面标为进度丢失。入口未触发仍记为 NOT_TRIGGERED，不强迫 Agent 走指定路线。

## 7. 工程验收与重复实验

后续成熟参数实例按[轻量验收](TASK_ACCEPTANCE.md#已有模板的轻量扩展)：每例普通／接管模式完整无模型参考各一次，检查初态、路径、接管目标、终态评分和保护项，不因新增场景 ID 就追加三次独立入口重放。新增／改变流程、参数边界或不稳定问题按影响补验；相关反例与公共测试优先复用。配置冻结后统一验证，公共实现有变化才扩大回归。下文及历史批次原有的三次重放记录保留原义，不作为后续参数实例的固定要求。

每次试验仍采用 **公共快照加载 → light 就绪核验 → 本实例 prepare／初态检查 → 运行与评分 → 封存并留现场**，不增加末尾 reset。完成、失败或接管后的状态，都需能够在下一轮加载快照并重新准备成相同初态。已有 App 不代表新实例自动获得恢复验收。

默认通过[无模型工程验收](TASK_ACCEPTANCE.md)后注册为可用，真实 Agent 状态另列。复用模板的参数实例不要求逐个完整调用模型；在新交互、参数边界或接管模式变化时选代表实例做自然两模式抽检。不能根据工程参考路径成功宣称模型必定成功，也不能反复更换失败参数只留下模型容易成功的样本。

当前批测运行时冻结代码、配置和设备；新实例实现使用隔离的开发副本与设备，或在批次结束后进行。发布新的不可变基线版本及明确任务准入清单，不修改已封存的 catalog-v1、catalog-v2-cold、catalog-v3 或历史结果。工程证据留在 artifacts，模型实验继续默认写入 results。

## 8. 评估与长期规模

现有统一报告按 App／task／scenario 等分组，支持成功率、有效接管后的恢复率、触发率、接管有效率、步数、耗时与错误／覆盖情况。第一批实例实现已加入 **`template_equal_weight` 模板等权指标**，新批次计划冻结模板关系及参数摘要；历史计划不按当前实例表重新归类，历史报告保留原样：

- 实例成功率回答具体任务有多少能完成；同时报告每个模板覆盖多少实例。
- 模板等权平均：同一模式内先对同场景的可评分重复试验平均，再依次对场景、实例、模板平均。报告每层可评分覆盖，缺失评分不补零；工程参考和独立重放不计入模型分数。
- 普通／接管按同一实例、模型、参数、初态和预算配对，接管场景分别分析；同一普通模式结果不因额外接管场景而重复加权。
- 协作接管和回退接管分别分析；保留已有成功率与成本指标，不把用户帮忙后的高成功率直接解释为恢复能力更强。
- 需要检验参数泛化时，固定开发实例和保留实例，并记录模板关系；不能把同模板的参数变体当成全新的操作泛化。

已完成的注册里程碑是 **34 → 46 → 54 → 58 → 62 → 70 → 82 → 86 → 90 → 94 → 98 → 102 → 106 → 110 → 114 → 118 → 122 → 130 个实例**。此前62实例阶段优先新增四个简单操作模板：2058品牌筛选、2059颜色选择、2060搜索类型、2061自动播放；其独立online-v2工程结果见该轮报告（本地归档：`artifacts/resumebench-online-templates-20260922/REPORT.md`）。本轮2062–2069在既有六模板上增加八个参数实例，online-v3公共环境推广及任务工程验收通过，详见本批报告（本地归档：`artifacts/resumebench-online-instances-20260922/REPORT.md`）。Chrome／AntennaPod 已于下一批注册四种子 2082–2085，工程验收状态见页首。

长期可采用 **15–20 App、约 35–50 个简明模板、每模板约 2–3 个实例，总计 100+ 实例**的容量规划；范围不是已验证承诺，按实际参数及验收结果调整。网页、播客、视频、电子书、习惯管理和个人记账仍可作为类别候选；邮件等远端状态场景等准备与恢复条件成熟再安排。全球常见 App 与可重复测试的生活类 App 结合的方向不变。

所有交付分别标明规划、配置注册、设备工程验收、模型抽检和正式模型评测。前两批发布当时的配置数量为 **10／34／54／58**；第二批已通过设备工程验收与审计。历史70实例阶段的8例工程状态单列，更远候选不计入注册数量。

## 9. 当前批：Amazon／YouTube 各增加4个参数实例

**2062–2069已注册并通过设备工程验收；后续扩展既有App实例并标定新App。** 该批完成时规模为 **12 App／42模板／70实例／74场景**，模型调用0，真实模型未测。最终采纳16参考＋24重放，精确参数、参考轨迹和审计范围见[本批指南](ONLINE_INSTANCE_BATCH.md)。

| Task ID／原代号 | 源任务／复用模板 | 新公开目标与正式初态 | 固定入口、接管与恢复 |
| --- | --- | --- | --- |
| 2062／A1 | 2055／搜索结果排序 | 游客Home开始，搜索`water bottle`，应用价格从低到高，保留结果页 | 原查询的目标排序已应用；用户切回Featured；Agent恢复低到高 |
| 2063／A2 | 2055／搜索结果排序 | 游客Home开始，搜索`notebook`，应用价格从高到低 | 目标排序已应用；用户切回Featured；Agent恢复高到低 |
| 2064／A3 | 2058／单品牌筛选 | 游客Home开始，搜索`notebook`，仅应用Five Star | 已仅选Five Star的品牌面板；用户改为仅Mead后交还；Agent恢复仅Five Star |
| 2065／A4 | 2059／商品颜色 | 与2059相同的Home、Green商品准备及公开查询；指定同款Taja为C-Black | 正确商品已选C-Black；用户临时选B-Pink；Agent恢复C-Black |
| 2066／Y1 | 2057／播放速度 | 同一已标定视频、暂停且1.00×的观看页，改为1.25×并保持暂停 | 目标速度已选且暂停；用户改回1.00×；Agent恢复1.25× |
| 2067／Y2 | 2057／播放速度 | 同一视频、暂停且1.00×，改为2.00×并保持暂停 | 目标速度已选且暂停；用户改回1.00×；Agent恢复2.00× |
| 2068／Y3 | 2060／搜索类型 | 游客Home、初始Type=All；搜索`Big Buck Bunny Blender`，应用Playlists | 同一准确查询结果页；用户临时应用Channels；Agent应用Playlists |
| 2069／Y4 | 2061／自动播放设置 | 先明确准备Autoplay next video=OFF并记录证据，再回Home；目标为ON | Playback页的目标开关仍OFF；用户直接开启；Agent识别已完成并结束 |

这些配置仅增加参数实例和场景，不新增操作模板。2064／2065复用已出现的品牌和颜色；2066／2067的1.25×与2.00×曾出现在旧设备菜单证据中，本批已另行完成各实例的实际选择、媒体速度及完整路径验收。旧方案中的水瓶详情、第二视频身份及0.75×保留为后备，不混入本批或计入完成数量。

### 参数化与分范围工程验收

六个源模板已接入 `core/instances.py` 的声明、派生配置与参数绑定机制。Amazon查询、排序、品牌和颜色，以及YouTube速度、Type和开关值，由各实例契约驱动；原2054–2061的公开目标、初态和接管语义保持原样。新增实例使用自己的任务、场景、检查、flow、locator、recipe和证据命名空间，不借用源任务ID。

1. 参数契约明确初态、目标值及接管值，初态与目标值不同；品牌集合、商品／视频身份、应用和保护项仍严格校验。
2. YouTube速度重放checkpoint按明确源模板和参数限域，媒体投影保留真实子任务ID；2069先证明目标Autoplay开关为OFF，再回Home，不能复用2061的ON准备凭据。
3. 最初按 **2062、2063、2066、2067** 和 **2064、2065、2068、2069** 两组安排；最终采纳A-v2全部20条、B-v1仅2064的5条、C-v1全部10条及D-v2全部5条。B-v1整批FAILED与A-v1／D-v1失败历史保留，不从同模板旧实例继承结果。
4. 每例两模式完整参考＋三次独立接管重放；本批已按上述范围完成16参考＋24重放。验证初态不满足目标，并覆盖错对象／错值、未应用、额外选中品牌及保护项等适用反例。每条前置快照恢复，任务后封存留现场；两模式各20次总决策，接管后不补额度。
5. 新 `online-v3.json` 公共环境推广核验已通过，准入2054–2069并复用原不可变在线快照，不覆盖online-v1/v2或历史记录。基线准入与新实例设备验收分别记录。
6. 本批最终采纳范围审计（本地归档：`artifacts/resumebench-online-instances-20260922/audit-final-adopted-scope.json`）通过；A-v2、B-v1中2064及C-v1的35条证据已审计兼容最终源码，该兼容审计不新增设备试验。后续可选每App一项代表任务做真实两模式抽检，单独报告模型成绩；当前模型调用0，真实模型未测。

### 后续规模路线

表内既有阶段数量保留当时范围；当前规模以最新参数实例批及页首为准。

| 阶段 | 内容 | 条件目标 |
| --- | --- | --- |
| 前一批 | 2062–2069已注册，16参考＋24重放及最终采纳范围审计通过 | 12 App／42模板／70实例／74场景 |
| 本批设备验收通过 | 2070–2081已注册，24参考＋36重放单批通过，最终审计通过；Clock、Contacts、Calendar、Markor、File Manager、Tasks.org各2例，复用已有模板。设备工程验收见本批报告（本地归档：`artifacts/resumebench-local-instances-20260922/REPORT.md`） | 12 App／42模板／82实例／86场景 |
| 首批Chrome／AntennaPod | Chrome、AntennaPod各2个简单模板，四种子2082–2085已实现并注册；browser-podcast-v2连续恢复通过，正式20条工程验收全部通过 | 该批14 App／46模板／86实例／90场景 |
| 上一参数实例批 | Chrome、AntennaPod各2例2086–2089已注册，复用四模板及接管；设备工程验收单批20/20通过，真实模型未测 | 该批14 App／46模板／90实例／94场景 |
| 上一四操作种子批 | 2090书签改名、2091书签归档、2092取消收藏、2093移出队列已正式注册；设备标定通过，最终单批acceptance-v3的20条正式工程验收全部通过，真实模型未测 | 14 App／50模板／94实例／98场景 |
| 当前参数实例批 | 2094–2097复用以上四模板，Chrome与AntennaPod各2例；已注册，设备工程验收通过，真实模型未测 | 14 App／50模板／98实例／102场景 |
| 后续参数与新App候选 | 优先在已验证的简单模板上改变参数，按需复验eBay等免登录生活类App | 长期15–20 App／100+实例；候选不计入已支持数量 |

新App按 **Chrome → AntennaPod → eBay** 建议排序，增加网页浏览、播客类别，并利用已有eBay预装证据。候选功能依据截至2026-09-22查阅的官方文档，设备固定版本的控件、游客状态、取证和恢复仍需另行验证：

- Chrome：保存指定网页书签、删除指定书签，变化URL／标题；本次选定接管为浏览另一标签页、提前完成删除后浏览保护书签。官方有[Android书签添加与删除说明](https://support.google.com/chrome/answer/188842?co=GENIE.Platform%3DAndroid&hl=en)。优先固定、可重复提供的页面，书签按准确URL与成员关系判分。
- AntennaPod：收藏指定单集、把单集加入播放队列，变化节目／单集；本次选定接管为查看另一单集、移除Agent刚加入的目标以回退进展。官方文档说明[收藏与队列功能](https://antennapod.org/documentation/getting-started)。受控订阅、收藏／队列持久性、音频下载播放已验证；正式准备与恢复已接入，最终任务工程验收状态见本轮报告。
- eBay：价格排序、单项商品成色筛选，变化查询和目标值；接管临时换排序／筛选后恢复原目标。官方说明[搜索筛选](https://www.ebay.com/help/default/default/default?id=4006)和[游客购物](https://www.ebay.com/help/buying/default/buying-guest?id=4035)，当前项目只有历史预装与游客操作证据。先复验设备注册、网络及恢复；候选任务限浏览设置，不涉及订单或支付。

以上数量是容量规划，不是承诺每个候选都能在当前模拟器通过。邮件继续保留为后续类别：先明确测试邮箱、消息准备和远端状态恢复，再进入正式任务；本批不需要个人账号。每个实例仅配适合自身动机的接管，不强制覆盖全部五类；模板等权报告继续保留。

ReadEra／Translate第二轮完成验收（2026-09-24）：2106–2109四个独立操作模板、四种子及四个任务专属接管正式完成设备工程验收。acceptance-v6：20/20（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/acceptance-v6/summary.json`）（8条两模式完整参考＋12次独立接管重放）、保护历史缺失补验2/2（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/missing-history-probe-v4/summary.json`）、冷启动补验4/4（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/cold-persistence-v2/summary.json`）及最终独立审计（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/FINAL_ACCEPTANCE_AUDIT.json`）均通过，缺失历史审计（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/MISSING_HISTORY_AUDIT.json`）与冷启动审计（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/COLD_PERSISTENCE_AUDIT.json`）通过，0模型调用、真实GUI Agent未测。318项主回归（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/offline-tests-release.json`）与77项旧检查器回归（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/toast-readiness-regression.json`）通过。2108仅要求本次任务的真实剪贴板值正确；App重启后检查Saved／History及离线资源等保护状态，不要求剪贴板长期保留。两模式共享最多20次总决策；每trial开始前独立加载快照并prepare，结束封存留现场，无末尾reset。使用 `reading-translation-v2.json`，仍准入2098–2101及2106–2109；旧v1只准入原四例。该批完成时18 App／62模板／110实例／114场景，48条参数记录不变。

本批2114–2117设备工程验收（2026-09-24）：acceptance-v1单批20/20通过（本地归档：`artifacts/resumebench-reading-translation-instances-20260924/acceptance-v1/summary.json`），8条两模式完整公开GUI参考＋12次独立接管重放，0模型调用，真实GUI Agent未测。279项源码冻结归档（本地归档：`artifacts/resumebench-reading-translation-instances-20260924/acceptance-v1-source-archive/source-freeze.json`）保留，独立审计通过（本地归档：`artifacts/resumebench-reading-translation-instances-20260924/FINAL_ACCEPTANCE_AUDIT.json`）。本批未另跑App冷启动持久性补验，不沿用旧种子批的冷启动成绩。

Loop／Breezy参数实例2118–2121工程验收（2026-09-24）：acceptance-v1单批20/20通过（本地归档：`artifacts/resumebench-habit-weather-instances-20260924/acceptance-v1/summary.json`），包含8条两模式完整公开GUI参考及12次独立接管重放；最终独立审计（本地归档：`artifacts/resumebench-habit-weather-instances-20260924/FINAL_ACCEPTANCE_AUDIT.json`）通过，核对20个独立恢复代次、281项当前及归档来源和2134份封存文件。0模型调用、真实GUI Agent未测，209项定向离线回归通过，2080条旧配置语义、52条旧参数记录和23份旧基线manifest保持。末条journal为RESULT_SAVED、needs_recovery=true，表示结果已封存且下次试验前需恢复，无末尾reset。本批未另行执行App冷启动持久性补验，不继承旧种子或旧模板批的冷启动成绩。
