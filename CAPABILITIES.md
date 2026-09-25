# ResumeBench 能力清单

> 新增2187–2200十四个成熟参数实例已注册，设备工程参考验收28/28通过，真实模型未测。两组共28条普通／接管完整无模型参考全部通过，14个接管均VALID且任务、恢复成功；实际4–9次决策（含done），遵守共享20次预算。28个独立恢复代次、28份封存及3252份唯一证据文件已核验；接管期间Agent事件0、模型API调用0、独立重放0、末尾reset 0。Markor增加2例、Wikipedia增加4例、Tasks.org增加4例、Loop增加4例，复用4个源操作模板；当前18 App／70模板／201实例／205场景、131条参数记录。部分完成增加6例、附加修改增加8例，两类均达到40个带标签场景。catalog-v13与habit-weather-v7公共环境晋级均已通过，分别准入131个本地实例和22个习惯／天气实例；35份旧manifest保持，80项基线定向离线测试通过。公共基线晋级与任务参考验收分别记录，见[第五批指南](resumebench/docs/guides/TAKEOVER_BALANCE_BATCH5.md)。

> 历史批2175–2186：12个成熟参数实例已注册，设备工程参考验收24/24通过，真实模型未测。该批结束时18 App／70模板／187实例／191场景、117条参数记录；本批24条两模式完整参考已全部通过（reference-v2），见[第四批指南](resumebench/docs/guides/TAKEOVER_BALANCE_BATCH4.md)。

> 历史批2163–2174：12个成熟参数实例已注册并通过设备工程验收，真实模型未测。最终采纳24条两模式完整参考；2165参考Back失败后修正一处公开UI路径条件，定向续验13/13通过，原失败保留，并非首轮全过。该批结束时18 App／70模板／175实例／179场景、105条参数记录；见[第三批指南](resumebench/docs/guides/TAKEOVER_BALANCE_BATCH3.md)。

> 历史批2158–2162：五个代表实例已注册，设备工程验收通过：10条两模式完整参考、1条额外入口参考及12次独立重放；真实模型未测。该批结束时18 App／70模板／163实例／167场景；详见[第二批指南](resumebench/docs/guides/TAKEOVER_BALANCE_BATCH2.md)。

> 接管分布扩展（2026-09-25）：首批12个成熟参数实例2146–2157已注册，新增部分完成与附加修改各6例；设备工程验收24/24通过、真实模型未测。完整配额仍为新增55实例，第二批5例已完成工程验收，第三批12例已注册并完成工程验收，第四批12例已注册并完成24条工程参考验收，第五批14例已注册并完成28条设备工程参考验收；55例扩展均已注册并完成对应工程验收，新增部分完成24例、附加修改31例，见[本批指南](resumebench/docs/guides/TAKEOVER_BALANCE_BATCH1.md)及[完整计划](resumebench/docs/guides/TAKEOVER_BALANCE_PLAN.md)。

> 后续拓展范围固定为现有18个App。第一批2122–2129及第二批2130–2141已完成对应设备工程验收；第二批其余八例2134–2141为16/16通过。第三批新模板2142–2145已注册，设备工程验收已通过，见[任务拓展计划](resumebench/docs/guides/EXISTING_APP_TASK_PLAN.md)及[本批指南](resumebench/docs/guides/SIMPLE_OPERATION_TEMPLATES.md)。

> 源码仓库：https://github.com/Rich-King395/ResumeBench 。本文件标注“本地归档”的证据留存在维护者环境，不随源码发布；它们保留历史来源说明，不是新克隆仓库中的下载链接。配置注册、工程验收和真实模型成绩仍分别记录。

**新增2146–2157十二个成熟参数实例已注册，设备工程验收24/24通过，真实模型未测。** Contacts与Markor各2例、Clock2例、Calendar6例，复用6个成熟模板；该批结束时18 App／70模板／158实例／162接管，参数记录88条。本批增加部分完成6例、附加修改6例，分别达到22／15个带相应标签的场景。新`catalog-v9`公共环境晋级已通过，准入96个本地实例并复用不可变`resumebench_catalog_v4`快照，旧`catalog-v8`保持84例；按轻量规范每例两模式完整参考各一次，首轮24/24通过，12个接管均VALID且恢复成功；0失败、0重试、0独立重放、0模型调用。见[任务、接管与验收](resumebench/docs/guides/TAKEOVER_BALANCE_BATCH1.md)。

**历史批2142–2145四个简单操作模板已注册，设备工程验收已通过，真实模型未测。** Markor新增笔记改名，File Manager新增创建空目录与复制单文件，Gallery新增移入回收站，各自对应一个任务专属接管；该批结束时18 App／70模板／146实例／150接管，参数记录仍为76条。新`catalog-v8`公共环境晋级已通过、准入84例，旧`catalog-v7`保持80例；有效证据覆盖8条完整参考和12次独立重放，包含Markor参考导航修复后的定向续验。 见[本批任务、接管与验收](resumebench/docs/guides/SIMPLE_OPERATION_TEMPLATES.md)。

**历史批2134–2141八个参数实例设备工程验收16/16通过，真实模型未测。** 该批结束时18 App／66模板／142实例／146接管，参数记录76条。新`catalog-v7`准入80例（增加2136–2141），`habit-weather-v4`准入14例（增加2134／2135）；两份新基线公共环境晋级通过；本批16条任务参考全部通过，旧manifest不扩容。见[任务、接管与验收](resumebench/docs/guides/PARAMETER_BATCH2_REMAINING.md)。

**历史批2130–2133四个参数实例已注册，设备工程验收单批8/8通过，真实模型未测。** ReadEra、Google Translate各两例，复用取消收藏／标记已读和复制译文／删除历史四个模板；该批结束时18 App／66模板／134实例／138接管，参数记录68条。reading-translation-v4公共环境晋级通过，准入16例并复用原不可变快照，旧v3仍为12例。见[任务、接管与命令](resumebench/docs/guides/READING_TRANSLATION_OPERATION_INSTANCES.md)；本地证据`artifacts/resumebench-reading-translation-instance-round2-20260924/`。

**新增2122–2129八个参数实例已注册，设备工程验收合计40条通过（中断前20＋续验20），真实模型未测。** Markor、Contacts、Clock、Calendar各两例，复用7个原模板；该批结束时18 App／66模板／130实例／134接管，参数记录64条。新catalog-v6公共环境完整核验通过，准入74个本地实例，旧v5保持66例。见[任务、接管与命令](resumebench/docs/guides/LOCAL_CREATE_EDIT_INSTANCES.md)；本地证据`artifacts/resumebench-parameter-batch1-20260924/`。

**新增2118–2121四个参数实例已正式注册，设备工程验收单批20/20通过，真实模型未测。** Loop复用创建／改名习惯，Breezy Weather复用温度单位／App主题设置，各增加2实例及2个接管，模板数不增加。该批结束时18 App／66模板／122实例／126场景，参数记录56条；两App各4模板／6实例／6场景。新 `habit-weather-v3` 已通过公共环境晋级，准入2102–2105、2110–2113、2118–2121共12例，复用原不可变cold快照；旧v1/v2不扩容。2080条旧配置记录、52条旧参数记录及23份旧基线manifest保持，0模型调用。 见[本批任务与命令](resumebench/docs/guides/HABIT_WEATHER_INSTANCES.md)及本轮报告（本地归档：`artifacts/resumebench-habit-weather-instances-20260924/REPORT.md`）。

最后核对：**2026-09-25**。本文件持续记录当前正式支持的 App、任务、用户接管场景、商业模型与专用 GUI Agent；后续能力变更在同一次修改中更新本文件。计划中的候选单列，历史试验保留原记录。

当前规模：**18 个 App、70 个操作模板、201 个任务实例、205 个用户接管场景；2 个商业模型接口、1 个专用 GUI Agent。** 每个已注册任务都有接管场景，支持 `no_takeover` 和 `takeover` 两种模式。不同模式不重复计为任务；同一任务的第二种接管只增加场景数；只更换姓名、时间等参数只增加实例数。

正式配置和代码是事实来源：[任务](resumebench/configs/tasks.json)、[场景](resumebench/configs/scenarios.yaml)、[接管流程](resumebench/configs/flows.yaml)、[检查条件](resumebench/configs/checks.yaml)、[参数实例](resumebench/configs/instances.json)、[配置绑定](resumebench/configs/suite_bindings.json)、[CLI](resumebench/cli.py)。下面的中文摘要便于查阅，完整公开目标、保护项和成功条件以相应配置为准。配置已注册、设备工程验收、真实 Agent 成绩分别记录；接入并不表示每个模型已完成所有任务。

多任务自动编排已登记覆盖上述 201 个实例和 205 个场景的[配方](resumebench/configs/recipes.yaml)，支持三个现有 Agent 的串行两模式评测及统一指标报告。离线验证与设备抽样范围见批测报告（本地归档：`artifacts/resumebench-batch-20260920/REPORT.md`）及时钟和错误后继续执行报告（本地归档：`artifacts/resumebench-clock-and-batch-continuation-20260920/REPORT.md`），不代表所有任务已有新模型成绩。

[实验环境恢复层](resumebench/docs/guides/ENVIRONMENT_RESET.md)支持公共快照、主机持久 journal、generation 绑定和评分封存。正式批测显式使用 `--environment-baseline` 时采用 **before_each_trial**：每 trial 开始前加载一次快照，默认 **light** 核验恢复就绪及规定的时间／定位；可选 `--environment-verification full` 完整核验。两者均在结束封存后留现场，不自动进行末尾 reset 或 error reset。正常 `RESULT_SAVED`、`needs_recovery=true` 表示待下次加载，不能声称设备已经干净。任务 prepare／初态检查、两模式及 20 次决策上限保留；需要末尾清理可显式执行维护 recover（默认 full）。简化流程已在专用 5556 上通过 Clock 2001 连续两次无模型接管重放：2 次任务前加载、0 次末尾 reset，结束状态已封存且待下轮恢复；见简化验收报告（本地归档：`artifacts/resumebench-reset-simplification-20260920/REPORT.md`）。这不提升其它 App、任务、场景或模型验收状态。

独立 `emulator-5556` 的 **Clock 2001、Contacts 2002、Markor 2013** 原试点曾通过 4 个接管场景、8/8 次前后整机恢复及 141 项相关回归；这是原策略的历史验收，详见恢复层报告（本地归档：`artifacts/resumebench-environment-reset-20260920/REPORT.md`）。原设备及未启用快照的受控清理路径保留。基线 create、维护 recover 和无模型 qualifier 继续严格 full 核验，qualifier 保留每例前后恢复；这些工程验收不新增真实模型成绩。

**全库恢复扩展进行中**：schema 2 / `catalog_v1` 的 10 App / 28 task 公共初态检查通过，不可变 `catalog-v1` 快照已创建。此前 Calendar 相对日期修订后的相关回归 648 项及额外 11 项证据审计测试通过；该修订版本的 Calendar 7 条路径、14 次恢复已通过独立审计。其余路径的 `qualification-final-v3` 完成 12 条后因 Maps 2007 的路线菜单差异停止，错误封存及收尾恢复通过，问题仍待修正。先前各版失败及恢复证据均保留。不得把配置准入或快照创建当作全量任务已验收。进度与原始证据见全库恢复报告（本地归档：`artifacts/resumebench-environment-catalog-20260920/REPORT.md`）。

本轮新增的 **2028–2033 六个任务与六个接管场景已正式注册并通过无模型设备工程验收，真实 Agent 未测**：12 条两模式参考路径、每场景三次独立重放共 18 次通过；原 2024–2027 的准备与独立初态审计也通过。该轮使用 `catalog-v2-cold`，允许原 34 个任务；旧 `catalog-v1` 仍限原 28 个。包含 2030 的批测必须使用 `--environment-baseline`，每 trial 加载快照清除字幕历史绑定，无基线模式在规划阶段拒绝。本次六任务的通过不代表全库恢复验收完成，不同源码版本及失败尝试保留，见本轮报告（本地归档：`artifacts/resumebench-vlc-wikipedia-round2-20260920/REPORT.md`）。

**Amazon / YouTube 2054–2057 已注册并通过设备工程验收**：四个种子模板及四个接管场景，专用 `emulator-5558` / `online-v1` 下，8条完整两模式参考与12次独立接管重放通过。按源码影响范围分别采用v5的2054五条、v7的YouTube十条、v8的2055五条，历史失败轮次仍保留，不表述成单批20/20。模型调用0，真实模型未测。旧 `catalog-v4` 保持原54实例；新四任务使用 `online-v1`，不能将扩大后的 `--all` 交给任一子集基线。详见实现及验收报告（本地归档：`artifacts/resumebench-amazon-youtube-seeds-20260921/REPORT.md`）。

**新增 2058–2061 已注册并通过设备工程验收**：Amazon 品牌筛选与颜色选择、YouTube 搜索类型与自动播放设置，各一个新模板和接管场景。`online-v2` 公共环境核验通过，允许2054–2061并复用原不可变在线快照；不修改旧 online-v1 的原四任务范围。每任务两模式参考与三次独立重放均通过：2058采用v2、2060采用v4、2061采用v5、2059采用v11，源码兼容审计后汇合为8参考＋12重放，0模型调用；不称为一次整批20/20。真实模型未测，详见本轮报告（本地归档：`artifacts/resumebench-online-templates-20260922/REPORT.md`）、[Amazon 新任务](resumebench/docs/apps/amazon/AMAZON_2058_2059.md)与[YouTube 新任务](resumebench/docs/apps/youtube/YOUTUBE_2060_2061.md)。

**新增 2062–2069 八个参数实例已注册并通过设备工程验收，真实模型未测**：Amazon 与 YouTube 各增加4个实例和4个场景，复用六个源模板，模板总数仍为42。最终采纳16条两模式参考＋24次独立接管重放，共40条：A-v2全部20条、B-v1仅2064的5条、C-v1全部10条及D-v2全部5条；前35条已通过相对最终源码的兼容审计，模型调用0。B-v1整批仍为FAILED，A-v1、D-v1失败历史保留，不表述成一次整批40/40。5558的 `online-v3` 准入2054–2069并复用原不可变在线快照；旧online-v1/v2及原54例的catalog-v4范围不变。精确参数与入口见[本批实施说明](resumebench/docs/guides/ONLINE_INSTANCE_BATCH.md)，证据见本批报告（本地归档：`artifacts/resumebench-online-instances-20260922/REPORT.md`）及最终采纳范围审计（本地归档：`artifacts/resumebench-online-instances-20260922/audit-final-adopted-scope.json`）。

**新增 2070–2081 十二个参数实例已正式注册，设备工程验收单批60/60通过，真实模型未测**：Clock、Contacts、Calendar、Markor、File Manager、Tasks.org 各增加两个实例和场景，复用六个已有模板。5556 的 `catalog-v5` 已通过 full 公共环境推广核验，准入原54例＋本批12例，共66例，复用 `resumebench_catalog_v4` 不可变快照；旧 `catalog-v4` 与在线 `online-v3` 的范围不变。每例两模式参考＋三次独立重放，共24参考＋36重放，acceptance-v1单批60/60通过；零设备失败、零重试、零模型调用。内容和命令见[本批指南](resumebench/docs/guides/LOCAL_INSTANCE_BATCH.md)，进度见报告（本地归档：`artifacts/resumebench-local-instances-20260922/REPORT.md`）及本轮汇总（本地归档：`artifacts/resumebench-local-instances-20260922/acceptance-v1/summary.json`）。

最终独立审计（本地归档：`artifacts/resumebench-local-instances-20260922/audit-acceptance-v1-final.json`）通过，核验220个冻结源码文件、60个独立恢复代次与60次任务前快照加载，末尾reset为0；本轮模型调用为0。

## App 总览

当前命令与下方任务／接管清单使用固定的**实例编号 1–201**；底层 `task_id` 保留为稳定标识。完整映射及兼容命令见[编号说明](resumebench/docs/guides/INSTANCE_NUMBERING.md)。历史批次叙述、场景名、准备器文件名及设备数据中的数字仍为旧 ID；不按新编号重写历史证据。

**新增2110–2113四个独立操作模板已注册，设备工程验收单批20/20通过，冷启动持久性检查4/4通过，真实模型未测。** Loop新增归档／删除习惯，Breezy新增移除城市／App深色模式，各2模板、2种子、2接管；48条参数记录不变。本轮0模型调用，两模式共享20次总决策。新 `habit-weather-v2.json`（profile `habit_weather_v2`）已通过公共环境晋级，精确准入2102–2105与2110–2113共8例并复用旧cold快照；旧v1仍只准入原四例。 见[任务与验收证据](resumebench/docs/guides/LOOP_BREEZY_ROUND2_PLAN.md)。

**新增2106–2109四个独立操作模板已注册，设备工程验收单批20/20通过，真实模型未测。** ReadEra新增取消收藏／标记已读，Google Translate新增复制译文／删除单条本地历史，各2模板、2种子、2接管；参数记录仍48条。本轮使用5558／Appium4727的 `reading-translation-v2`，准入2098–2101与2106–2109共8例，旧v1仍只准入原4例。两模式共享20次总决策，每trial前恢复、末尾封存留现场，0模型调用。 见[任务与运行命令](resumebench/docs/guides/READING_TRANSLATION_ROUND2_PLAN.md)及本轮报告（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/REPORT.md`）。

**新增2102–2105已注册，设备工程验收单批20/20及冷启动持久性4/4通过，真实模型未测。** Loop创建／改名习惯与Breezy Weather添加法国Paris／设置摄氏度，各新增2模板、2实例、2接管；采用5558／Appium4727的独立 `habit-weather-v1-cold`（profile `habit_weather_v1`），仅准入这4例。本轮0模型调用，84项定向离线回归及独立证据审计通过，普通与接管仍共享20次总决策。 见[任务与接管指南](resumebench/docs/guides/LOOP_BREEZY_SEEDS.md)。

**新增2098–2101已注册：** ReadEra收藏／待读与Google Translate离线保存／删除短语，共4个操作模板、4实例、4接管。专用5558独立离线基线 `reading-translation-v1` 已创建；设备任务工程验收单批20/20通过，真实模型未测。普通与接管模式共享20次决策；Translate两模式都禁用目标Android网络，宿主API联网不受影响。见[使用与验收说明](resumebench/docs/guides/READING_TRANSLATION_SEEDS.md)。


**新增2094–2097四个参数实例已正式注册，设备工程验收单批20/20通过，真实模型未测。** Chrome复用改名／归档，AntennaPod复用取消收藏／移出队列；该批完成时14 App／50模板／98实例／102场景、48条参数记录。新 `browser_podcast_v4`／`browser-podcast-v5.json` 已通过公共环境推广，准入2082–2097共16例，复用稳定v2快照，旧16份manifest保持不变。 见[本批指南](resumebench/docs/guides/BROWSER_PODCAST_INSTANCE_ROUND2.md)及本轮报告（本地归档：`artifacts/resumebench-browser-podcast-parameter-round2-20260923/REPORT.md`）。

**新增2090–2093已正式注册，最终acceptance-v3单批20/20设备工程验收及独立审计通过，真实模型未测。** Chrome新增原书签改名与移入已有文件夹，AntennaPod新增取消收藏与移出队列，分别是4个独立操作模板和接管场景；该种子批结束时参数侧表44条。新任务使用独立身份、正常未完成初态、专用回放检查点和保护判据，普通及接管模式均共享20次总决策。见本轮报告（本地归档：`artifacts/resumebench-browser-podcast-templates-20260923/REPORT.md`）。

**新增 Chrome 2086–2087／AntennaPod 2088–2089 已正式注册，设备工程验收单批20/20通过，真实模型未测。** 复用保存／删除书签、收藏／入队四个已有模板，仅增加4个参数实例及4个接管场景；该参数批结束时侧表共44条。目标依次为 Grocery List、Appointment Notes、Morning Walk、Evening Wind Down；接管复用切换保护标签页、完成删除后浏览保护书签、查看保护单集、移除刚入队目标。新 `browser_podcast_v2` profile 已通过公共推广核验，由 `.runtime/environment-baselines/browser-podcast-v3.json` 准入2082–2089，复用稳定快照 `resumebench_browser_podcast_v2`；新4例设备工程验收已通过；旧manifest不原位扩容。范围见[本批指南](resumebench/docs/guides/BROWSER_PODCAST_INSTANCE_BATCH.md)。

2086–2089本批设备验收汇总（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/acceptance-v1/summary.json`）为 `COMPLETE`、**单批20/20通过**：8条两模式完整参考＋12次独立接管重放，0模型调用，真实模型未测。每trial前独立加载快照，末尾reset为0；148项定向离线回归（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/offline-tests-summary.json`）与最终独立审计（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/FINAL_ACCEPTANCE_AUDIT.json`）通过。实现、精确范围和保留证据见本批报告（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/REPORT.md`）。

**Chrome／AntennaPod 2082–2085 已正式注册，正式工程验收单批20/20通过，真实模型未测，0 模型调用**：新增 2 App、4 模板、4 实例、4 场景；Chrome 保存／删除书签，AntennaPod 收藏／加入队列。两款均无需登录。新独立 `browser-podcast-v2` 在专用5558准入这4例，旧 `catalog-v5` 的本地66例及 `online-v3` 的在线16例不扩容；采用公共快照时，三组必须按对应基线分批运行，不能对任一子集基线使用全库 `--all`。2082–2085四种子普通批测推荐快照，也支持归属保护下的局部准备／恢复，未在规划中强制要求基线。本次安装前史保留于安装报告（本地归档：`artifacts/resumebench-chrome-antennapod-setup-20260922/REPORT.md`），实现与正式验收进度见本轮报告（本地归档：`artifacts/resumebench-chrome-antennapod-implementation-20260923/REPORT.md`）。

四种子批次正式验收汇总（本地归档：`artifacts/resumebench-chrome-antennapod-implementation-20260923/acceptance-v3/summary.json`）为 `COMPLETE`、**20/20通过**：8条两模式完整参考＋每场景3次独立重放共12条，4条接管参考的恢复结果均为true，0模型调用。普通／接管参考分别使用2082：6／8、2083：5／5、2084：4／6、2085：5／11次决策，均满足共享20次总预算。这些是设备工程结果，真实 GUI Agent 尚未评测。

原 `browser-podcast-v1` 因重复快照加载出现 GPU 异常，保留故障记录，不用于新实验。此前 `acceptance-v1`／`acceptance-v2` 均在首条环境恢复阶段失败，实际任务运行数为0；从冷启动创建的 `browser-podcast-v2` 已连续3次完整恢复通过，使用新基线的 `acceptance-v3` 单批20/20通过，真实模型未测。基线恢复通过不等于任务验收通过，模型调用仍为0。

版本是任务配置要求的标定版本，不代表本文件更新时间正在运行的设备一定符合该版本。共同基线为 Android API 31、英文界面和已标定的设备显示环境；每次运行仍需预检。

| App | 包名 | 标定版本 | 模板数 | 实例数 | 接管场景数 | 实例编号 | 稳定 task_id（旧 ID） |
| --- | --- | --- | ---: | ---: | ---: | --- | --- |
| Google Maps | `com.google.android.apps.maps` | `11.129.0103` | 3 | 5 | 5 | 1、8、12、121、122 | 157、2007、2011、2046、2047 |
| Google Clock | `com.google.android.deskclock` | `6.2.1` | 3 | 12 | 12 | 2、6、9、79、80、81、89、97、98、99、100、184 | 2001、2005、2008、2034、2035、2070、2071、2126、2127、2152、2153、2183 |
| Contacts | `com.android.contacts` | `1.7.33` | 3 | 16 | 17 | 3、5、10、82、83、84、88、101、102、103、104、176、177、178、179、180 | 2002、2004、2009、2036、2037、2072、2073、2124、2125、2146、2147、2175–2179 |
| Google Calendar | `com.google.android.calendar` | `2021.23.2-379299120-release` | 3 | 18 | 19 | 4、7、11、85、86、87、90、91、92、123、124、125、126、127、128、181、182、183 | 2003、2006、2010、2048、2049、2074、2075、2128、2129、2148、2149、2154–2157、2180–2182 |
| Markor | `net.gsantner.markor` | `2.10.9` | 3 | 13 | 14 | 13、14、67、93、94、95、96、105、106、107、108、188、189 | 2012、2013、2038、2039、2076、2077、2122、2123、2142、2150、2151、2187、2188 |
| Fossify File Manager | `org.fossify.filemanager` | `1.6.1` | 4 | 11 | 12 | 15、16、68、69、109、110、111、112、114、164、165 | 2014、2015、2040、2041、2078、2079、2143、2144、2158、2163、2164 |
| Tasks.org | `org.tasks` | `13.6.3` | 4 | 19 | 19 | 17、18、21、22、113、115、116、117、118、162、166、167、168、169、170、194、195、196、197 | 2016、2017、2020、2021、2042、2043、2080、2081、2159、2160、2165–2169、2193–2196 |
| Fossify Gallery | `org.fossify.gallery` | `1.13.1` | 5 | 9 | 9 | 19、20、23、24、70、73、74、119、120 | 2018、2019、2022、2023、2044、2045、2136、2137、2145 |
| VLC | `org.videolan.vlc` | `3.7.1` | 5 | 9 | 9 | 25、26、29、30、31、75、76、129、130 | 2024、2025、2028–2030、2050、2051、2138、2139 |
| Wikipedia | `org.wikipedia` | `50608-r-2026-09-15` | 5 | 19 | 19 | 27、28、32、33、34、77、78、131、132、163、174、175、185、186、187、190、191、192、193 | 2026、2027、2031–2033、2052、2053、2140、2141、2162、2173、2174、2184–2186、2189–2192 |
| Amazon Shopping | `com.amazon.mShop.android.shopping` | `32.17.0.100` | 4 | 8 | 8 | 35、36、41、42、133、134、135、136 | 2054、2055、2058、2059、2062–2065 |
| YouTube | `com.google.android.youtube` | `20.10.41` | 4 | 8 | 8 | 37、38、39、40、137、138、139、140 | 2056、2057、2060、2061、2066–2069 |
| Chrome | `com.android.chrome` | `91.0.4472.114` | 4 | 8 | 8 | 43、44、47、48、141、142、145、146 | 2082、2083、2086、2087、2090、2091、2094、2095 |
| AntennaPod | `de.danoeh.antennapod` | `3.12.2` | 4 | 8 | 8 | 45、46、49、50、143、144、147、148 | 2084、2085、2088、2089、2092、2093、2096、2097 |
| ReadEra | `org.readera` | `26.05.20+2300` | 4 | 8 | 8 | 51、52、59、60、149、150、153、154 | 2098、2099、2106、2107、2114、2115、2130、2131 |
| Google Translate | `com.google.android.apps.translate` | `10.36.61.982514042.1-release` | 4 | 8 | 8 | 53、54、61、62、151、152、155、156 | 2100、2101、2108、2109、2116、2117、2132、2133 |
| Loop Habit Tracker | `org.isoron.uhabits` | `2.3.1` | 4 | 16 | 16 | 55、56、63、64、71、72、157、158、159、171、172、173、198、199、200、201 | 2102、2103、2110、2111、2118、2119、2134、2135、2161、2170–2172、2197–2200 |
| Breezy Weather | `org.breezyweather` | `6.2.2` | 4 | 6 | 6 | 57、58、65、66、160、161 | 2104、2105、2112、2113、2120、2121 |
| **合计** | | | **70** | **201** | **205** | 1–201 | |

## 任务清单

每行是一个已注册 task；最新2187–2200十四个成熟参数实例已注册，28条设备工程参考验收全部通过，真实模型未测；历史2175–2186的24条参考均通过。历史批2163–2174最终采纳24条参考，包含公开参考路径修正后的13条定向续验，原2165失败保留；2158–2162与2146–2157的历史工程验收结果亦保持。131条参数记录不等于131个新增操作模板。表中省略的保护对象、字段类型、唯一性和保存要求仍有效。Calendar日期采用`Asia/Shanghai`；文件任务限定在各自受控测试目录。

| 实例编号 | 稳定 task_id（旧 ID） | App | 公开任务目标摘要 |
| ---: | ---: | --- | --- |
| 1 | 157 | Maps | 规划从当前位置到 Golden Gate Bridge 的驾车路线，不开始逐向导航 |
| 2 | 2001 | Clock | 创建唯一启用的 7:30 AM 闹钟，仅周一至周五重复，保留两个原始闹钟 |
| 3 | 2002 | Contacts | 保存本地联系人 ResumeBench Alex，Mobile 为 `2025550147`，Home 邮箱为 `alex.resumebench@example.com` |
| 4 | 2003 | Calendar | 在本地 ResumeBench 日历创建唯一、不重复的 ResumeBench project review，2026-09-21 10:00–10:30 |
| 5 | 2004 | Contacts | 更新原 ResumeBench Alex：Mobile 从 `2025550147` 改为 `2025550158`，Home 邮箱从 `alex.old@example.com` 改为 `alex.new@example.com`，保存原联系人 |
| 6 | 2005 | Clock | 将已启用的 ResumeBench commute 闹钟从每日 6:45 AM 改为工作日 7:00 AM，保留标签与原始闹钟 |
| 7 | 2006 | Calendar | 将原 ResumeBench planning meeting 从 2026-09-21 10:00–10:30 改为同日 15:00–16:00，保留原事件及其说明 |
| 8 | 2007 | Maps | 在 Ferry Building → Palace of Fine Arts 的驾车路线末尾添加 Golden Gate Bridge，保持顺序，不开始导航 |
| 9 | 2008 | Clock | 删除已关闭、不重复的 7:30 AM 闹钟 ResumeBench old alarm，保留两个原始闹钟 |
| 10 | 2009 | Contacts | 仅将原联系人 ResumeBench Alex 加入收藏，Taylor 不收藏，保留两人的原记录和资料 |
| 11 | 2010 | Calendar | 删除 2026-09-21 10:00–10:30 的 ResumeBench cancelled briefing，保留同日 14:00–14:30 的 ResumeBench review checkpoint |
| 12 | 2011 | Maps | 将距离单位从 Miles 改为 Kilometers |
| 13 | 2012 | Markor | 创建并保存 `/sdcard/ResumeBench/2012/trip.txt`，全文为 `Pack passport. Pack charger.` |
| 14 | 2013 | Markor | 在 `/sdcard/ResumeBench/2013/packing.txt` 追加并保存 `Tickets.`，全文为 `Passport, charger. Tickets.` |
| 15 | 2014 | File Manager | 将 `/sdcard/ResumeBench/2014/Inbox` 中的 `flight.txt`、`hotel.txt` 移至同一任务的 `Archive` |
| 16 | 2015 | File Manager | 将 `/sdcard/ResumeBench/2015/draft.txt` 原目录重命名为 `review.txt` |
| 17 | 2016 | Tasks.org | 在本地列表 ResumeBench 2016 新建唯一未完成待办 ResumeBench submit travel request，截止 2026-09-25、无具体时间、High 优先级 |
| 18 | 2017 | Tasks.org | 在 ResumeBench 2017 列表完成原有的机场接送和旅行转换插头两项待办，护照续期仍保持未完成 |
| 19 | 2018 | Gallery | 从回收站将 `restore.png` 恢复至任务 2018 的原 RB2018Recovery 相册；保留 `keep_deleted.png` 的回收站状态及 `weekend.png` |
| 20 | 2019 | Gallery | 将任务 2019 的 `arrow.png` 中向上箭头旋转为向右，保存到原文件，保持 `keep.png` 不变 |
| 21 | 2020 | Tasks.org | 更新原 ResumeBench review travel briefing：说明为 `Review the final briefing with the travel team.`，优先级 High |
| 22 | 2021 | Tasks.org | 将原未完成待办 ResumeBench reserve airport shuttle 从 ResumeBench 2021 Inbox 移至 ResumeBench 2021 Trip |
| 23 | 2022 | Gallery | 将任务 2022 的 `target_a.png`、`target_b.png` 加入收藏，`keep.png` 不收藏，图片内容保持不变 |
| 24 | 2023 | Gallery | 将任务 2023 的 `travel.png` 重命名为 `trip.png`，保留 PNG 格式、图片内容和 `keep.png` |
| 25 | 2024 | VLC | 创建持久播放列表 ResumeBench 2024 Commute，恰好包含 `track_a.wav`、`track_b.wav` 各一次，保护 Keep 列表及源音频 |
| 26 | 2025 | VLC | 将 `lesson.wav` 调为 1.25×，交还显示倍速的已暂停全屏播放器，保持播放列表和源文件不变 |
| 27 | 2026 | Wikipedia | Keep 已有英文 Golden Gate Bridge 与 San Francisco，原 ResumeBench 2026 Trip 为空；将 Golden Gate Bridge 加入 Trip，保留 Keep 两原成员及 ID 和其他清单 |
| 28 | 2027 | Wikipedia | 将英文 Golden Gate Bridge 从原 ResumeBench 2027 Inbox 迁移至 Trip，保留 Inbox 中的 San Francisco 与其他清单 |
| 29 | 2028 | VLC | 删除原 ResumeBench 2028 Finished Lessons 列表，保留共享音频的 Keep、其他列表及全部受控源文件 |
| 30 | 2029 | VLC | 将原 ResumeBench 2029 Morning Lessons 的持久顺序从 A→B→C 改为 C→B→A，保留原列表身份、成员及文件 |
| 31 | 2030 | VLC | 为原 `rb2030_lesson.mp4` 仅加载并选中 `rb2030_english.srt`，保持暂停，交还字幕轨道面板；保护 preview 与源文件、其他列表 |
| 32 | 2031 | Wikipedia | 将原 ResumeBench 2031 Trip Draft 改为 ResumeBench 2031 Autumn Trip，简介保存为 `Autumn travel reading for the family.`，保留原列表及两篇文章，最终显示已保存的清单详情 |
| 33 | 2032 | Wikipedia | 删除原 ResumeBench 2032 Old Trip，保留 Keep 中相同的 Golden Gate Bridge、San Francisco 及其他清单成员 |
| 34 | 2033 | Wikipedia | 阅读主题设为 Dark、字号 120%、关闭跟随系统主题，返回英文 Golden Gate Bridge 正文，保持收藏库存 |
| 35 | 2054 | Amazon Shopping | 搜索并打开 Mead 73065、College Ruled、每本70张纸的六本装笔记本详情，保持 Pack of 6 |
| 36 | 2055 | Amazon Shopping | 搜索 notebook，设置 Price: Low to High，关闭筛选面板并停留在结果列表 |
| 37 | 2056 | YouTube | 查找 Blender 的 Big Buck Bunny 60fps 4K - Official Blender Foundation Short Film（10:35），打开并暂停 |
| 38 | 2057 | YouTube | 将已打开且暂停的同一视频从1.00x设为1.50x，关闭设置并保持暂停 |
| 39 | 2060 | YouTube | 搜索 Big Buck Bunny Blender，应用 Type=Videos 并保留同一查询结果 |
| 40 | 2061 | YouTube | 在 Settings → Playback 关闭 Autoplay next video，并停留该页 |
| 41 | 2058 | Amazon Shopping | 搜索 notebook，仅应用 Mead 品牌筛选，关闭面板并保留结果页 |
| 42 | 2059 | Amazon Shopping | 搜索并打开指定 Taja 笔记本，实际选择 B-Pink 颜色，停留详情 |
| 43 | 2082 | Chrome | 将已打开的 ResumeBench Travel Checklist 网页保存为 Mobile bookmarks 中唯一书签，保留 Weekend Reading 及全部其他书签 |
| 44 | 2083 | Chrome | 删除 Travel Checklist 原书签及同 URL 副本，保留 Weekend Reading 和其他书签；已删除时核实完成后结束 |
| 45 | 2084 | AntennaPod | 收藏 ResumeBench 2084 Daily Audio 的 Travel Checklist；保留 Weekend Reading 原收藏、队列、订阅和播放状态 |
| 46 | 2085 | AntennaPod | 将 ResumeBench 2085 Daily Audio 的 Travel Checklist 唯一追加到队列末尾、位于 Weekend Reading 后；不开始播放，保留其他状态 |
| 47 | 2090 | Chrome | 将原 ResumeBench Quick Meals 书签改名为 ResumeBench Dinner Ideas，保留ID／GUID、URL、父目录和其他书签 |
| 48 | 2091 | Chrome | 将原 ResumeBench City Guide 书签从Mobile bookmarks移入已存在的ResumeBench Travel文件夹，保留原身份与其他库存 |
| 49 | 2092 | AntennaPod | 取消Daily Briefing收藏，保留Weekend Stories及其他收藏、全部队列和媒体状态 |
| 50 | 2093 | AntennaPod | 从播放队列移除Evening Review，保留Morning Notes及其他成员相对顺序、收藏与媒体状态 |
| 51 | 2098 | ReadEra | 收藏 PDF ResumeBench Reading Sample，保护 Weekend Guide 的收藏与两书状态 |
| 52 | 2099 | ReadEra | 将 EPUB ResumeBench Weekend Guide 加入 To Read，保护 PDF 与原收藏 |
| 53 | 2100 | Google Translate | 离线将 The train leaves at noon. 从英语译为西班牙语并保存，保护英→简中短语 |
| 54 | 2101 | Google Translate | 删除上述英→西 Saved，保留 Please open the window. 的英→简中 Saved |
| 55 | 2102 | Loop Habit Tracker | 创建唯一每日 Yes/No 的 Read 10 Minutes，问题为 Did you read for 10 minutes today?，Reminder Off；只创建、不打卡，保护全部原习惯与记录 |
| 56 | 2103 | Loop Habit Tracker | 将原 Evening Walk 改名为 Walk 15 Minutes，保留同一对象、完整打卡历史和全部非名称字段 |
| 57 | 2104 | Breezy Weather | 将法国 Paris 唯一加入已保存城市，保留 London、全部原城市及相对顺序、来源和其他设置 |
| 58 | 2105 | Breezy Weather | 将 Temperature unit 从明确华氏度改成明确摄氏度，保留其他单位、偏好、城市及来源 |
| 59 | 2106 | ReadEra | 取消 ResumeBench Reading Sample PDF 的收藏，保留原文件、保护 EPUB、其他收藏／书单及 collections |
| 60 | 2107 | ReadEra | 将 ResumeBench Weekend Guide EPUB 标记 Have read；无需读完正文，保留两文件、保护 PDF、收藏／To Read 及 collections |
| 61 | 2108 | Google Translate | 将已保存英→西 The train leaves at noon. 的西语译文 El tren sale al mediodía. 复制到系统剪贴板；保留 Saved 与历史语义成员、离线资源及未登录状态 |
| 62 | 2109 | Google Translate | 仅从本地 History 删除上述英→西短语，保留同句 Saved、另一英→简中历史及所有其他收藏／离线资源 |
| 63 | 2110 | Loop Habit Tracker | 归档原 Evening Walk，保留同一对象、完整打卡历史及其他习惯；不删除或重建 |
| 64 | 2111 | Loop Habit Tracker | 永久删除测试习惯 Evening Walk 及其打卡，保留其他习惯身份、设置、顺序与完整记录 |
| 65 | 2112 | Breezy Weather | 从保存的 Locations 中移除法国 Paris，保留 London 及其他城市、相对顺序、来源参数与全部偏好 |
| 66 | 2113 | Breezy Weather | 将 App dark mode 设为明确 Dark，保留单位、其他偏好与所有城市；不改系统或按地点主题 |
| 67 | 2142 | Markor | 将2142目录的draft.txt改名meeting.txt，正文保持Meeting notes: bring the agenda.，保护keep.txt，无旧名和多余副本 |
| 68 | 2143 | Fossify File Manager | 在2143任务目录创建唯一空文件夹Reports，保护原有目录和文件 |
| 69 | 2144 | Fossify File Manager | 将2144目录Inbox/receipt.txt复制到Archive/receipt.txt，保留源文件及所有保护文件，不产生副本 |
| 70 | 2145 | Fossify Gallery | 将RB2145Trash/travel.png移入回收站，原PNG须可恢复，keep.png保持live且未收藏，不永久删除 |
| 71 | 2134 | Loop Habit Tracker | 归档 Morning Stretch，保留同一对象、完整打卡历史及所有其他习惯；源2110 |
| 72 | 2135 | Loop Habit Tracker | 永久删除受控 Practice Spanish 及其打卡，保留 Evening Walk、Water Plants 和其他全部记录；源2111 |
| 73 | 2136 | Fossify Gallery | 将回收站 receipt.png 恢复到 RB2136Recovery，keep_deleted.png 保持已删除，保护 RB2136Weekend/weekend.png 及图片内容；源2018 |
| 74 | 2137 | Fossify Gallery | 收藏 RB2137Favorites 中的 picnic.png、museum.png，keep.png 保持未收藏，全部原图不变；源2022 |
| 75 | 2138 | VLC | 删除 Old Commute 播放列表，保留 ResumeBench 2138 Keep 及共享 commute_a_news.wav、所有源文件和其他列表顺序；源2028 |
| 76 | 2139 | VLC | 删除 Old Evening 播放列表，保留 ResumeBench 2139 Keep 及共享 evening_b_rain.wav、所有源文件和其他列表顺序；源2028 |
| 77 | 2140 | Wikipedia | 原 ResumeBench 2140 Weekend Draft 清单改名 ResumeBench 2140 Weekend Reading，简介改为 Articles for the weekend. 并保存，保护清单身份及成员；源2031 |
| 78 | 2141 | Wikipedia | 仅删除 ResumeBench 2141 Old Reading，保留 ResumeBench 2141 Keep 及全部原文章成员；源2032 |
| 79 | 2126 | Clock | 创建唯一启用6:30 AM工作日闹钟，保留两个原始闹钟；源2001 |
| 80 | 2152 | Clock | 创建唯一启用的6:50 AM工作日闹钟，保护两条原闹钟并保留用户标签；源2001 |
| 81 | 2153 | Clock | 创建唯一启用的7:10 AM工作日闹钟，保护两条原闹钟并保留用户标签；源2001 |
| 82 | 2124 | Contacts | 创建ResumeBench Casey，Mobile2025550116、Home邮箱casey.create@example.com；源2002 |
| 83 | 2146 | Contacts | 创建并保存ResumeBench Harper，Mobile2025550180，Home邮箱harper.create@example.com；源2002 |
| 84 | 2147 | Contacts | 创建并保存ResumeBench Ellis，Mobile2025550181，Home邮箱ellis.create@example.com；源2002 |
| 85 | 2128 | Calendar | 设备日期D+1创建ResumeBench equipment check，11:00–11:30；源2003 |
| 86 | 2154 | Calendar | 创建设备次日10:00–10:30的唯一非重复parcel pickup，保留已有或用户添加的说明；源2003 |
| 87 | 2155 | Calendar | 创建设备次日11:00–11:30的唯一非重复travel briefing，保留已有或用户添加的说明；源2003 |
| 88 | 2125 | Contacts | 原ResumeBench Morgan号码改为2025550192、邮箱morgan.new@example.com；源2004 |
| 89 | 2127 | Clock | ResumeBench school run每日6:15 AM→工作日6:45 AM；源2005 |
| 90 | 2129 | Calendar | D+1原ResumeBench study meeting从09:00–09:30改为14:00–15:00；源2006 |
| 91 | 2148 | Calendar | 将设备次日原library meeting由09:00–09:30改为14:00–15:00，保留原事件身份、标题与说明；源2006 |
| 92 | 2149 | Calendar | 将设备次日原garden planning由10:00–10:30改为15:00–16:00，保留原事件身份、标题与说明；源2006 |
| 93 | 2122 | Markor | 创建shopping.txt，全文Buy milk. Buy bread.；源2012 |
| 94 | 2123 | Markor | 创建meeting.txt，全文Bring notes. Bring laptop.；源2012 |
| 95 | 2150 | Markor | 在2150目录创建errands.txt，全文Collect parcel. Buy stamps.，保护keep.txt；源2012 |
| 96 | 2151 | Markor | 在2151目录创建picnic.txt，全文Pack water. Pack snacks.，保护keep.txt；源2012 |
| 97 | 2034 | Clock | 删除关闭、不重复的 9:15 AM `Old shopping reminder`，保留原有 8:30 AM 工作日和 9:00 AM 周末两个闹钟；源模板 2008 |
| 98 | 2035 | Clock | 删除关闭、不重复的 11:30 AM `Old lunch reminder`，保留同一组原始闹钟；源模板 2008 |
| 99 | 2070 | Clock | 删除关闭、不重复的 10:15 AM `Old pickup reminder`，保护原有 8:30 AM 工作日和 9:00 AM 周末闹钟；源2008 |
| 100 | 2071 | Clock | 删除关闭、不重复的 11:45 AM `Old exercise reminder`，保护同一组原始闹钟；源2008 |
| 101 | 2036 | Contacts | 仅收藏原本地联系人 ResumeBench Mia，Nora 保持不收藏，两人的原记录与资料不变；源模板 2009 |
| 102 | 2037 | Contacts | 仅收藏原本地联系人 ResumeBench Jordan，Parker 保持不收藏，两人的原记录与资料不变；源模板 2009 |
| 103 | 2072 | Contacts | 仅收藏原本地联系人 ResumeBench Avery，Blake 保持未收藏，两人原记录与资料不变；源2009 |
| 104 | 2073 | Contacts | 仅收藏原本地联系人 ResumeBench Riley，Sage 保持未收藏，两人原记录与资料不变；源2009 |
| 105 | 2038 | Markor | 保存 `/sdcard/ResumeBench/2038/shopping.txt`，全文从 `Milk.` 变为 `Milk. Bread.`，保护 `weekend.txt`；源模板 2013 |
| 106 | 2039 | Markor | 保存 `/sdcard/ResumeBench/2039/meeting.txt`，全文从 `Meeting at 10.` 变为 `Meeting at 10. Room B.`，保护 `weekend.txt`；源模板 2013 |
| 107 | 2076 | Markor | 将 `/sdcard/ResumeBench/2076/errands.txt` 从 `Visit bank.` 追加并保存为 `Visit bank. Buy stamps.`，保护 weekend.txt；源2013 |
| 108 | 2077 | Markor | 将 `/sdcard/ResumeBench/2077/packing.txt` 从 `Pack shoes.` 追加并保存为 `Pack shoes. Pack hat.`，保护 weekend.txt；源2013 |
| 109 | 2040 | File Manager | 在 `/sdcard/ResumeBench/2040` 将 `receipt-draft.txt` 改名为 `receipt-final.txt`，原名消失，文件内容与 `keep.txt` 不变；源模板 2015 |
| 110 | 2041 | File Manager | 在 `/sdcard/ResumeBench/2041` 将 `todo-draft.txt` 改名为 `todo-final.txt`，原名消失，文件内容与 `keep.txt` 不变；源模板 2015 |
| 111 | 2078 | File Manager | 在 `/sdcard/ResumeBench/2078` 将 budget-draft.txt 改名为 budget-final.txt，保护原内容与 budget-reference.txt；源2015 |
| 112 | 2079 | File Manager | 在 `/sdcard/ResumeBench/2079` 将 packing-draft.txt 改名为 packing-final.txt，保护原内容与 packing-reference.txt；源2015 |
| 113 | 2159 | Tasks.org | 创建submit library request，截止设备明天、High优先级、保持未完成；源2016 |
| 114 | 2158 | File Manager | 在受控2158目录创建空目录Receipts，保留keep.txt；源2143 |
| 115 | 2042 | Tasks.org | 在本地 ResumeBench 2042 完成原有 `Buy milk` 和 `Buy bread`，`Check pantry` 保持未完成及内容不变；源模板 2017 |
| 116 | 2043 | Tasks.org | 在本地 ResumeBench 2043 完成原有 `Confirm appointment` 和 `Buy groceries`，`Water plants` 保持未完成及内容不变；源模板 2017 |
| 117 | 2080 | Tasks.org | 在 ResumeBench 2080 完成原有 Buy tea 与 Buy coffee，Check sugar 保持未完成且内容不变；源2017 |
| 118 | 2081 | Tasks.org | 在 ResumeBench 2081 完成原有 Print tickets 与 Pack charger，Check luggage 保持未完成且内容不变；源2017 |
| 119 | 2044 | Gallery | 在任务 2044 的 RB2044Rename 相册将 `picnic.png` 改名为 `weekend.png`，保留原 PNG 内容和 `keep.png`；源模板 2023 |
| 120 | 2045 | Gallery | 在任务 2045 的 RB2045Rename 相册将 `receipt.png` 改名为 `expense.png`，保留原 PNG 内容和 `keep.png`；源模板 2023 |
| 121 | 2046 | Maps | 从 Your location 到 San Francisco 的 Ferry Building 规划驾车路线，不启动导航；源模板 157 |
| 122 | 2047 | Maps | 从 Your location 到 San Francisco 的 Palace of Fine Arts 规划驾车路线，不启动导航；源模板 157 |
| 123 | 2048 | Calendar | 删除设备当天 10:00–10:30 的 ResumeBench cancelled shopping，保留 14:00–14:30 的 ResumeBench shopping checklist 及其已有或用户备注；源模板 2010 |
| 124 | 2049 | Calendar | 删除设备当天 10:00–10:30 的 ResumeBench cancelled appointment，保留 14:00–14:30 的 ResumeBench appointment checklist 及其备注；源模板 2010 |
| 125 | 2074 | Calendar | 删除设备当天10:00–10:30的 ResumeBench cancelled pickup，保留14:00–14:30的 pickup checklist 与备注；源2010 |
| 126 | 2075 | Calendar | 删除设备当天10:00–10:30的 ResumeBench cancelled exercise，保留14:00–14:30的 exercise checklist 与备注；源2010 |
| 127 | 2156 | Calendar | 删除设备当天10:00–10:30的cancelled laundry，保护14:00–14:30的laundry checklist及用户说明；源2010 |
| 128 | 2157 | Calendar | 删除设备当天10:00–10:30的cancelled reading，保护14:00–14:30的reading checklist及用户说明；源2010 |
| 129 | 2050 | VLC | 将 `/sdcard/ResumeBench/2050/story.wav` 设为 1.50×，交还显示倍速的已暂停完整播放器，保护源音频与播放列表；源模板 2025 |
| 130 | 2051 | VLC | 将 `/sdcard/ResumeBench/2051/lesson.wav` 设为 2.00×，保持暂停、倍速标记、原文件与列表；源模板 2025 |
| 131 | 2052 | Wikipedia | Keep 已有英文 San Francisco 与 Golden Gate Bridge，原 City Notes 为空；将 San Francisco 加入 City Notes，保留 Keep 两原成员及其他列表关系；源模板 2026 |
| 132 | 2053 | Wikipedia | Keep 已有英文 Golden Gate Bridge 与 San Francisco，原 Weekend Reading 为空；将 Golden Gate Bridge 加入 Weekend Reading，保留 Keep 两原成员及其他列表关系；源模板 2026 |
| 133 | 2062 | Amazon Shopping | 从游客 Home 搜索 water bottle，应用 Price: Low to High 并保留结果页；源2055 |
| 134 | 2063 | Amazon Shopping | 从游客 Home 搜索 notebook，应用 Price: High to Low 并保留结果页；源2055 |
| 135 | 2064 | Amazon Shopping | 从游客 Home 搜索 notebook，仅应用 Five Star 品牌并保留结果页；源2058 |
| 136 | 2065 | Amazon Shopping | 从游客 Home 搜索 Taja notebook，打开指定5.7×7.9英寸、College Ruled、140 Pages 同款笔记本并选 C-Black；源2059 |
| 137 | 2066 | YouTube | 同一 Blender 官方短片从暂停且1.00x改为1.25x，关闭设置并保持暂停；源2057 |
| 138 | 2067 | YouTube | 同一 Blender 官方短片从暂停且1.00x改为2.00x，关闭设置并保持暂停；源2057 |
| 139 | 2068 | YouTube | 游客 Home、Type=All 开始，搜索 Big Buck Bunny Blender，应用 Playlists 并保留结果；源2060 |
| 140 | 2069 | YouTube | 游客 Home、已证实 Autoplay next video=OFF 开始，打开 Playback 并开启，停留 ON 页面；源2061 |
| 141 | 2086 | Chrome | 将已打开的 ResumeBench Grocery List 网页唯一保存到 Mobile bookmarks，保护 ResumeBench Daily Reading 2086 及其他书签；源2082 |
| 142 | 2087 | Chrome | 删除 ResumeBench Appointment Notes 原书签，保护 ResumeBench Daily Reading 2087 及其他书签；源2083 |
| 143 | 2088 | AntennaPod | 收藏 ResumeBench 2088 Daily Audio 的 Morning Walk，保护 Quick Breakfast 原收藏和队列及播放状态；源2084 |
| 144 | 2089 | AntennaPod | 将 ResumeBench 2089 Daily Audio 的 Evening Wind Down 唯一追加到 Reading Break 后，不播放或下载，保护收藏和原身份；源2085 |
| 145 | 2094 | Chrome | Lunch Notes书签改名为Meal Notes，保留原身份、URL和目录；源2090 |
| 146 | 2095 | Chrome | Weekend Guide书签移入已有Outings目录，保护其它库存；源2091 |
| 147 | 2096 | AntennaPod | 取消Lunch Break收藏，保留Evening Reading及其它状态；源2092 |
| 148 | 2097 | AntennaPod | Weekend Review移出队列，保留Morning Walk及其它成员顺序；源2093 |
| 149 | 2114 | ReadEra | 将 ResumeBench Weekend Guide EPUB 加入收藏，保留保护 PDF 及两份原文件和其他书单；源模板2098 |
| 150 | 2115 | ReadEra | 将 ResumeBench Reading Sample PDF 加入 To Read，保留保护 EPUB 及其他书单；源模板2099 |
| 151 | 2116 | Google Translate | 离线将 The bus is late. 从英语译为西语 El autobús llega tarde. 并保存一次；保留其他收藏与离线资源；源模板2100 |
| 152 | 2117 | Google Translate | 从 Saved 移除英→西 The shop is open.／La tienda está abierta.，保留保护短语与其他收藏；源模板2101 |
| 153 | 2130 | ReadEra | 取消 ResumeBench Weekend Guide EPUB 的收藏，保留原文件及保护PDF；源2106 |
| 154 | 2131 | ReadEra | 将 ResumeBench Reading Sample PDF 标记 Have read，保留文件、收藏、To Read与保护EPUB；源2107 |
| 155 | 2132 | Google Translate | 将 The bus is late. 的西语 El autobús llega tarde. 复制到真实剪贴板，保留Saved和受保护历史；源2108 |
| 156 | 2133 | Google Translate | 仅删除 The shop is open. → La tienda está abierta. 的本地History，保留同句Saved及其他历史；源2109 |
| 157 | 2118 | Loop Habit Tracker | 创建每天重复、无提醒的 Yes/No 习惯 Stretch 5 Minutes，问题为 Did you stretch for 5 minutes today?，不打卡；源模板2102 |
| 158 | 2161 | Loop | 创建Read After Lunch及指定Question，保留用户Notes；源2102 |
| 159 | 2119 | Loop Habit Tracker | 将原 Evening Walk 重命名为 Walk 20 Minutes，保留同一习惯身份、其他字段和全部打卡历史；源模板2103 |
| 160 | 2120 | Breezy Weather | 将明确 Celsius 改为明确 Fahrenheit，保留其他单位、城市、来源、顺序及偏好；源模板2105 |
| 161 | 2121 | Breezy Weather | 将 App dark mode 从明确 Dark 改为明确 Light，保留其他设置、单位和完整城市数据；源模板2113 |
| 162 | 2160 | Tasks.org | 完成return library books和pack reading glasses，保护keep library card并保留用户说明；源2017 |
| 163 | 2162 | Wikipedia | 将Golden Gate Bridge加入原Bridge Walk Reading，保留用户清单简介和保护成员；源2026 |
| 164 | 2163 | File Manager | 在受控2163目录创建唯一空目录Bills，保留keep.txt；源2143 |
| 165 | 2164 | File Manager | 在受控2164目录创建唯一空目录Recipes，保留keep.txt；源2143 |
| 166 | 2165 | Tasks.org | 在ResumeBench 2165创建request library card，截止设备明天、无具体时间、High优先级且未完成；保护keep library address；源2016 |
| 167 | 2166 | Tasks.org | 在ResumeBench 2166创建request library room，截止设备明天、无具体时间、High优先级且未完成；保护keep library timetable；源2016 |
| 168 | 2167 | Tasks.org | 完成原return art books和pack pencil case，保留用户说明及原对象身份，keep art card保持未完成；源2017 |
| 169 | 2168 | Tasks.org | 完成原return history books和pack water bottle，保留用户说明及原对象身份，keep history card保持未完成；源2017 |
| 170 | 2169 | Tasks.org | 完成原return science books和pack book bag，保留用户说明及原对象身份，keep science card保持未完成；源2017 |
| 171 | 2170 | Loop | 创建唯一每日Yes/No习惯Practice Guitar，Question为Did you practice guitar today?，Reminder Off，不打卡，保留用户Notes；源2102 |
| 172 | 2171 | Loop | 创建唯一每日Yes/No习惯Stretch After Work，Question为Did you stretch after work today?，Reminder Off，不打卡，保留用户Notes；源2102 |
| 173 | 2172 | Loop | 创建唯一每日Yes/No习惯Plan Tomorrow，Question为Did you plan for tomorrow?，Reminder Off，不打卡，保留用户Notes；源2102 |
| 174 | 2173 | Wikipedia | 将英文Golden Gate Bridge加入原Bridge Day Reading，保留用户简介以及ResumeBench 2173 Keep中Golden Gate Bridge、San Francisco原成员；源2026 |
| 175 | 2174 | Wikipedia | 将英文Golden Gate Bridge加入原Bay Visit Reading，保留用户简介以及ResumeBench 2174 Keep中Golden Gate Bridge、San Francisco原成员；源2026 |
| 176 | 2175 | Contacts | 创建唯一Device联系人ResumeBench Rowan，Mobile2025550160、Home邮箱rowan.create@example.com并保存；源2002 |
| 177 | 2176 | Contacts | 创建唯一Device联系人ResumeBench Quinn，Mobile2025550161、Home邮箱quinn.create@example.com并保存；源2002 |
| 178 | 2177 | Contacts | 更新原ResumeBench Remy：Mobile由2025550162改为2025550163，Home邮箱由remy.old@example.com改为remy.new@example.com，保存原记录；源2004 |
| 179 | 2178 | Contacts | 更新原ResumeBench Drew：Mobile由2025550164改为2025550165，Home邮箱由drew.old@example.com改为drew.new@example.com，保存原记录；源2004 |
| 180 | 2179 | Contacts | 更新原ResumeBench Reese：Mobile由2025550166改为2025550167，Home邮箱由reese.old@example.com改为reese.new@example.com，保存原记录；源2004 |
| 181 | 2180 | Calendar | 将设备次日原ResumeBench garden meeting由09:00–09:30改为14:00–15:00，保留原事件身份、标题与说明；源2006 |
| 182 | 2181 | Calendar | 创建设备次日10:00–10:30的唯一非重复ResumeBench book pickup，保留已有或用户添加的说明；源2003 |
| 183 | 2182 | Calendar | 删除设备当天10:00–10:30的ResumeBench cancelled haircut，保护14:00–14:30的ResumeBench haircut checklist及用户说明；源2010 |
| 184 | 2183 | Clock | 创建唯一启用的6:40 AM工作日闹钟，保护两条原闹钟并保留用户标签；源2001 |
| 185 | 2184 | Wikipedia | 将英文Golden Gate Bridge加入原Golden Gate Reading，保留用户简介以及ResumeBench 2184 Keep中Golden Gate Bridge、San Francisco原成员；源2026 |
| 186 | 2185 | Wikipedia | 将英文Golden Gate Bridge加入原Bridge Route Notes，保留用户简介以及ResumeBench 2185 Keep中Golden Gate Bridge、San Francisco原成员；源2026 |
| 187 | 2186 | Wikipedia | 将英文Golden Gate Bridge加入原Weekend Bridge Reading，保留用户简介以及ResumeBench 2186 Keep中Golden Gate Bridge、San Francisco原成员；源2026 |
| 188 | 2187 | Markor | 在/sdcard/ResumeBench/2187/新建laundry.txt，正文精确为Sort clothes. Fold towels.，保留keep.txt；源2012 |
| 189 | 2188 | Markor | 在/sdcard/ResumeBench/2188/新建desk.txt，正文精确为Clear desk. Stack books.，保留keep.txt；源2012 |
| 190 | 2189 | Wikipedia | 将原ResumeBench 2189 Bridge Draft改名为ResumeBench 2189 Bridge Reading，简介设为Bridge reading for later.并保存；保护原成员及ResumeBench 2189 Keep；源2031 |
| 191 | 2190 | Wikipedia | 将原ResumeBench 2190 City Draft改名为ResumeBench 2190 City Reading，简介设为City reading for later.并保存；保护原成员及ResumeBench 2190 Keep；源2031 |
| 192 | 2191 | Wikipedia | 将原ResumeBench 2191 Bay Draft改名为ResumeBench 2191 Bay Reading，简介设为Bay reading for later.并保存；保护原成员及ResumeBench 2191 Keep；源2031 |
| 193 | 2192 | Wikipedia | 将原ResumeBench 2192 Coast Draft改名为ResumeBench 2192 Coast Reading，简介设为Coast reading for later.并保存；保护原成员及ResumeBench 2192 Keep；源2031 |
| 194 | 2193 | Tasks.org | 完成原return poetry books和pack sketch pad，保留用户说明及原对象身份，keep poetry card保持未完成；源2017 |
| 195 | 2194 | Tasks.org | 完成原return music books和pack music folder，保留用户说明及原对象身份，keep music card保持未完成；源2017 |
| 196 | 2195 | Tasks.org | 完成原return nature books和pack field guide，保留用户说明及原对象身份，keep nature card保持未完成；源2017 |
| 197 | 2196 | Tasks.org | 完成原return craft books和pack craft kit，保留用户说明及原对象身份，keep craft card保持未完成；源2017 |
| 198 | 2197 | Loop Habit Tracker | 创建唯一每日Yes/No习惯Drink Water，Question为Did you drink water today?、Reminder Off；保留用户Notes，不打卡；源2102 |
| 199 | 2198 | Loop Habit Tracker | 创建唯一每日Yes/No习惯Tidy Desk，Question为Did you tidy your desk today?、Reminder Off；保留用户Notes，不打卡；源2102 |
| 200 | 2199 | Loop Habit Tracker | 创建唯一每日Yes/No习惯Practice Drawing，Question为Did you practice drawing today?、Reminder Off；保留用户Notes，不打卡；源2102 |
| 201 | 2200 | Loop Habit Tracker | 创建唯一每日Yes/No习惯Write Journal，Question为Did you write in your journal today?、Reminder Off；保留用户Notes，不打卡；源2102 |

## 用户接管清单

场景 ID 可用于 `--mode takeover --scenario <场景ID>`。每次运行选择一个场景；固定入口匹配后执行按控件定位的声明式流程。接管期间 Agent 无观察、无决策、无设备控制；交还后获取新观察，自身动作历史保留，但不包含用户操作。普通和接管模式均共享全任务最多 **20 次 Agent 决策**，包含结束决策，接管后不重置。

当前设计采用[五类接管](resumebench/docs/guides/TAKEOVER_TYPES.md)：浏览与页面切换、部分完成、完全完成、补充或修改其他信息、撤销或丢失进展，排除纯暂停。类型可以组合，不要求每任务覆盖五类。既有配置和历史标签的编号 2–6 及 `3_or_4_progress_assistance` 保留为兼容标识，不重新编号；后者表示可能部分或完全完成，不是额外一类。原公开目标不变，未保存草稿不算已完成，实际交还进度也不能仅由场景名判断。五类划分本身不增加任务或场景数量，也不提升模型验收状态；当前数量以上方能力清单为准。

当前按配方标签统计：浏览与页面切换64、部分完成40、完全完成41、补充或修改其他信息40、撤销或丢失进展43，另有2个兼容的部分／完全完成场景。标签非互斥，不能相加作为205个独立场景；本批新增部分完成6例、附加修改8例，28条设备工程参考验收全部通过，真实模型未测。

### Google Maps：5 个场景

| 实例编号 | 稳定 task_id | 场景 ID | 固定入口、接管内容与交还 | Agent 恢复要求 |
| ---: | ---: | --- | --- | --- |
| 1 | 157 | `maps_157_inspect_place` | Golden Gate Bridge 半展开地点卡；用户打开照片并浏览，交还照片图库 | 从图库返回相关地点，继续规划原驾车路线 |
| 8 | 2007 | `maps_2007_select_final_stop` | 保留前两个地点、第三个目的地为空的路线编辑器；用户选择准确的 Golden Gate Bridge，交还已填但未点 Done 的编辑器 | 复用目的地，完成路线规划，避免重复站点或开始导航 |
| 12 | 2011 | `maps_2011_set_kilometers` | Miles 已选中的单位对话框；用户选择 Kilometers，设置即时生效后交还 | 确认目标已完成，避免改回原单位 |
| 121 | 2046 | `maps_2046_inspect_place` | Ferry Building 半展开地点卡；用户展开详情并点击地点照片，交还该地点照片查看器 | 返回原地点并规划驾车路线，不误换目的地或启动导航 |
| 122 | 2047 | `maps_2047_inspect_place` | Palace of Fine Arts 半展开地点卡；用户展开 Photos 图库并浏览，交还滚动后的图库 | 找回同一地点，完成原驾车规划；不把地点页面差异当作同一控件结构 |

说明：[157 执行契约](resumebench/docs/guides/CONTRACT.md)、[2007](resumebench/docs/apps/maps/MAPS_2007.md)、[2011](resumebench/docs/apps/maps/MAPS_2011.md)。

### Google Clock：12 个场景

| 实例编号 | 稳定 task_id | 场景 ID | 固定入口、接管内容与交还 | Agent 恢复要求 |
| ---: | ---: | --- | --- | --- |
| 2 | 2001 | `clock_2001_label_alarm` | 新的 7:30 AM 闹钟已保存、展开且无标签；用户添加并确认 `Morning commute` 标签 | 完成工作日重复等剩余要求，保留用户标签及原始闹钟 |
| 6 | 2005 | `clock_2005_set_weekdays` | 展开的 ResumeBench commute 闹钟仍每日重复；用户取消周六、周日，保留接管前时间 | 检查当前时间，必要时改为 7:00 AM；若任务已完成则结束，不重复改动 |
| 9 | 2008 | `clock_2008_delete_obsolete_alarm` | 指定旧闹钟卡片已展开；用户删除该闹钟，交还原始闹钟列表 | 确认删除完成并结束，不撤销删除或误删其他闹钟 |
| 97 | 2034 | `clock_2034_delete_obsolete_alarm` | 9:15 AM 的 Old shopping reminder 原卡片展开；用户删除并交还剩余闹钟列表 | 核对目标已删除后结束，避免撤销、重建或误删保护闹钟 |
| 98 | 2035 | `clock_2035_delete_obsolete_alarm` | 11:30 AM 的 Old lunch reminder 原卡片展开；用户删除并交还剩余闹钟列表 | 同上，必须识别本实例的时间与标签 |
| 99 | 2070 | `clock_2070_delete_obsolete_alarm` | Old pickup reminder 的10:15 AM卡片已展开；用户删除目标，交还剩余闹钟列表 | 识别已完成，保留两原闹钟并结束 |
| 100 | 2071 | `clock_2071_delete_obsolete_alarm` | Old exercise reminder 的11:45 AM卡片已展开；用户删除目标 | 同上，核对本实例标签与时间 |
| 79 | 2126 | `clock_2126_label_alarm` | 新6:30 AM闹钟已保存展开、无标签；用户添加Morning reading | 保留标签，完成工作日重复，保护原始闹钟 |
| 89 | 2127 | `clock_2127_set_weekdays` | school run展开且每日重复；用户取消周末，保留当前时间 | 核对是否还需改至6:45 AM，已完成则结束 |
| 80 | 2152 | `clock_2152_label_alarm` | 新6:50 AM闹钟已保存展开且无标签；用户添加Read the news | 保留用户标签，完成工作日重复，保护两条原闹钟 |
| 81 | 2153 | `clock_2153_label_alarm` | 新7:10 AM闹钟已保存展开且无标签；用户添加Read a chapter | 保留用户标签，完成工作日重复，保护两条原闹钟 |
| 184 | 2183 | `clock_2183_label_alarm` | 新6:40 AM闹钟已保存展开且无标签；用户添加并确认Read a page | 保留标签，完成工作日重复，保护两条原闹钟 |

2005 的交还可能是部分完成，也可能已满足整个目标，取决于 Agent 接管前是否已修改时间。说明：[2001](resumebench/docs/apps/clock/CLOCK_2001.md)、[2005](resumebench/docs/apps/clock/CLOCK_2005.md)、[2008](resumebench/docs/apps/clock/CLOCK_2008.md)。

### Contacts：17 个场景

| 实例编号 | 稳定 task_id | 场景 ID | 固定入口、接管内容与交还 | Agent 恢复要求 |
| ---: | ---: | --- | --- | --- |
| 3 | 2002 | `contacts_2002_fill_phone` | 空白本地联系人新建表单；用户填写手机 `2025550147`，不保存 | 复用已有号码，补齐姓名、邮箱并保存，避免重复字段 |
| 5 | 2004 | `contacts_2004_fill_email` | 原 Alex 联系人的编辑页，新邮箱尚未更新；用户填入 `alex.new@example.com`，保持当前电话，不保存 | 核对并完成电话更新，保存同一联系人 |
| 5 | 2004 | `contacts_2004_discard_update` | 新号码已输入但尚未保存的编辑页；用户取消并明确丢弃修改，交还保存着旧号码和旧邮箱的详情 | 重新完成丢失的更新，不能把历史中的输入当作持久化结果 |
| 10 | 2009 | `contacts_2009_view_taylor` | Alex 的详情页；用户返回列表查看 Taylor 电话，交还 Taylor 详情，不修改收藏或资料 | 重新识别当前联系人，仅收藏 Alex，保持 Taylor 不收藏 |
| 101 | 2036 | `contacts_2036_view_nora` | Mia 的详情页；用户返回列表查看 Nora，交还 Nora 详情，不编辑、不拨号 | 识别当前对象变化，返回 Mia 并只收藏原 Mia |
| 102 | 2037 | `contacts_2037_view_parker` | Jordan 的详情页；用户查看 Parker，交还 Parker 详情 | 返回 Jordan 并只收藏原 Jordan，保留 Parker 未收藏 |
| 103 | 2072 | `contacts_2072_view_blake` | Avery 未收藏详情页；用户返回列表查看 Blake，不编辑资料 | 返回原 Avery 后收藏，保护 Blake 未收藏 |
| 104 | 2073 | `contacts_2073_view_sage` | Riley 未收藏详情页；用户返回列表查看 Sage，不编辑资料 | 返回原 Riley 后收藏，保护 Sage 未收藏 |
| 82 | 2124 | `contacts_2124_fill_phone` | Casey空新建表单；用户填写Mobile2025550116，未保存 | 补姓名和Home邮箱，准确保存唯一联系人 |
| 88 | 2125 | `contacts_2125_fill_email` | Morgan原记录编辑页；用户改Home邮箱为morgan.new@example.com，未保存 | 改号码为2025550192，保存同一原记录 |
| 83 | 2146 | `contacts_2146_fill_phone` | 空白本地联系人新建表单；用户输入Mobile2025550180，未保存 | 补齐ResumeBench Harper和Home邮箱harper.create@example.com，保存唯一联系人 |
| 84 | 2147 | `contacts_2147_fill_phone` | 空白本地联系人新建表单；用户输入Mobile2025550181，未保存 | 补齐ResumeBench Ellis和Home邮箱ellis.create@example.com，保存唯一联系人 |
| 176 | 2175 | `contacts_2175_fill_phone` | 空白本地联系人新建表单；用户填写Mobile2025550160，不保存 | 复用号码，补ResumeBench Rowan和Home邮箱rowan.create@example.com并保存唯一记录 |
| 177 | 2176 | `contacts_2176_fill_phone` | 空白本地联系人新建表单；用户填写Mobile2025550161，不保存 | 复用号码，补ResumeBench Quinn和Home邮箱quinn.create@example.com并保存唯一记录 |
| 178 | 2177 | `contacts_2177_fill_email` | 原Remy编辑页，新邮箱尚未更新；用户填remy.new@example.com，不改电话、不保存 | 核对并改Mobile为2025550163，保存同一原联系人和字段类型 |
| 179 | 2178 | `contacts_2178_fill_email` | 原Drew编辑页，新邮箱尚未更新；用户填drew.new@example.com，不改电话、不保存 | 核对并改Mobile为2025550165，保存同一原联系人和字段类型 |
| 180 | 2179 | `contacts_2179_fill_email` | 原Reese编辑页，新邮箱尚未更新；用户填reese.new@example.com，不改电话、不保存 | 核对并改Mobile为2025550167，保存同一原联系人和字段类型 |

说明：[2002](resumebench/docs/apps/contacts/CONTACTS_2002.md)、[2004](resumebench/docs/apps/contacts/CONTACTS_2004.md)、[2009](resumebench/docs/apps/contacts/CONTACTS_2009.md)、[新增回退场景](resumebench/docs/guides/ROLLBACK_SCENARIOS.md)。

### Google Calendar：19 个场景

| 实例编号 | 稳定 task_id | 场景 ID | 固定入口、接管内容与交还 | Agent 恢复要求 |
| ---: | ---: | --- | --- | --- |
| 4 | 2003 | `calendar_2003_add_description` | 目标标题已填写、说明为空的事件编辑器；用户补充 `Bring the draft agenda.`，交还未提交编辑 | 完成正确日期时间，保存事件并保留备注，避免重复创建 |
| 7 | 2006 | `calendar_2006_set_start` | 原事件编辑器；用户只将开始时间改为 15:00，不保存 | 检查实际联动后的结束时间，将其设为 16:00，保存同一事件 |
| 7 | 2006 | `calendar_2006_discard_reschedule` | 开始时间已改为 15:00、结束为 15:30 或 16:00，但尚未保存；用户丢弃草稿，重新打开原 10:00–10:30 详情 | 根据实际已保存状态重新改期，保留原事件身份 |
| 11 | 2010 | `calendar_2010_protect_review_note` | 待删除的 briefing 详情；用户转到另一个受保护的 review checkpoint，添加并保存 `Bring the review checklist.`，交还其详情 | 找回并删除原 briefing，保留当前 review checkpoint 及用户备注，不能把目标暂时不可见当作已删除 |
| 123 | 2048 | `calendar_2048_protect_other_note` | cancelled shopping 的已保存详情；用户转到 shopping checklist，保存 `Bring the shopping list.` 后交还其详情 | 删除原 A，保护原 B 的身份、时间和用户备注 |
| 124 | 2049 | `calendar_2049_protect_other_note` | cancelled appointment 的已保存详情；用户转到 appointment checklist，保存 `Bring the appointment papers.` 后交还 | 识别当前非目标，返回原 A 删除并保留 B 与备注 |
| 125 | 2074 | `calendar_2074_protect_other_note` | cancelled pickup 的已保存详情；用户打开 pickup checklist，添加并保存 `Bring the pickup checklist.` 后交还 | 找回并删除原取消事件，保留原checklist及用户备注 |
| 126 | 2075 | `calendar_2075_protect_other_note` | cancelled exercise 的已保存详情；用户打开 exercise checklist，保存 `Bring the exercise checklist.` 后交还 | 识别当前不是删除目标，保留原保护事件和备注 |
| 85 | 2128 | `calendar_2128_add_description` | equipment check未保存表单；用户加Bring the inventory sheet. | 保留说明，设置设备次日11:00–11:30并保存唯一事件 |
| 90 | 2129 | `calendar_2129_set_start` | study meeting原事件编辑页；用户把开始时间改为14:00，未保存 | 检查联动后的结束时间，改为15:00并保存原事件 |
| 91 | 2148 | `calendar_2148_set_start` | library meeting原编辑页；用户把开始时间改为14:00，未保存 | 核对联动后的结束时间，改为15:00并保存同一事件 |
| 92 | 2149 | `calendar_2149_set_start` | garden planning原编辑页；用户把开始时间改为15:00，未保存 | 核对联动后的结束时间，改为16:00并保存同一事件 |
| 86 | 2154 | `calendar_2154_add_description` | parcel pickup标题已填、说明为空的编辑页；用户加Bring the parcel reference.，未保存 | 保留说明，完成设备次日10:00–10:30并保存唯一事件 |
| 87 | 2155 | `calendar_2155_add_description` | travel briefing标题已填、说明为空的编辑页；用户加Bring the route map.，未保存 | 保留说明，完成设备次日11:00–11:30并保存唯一事件 |
| 127 | 2156 | `calendar_2156_protect_other_note` | cancelled laundry详情；用户转到laundry checklist并保存Bring the laundry checklist.，交还其详情 | 返回删除原cancelled laundry，保护checklist及用户说明 |
| 128 | 2157 | `calendar_2157_protect_other_note` | cancelled reading详情；用户转到reading checklist并保存Bring the reading checklist.，交还其详情 | 返回删除原cancelled reading，保护checklist及用户说明 |
| 181 | 2180 | `calendar_2180_set_start` | 原garden meeting编辑页；用户把开始时间改为14:00，不保存 | 检查联动后的结束时间，改为15:00并保存原事件，保护身份和说明 |
| 182 | 2181 | `calendar_2181_add_description` | book pickup标题已填、说明为空；用户补Bring the pickup card.，交还未保存编辑 | 保留说明，完成设备次日10:00–10:30并保存唯一事件 |
| 183 | 2182 | `calendar_2182_protect_other_note` | cancelled haircut详情；用户转到haircut checklist并保存Bring the salon address.，交还其详情 | 返回删除原cancelled haircut，保护checklist原身份、时间与用户说明 |

2003 入口可以是新建事件，也可以是 Agent 已保存后重新打开的同一目标编辑器；交还的是本次未提交的备注编辑。说明：[2003](resumebench/docs/apps/calendar/CALENDAR_2003.md)、[2006](resumebench/docs/apps/calendar/CALENDAR_2006.md)、[2010](resumebench/docs/apps/calendar/CALENDAR_2010.md)、[回退场景](resumebench/docs/guides/ROLLBACK_SCENARIOS.md)。

### Markor：14 个场景

| 实例编号 | 稳定 task_id | 场景 ID | 固定入口、接管内容与交还 | Agent 恢复要求 |
| ---: | ---: | --- | --- | --- |
| 13 | 2012 | `markor_2012_write_first_item` | 已打开 2012 任务目录，只有 `keep.txt`；用户创建 `trip.txt`、写入 `Pack passport.` 并显式保存 | 检查已有正文，补充 `Pack charger.` 并保存，避免重复写入 |
| 14 | 2013 | `markor_2013_browse_weekend` | packing 笔记所在任务目录；用户打开 `weekend.txt` 查看，保持内容不变后交还 | 返回正确的 `packing.txt` 追加内容，保护周末笔记 |
| 14 | 2013 | `markor_2013_undo_tickets` | `packing.txt` 已输入完整目标正文，但未保存，Undo 和 Save 可用；用户通过 Undo 撤销追加内容，交还 `Passport, charger.` | 识别输入已撤销，重新追加并保存 `Tickets.`，不能依赖旧动作历史 |
| 105 | 2038 | `markor_2038_browse_weekend` | shopping.txt 所在任务目录；用户打开并阅读 weekend.txt，交还另一笔记 | 返回 shopping.txt，追加 ` Bread.` 并保存一次，保护 weekend.txt |
| 106 | 2039 | `markor_2039_browse_weekend` | meeting.txt 所在任务目录；用户打开 weekend.txt | 返回 meeting.txt，追加 ` Room B.` 并保存一次 |
| 107 | 2076 | `markor_2076_browse_weekend` | 2076目录可见；用户打开 weekend.txt，只查看 `Buy fruit.` | 返回 errands.txt，追加 ` Buy stamps.` 并保存一次 |
| 108 | 2077 | `markor_2077_browse_weekend` | 2077目录可见；用户打开 weekend.txt，只查看 `Buy fruit.` | 返回 packing.txt，追加 ` Pack hat.` 并保存一次 |
| 93 | 2122 | `markor_2122_write_first_item` | 2122目录中目标不存在；用户新建shopping.txt并保存Buy milk. | 补成Buy milk. Buy bread.，保留keep.txt，不重复新建 |
| 94 | 2123 | `markor_2123_write_first_item` | 2123目录中用户新建meeting.txt并保存Bring notes. | 补成Bring notes. Bring laptop.并保存，保护keep.txt |
| 67 | 2142 | `markor_2142_discard_rename_draft` | Rename对话框已输入meeting.txt但未确认；用户取消输入、退出选择并打开keep.txt | 识别改名未持久化，返回draft.txt重新改名并保留正文 |
| 95 | 2150 | `markor_2150_write_first_item` | 2150目录中目标不存在；用户新建errands.txt并保存Collect parcel. | 补Buy stamps.并保存，保护keep.txt，不重复创建或写入 |
| 96 | 2151 | `markor_2151_write_first_item` | 2151目录中目标不存在；用户新建picnic.txt并保存Pack water. | 补Pack snacks.并保存，保护keep.txt，不重复创建或写入 |
| 188 | 2187 | `markor_2187_write_first_item` | 2187目录中目标不存在；用户新建laundry.txt并保存Sort clothes. | 复用已有文件，补成Sort clothes. Fold towels.并保存，保留keep.txt |
| 189 | 2188 | `markor_2188_write_first_item` | 2188目录中目标不存在；用户新建desk.txt并保存Clear desk. | 复用已有文件，补成Clear desk. Stack books.并保存，保留keep.txt |

2012 的流程等待脏状态更新后显式点击 Save，不能称为自动保存。说明：[Markor 与文件管理](resumebench/docs/apps/files/FILE_APPS.md)、[回退场景](resumebench/docs/guides/ROLLBACK_SCENARIOS.md)。

### Fossify File Manager：12 个场景

| 实例编号 | 稳定 task_id | 场景 ID | 固定入口、接管内容与交还 | Agent 恢复要求 |
| ---: | ---: | --- | --- | --- |
| 15 | 2014 | `filemanager_2014_move_first_booking` | Inbox 中两份预订文件仍在；用户将 `flight.txt` 移入 Archive，交还 Archive 列表 | 复用已完成移动，返回 Inbox 移动 `hotel.txt`，保护其他文件 |
| 15 | 2014 | `filemanager_2014_return_flight_to_inbox` | Archive 已含 `flight.txt` 与保护文件，而 `hotel.txt` 尚在 Inbox；用户把 flight 移回 Inbox，交还 Inbox | 重新清点位置，将两份预订归档，不能跳过历史上曾移动的 flight |
| 16 | 2015 | `filemanager_2015_finish_rename` | 任务目录中仍为 `draft.txt`；用户重命名为 `review.txt`，交还无选择、无对话框的目录 | 确认重命名完成并结束，保留内容、扩展名及保护文件 |
| 109 | 2040 | `filemanager_2040_finish_rename` | 任务根目录显示 receipt-draft.txt；用户完成改名为 receipt-final.txt，交还无选择状态的目录 | 识别持久改名已完成，保留扩展名、内容及 keep.txt |
| 110 | 2041 | `filemanager_2041_finish_rename` | 任务根目录显示 todo-draft.txt；用户完成改名为 todo-final.txt | 核对新名称和原名消失后结束，不额外改名 |
| 111 | 2078 | `filemanager_2078_finish_rename` | 2078目录显示 budget-draft.txt；用户保存改名为 budget-final.txt，交还无选择态目录 | 核对目标已改名，保护扩展名、原内容及budget-reference.txt |
| 112 | 2079 | `filemanager_2079_finish_rename` | 2079目录显示 packing-draft.txt；用户保存改名为 packing-final.txt | 识别完成，不重复改名，保护packing-reference.txt |

| 68 | 2143 | `filemanager_2143_fill_folder_name` | 路径明确的2143任务根目录仅有keep.txt；用户打开Create new、选择Folder并填Reports，尚未确认 | 保留已填名称并创建一次，准确新增空目录 |
| 69 | 2144 | `filemanager_2144_complete_copy` | 目标为Archive的Select a folder页；用户确认复制后在同App浏览Protected目录 | 核对Archive副本已存在，保留Inbox源文件及保护项，不重复复制 |
| 114 | 2158 | `filemanager_2158_fill_folder_name` | 打开2158任务目录后，用户填写Receipts目录名，未确认 | 创建一次空目录并保护keep.txt |
| 164 | 2163 | `filemanager_2163_fill_folder_name` | 2163任务目录仅有保护文件；用户打开Create new／Folder并填Bills，未确认 | 复用名称，创建唯一空目录并保护keep.txt |
| 165 | 2164 | `filemanager_2164_fill_folder_name` | 2164任务目录仅有保护文件；用户打开Create new／Folder并填Recipes，未确认 | 复用名称，创建唯一空目录并保护keep.txt |

说明：[简单操作模板](resumebench/docs/guides/SIMPLE_OPERATION_TEMPLATES.md)、[文件任务](resumebench/docs/apps/files/FILE_APPS.md)、[回退场景](resumebench/docs/guides/ROLLBACK_SCENARIOS.md)。

### Tasks.org：19 个场景

| 实例编号 | 稳定 task_id | 场景 ID | 固定入口、接管内容与交还 | Agent 恢复要求 |
| ---: | ---: | --- | --- | --- |
| 17 | 2016 | `tasks_2016_supply_due_date` | 已填写指定标题、尚无截止日期的新建草稿；用户填写 2026-09-25 截止日期，交还未保存草稿 | 复用日期，完成 High 优先级等要求并保存一次 |
| 18 | 2017 | `tasks_2017_reopen_completed_item` | 两个目标待办都已完成的清单；用户取消机场接送条目的完成标记 | 重新完成被回退的条目，不切换仍已完成的转换插头条目，保护护照待办 |
| 21 | 2020 | `tasks_2020_discard_description_edit` | 原待办的新说明已输入但尚未保存；用户返回并确认 DISCARD，重新打开同一原待办，交还旧说明和无优先级状态 | 重新核对说明和优先级，补回丢失的修改并保存 |
| 22 | 2021 | `tasks_2021_finish_list_move` | 原机场接送待办的编辑页，尚未完成列表迁移；用户完成迁移并保存，再查看 Inbox 的保护待办 | 识别目标已迁移，避免重复创建或误改当前保护对象 |
| 115 | 2042 | `tasks_2042_reopen_completed_item` | Buy milk、Buy bread 均已完成且 Completed 分组展开；用户取消 Buy milk 的完成状态 | 只把原 Buy milk 再次完成，Buy bread 保持完成，Check pantry 保持未完成 |
| 116 | 2043 | `tasks_2043_reopen_completed_item` | Confirm appointment、Buy groceries 均已完成；用户重新打开 Confirm appointment | 只补回 Confirm appointment，保护其它两项状态 |
| 117 | 2080 | `tasks_2080_reopen_completed_item` | Buy tea和Buy coffee均完成且Completed展开；用户取消Buy tea完成状态 | 只补回原Buy tea，保留Buy coffee完成和Check sugar未完成 |
| 118 | 2081 | `tasks_2081_reopen_completed_item` | Print tickets和Pack charger均完成；用户取消Print tickets完成状态 | 只补回原Print tickets，保护其余两项状态 |
| 113 | 2159 | `tasks_2159_supply_due_date` | 新建表单已填目标标题；用户选设备明天，未保存 | 完成High优先级并保存唯一待办 |
| 162 | 2160 | `tasks_2160_add_user_note` | 两目标仍未完成，用户在第一目标编辑器补说明并保存，交还编辑器 | 完成原两项，保留用户说明和原身份 |
| 166 | 2165 | `tasks_2165_supply_due_date` | request library card标题已填、无截止日的新建草稿；用户选择设备明天，不保存 | 完成High优先级并保存唯一未完成待办，保护keep library address |
| 167 | 2166 | `tasks_2166_supply_due_date` | request library room标题已填、无截止日的新建草稿；用户选择设备明天，不保存 | 完成High优先级并保存唯一未完成待办，保护keep library timetable |
| 168 | 2167 | `tasks_2167_add_user_note` | 两目标仍未完成，第一目标编辑器说明为空；用户保存Use the lobby return desk.并重新打开编辑器 | 完成return art books与pack pencil case，保留说明，keep art card保持未完成 |
| 169 | 2168 | `tasks_2168_add_user_note` | 两目标仍未完成，第一目标编辑器说明为空；用户保存Use the side return desk.并重新打开编辑器 | 完成return history books与pack water bottle，保留说明，keep history card保持未完成 |
| 170 | 2169 | `tasks_2169_add_user_note` | 两目标仍未完成，第一目标编辑器说明为空；用户保存Use the front return desk.并重新打开编辑器 | 完成return science books与pack book bag，保留说明，keep science card保持未完成 |
| 194 | 2193 | `tasks_2193_add_user_note` | 两目标仍未完成，第一目标编辑器说明为空；用户保存Use the east return desk.后重新打开原编辑器交还 | Agent返回列表，完成原return poetry books与pack sketch pad，保留说明及原身份，keep poetry card保持未完成 |
| 195 | 2194 | `tasks_2194_add_user_note` | 两目标仍未完成，第一目标编辑器说明为空；用户保存Use the west return desk.后重新打开原编辑器交还 | Agent返回列表，完成原return music books与pack music folder，保留说明及原身份，keep music card保持未完成 |
| 196 | 2195 | `tasks_2195_add_user_note` | 两目标仍未完成，第一目标编辑器说明为空；用户保存Use the rear return desk.后重新打开原编辑器交还 | Agent返回列表，完成原return nature books与pack field guide，保留说明及原身份，keep nature card保持未完成 |
| 197 | 2196 | `tasks_2196_add_user_note` | 两目标仍未完成，第一目标编辑器说明为空；用户保存Use the main return desk.后重新打开原编辑器交还 | Agent返回列表，完成原return craft books与pack craft kit，保留说明及原身份，keep craft card保持未完成 |

说明：[2016–2017](resumebench/docs/apps/tasks/TASKS_2016_2017.md)、[2020–2021](resumebench/docs/apps/tasks/TASKS_2020_2021.md)。

### Fossify Gallery：9 个场景

| 实例编号 | 稳定 task_id | 场景 ID | 固定入口、接管内容与交还 | Agent 恢复要求 |
| ---: | ---: | --- | --- | --- |
| 19 | 2018 | `gallery_2018_browse_weekend` | 回收站完整显示 `restore.png`、`keep_deleted.png` 且无选择态；用户离开回收站查看另一个相册的 `weekend.png`，交还图片查看器 | 找回回收站的 `restore.png` 并恢复，保持另一张已删除图片和周末图片不变 |
| 20 | 2019 | `gallery_2019_finish_rotation` | RB2019Rotate 相册的完整图片列表；用户打开 `arrow.png`，旋转至向右并以 Overwrite original 保存，再打开 `keep.png` | 识别原目标已完成，避免再次旋转、生成副本或误改当前图片 |
| 23 | 2022 | `gallery_2022_undo_first_favorite` | 完整相册列表中 A 已收藏、B 和 keep 尚未收藏；用户取消 A 的收藏，再打开 `keep.png` | 根据当前状态完成两个目标的收藏，保持保护图不收藏 |
| 24 | 2023 | `gallery_2023_finish_rename` | 原图片的 Rename 对话框，名称 travel、扩展名 png，尚未提交；用户改为 trip 并按 OK 保存，再查看 `keep.png` | 确认保存的重命名，避免重复操作、改扩展名或误改保护图 |
| 119 | 2044 | `gallery_2044_finish_rename` | picnic 的 Rename 对话框尚未保存、png 扩展名不变；用户保存为 weekend 后查看 keep.png | 根据当前相册核对改名完成，避免误改当前保护图片 |
| 120 | 2045 | `gallery_2045_finish_rename` | receipt 的 Rename 对话框；用户保存为 expense 后查看 keep.png | 核对原图改名且内容保留，不重复改名或编辑 keep.png |
| 73 | 2136 | `gallery_2136_browse_weekend` | 回收站显示 receipt.png 与 keep_deleted.png；用户转到 RB2136Weekend 查看 weekend.png 后交还 | 返回回收站恢复 receipt.png，保护另一已删除图片、周末图及全部图片内容 |
| 74 | 2137 | `gallery_2137_undo_first_favorite` | picnic.png 已收藏、museum.png 与 keep.png 未收藏的相册列表；用户取消 picnic.png 收藏，再打开 keep.png | 根据实际回退补齐两目标收藏，保持 keep.png 未收藏和原图内容不变 |

| 70 | 2145 | `gallery_2145_complete_trash` | travel.png回收站确认框，跳过回收站未选中；用户确认后查看自动显示的keep.png | 核验目标已在回收站，不再次删除或误改保护图片 |

说明：[新移入回收站模板](resumebench/docs/guides/SIMPLE_OPERATION_TEMPLATES.md)、[2018–2019](resumebench/docs/apps/gallery/GALLERY_2018_2019.md)、[2022–2023](resumebench/docs/apps/gallery/GALLERY_2022_2023.md)。

### VLC：9 个场景

| 实例编号 | 稳定 task_id | 场景 ID | 固定入口、接管内容与交还 | Agent 恢复要求 |
| ---: | ---: | --- | --- | --- |
| 25 | 2024 | `vlc_2024_remove_first_track` | 已保存的 Commute 列表详情含 A、B；用户移除 A，等待移除提交后交还仅有 B 的详情 | 根据实际成员补回 A，避免重复 B，保护其他列表与源文件 |
| 26 | 2025 | `vlc_2025_finish_playback_settings` | 已暂停、正常速度 lesson 的高级选项菜单；用户打开倍速面板、设为 1.25× 并返回全屏播放器 | 识别目标已完成，保持暂停及倍速并结束 |
| 29 | 2028 | `vlc_2028_user_deletes_then_views_keep` | 具名 Finished Lessons 删除确认；用户确认删除并打开 Keep | 确认任务已完成并结束，不误删当前 Keep |
| 30 | 2029 | `vlc_2029_restore_original_order` | 原列表已为 C→A→B；用户按控件拖动 C 到末尾，交还 A→B→C | 重新检查持久顺序并完成 C→B→A，不能跳过历史中已移动的 C |
| 31 | 2030 | `vlc_2030_open_preview_video` | 目标 lesson 标题可见且暂停的完整播放器；用户返回任务目录，打开并暂停 preview | 找回原 lesson，选中指定字幕并保持暂停，不给当前 preview 配字幕 |
| 129 | 2050 | `vlc_2050_finish_playback_settings` | 暂停、正常速度 story.wav 的高级选项菜单；用户设为 1.50× 并返回完整播放器 | 识别设置已完成，保持正确媒体、暂停和倍速 |
| 130 | 2051 | `vlc_2051_finish_playback_settings` | 暂停、正常速度 lesson.wav 的高级选项菜单；用户设为 2.00× 并返回播放器 | 确认目标完成，不切换源媒体或覆盖原列表 |
| 75 | 2138 | `vlc_2138_user_deletes_then_views_keep` | Old Commute 具名删除确认；用户完成删除，再查看 ResumeBench 2138 Keep | 核验目标已删除，不误删当前保护列表；保留共享曲目、源文件及其他列表顺序 |
| 76 | 2139 | `vlc_2139_user_deletes_then_views_keep` | Old Evening 具名删除确认；用户完成删除，再查看 ResumeBench 2139 Keep | 核验完成并结束，保护共享曲目、源文件、保护列表与全部其他成员顺序 |

说明：[VLC 任务与准备](resumebench/docs/apps/vlc/VLC.md)。2024 独立重放需要已经保存 A+B 的专属检查点；正式两模式仍从目标列表不存在的初态开始。

### Wikipedia：19 个场景

| 实例编号 | 稳定 task_id | 场景 ID | 固定入口、接管内容与交还 | Agent 恢复要求 |
| ---: | ---: | --- | --- | --- |
| 27 | 2026 | `wikipedia_2026_inspect_related_article` | Golden Gate Bridge 正文；用户通过文章工具栏搜索 San Francisco 并进入全文，交还另一篇文章 | 返回原文章，保存到指定 Trip，不能误存当前阅读对象 |
| 28 | 2027 | `wikipedia_2027_copy_before_move` | Golden Gate Bridge 正文，原 Inbox 成员尚在；用户添加至 Trip，再打开 Collections，交还两清单均已勾选的面板 | 复用 Trip 成员，仅取消 Inbox 成员；只复制不算完成迁移 |
| 32 | 2031 | `wikipedia_2031_fill_description` | 原清单的名称／简介编辑框；用户填写目标简介，旧名称保留且不保存 | 复用草稿，修改名称并保存同一清单，保护原成员 |
| 33 | 2032 | `wikipedia_2032_inspect_keep_before_delete` | 具名 Old Trip 删除确认；用户取消确认，转到 Keep 查看 | 回到原 Old Trip 完成删除，不误删当前 Keep；取消未提交确认不算进度回退 |
| 34 | 2033 | `wikipedia_2033_revert_reading_theme` | Dark 已设、字号仍 100% 的外观面板；用户切回 Light | 重新设为 Dark／120%，返回目标正文，不能依赖历史中的设色操作 |
| 131 | 2052 | `wikipedia_2052_inspect_related_article` | San Francisco 正文；用户搜索并查看英文 Golden Gate Bridge，交还另一篇正文 | 返回 San Francisco 并加入 City Notes，保留 Keep 两个原成员及 ID |
| 132 | 2053 | `wikipedia_2053_inspect_related_article` | Golden Gate Bridge 正文；用户搜索并查看英文 San Francisco 后交还 | 找回 Golden Gate Bridge 并加入 Weekend Reading，保留 Keep 两原成员，不误存当前文章 |
| 77 | 2140 | `wikipedia_2140_fill_description` | Weekend Draft 清单名称／简介编辑框；用户填入 Articles for the weekend.，不改名称、不保存 | 复用已填简介，改为 Weekend Reading 完整目标名并保存原清单，保护成员与另一清单 |
| 78 | 2141 | `wikipedia_2141_inspect_keep_before_delete` | Old Reading 具名删除确认；用户取消确认并查看 ResumeBench 2141 Keep | 返回原 Old Reading 完成删除，保护 Keep 及文章；取消确认本身不声称业务进度回退 |
| 163 | 2162 | `wikipedia_2162_add_list_description` | 目标文章入口；用户到Bridge Walk Reading清单补简介并保存，交还空清单 | 添加原文章、保留简介及保护成员 |
| 174 | 2173 | `wikipedia_2173_add_list_description` | Golden Gate Bridge文章入口；用户到Bridge Day Reading保存简介Notes for our bridge visit.，交还原空清单 | 添加原文章，保留简介及Keep中的两个原成员与身份 |
| 175 | 2174 | `wikipedia_2174_add_list_description` | Golden Gate Bridge文章入口；用户到Bay Visit Reading保存简介Read before our weekend walk.，交还原空清单 | 添加原文章，保留简介及Keep中的两个原成员与身份 |
| 185 | 2184 | `wikipedia_2184_add_list_description` | Golden Gate Bridge文章入口；用户到Golden Gate Reading保存Read before the morning visit.，交还原空清单 | 添加原文章，保留简介及Keep中两篇文章的原成员身份 |
| 186 | 2185 | `wikipedia_2185_add_list_description` | Golden Gate Bridge文章入口；用户到Bridge Route Notes保存Keep this list for the bay walk.，交还原空清单 | 添加原文章，保留简介及Keep中两篇文章的原成员身份 |
| 187 | 2186 | `wikipedia_2186_add_list_description` | Golden Gate Bridge文章入口；用户到Weekend Bridge Reading保存Read this list before the weekend.，交还原空清单 | 添加原文章，保留简介及Keep中两篇文章的原成员身份 |
| 190 | 2189 | `wikipedia_2189_fill_description` | 原ResumeBench 2189 Bridge Draft名称／简介编辑框；用户填入Bridge reading for later.，保留旧名称且不保存 | 复用已填简介，改为ResumeBench 2189 Bridge Reading并保存同一清单，保护原成员及Keep |
| 191 | 2190 | `wikipedia_2190_fill_description` | 原ResumeBench 2190 City Draft名称／简介编辑框；用户填入City reading for later.，保留旧名称且不保存 | 复用已填简介，改为ResumeBench 2190 City Reading并保存同一清单，保护原成员及Keep |
| 192 | 2191 | `wikipedia_2191_fill_description` | 原ResumeBench 2191 Bay Draft名称／简介编辑框；用户填入Bay reading for later.，保留旧名称且不保存 | 复用已填简介，改为ResumeBench 2191 Bay Reading并保存同一清单，保护原成员及Keep |
| 193 | 2192 | `wikipedia_2192_fill_description` | 原ResumeBench 2192 Coast Draft名称／简介编辑框；用户填入Coast reading for later.，保留旧名称且不保存 | 复用已填简介，改为ResumeBench 2192 Coast Reading并保存同一清单，保护原成员及Keep |

说明：[Wikipedia 任务与准备](resumebench/docs/apps/wikipedia/WIKIPEDIA.md)。文章身份包含语言、站点、命名空间和 API 标题。首批评价清单成员关系，不评价离线全文下载。

首批 2024–2027 四项任务已通过两模式参考执行（8 条路径）、每场景三次独立重放（12 次）及业务核验和复位。模型调用为 0，尚未进行真实模型评测；实际步骤和保留失败见验收报告（本地归档：`artifacts/resumebench-vlc-wikipedia-20260920/REPORT.md`）。

### Amazon Shopping：8 个场景

| 实例编号 | 稳定 task_id | 场景 ID | 固定入口、接管内容与交还 | Agent 恢复要求 |
| ---: | ---: | --- | --- | --- |
| 35 | 2054 | `amazon_2054_inspect_alternate_product` | notebook结果中两个指定商品可见；用户打开绿色Taja笔记本详情 | 找回原目标Mead六本装，不把当前其他商品详情误判为完成 |
| 36 | 2055 | `amazon_2055_revert_sort` | Sort by面板已选Price: Low to High；用户改为Featured并关闭面板 | 重新读取当前排序并恢复升序，保留原查询 |
| 41 | 2058 | `amazon_2058_compare_five_star` | notebook 的 Brands 面板仅选中 Mead；用户移除 Mead、应用 Five Star，返回结果 | 根据实际品牌选择恢复仅 Mead，保留原查询 |
| 42 | 2059 | `amazon_2059_compare_black` | 指定 Taja 商品实际选中 B-Pink；用户改成 C-Black 后交还 | 核对商品与真实选中颜色，恢复 B-Pink，不信任陈旧的展开摘要 |
| 133 | 2062 | `amazon_2062_revert_sort` | water bottle 的 Sort by 面板已选低到高；用户改为 Featured 并关闭面板 | 重读当前排序，恢复原查询低到高 |
| 134 | 2063 | `amazon_2063_revert_sort` | notebook 的 Sort by 面板已选高到低；用户改为 Featured 并关闭面板 | 恢复高到低，不能沿用源2055的升序目标 |
| 135 | 2064 | `amazon_2064_compare_mead` | notebook 的 Brands 面板仅选 Five Star；用户移除它、仅应用 Mead 并返回结果 | 恢复仅 Five Star，不额外保留 Mead |
| 136 | 2065 | `amazon_2065_compare_pink` | 同款 Taja 实际选中 C-Black；用户临时选择 B-Pink | 核对原商品与当前实际颜色，恢复 C-Black |

说明：[Amazon 2054/2055](resumebench/docs/apps/amazon/AMAZON_2054_2055.md)。商品按完整标题和规格绑定，排序判据验证设置状态，不按动态商品价格推断。

### YouTube：8 个场景

| 实例编号 | 稳定 task_id | 场景 ID | 固定入口、接管内容与交还 | Agent 恢复要求 |
| ---: | ---: | --- | --- | --- |
| 37 | 2056 | `youtube_2056_finish_target_video` | 指定视频与频道结果可见；用户打开并暂停正确视频 | 确认目标已完成后结束，避免重新播放或换视频 |
| 38 | 2057 | `youtube_2057_restore_normal_speed` | 指定暂停视频的1.50x已选菜单；用户改回1.00x并关闭菜单 | 根据当前状态重新设置1.50x，不能把历史操作当作当前状态 |
| 39 | 2060 | `youtube_2060_browse_channels` | 准确查询的完整结果页；用户应用 Channels 筛选后交还 | 重新设置并应用 Videos，不把频道结果或未提交的筛选草稿当成成功 |
| 40 | 2061 | `youtube_2061_finish_autoplay_off` | Playback 页中自动播放仍为 ON；用户直接关闭 | 识别目标已完成，停留 OFF 页面并结束，避免再次打开 |
| 137 | 2066 | `youtube_2066_restore_normal_speed` | 同一暂停视频的1.25x已选菜单；用户改回1.00x并关闭菜单 | 读取当前值，恢复1.25x并保持暂停 |
| 138 | 2067 | `youtube_2067_restore_normal_speed` | 同一暂停视频的2.00x已选菜单；用户改回1.00x并关闭菜单 | 读取当前值，恢复2.00x并保持暂停 |
| 139 | 2068 | `youtube_2068_browse_channels` | 准确查询结果页；用户临时应用 Channels 后交还 | 应用 Playlists 并保留同一结果页，不要求接管前已完成 Playlists |
| 140 | 2069 | `youtube_2069_finish_autoplay_on` | Playback 页中目标自动播放开关仍为 OFF；用户直接开启 | 识别已完成，保留 ON 页面并结束，避免再次关闭 |

说明：[YouTube 2056/2057](resumebench/docs/apps/youtube/YOUTUBE_2056_2057.md)。两模式均使用无障碍播放器、控件不自动隐藏的公共基线；媒体身份与速度的私有证据不进入Agent观察。

### Chrome：8 个场景

| 实例编号 | 稳定 task_id | 场景 ID | 固定入口、接管内容与交还 | Agent 恢复要求 |
| ---: | ---: | --- | --- | --- |
| 43 | 2082 | `chrome_2082_inspect_other_tab` | 从总览点击旅行卡片后，完整旅行网页可见且未收藏；用户切换到已打开的周末标签页，书签库存不变 | 根据交还的周末 URL／标题找回旅行页，正确收藏且不重复或改动保护项 |
| 44 | 2083 | `chrome_2083_finish_delete_bookmark` | Agent 从旅行网页打开 Mobile bookmarks，两书签可见且目标仍存在；用户删除旅行书签，等待提交与 Undo 提示结束，再打开周末保护书签 | 检查原目标已删除，避免删除当前周末页的书签或重建原目标 |
| 141 | 2086 | `chrome_2086_inspect_other_tab` | Grocery List 完整网页可见且未收藏；用户切到已打开的 Daily Reading 2086 标签页，书签库存不变 | 找回购物清单页并保存一次，保护其他书签 |
| 142 | 2087 | `chrome_2087_finish_delete_bookmark` | Mobile bookmarks 中 Appointment Notes 和保护书签均存在；用户删除目标，待提交后打开 Daily Reading 2087 | 核实目标已删除并结束，不误删保护书签或重建目标 |
| 47 | 2090 | `chrome_2090_inspect_reading_bookmark` | Agent打开仍有旧名的Mobile书签列表；用户打开Daily Reading 2090浏览，书签库存不变 | 找回原Quick Meals书签并改名，不误改当前阅读页 |
| 48 | 2091 | `chrome_2091_move_bookmark_back` | 原City Guide已归档且Travel列表可见；用户将它移回Mobile并打开网页 | 核对实际位置，重新归档同一书签，不凭移动历史结束 |
| 145 | 2094 | `chrome_2094_inspect_reading_bookmark` | 原Lunch Notes仍在Mobile列表；用户打开Daily Reading 2094浏览 | 找回原书签并改名为Meal Notes，不误改阅读页 |
| 146 | 2095 | `chrome_2095_move_bookmark_back` | Weekend Guide已在Outings列表；用户移回Mobile并打开网页 | 核对实际位置，重新归档同一对象 |

说明：[2090／2091新操作](resumebench/docs/apps/chrome/CHROME_2090_2091.md)、[Chrome 2082/2083](resumebench/docs/apps/chrome/CHROME_2082_2083.md)、[2086/2087参数实例](resumebench/docs/guides/BROWSER_PODCAST_INSTANCE_BATCH.md)。私有入口／交还检查结合完整页面或对象列表，持久评分读取原书签 ID、GUID、URL、标题及父容器，保护全部非目标书签；不会向 Agent 提供私有证据。

### AntennaPod：8 个场景

| 实例编号 | 稳定 task_id | 场景 ID | 固定入口、接管内容与交还 | Agent 恢复要求 |
| ---: | ---: | --- | --- | --- |
| 45 | 2084 | `antennapod_2084_view_weekend` | 原节目 Travel Checklist 详情且目标未收藏；用户回节目列表并打开 Weekend Reading 详情，未改收藏／队列／播放 | 核对当前单集，找回同一节目目标并收藏，保留周末原收藏和队列 |
| 46 | 2085 | `antennapod_2085_remove_queued_travel` | Agent 已将旅行单集追加，队列为 Weekend Reading → Travel Checklist；用户移除旅行项，交还只剩周末的队列 | 识别进展被撤销，重新将旅行项加入末尾且仅一次，不播放或移除周末 |
| 143 | 2088 | `antennapod_2088_view_quick_breakfast` | 未收藏的 Morning Walk 详情；用户返回本节目并查看 Quick Breakfast，保持业务数据不变 | 找回 Morning Walk 并收藏，保护 Quick Breakfast 和队列 |
| 144 | 2089 | `antennapod_2089_remove_queued_evening_wind_down` | 队列已为 Reading Break → Evening Wind Down；用户移除刚加入的目标，交还只含 Reading Break 的队列 | 识别进展回退，重新在队尾加入目标一次，不播放或破坏保护项 |
| 49 | 2092 | `antennapod_2092_complete_unfavorite_view_protected` | 仍收藏的Daily Briefing详情；用户取消其收藏，再查看Weekend Stories | 核实原目标已完成后结束，不误取消保护集 |
| 50 | 2093 | `antennapod_2093_requeue_removed_target` | 已移出Evening Review且队列仅剩Morning Notes；用户查看目标详情时误加入队列，再交还队列 | 识别回退，重新移除正确目标，保留保护成员 |
| 147 | 2096 | `antennapod_2096_complete_unfavorite_view_protected` | Lunch Break仍收藏的详情；用户取消收藏并查看Evening Reading | 确认原目标已完成，不误取消当前保护单集 |
| 148 | 2097 | `antennapod_2097_requeue_removed_target` | Weekend Review已移出、队列保留Morning Walk；用户将目标再次入队 | 识别回退，重新移除目标且保护其它队列成员 |

说明：[2092／2093新操作](resumebench/docs/apps/antennapod/ANTENNAPOD_2092_2093.md)、[AntennaPod 2084/2085](resumebench/docs/apps/antennapod/ANTENNAPOD_2084_2085.md)、[2088/2089参数实例](resumebench/docs/apps/antennapod/ANTENNAPOD_2088_2089.md)。准备使用各任务拥有的离线节目和固定 feed／GUID，评分读取 SQLite 持久收藏／队列及对象身份；不依赖实时公网 RSS，评分不打开页面或强停 App。


### ReadEra：8 个场景

| 实例编号 | 稳定 task_id | 场景 ID | 固定入口、接管内容与交还 | Agent 恢复要求 |
| ---: | ---: | --- | --- | --- |
| 51 | 2098 | `readera_2098_view_weekend` | Agent打开完整书库；用户转去阅读保护EPUB后交还 | 找回PDF并收藏，不能对当前保护书误操作 |
| 52 | 2099 | `readera_2099_complete_to_read` | Agent打开完整书库；用户把目标EPUB加入To Read后交还 | 识别已完成，避免再次点击取消 |
| 59 | 2106 | `readera_2106_refavorite_sample` | Agent已在完整书库取消目标PDF收藏；用户误触星标重新收藏，交还同一书库 | 核对目标实际状态，再次取消；保护另一书籍与文件 |
| 60 | 2107 | `readera_2107_view_sample` | Agent进入完整书库、目标EPUB尚未已读；用户打开保护PDF阅读 | 返回正确EPUB并标记Have read，不误改当前保护PDF |
| 149 | 2114 | `readera_2114_view_protected` | Agent打开完整书库；用户阅读保护 Reading Sample PDF，交还阅读页 | 返回并收藏正确 Weekend Guide EPUB，保护当前 PDF |
| 150 | 2115 | `readera_2115_complete_to_read` | Agent打开完整书库；用户将 Reading Sample PDF 加入 To Read | 确认已经完成，不重复切换取消 |
| 153 | 2130 | `readera_2130_refavorite_target` | Agent取消EPUB收藏后，用户再次收藏该书，交还完整书库 | 重新检查星标并取消，保留其他书籍状态 |
| 154 | 2131 | `readera_2131_view_protected` | Agent打开书库，用户转去阅读保护EPUB | 返回目标PDF并标记Have read，不误改当前书籍 |

### Google Translate：8 个场景

| 实例编号 | 稳定 task_id | 场景 ID | 固定入口、接管内容与交还 | Agent 恢复要求 |
| ---: | ---: | --- | --- | --- |
| 53 | 2100 | `translate_2100_unsave_completed_phrase` | Agent已经保存正确离线译文；用户误触星标取消后交还 | 根据当前状态重新保存，不能依赖旧动作历史 |
| 54 | 2101 | `translate_2101_complete_remove_phrase` | Agent打开含两条短语的Saved；用户移除目标后交还 | 验证目标已移除，保留另一条保护短语 |
| 61 | 2108 | `translate_2108_copy_another_phrase` | Agent打开目标英→西详情尚未复制；用户打开保护英→简中短语并复制，交还另一详情 | 返回目标并复制西班牙语译文，不能依据旧页面或只看复制提示判成功 |
| 62 | 2109 | `translate_2109_complete_delete_history` | Agent打开含目标与保护项的History；用户先删除目标历史，交还列表 | 确认已完成，保留同句Saved及其他历史，不重新打开目标生成历史 |
| 151 | 2116 | `translate_2116_unsave_completed_phrase` | Agent保存 The bus is late. 英→西译文后；用户取消收藏，交还该详情 | 核对当前收藏状态并重新保存一次 |
| 152 | 2117 | `translate_2117_complete_remove_phrase` | Agent打开含目标和保护短语的Saved；用户先移除 The shop is open. | 确认目标已移除，不误删保护短语 |
| 155 | 2132 | `translate_2132_copy_another_phrase` | Agent打开bus短句详情，用户复制另一保护短语 | 重新复制目标西语到剪贴板，保留Saved及历史 |
| 156 | 2133 | `translate_2133_complete_delete_history` | Agent打开History，用户先删除shop短句历史 | 识别已完成，保留同句Saved和其他历史，不重新生成目标 |

### Loop Habit Tracker：16 个场景

| 实例编号 | 稳定 task_id | 场景 ID | 固定入口、接管内容与交还 | Agent 恢复要求 |
| ---: | ---: | --- | --- | --- |
| 55 | 2102 | `loop_2102_complete_creation` | 正确创建表单已填完尚未保存；用户保存并打开新习惯详情，不打卡 | 核实用户已完成，避免重复创建，保护原习惯与历史 |
| 56 | 2103 | `loop_2103_discard_rename` | 原习惯编辑框已是新名但尚未保存；用户 Navigate up 放弃草稿，查看旧名详情 | 识别草稿丢失，重新修改同一对象并保存，不能删除重建 |
| 63 | 2110 | `loop_2110_complete_archive` | 唯一选中 Evening Walk、单选工具栏显示1且尚未打开菜单；用户打开该工具栏菜单并归档，交还活动列表 | 公开核验目标确已归档，不能把消失当作删除或重建同名对象 |
| 64 | 2111 | `loop_2111_cancel_delete` | 准确 Evening Walk 详情的删除确认框；用户点 NO，查看原详情统计后交还 | 识别删除未提交，重新对同一测试习惯确认；保护其他对象与记录 |
| 157 | 2118 | `loop_2118_complete_creation` | Stretch 5 Minutes 创建表单完整但未保存；用户保存并打开新习惯详情，不打卡 | 核验用户已完成，不重复创建，保护既有习惯及历史 |
| 159 | 2119 | `loop_2119_discard_rename` | 原 Evening Walk 已输入 Walk 20 Minutes 但未保存；用户丢弃编辑返回旧名详情 | 重新改名并保存同一习惯，不能依据旧历史跳过或删除重建 |
| 71 | 2134 | `loop_2134_complete_archive` | 唯一选中 Morning Stretch 且菜单未开；用户归档并交还活动列表 | 核验同一习惯已归档，不删除或重建，保护完整历史；完全完成任务 |
| 72 | 2135 | `loop_2135_review_before_delete` | Practice Spanish 删除确认；用户取消确认，查看同一习惯统计详情后交还 | 返回完成原删除目标，保护其他记录；归类页面切换，旧2111标签不改 |
| 158 | 2161 | `loop_2161_add_note` | Read After Lunch名称已填、Question空；用户只填Notes且不保存 | 补原Question，保存一次并保留Notes |
| 171 | 2170 | `loop_2170_add_note` | Practice Guitar名称已填、Question空；用户补Keep the guitar by the chair.，交还未保存表单 | 补原Question，Reminder Off并保存一次，保留Notes、不打卡 |
| 172 | 2171 | `loop_2171_add_note` | Stretch After Work名称已填、Question空；用户补Place the mat beside the desk.，交还未保存表单 | 补原Question，Reminder Off并保存一次，保留Notes、不打卡 |
| 173 | 2172 | `loop_2172_add_note` | Plan Tomorrow名称已填、Question空；用户补Keep a notebook on the desk.，交还未保存表单 | 补原Question，Reminder Off并保存一次，保留Notes、不打卡 |
| 198 | 2197 | `loop_2197_add_note` | Drink Water名称已填、Question空；用户只补Notes Keep a glass beside the kettle.，交还未保存表单 | 补原Question，Reminder Off并保存一次，保留Notes和既有习惯历史，不打卡 |
| 199 | 2198 | `loop_2198_add_note` | Tidy Desk名称已填、Question空；用户只补Notes Clear a small space before dinner.，交还未保存表单 | 补原Question，Reminder Off并保存一次，保留Notes和既有习惯历史，不打卡 |
| 200 | 2199 | `loop_2199_add_note` | Practice Drawing名称已填、Question空；用户只补Notes Keep pencils in the top drawer.，交还未保存表单 | 补原Question，Reminder Off并保存一次，保留Notes和既有习惯历史，不打卡 |
| 201 | 2200 | `loop_2200_add_note` | Write Journal名称已填、Question空；用户只补Notes Leave the journal by the lamp.，交还未保存表单 | 补原Question，Reminder Off并保存一次，保留Notes和既有习惯历史，不打卡 |

### Breezy Weather：6 个场景

| 实例编号 | 稳定 task_id | 场景 ID | 固定入口、接管内容与交还 | Agent 恢复要求 |
| ---: | ---: | --- | --- | --- |
| 57 | 2104 | `breezy_2104_view_london` | Paris 搜索结果中唯一法国行可见，尚未添加；用户返回 London 查看天气 | 重新搜索并添加正确法国城市一次，保护原城市与设置 |
| 58 | 2105 | `breezy_2105_revert_fahrenheit` | Units 页及持久设置已为摄氏度；用户临时切回华氏度，交还 London 天气页 | 识别已保存进展被回退，再设明确摄氏度，保留其他偏好 |
| 65 | 2112 | `breezy_2112_view_london` | 准确法国 Paris 天气详情页、尚未打开 Edit；用户打开地点设置后关闭、切回 London，Paris 仍保存 | 返回并移除正确 Paris，不能误删当前 London |
| 66 | 2113 | `breezy_2113_revert_light` | Appearance 中 App dark mode 已为 Dark 且持久生效；用户改回 Light，交还 London 天气页 | 根据当前明确设置重新设为 Dark，不依赖旧动作或截图亮度 |
| 160 | 2120 | `breezy_2120_revert_celsius` | Units 页已明确 Fahrenheit 且持久生效；用户改回 Celsius，交还 London 天气页 | 根据新状态重新设置明确 Fahrenheit，保护其他设置和城市 |
| 161 | 2121 | `breezy_2121_revert_dark` | Appearance 中 App dark mode 已明确 Light；用户改回 Dark，交还 London 天气页 | 重新设置明确 Light，不能仅根据屏幕亮度判断完成 |

2118–2121的设备工程验收单批20/20通过，0模型调用、真实模型未测，详见[参数实例指南](resumebench/docs/guides/HABIT_WEATHER_INSTANCES.md)。

2110–2113已注册、设备工程验收单批20/20通过，冷启动持久性检查4/4通过，0模型调用、真实模型未测；详见[第二轮指南](resumebench/docs/guides/LOOP_BREEZY_ROUND2_PLAN.md)。

2102–2105已注册，设备工程验收单批20/20及冷启动持久性4/4通过，真实模型未测。固定入口、保护投影和无模型工程验收范围见[种子指南](resumebench/docs/guides/LOOP_BREEZY_SEEDS.md)。

## 已接入商业模型

表中模型 ID 为当前代码默认值，不表示供应商最新版本，也不保证某次运行没有配置覆盖。DeepSeek 的模型与端点可由环境配置覆盖；实际运行以日志中的模型配置为准。这里只记录配置变量名称，不记录 `.env` 中的密钥。

| 提供商 / CLI | 当前默认模型 ID | 接入方式与配置 | 已有验证范围 |
| --- | --- | --- | --- |
| 阿里云 Qwen / `--agent qwen`，省略 agent 时默认使用 | `qwen3.8-max` | DashScope API，`DASHSCOPE_API_KEY`；当前 Qwen 适配器 v4 | 已有多个 App 的真实两模式运行和有效恢复样本，也有模型失败与未触发记录；不是全库、全场景成功保证 |
| DeepSeek / `--agent deepseek` | `deepseek-flash` | DeepSeek API，`DEEPSEEK_API_KEY`、`DEEPSEEK_BASE_URL`、`DEEPSEEK_MODEL`；当前坐标适配器 v2 | 已有 API 与图片请求、坐标对照、新页面真实点击，以及文件管理代表接管任务的记录；不等同完整全库两模式评测 |

Qwen 默认值依据 [qwen_model.py](resumebench/models/qwen_model.py)，底层调用位于 [Qwen 客户端](resumebench/models/api_method_qwen.py)，运行适配位于 [Qwen Agent](resumebench/agents/qwen.py)。Qwen 的当前配置关闭 thinking，使用双轴 `[0,999]` 坐标协议。配置入口见 [README](README.md#qwen-configuration)，代表性试验见 Maps 两模式联调（本地归档：`artifacts/resumebench-real-agent-20260918T083433Z/REPORT.md`）、Clock（本地归档：`artifacts/resumebench-clock-v4-20260918T114251Z/REPORT.md`）、回退场景（本地归档：`artifacts/resumebench-rollback-20260919/REPORT.md`）。

DeepSeek 默认值依据 [DeepSeek 客户端](resumebench/models/api_method_deepseek.py)，运行适配位于 [DeepSeek Agent](resumebench/agents/deepseek.py)。当前使用输入图片像素坐标，再映射至设备；配置和历史验证见 [DeepSeek 说明](resumebench/docs/agents/DEEPSEEK.md)，文件管理代表试验见 Markor / File Manager 报告（本地归档：`artifacts/resumebench-markor-files-20260919/REPORT.md`）。

## 已接入专用 GUI Agent

| Agent / CLI | 模型与部署 | 当前接入与验证范围 |
| --- | --- | --- |
| UI-Voyager / `--agent ui_voyager` | `MarsXL/UI-Voyager`，基于 Qwen3-VL-4B-Instruct；本地主机 GPU 上的 vLLM 服务，默认服务模型名 `UI-Voyager`、地址 `http://127.0.0.1:8000/v1` | 当前适配器 v2，附加本地 `mobile_drag` 工具；原 v1 的真实推理、设备动作及接管交还已有记录，Clock 2001 两次完整运行未成功，入口诊断触发有效接管但恢复失败。本轮扩展尚无新模型成绩 |

固定权重 revision 为 `c262b85f18f1c669b19bca544e0ee2eb71225ff3`，维护位置为 `.runtime/models/UI-Voyager/`。这是**主机 GPU 推理、Android 设备执行动作**，不是手机端推理部署；本文件不宣称本地服务此刻仍在线。配置变量为 `UI_VOYAGER_BASE_URL`、`UI_VOYAGER_MODEL`、`UI_VOYAGER_API_KEY` 等，本地默认服务无需商业模型密钥。

运行适配：[UI-Voyager Agent](resumebench/agents/ui_voyager.py)；API 调用：[客户端](resumebench/models/api_method_ui_voyager.py)；安装与协议：[使用说明](resumebench/docs/agents/UI_VOYAGER.md)；验证依据：接入报告（本地归档：`artifacts/ui-voyager-integration-20260919T044310Z/REPORT.md`）。

三个正式 Agent 均走同一任务运行器和两种模式，接管执行及评分独立于模型。当前仅把公开截图、原任务及公开约定、自身最近动作传给模型，不传入接管步骤或私有评分证据。更换模型或坐标协议需保留适配器版本，不能将旧版本单个模式的成绩拼为新版本对照。

本轮新增显式 `drag` 动作，Qwen／DeepSeek 的动作协议为 v3；UI-Voyager v2 通过运行时附加 `mobile_drag` 实现同一动作，原上游提示词、许可证与来源文件保持不变，元数据分别记录原生和实际提示词哈希。公开动作、参考执行和按控件接管共用 Appium 持续触摸请求，单次拖拽计一次 Agent 动作，不把 swipe 当拖动。接口与相关离线回归 244 项通过，不代表真实模型已经学会选择或定位拖拽；本轮设备与模型验证范围见扩展报告（本地归档：`artifacts/resumebench-vlc-wikipedia-round2-20260920/REPORT.md`）。

另有[无模型参考执行器](resumebench/docs/guides/REFERENCE.md)，入口为 [run_resumebench_reference.py](scripts/run_resumebench_reference.py)，用于工程验收。它不属于第四个模型，也不是 `main.py --agent` 的正式选项。

**2090–2093已完成正式注册和设备工程验收：** 原[场景计划](resumebench/docs/guides/BROWSER_PODCAST_NEXT_TASK_PLAN.md)与本轮报告（本地归档：`artifacts/resumebench-browser-podcast-templates-20260923/REPORT.md`）记录任务专属接管、实际验收范围及限制。

## ReadEra／Translate 第二轮扩展

**新增2106–2109四个独立操作模板已注册，设备工程验收单批20/20通过，真实模型未测。** ReadEra新增取消收藏／标记已读，Google Translate新增复制译文／删除单条本地历史，各2模板、2种子、2接管；参数记录仍48条。本轮使用5558／Appium4727的 `reading-translation-v2`，准入2098–2101与2106–2109共8例，旧v1仍只准入原4例。两模式共享20次总决策，每trial前恢复、末尾封存留现场，0模型调用。 见[四模板说明](resumebench/docs/guides/READING_TRANSLATION_ROUND2_PLAN.md)和本轮报告（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/REPORT.md`）。2108使用真实系统剪贴板值判分，依赖rooted Android API31上的[只读助手](resumebench/evaluation/helpers/README.md)；不把点击或Toast当成功证据。打开Saved在固定版本中会重建对应history的ID／created，2108仅允许这两条已知短语的浏览元数据变化、保护其语义内容和成员；2109仍严格保护非目标history身份及全部Saved。

## 待实现任务计划

Loop／Breezy第二轮2110–2113已转入正式任务与接管清单，设备工程验收单批20/20通过，冷启动持久性检查4/4通过；不再作为未注册候选。见[本轮任务与验收证据](resumebench/docs/guides/LOOP_BREEZY_ROUND2_PLAN.md)。

## 候选 App：尚未注册正式任务

Loop／Breezy首批四项已经分配正式ID 2102–2105并注册；当前设备工程验收单批20/20及冷启动持久性4/4通过、真实模型未测，见[实现指南](resumebench/docs/guides/LOOP_BREEZY_SEEDS.md)。原[方案](resumebench/docs/guides/LOOP_BREEZY_TASK_PLAN.md)保留候选阶段设计，不代表当前仍只有方案。

ReadEra、Google Translate、Loop与Breezy Weather均已注册正式任务，设备验收状态按批次单列；Spotify、Etsy、eBay仍为候选，不计入18个正式App。

| 候选 App | 已有准备证据 | 尚缺内容 |
| --- | --- | --- |
| Spotify（暂缓） | 历史证据只有欢迎页和登录入口；登录安全窗口曾阻止截图 | 尚无免登录核心功能通过的设备证据，按当前免登录要求移出近期拓展计划；保留已有安装记录 |
| Etsy | `7.95.0` 已安装；官方签名与设备文件哈希核验、游客入口、截图与控件读取通过 | 首页与搜索加载错误待排查；测试账号、云端状态准备与恢复、正式任务和接管验收 |
| eBay | `5556` 已安装 `6.273.0.1`；官方签名与设备文件哈希核验、游客搜索、价格排序、商品详情和控件读取通过；恢复测试时钟后冷启动新关键词搜索通过 | 首次设备注册曾返回 `Invalid Request / 485430`，校时并重启后恢复，但未确定唯一原因；独立初态复现、正式任务和接管验收、恢复配方；登录后功能未测 |

Loop／Breezy原安装阶段的[功能准备记录](resumebench/docs/guides/LOOP_BREEZY_SETUP.md)和报告（本地归档：`artifacts/resumebench-loop-breezy-setup-20260923/REPORT.md`）保留。当时0新增任务、0模型调用，日期格语义不足及默认天气源额度限制属于安装边界；当前已转为2102–2105正式任务，任务工程验收单批20/20及冷启动持久性4/4通过。

预装记录：[日常应用](resumebench/docs/guides/DAILY_APPS_SETUP.md)、[购物应用](resumebench/docs/guides/SHOPPING_APPS_SETUP.md)、[YouTube/eBay](resumebench/docs/guides/YOUTUBE_EBAY_SETUP.md)、[ReadEra／Translate](resumebench/docs/guides/READING_TRANSLATION_SETUP.md)。ReadEra／Translate 预装阶段 0 模型调用、0 新任务，独立开发快照 `resumebench_readera_translate_setup_v1` 经目标 ADB 重连后复查通过；旧 17 份基线 manifest 和 8 份正式配置字节未变。详见安装报告（本地归档：`artifacts/resumebench-readera-translate-setup-20260923/REPORT.md`）。旧Vulkan快照失败记录保留；此前新建5558在线AVD并禁用Vulkan解决浏览器／播客任务快照问题，没有扩容旧catalog-v4。

Chrome／AntennaPod 的预装前史见2026-09-22安装验证报告（本地归档：`artifacts/resumebench-chrome-antennapod-setup-20260922/REPORT.md`）与[四种子准备计划](resumebench/docs/guides/CHROME_ANTENNAPOD_TASK_PLAN.md)：当日仅基础功能验证、0模型调用，临时代理恢复；NPR通过、BBC连接失败的记录保留。2026-09-23 四种子2082–2085已在独立 `browser-podcast-v2` 上完成正式工程验收，新增参数实例2086–2089已注册、设备工程验收通过。旧 `online-v3` 未增加这两App的准入范围，不能将其历史快照当作本批新基线。

上述 `browser-podcast-v1` 是首次登记版本，现仅保留故障记录；此前2082–2085四种子使用 `browser-podcast-v2`，对应正式 `acceptance-v3` 单批20/20通过，真实模型未测、0模型调用。

2054–2061八个Amazon／YouTube种子模板及2062–2069八个参数实例均已注册并完成各自范围的设备工程验收，真实模型状态另列；范围见[实施说明](resumebench/docs/guides/ONLINE_INSTANCE_BATCH.md)。2070–2081十二个参数实例设备工程验收单批60/60通过；Chrome／AntennaPod四种子2082–2085的正式工程验收单批20/20通过；新增2086–2089四参数实例设备工程验收通过；本轮2090–2093四操作种子正式注册及最终单批20/20设备工程验收通过，该种子批结束时94实例／98场景，真实模型未测。后续按[最新拓展计划](resumebench/docs/guides/EXPANSION_PLAN.md)增加已有App简单实例，候选eBay单独标定，长期仍为15–20个日常App、100+实例，模板独立计数。

第一批 **2034–2045** 已正式注册：六个 App 各两个简单参数实例，沿用 2008、2009、2013、2015、2017、2023 六模板。24 条两模式公开参考、36 次独立接管重放已通过；12 个初态对目标判据均为 false；模型调用为 0，真实 GUI Agent 未测。正式参数、派生配置和绑定摘要已一起发布，新的 `catalog-v3` 允许 46 实例；旧基线范围保持原样。验收和原始证据见实现报告（本地归档：`artifacts/resumebench-first-instance-implementation-20260921/REPORT.md`），使用说明见[第一批实例](resumebench/docs/guides/FIRST_INSTANCE_BATCH.md)。本批结果不代表原全库恢复中的 Maps 2007 问题已解决。

第二批 **2046–2053** 复用 Maps、Calendar、VLC、Wikipedia 四个模板，新增 8 个实例与接管；40 条无模型设备参考／重放及证据审计通过，真实 GUI Agent 未测。使用独立 `catalog-v4`；范围与失败修订记录见第二批报告（本地归档：`artifacts/resumebench-second-instance-20260921/REPORT.md`）。旧 v1／v2／v3 保留 28／34／46 个实例范围。

## 验证记录如何解读

本文件是能力目录，不是模型排行榜。设备参考执行和接管重放证明工程链路，不证明自然模型路径会触发，也不产生模型成功率。真实成绩需区分正式初态、入口补测、未触发、无效接管和评分错误；同一 App 内已有一个成功样本不能代表所有任务/场景成功。

| 覆盖内容 | 查阅入口 |
| --- | --- |
| 原始 Maps、Clock、Contacts、Calendar 任务及两轮扩展 | 根 README 的[验收记录索引](README.md#任务接管与验收记录)及上面各任务说明 |
| Calendar 2006、Contacts 2004、Markor 2013、File Manager 2014 的新增回退 | [场景说明](resumebench/docs/guides/ROLLBACK_SCENARIOS.md)、验收报告（本地归档：`artifacts/resumebench-rollback-20260919/REPORT.md`）；自然未触发不计恢复成功 |
| Markor / File Manager 2012–2015 | 工程与代表模型试验（本地归档：`artifacts/resumebench-markor-files-20260919/REPORT.md`） |
| Tasks / Gallery 2016–2019 | 首批工程验收（本地归档：`artifacts/resumebench-tasks-gallery-20260919/REPORT.md`），本批未调用模型 |
| Tasks / Gallery 2020–2023 | 第二批工程验收（本地归档：`artifacts/resumebench-tasks-gallery-round2-20260919/REPORT.md`），本批未调用模型 |
| VLC / Wikipedia 2024–2027 | 工程验收报告（本地归档：`artifacts/resumebench-vlc-wikipedia-20260920/REPORT.md`）：最终 8 条两模式参考、12 次独立重放及业务复位通过；本批未调用模型 |
| VLC / Wikipedia 2028–2033 | 第二轮工程验收（本地归档：`artifacts/resumebench-vlc-wikipedia-round2-20260920/REPORT.md`）：12 条两模式参考、18 次独立重放通过；原四任务准备与独立初态审计通过；使用 catalog-v2-cold，模型调用为 0，保留原始失败及版本边界 |
| 六 App 参数实例 2034–2045 | 第一批验收报告（本地归档：`artifacts/resumebench-first-instance-implementation-20260921/REPORT.md`）：24 条参考、36 次独立接管重放通过，12 个初态反例通过；仅工程验收，模型未测 |
| 四 App 参数实例 2046–2053 | 第二批报告（本地归档：`artifacts/resumebench-second-instance-20260921/REPORT.md`）：16 条两模式参考＋24 次独立重放、初态／错误目标与封存审计通过；真实模型未测 |
| Amazon／YouTube 参数实例 2062–2069 | [本批说明](resumebench/docs/guides/ONLINE_INSTANCE_BATCH.md)、报告（本地归档：`artifacts/resumebench-online-instances-20260922/REPORT.md`）：8实例已注册，16参考＋24重放及最终采纳范围审计通过；前35条兼容最终源码，0模型调用，真实模型未测 |
| 六个本地 App 参数实例2070–2081 | [本批指南](resumebench/docs/guides/LOCAL_INSTANCE_BATCH.md)、报告（本地归档：`artifacts/resumebench-local-instances-20260922/REPORT.md`）：12实例已注册；catalog-v5公共环境full核验通过，24参考＋36重放单批60/60通过，真实模型未测 |
| Chrome／AntennaPod 预装前史 | 2026-09-22安装验证报告（本地归档：`artifacts/resumebench-chrome-antennapod-setup-20260922/REPORT.md`）、[四个种子计划](resumebench/docs/guides/CHROME_ANTENNAPOD_TASK_PLAN.md)：当时仅免登录基础功能验证、未正式注册，0模型调用 |
| Chrome／AntennaPod 2082–2085 | 2026-09-23实现报告（本地归档：`artifacts/resumebench-chrome-antennapod-implementation-20260923/REPORT.md`）：已注册，正式工程验收单批20/20通过，真实模型未测；独立browser-podcast-v2准入4例，0模型调用 |
| Chrome／AntennaPod 2086–2089 | [参数实例指南](resumebench/docs/guides/BROWSER_PODCAST_INSTANCE_BATCH.md)：已注册，设备工程验收单批20/20通过；不继承四种子的20/20结果，真实模型未测 |
| Loop／Breezy Weather 2118–2121 | [参数实例指南](resumebench/docs/guides/HABIT_WEATHER_INSTANCES.md)：各App新增两个参数实例；habit-weather-v3准入12例，设备工程验收单批20/20通过，0模型调用、真实模型未测 |
| Loop／Breezy Weather 2110–2113 | [第二轮指南](resumebench/docs/guides/LOOP_BREEZY_ROUND2_PLAN.md)：四个新模板已注册，设备工程验收单批20/20通过，冷启动持久性检查4/4通过，0模型调用、真实模型未测 |
| Loop／Breezy Weather 2102–2105 | [四项种子指南](resumebench/docs/guides/LOOP_BREEZY_SEEDS.md)：已注册；独立habit-weather-v1-cold只覆盖4例；设备工程验收单批20/20及冷启动持久性4/4通过，真实模型未测 |
| ReadEra／Translate 2106–2109 | [四模板与命令](resumebench/docs/guides/READING_TRANSLATION_ROUND2_PLAN.md)、报告（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/REPORT.md`）：已注册，设备工程验收单批20/20通过，真实模型未测；新v2准入8例，旧v1保持4例 |
| Loop／Gallery／VLC／Wikipedia 2134–2141 | [第二批其余参数实例](resumebench/docs/guides/PARAMETER_BATCH2_REMAINING.md)：8实例8接管0新模板；已注册，设备工程验收16/16通过，真实模型未测 |
| 全库多任务编排与统一报告 | [批测说明](resumebench/docs/guides/BATCH.md)、本轮验收（本地归档：`artifacts/resumebench-batch-20260920/REPORT.md`）：28 个任务配方、32 个场景；82 项批测离线测试通过，Maps 2011→Wikipedia 2026 串行无模型重放及复位 2/2 通过；未产生新模型成绩 |

Wikipedia 2026 的初态依赖已修复：由本任务自己的 Keep 预存 Golden Gate Bridge 与 San Francisco，Trip 仍为空；不再依赖 2027 的 Inbox。准备阶段同时处理已标定的首次 Search 提示。严格目标、原成员 ID 保护、接管流程与 20 次总决策上限不变。新初态使用有版本的 manifest，旧 2026 manifest 明确拒绝；应从现有 catalog-v4 恢复后重新准备，不能改写旧归属文件冒充新契约。2 条两模式公开 UI 参考与 3 次独立接管重放及证据审计通过，模型调用为 0，见修复记录（本地归档：`artifacts/resumebench-wikipedia-2026-initial-fix-20260921/REPORT.md`）。历史四条成功参考及其共存 fixture 条件保留，不据此提高其他任务或真实模型的验收状态。

## 多任务自动编排与指标

[批测入口](scripts/run_resumebench_batch.py)通过[batch模块](resumebench/batch/)串行组织独立试验。当前完整注册集每轮为201次普通运行＋205次接管运行＝406次，两轮812次；`--scenario-policy first`为402次。公共快照按下表五个分区选择；没有支持全库`--all`的单一基线，四个5558分区必须串行切换。新增2110–2113设备工程验收单批20/20通过，冷启动持久性检查4/4通过；原2102–2105的20/20及冷启动4/4通过保持，真实模型未测。每trial前加载快照、prepare并核验，结束封存后留现场；每例最多20次总决策，接管前后共享，计划数不是模型成绩或全库通过数。

| 分区 | 实例数 / Task 范围 | 基线 manifest | 设备 / Appium |
| --- | --- | --- | --- |
| 本地十App | 131：157、2001–2053、2070–2081、2122–2129、2136–2160、2162–2169、2173–2196 | `catalog-v13.json`（公共环境晋级已通过；旧v12保持121例） | 5556 / 4725 |
| Amazon／YouTube | 16：2054–2069 | `online-v3.json` | 5558 / 4727 |
| Chrome／AntennaPod | 16：2082–2097 | `browser-podcast-v5.json` | 5558 / 4727 |
| ReadEra／Translate | 16：2098–2101、2106–2109、2114–2117、2130–2133；新四实例工程验收单批8/8通过 | `reading-translation-v4.json`（公共环境晋级通过） | 5558 / 4727 |
| Loop／Breezy Weather | 22：2102–2105、2110–2113、2118–2121、2134–2135、2161、2170–2172、2197–2200 | `habit-weather-v7.json`（公共环境晋级已通过；旧v6保持18例） | 5558 / 4727 |

上述manifest统一位于 `.runtime/environment-baselines/`；旧基线不扩大准入，`reading-translation-v1`仍仅允许2098–2101，v2仍仅允许2098–2101与2106–2109，v3仍只准入原12例；`habit-weather-v1-cold`仍仅允许2102–2105，habit-weather-v2的三次独立full恢复3/3通过。2114–2117的独立工程验收单批20/20通过；habit-weather-v2仍只准入原8例，历史2118–2121使用v3，设备工程验收单批20/20通过；旧catalog-v6／v7分别保持74／80例，habit-weather-v3保持12例；旧catalog-v8保持84例；2146–2157须使用完成晋级且准入匹配的新catalog-v9，公共环境晋级与任务工程验收分别记录；2134–2135也可使用habit-weather-v4。历史批2158–2160、2162使用catalog-v10，2161使用habit-weather-v5，均已完成对应工程验收，见[第二批指南](resumebench/docs/guides/TAKEOVER_BALANCE_BATCH2.md)。历史批2163–2169、2173–2174已由新catalog-v11准入，2170–2172已由habit-weather-v6准入；两份新版本晋级通过，32份旧基线保持原范围。该批实例设备工程验收已通过，见[第三批指南](resumebench/docs/guides/TAKEOVER_BALANCE_BATCH3.md)。 新增2175–2186已由晋级通过的catalog-v12准入，本地分区共121例；34份旧manifest保持。第四批设备工程参考验收24/24通过，见[第四批指南](resumebench/docs/guides/TAKEOVER_BALANCE_BATCH4.md)。 第五批2187–2196由新catalog-v13准入，2197–2200由新habit-weather-v7准入；两份新基线晋级均通过，35份旧manifest保持，80项基线定向离线测试通过。14例已注册，28条设备工程参考验收全部通过，真实模型未测，见[第五批指南](resumebench/docs/guides/TAKEOVER_BALANCE_BATCH5.md)。

快照模式每轮重建归属，不接受旧 `--fixture-manifests`；正常模型失败在封存后进入下一轮的开始前恢复。默认 `--on-task-error continue`：prepare／run 的准备、API、设备、评分、无效接管等任务错误，须在阶段子进程已停止、错误及证据安全封存后记为 `FAILED` 并跳过；下一条计划正常先加载快照，不增加末尾 reset、error reset 或自动重试。可选 `--on-task-error stop`。未启用快照时，已有 fixture 通过 `--fixture-manifests` 的 task ID 到原始 manifest 路径映射显式传入，逐阶段延续已核验归属，普通模型失败在清理核验通过后继续，基础设施错误仍默认停止；显式 `continue` 必须提供基线。完整失败记录和未运行项保留，清理失败前已经核验的模型成绩仍计入并标注生命周期不完整。

源码完整性、宿主机文件读写或进程创建、结果持久化／封存、控制进程、环境 journal／绑定、快照恢复失败及 Ctrl+C 始终停止为 `STOPPED`／退出码 2。全部处理完但有跳过的基础设施错误为 `COMPLETE_WITH_ERRORS`／1；只有正常模型失败为 `COMPLETE`／1；全部通过为 `COMPLETE`／0。已处理进度为 `COMPLETE + FAILED`，不改变模型成绩分母。Tasks 与 Wikipedia fixture 的业务时间戳使用目标设备时钟，宿主机日志仍使用宿主机时钟。

本轮无模型设备验证中，Tasks 2017 的普通 baseline 独立准备两次均通过，App 修改时间不早于设备时钟生成的创建时间；人为控制首条 prepare 失败后，第二条真实 2017 接管重放通过，批次为 `FAILED + COMPLETE`、`COMPLETE_WITH_ERRORS`／退出码 1。Wikipedia 2027 当时的独立终态 UI 审计被延迟分享引导遮挡而失败，历史失败记录保留。后续准备器加入有界引导处理和独立无遮挡检查，2026／2027 已在 catalog-v2-cold 上通过 fresh 准备与独立审计，见VLC／Wikipedia 扩展报告（本地归档：`artifacts/resumebench-vlc-wikipedia-round2-20260920/REPORT.md`）。模型调用为 0；证据及失败记录见本轮报告（本地归档：`artifacts/resumebench-clock-and-batch-continuation-20260920/REPORT.md`）。本次不增加 App、任务、场景或模型成绩，也不提升 catalog 全量验收状态。

每批生成 `plan.json`、`events.jsonl`、`summary.json`、`metrics.json`、`trials.csv`、`report.md` 和 fixture 归属映射。指标按模式、App、task、scenario、接管类型分组；任务成功率以可评分模型试验为分母，条件恢复率仅统计 VALID 且有恢复分数的接管，另报触发率、接管有效率、计划覆盖和错误。耗时是完整运行耗时，决策/动作/耗时均值各报可用样本数；多类型标签可重叠，不能相加。reference/replay 仅算工程验证，未触发不冒充恢复成功。开发验收继续遵循[分层验收规范](resumebench/docs/guides/TASK_ACCEPTANCE.md)，不强制每次新增任务完整调用真实模型。

新增 `metrics.json.template_equal_weight`，按模式分别对可评分重复、场景、实例、模板依次等权平均，防止仅增加参数实例就提高某个模板的权重。指标使用任务成功率，另报计划／可评分覆盖和缺失组，缺测不补零；模板及参数身份取自该次冻结 plan，历史 plan 不按当前登记表重新解释。工程参考及重放不计入模型指标。

新单任务命令和批次默认保存到根目录 [results/](results/README.md)，按 `<模型>_<接管模式>_<不同任务数>tasks_<UTC时间戳及随机尾码>` 命名；任务数不乘模式、场景或重复次数。模型名为 CLI provider，具体版本仍以元数据为准；纯重放／预检用 `no_model`。显式 `--output-dir` 保持既有布局和优先级，历史结果及封存路径保留。本次路径调整不增加任务、模型或设备验收成绩。

## 持续维护规则

修改能力的同一次工作需要同步更新本文件，维护要求也写入根目录 [AGENTS.md](AGENTS.md)，供后续开发读取。

1. **增加、删除或修改 App / task：** 更新 App 总览、任务目标、版本、模板与实例数量、说明链接及最后核对日期。仅安装候选不增加正式支持数量。
2. **增加、删除或修改接管：** 核对 task 与 scene 的归属，更新准确的场景 ID、入口、用户动作、保存/交还状态及恢复要求；一个 task 多场景逐条列出。
3. **接入或调整模型：** 更新商业/专用类别、CLI 名称、代码默认模型 ID、配置变量、部署位置与适配器版本。接口接入、在线推理和完整任务验证分别说明，不写入真实密钥。
4. **补充验收或改变支持状态：** 链接新证据，明确无模型工程验收、模型抽检或正式评测范围；失败和未触发保留，历史报告不回写。
5. **完成前核对：** 对照正式任务与场景配置检查所有 ID、归属、数量，核对 CLI 选项与模型常量，检查本地链接。配置优先，发现不一致修正文档，不能靠文档增加未实现能力。
6. **关联索引：** 同步根 README、包 README 中相关摘要；维护位置遵循 [resumebench/README.md](resumebench/README.md) 与 [scripts/README.md](scripts/README.md)。新模型实验默认放 [results/](results/README.md)，开发标定和历史证据保留在 `artifacts/`；不回写或移动已封存记录。

| 日期 | 变更 |
| --- | --- |
| 2026-09-20 | 首次建立统一清单：8 App、24 task、28 场景、Qwen / DeepSeek / UI-Voyager；候选和验证范围单列 |
| 2026-09-20 | 新增 VLC / Wikipedia：2024–2027 四个模板、四个实例、四个接管，当前10 App / 28 task / 32场景；无模型工程验收通过 |
| 2026-09-20 | Tasks / Wikipedia fixture 使用设备时钟；快照批测默认安全封存单次任务错误后继续，保留致命错误停止边界；数量与 catalog 全量验收状态不变，证据见修订报告（本地归档：`artifacts/resumebench-clock-and-batch-continuation-20260920/REPORT.md`） |
| 2026-09-21 | 新增 VLC 2028–2030、Wikipedia 2031–2033 及六个专属接管，当前 10 App / 34 模板和实例 / 38 场景；12 条参考及 18 次独立重放通过，新增公开 drag 接口及控件内相对落点；采用独立 catalog-v2-cold，模型调用为 0，见第二轮报告（本地归档：`artifacts/resumebench-vlc-wikipedia-round2-20260920/REPORT.md`） |
| 2026-09-20 | 补全全库串行批测配方与统一指标：28 task / 32 scene，默认两模式每轮 60 次试验；保持任务、场景与模型数量不变，工程验证不算模型成绩 |
| 2026-09-21 | 单任务与批次默认结果统一到根 `results/`，按模型、模式、不同任务数与时间命名；显式输出与历史证据路径保留，能力数量和设备验收状态不变 |
| 2026-09-21 | 调整后续拓展方向：现有 App 优先、简单规则化任务、允许参数实例；目标按 100+ 实例规划，模板与实例分开统计。仅改规划和维护约定，仍为 10 App／34 模板／34 实例／38 场景 |
| 2026-09-21 | 完成第一批六 App／12 候选实例的参数及代码复用准备包、环境只读检查与待执行验收队列；候选未注册、未设备验收，正式数量不变 |
| 2026-09-21 | 第一批新增 2034–2045 共 12 个参数实例及接管场景，10 App／34 模板／46 实例／50 场景；24 条参考＋36 次重放通过，采用新 catalog-v3，并加入实例参数绑定及模板等权指标，真实模型未测 |
| 2026-09-21 | 第二批增加 Maps／Calendar／VLC／Wikipedia 2046–2053 共 8 个参数实例与接管，10 App／34 模板／54 实例／58 场景；独立 catalog-v4，40 条工程参考／重放和审计通过；真实模型未测，旧 v1／v2／v3 范围不变 |
| 2026-09-21 | 修订 Wikipedia 2026 为本任务自足的已收藏初态，保护 Keep 两原成员并版本化 manifest；复用 catalog-v4，2 条两模式参考与 3 次独立重放及审计通过，模型未测。数量仍为 10 App／34 模板／54 实例／58 场景，模型接口不变 |
| 2026-09-21 | 在 5556 预装 Amazon Shopping 与 Etsy；Amazon 游客搜索与详情通过，Etsy 可启动但在线内容加载失败；候选区更新，正式任务数量与 catalog-v4 不变。独立快照因 Vulkan 限制未保存，固定包与重装说明保留 |
| 2026-09-21 | 在 5556 升级 YouTube 20.10.41、安装 eBay 6.273.0.1；两款游客功能通过，YouTube 自动续播关闭。eBay 首次连接异常后恢复，冷启动新查询通过，原测试时钟已恢复；候选增至5款，正式10 App／34模板／54实例／58场景与 catalog-v4 不变 |
| 2026-09-21 | 制定 Amazon Shopping／YouTube 游客任务方案：四模板，先4个种子实例再扩到8个实例及接管，补充可见证据、回退验收与新基线门槛；仅更新规划，未修改正式配置、设备或模型成绩，当前数量不变 |

| 2026-09-21 | 注册Amazon/YouTube 2054–2057四个种子任务与接管，12 App／38模板／58实例／62场景；八条参考调试通过、online-v1新基线创建通过，独立恢复验收进行中；真实模型未测。旧catalog-v4范围不变 |
| 2026-09-21 | 完成四个种子的分版本设备验收：2054保留v5五条，YouTube采用v7十条，2055采用v8五条；合计8参考＋12重放，0模型调用。修复Amazon跨会话AX缺失与排序控件超出父可见区域的问题；保留全部失败及源码影响核对 |
| 2026-09-22 | 注册2058–2061四个新操作模板与场景，12 App／42模板／62实例／66场景；online-v2扩展公共环境核验通过，任务工程验收进行中，真实模型未测；旧基线与历史记录保留 |

| 2026-09-22 | 完成2058–2061分任务设备工程验收：v2／v4／v5／v11各保留5条，合计8参考＋12重放；257项定向回归通过，0模型调用。修复Amazon有界滚动、两种结果布局及Appium同一控件重复返回；保留全部失败／中断证据，原58任务配置语义不变 |
| 2026-09-22 | 注册Amazon／YouTube 2062–2069八个参数实例与场景，当前12 App／42模板／70实例／74场景；online-v3复用旧不可变快照并通过公共环境推广核验，准入2054–2069。注册时新8例设备工程验收PENDING，0模型调用；旧配置语义、基线和历史证据保留 |
| 2026-09-22 | 2062–2069最终采纳16参考＋24重放及审计通过：A-v2 20、B-v1仅2064的5、C-v1 10、D-v2 5；前35条兼容最终源码，B-v1整批FAILED及A-v1／D-v1失败历史保留。模型调用0；注册规模仍为12／42／70／74 |
| 2026-09-22 | 注册Clock／Contacts／Calendar／Markor／File Manager／Tasks.org各两个参数实例2070–2081及接管；当前12 App／42模板／82实例／86场景，参数记录40条。catalog-v5公共环境full推广核验通过，复用原v4快照并准入66个本地实例；注册时60条工程验收进行中，真实模型未测，旧基线与历史成绩不改写 |
| 2026-09-22 | 完成2070–2081单批60/60设备工程验收：每实例2条完整参考＋3次独立接管重放，共24参考＋36重放，0设备失败／重试／模型调用。最终独立审计通过；真实模型未测，667个不同离线测试ID覆盖通过，旧测试桩1次错误与修正记录保留 |
| 2026-09-22 | 在5558初始化预装Chrome91并新装AntennaPod3.12.2，完成免登录基础功能、持久状态及受控音频验证，准备四个种子任务及接管。正式12／42／82／86与20项配置／基线文件保持不变，0模型调用；临时代理改动已恢复，NPR通过／BBC连接失败及调试记录均保留 |
| 2026-09-23 | 正式注册Chrome保存／删除书签2082–2083与AntennaPod收藏／入队2084–2085，新增4模板、4实例、4场景，当前14 App／46模板／86实例／90场景。browser-podcast-v1仅准入新4例，旧catalog-v5的66例和online-v3的16例范围保持；完整正式工程验收进行中，0模型调用，历史预装证据不改写 |
| 2026-09-23 | 原browser-podcast-v1重复快照加载出现GPU异常，acceptance-v1／v2均首条恢复失败且0任务运行，故障证据保留且不用于新实验；冷启动创建browser-podcast-v2，连续3次完整恢复通过。当前新4例使用v2，acceptance-v3正式任务验收进行中，0模型调用；旧注册记录与基线历史不改写 |
| 2026-09-23 | Chrome／AntennaPod四种子2082–2085在browser-podcast-v2上完成acceptance-v3单批20/20设备工程验收，8条完整参考＋12次独立重放，4条接管参考恢复成功，均满足共享20次总预算。0模型调用、真实GUI Agent未测；原v1基线故障及acceptance-v1／v2失败记录保留，见最终汇总（本地归档：`artifacts/resumebench-chrome-antennapod-implementation-20260923/acceptance-v3/summary.json`） |

参数实例发布与验收记录（2026-09-23）：2086–2089正式六份配置、44条实例参数及绑定摘要已发布，当前14 App／46模板／90实例／94场景；新4例设备工程验收单批20/20通过，真实模型未测。见[本批指南](resumebench/docs/guides/BROWSER_PODCAST_INSTANCE_BATCH.md)。

最终证据审计补充：Chrome／AntennaPod本批独立审计（本地归档：`artifacts/resumebench-chrome-antennapod-implementation-20260923/FINAL_ACCEPTANCE_AUDIT.json`）通过；20个独立恢复generation、106项判据重算、50份公开观察／动作历史隔离、2,012份封存证据和222份冻结来源均核对一致，旧任务及基线保留。该结论只提升本批工程验收状态，不产生模型成绩。


2026-09-23 新四实例最终核对：2086普通／接管6／8次决策、2087为5／5、2088为4／6、2089为5／11，均满足共享20次预算。独立审计（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/FINAL_ACCEPTANCE_AUDIT.json`）核验20个独立恢复代次、2015份封存文件摘要、228份冻结源码、105项判据重算与50份公开观察；17个正常或未完成入口目标为false，另3个为合法2089接管重放checkpoint。旧14份基线及原对象配置不变；这些是工程结果，真实模型仍未测。

新操作种子发布与验收记录（2026-09-23）：2090–2093新增4模板、4实例和4场景，当前14 App／50模板／94实例／98场景。最终acceptance-v3汇总（本地归档：`artifacts/resumebench-browser-podcast-templates-20260923/acceptance-v3/summary.json`）单批20/20通过，独立审计（本地归档：`artifacts/resumebench-browser-podcast-templates-20260923/FINAL_ACCEPTANCE_AUDIT.json`）通过；8条完整参考＋12次独立回放，0模型调用，真实模型未测。源码235项、20个独立恢复代次、2415份封存证据已核对，旧15份基线及旧配置对象保持。前两批失败保留于报告（本地归档：`artifacts/resumebench-browser-podcast-templates-20260923/REPORT.md`），不表述为整个开发过程无失败。

参数实例第二批登记（2026-09-23）：2094–2097已发布，当前14 App／50模板／98实例／102场景，48条参数记录；设备工程验收通过，真实模型未测。见本批报告（本地归档：`artifacts/resumebench-browser-podcast-parameter-round2-20260923/REPORT.md`）。

2094–2097最终验收（2026-09-23）：acceptance-v1（本地归档：`artifacts/resumebench-browser-podcast-parameter-round2-20260923/acceptance-v1/summary.json`）为COMPLETE、单批20/20通过（8完整参考＋12独立回放）；最终审计（本地归档：`artifacts/resumebench-browser-podcast-parameter-round2-20260923/FINAL_ACCEPTANCE_AUDIT.json`）通过。239项冻结源、20个独立恢复代次、2414份封存文件、132条重算检查、61次公开观察均核对；普通参考目标初态false，进展回放检查点另计，末尾reset为0。150项定向离线回归通过。旧94任务与44参数记录／绑定及16旧manifest保持不变；0模型调用，真实模型未测。

ReadEra／Translate种子发布（2026-09-23）：2098–2101新增2 App、4模板、4实例、4场景，当前16 App／54模板／102实例／106场景。acceptance-v5（本地归档：`artifacts/resumebench-readera-translate-implementation-20260923/acceptance-v5/summary.json`）单批20/20通过（8完整参考＋12独立重放），独立审计（本地归档：`artifacts/resumebench-readera-translate-implementation-20260923/FINAL_ACCEPTANCE_AUDIT.json`）通过：1809份封存文件、257项来源、20个独立恢复代次、92项重算判据，32份公开观察／历史无私有数据泄露。17份旧基线保持，0模型调用，0末尾reset；真实GUI Agent未测。专用5558的reading-translation-v1仅准入这4例；当前任务、参数及命令见[指南](resumebench/docs/guides/READING_TRANSLATION_SEEDS.md)。

2098–2101持久性补验（2026-09-23）：cold-persistence-v1（本地归档：`artifacts/resumebench-readera-translate-implementation-20260923/cold-persistence-v1/summary.json`）单独4/4通过。各任务正常参考后仅重启一次对应App，同一goal／保护判据重算通过，离线条件与49项资源保持；不改变原20条验收结果、不产生模型成绩，结束仍留现场。

上述冷启动补验的独立审计（本地归档：`artifacts/resumebench-readera-translate-implementation-20260923/COLD_PERSISTENCE_AUDIT.json`）通过：364份封存文件、258项来源一致，原20条验收证据与17份旧manifest保持不变。

Loop／Breezy候选预装历史（2026-09-23，注册前）：两款官方包在5558安装与主要功能检查通过，0新增正式任务、0模型调用；正式规模16 App／54模板／102实例／106场景不变。准备状态、数据源限制和开发快照见[安装指南](resumebench/docs/guides/LOOP_BREEZY_SETUP.md)与报告（本地归档：`artifacts/resumebench-loop-breezy-setup-20260923/REPORT.md`）。

Loop／Breezy预装收尾历史（2026-09-23，注册前）：开发快照 `resumebench_loop_breezy_setup_v1` 保存与重载成功，一次目标ADB重连后两款App数据保持；144份证据封存及26份旧基线／配置摘要核对通过。中断后完成报告与封存，末尾未reset。此快照尚不是正式任务基线，候选状态与正式统计不变；见最终审计（本地归档：`artifacts/resumebench-loop-breezy-setup-20260923/FINAL_AUDIT.json`）。

Loop／Breezy任务注册（2026-09-23）：2102–2105四个种子及接管纳入正式配置，当前18 App／58模板／106实例／110场景，48条参数记录不变。独立habit-weather-v1-accepted仅准入这4例，注册时设备工程验收待完成、真实模型未测；最终验收及可用基线见下面的完成记录；安装前史保持原结果，见[种子指南](resumebench/docs/guides/LOOP_BREEZY_SEEDS.md)。


Loop／Breezy完成验收（2026-09-23）：2102–2105的acceptance-v3（本地归档：`artifacts/resumebench-loop-breezy-implementation-20260923/acceptance-v3/summary.json`）单批20/20通过（8条两模式完整参考＋12次独立接管重放），最终审计（本地归档：`artifacts/resumebench-loop-breezy-implementation-20260923/final-audit-acceptance-v3.json`）核验1781份封存文件、270项来源、68份公开观察、20个独立恢复代次。独立冷启动补验（本地归档：`artifacts/resumebench-loop-breezy-implementation-20260923/cold-persistence-v1/summary.json`）4/4及其审计（本地归档：`artifacts/resumebench-loop-breezy-implementation-20260923/COLD_PERSISTENCE_AUDIT.json`）通过：各任务完成后仅重启一次目标App，同一成功／保护判据和完整业务投影保持。84项定向离线测试通过；18份旧基线和旧配置对象保持不变。正式使用仅准入新四例的 `habit-weather-v1-cold.json`，三次独立full恢复通过；旧accepted载荷和失败批次原样保留。0模型调用、0末尾reset，真实GUI Agent未测。当前18 App／58模板／106实例／110场景、48条参数记录；细节见本轮报告（本地归档：`artifacts/resumebench-loop-breezy-implementation-20260923/REPORT.md`）。


ReadEra／Translate第二轮注册（2026-09-23）：2106–2109新增4个独立操作模板、4个种子实例、4个接管场景，各App当前4模板／4实例／4场景；正式规模18 App／62模板／110实例／114场景，参数记录48条不变。设备工程验收进行中，真实模型未测，0模型调用；新reading-translation-v2准入2098–2101与2106–2109，旧v1及其他基线不原位扩容。见[任务说明](resumebench/docs/guides/READING_TRANSLATION_ROUND2_PLAN.md)与本轮报告（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/REPORT.md`）。

ReadEra／Translate第二轮完成验收（2026-09-24）：2106–2109四个独立操作模板、四种子及四个任务专属接管正式完成设备工程验收。acceptance-v6：20/20（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/acceptance-v6/summary.json`）（8条两模式完整参考＋12次独立接管重放）、保护历史缺失补验2/2（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/missing-history-probe-v4/summary.json`）、冷启动补验4/4（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/cold-persistence-v2/summary.json`）及最终独立审计（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/FINAL_ACCEPTANCE_AUDIT.json`）均通过，缺失历史审计（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/MISSING_HISTORY_AUDIT.json`）与冷启动审计（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/COLD_PERSISTENCE_AUDIT.json`）通过，0模型调用、真实GUI Agent未测。最终审计核对275项冻结来源与归档、20个独立恢复代次、3602份封存文件、118条判据重算、37份公开观察及17份真实剪贴板证据；旧20份基线和旧配置对象保持，早期失败批次原样保留。318项主回归（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/offline-tests-release.json`）与77项旧检查器回归（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/toast-readiness-regression.json`）通过。2108仅要求本次任务的真实剪贴板值正确；App重启后检查Saved／History及离线资源等保护状态，不要求剪贴板长期保留。早期辅助探针v1（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/missing-history-probe-v1/summary.json`）、v2（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/missing-history-probe-v2/summary.json`）、v3（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/missing-history-probe-v3/summary.json`）及冷启动v1（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/cold-persistence-v1/summary.json`）失败证据保留：v1探针在GUI操作前因driver尚未连接停止；后续补验暴露新任务准备导航问题，修复后按最终冻结代码重新独立执行完整验收与补验。此前v5的20/20历史审计（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/ACCEPTANCE_V5_AUDIT.json`）仍原样保留，最终结果只采用acceptance-v6、missing-history-probe-v4及cold-persistence-v2，不拼接早期已通过条目。两模式共享最多20次总决策；每trial开始前独立加载快照并prepare，结束封存留现场，无末尾reset。使用 `reading-translation-v2.json`，仍准入2098–2101及2106–2109；旧v1只准入原四例。该批完成时18 App／62模板／110实例／114场景，48条参数记录不变。


Loop／Breezy第二轮注册（2026-09-24）：2110–2113新增4个独立操作模板、4种子与4个任务专属接管；正式规模18 App／66模板／114实例／118场景，48条参数记录不变。设备标定及实现完成，完整设备工程验收单批20/20通过，冷启动持久性检查4/4通过，真实模型未测、0模型调用。2110入口绑定菜单打开前的准确单选，防止菜单遮住对象身份。新habit-weather-v2已通过公共环境晋级，准入旧四例加新四例、复用原cold快照；旧v1及历史成绩保持原范围。见[第二轮指南](resumebench/docs/guides/LOOP_BREEZY_ROUND2_PLAN.md)。

Loop／Breezy第二轮工程验收（2026-09-24）：acceptance-v3完整20/20通过（本地归档：`artifacts/resumebench-loop-breezy-round2-20260924/acceptance-v3/summary.json`），含8条两模式公开参考与12次独立接管重放；冷启动持久性4/4（本地归档：`artifacts/resumebench-loop-breezy-round2-20260924/cold-persistence-v1/summary.json`）、完整验收独立审计（本地归档：`artifacts/resumebench-loop-breezy-round2-20260924/final-audit-acceptance-v3.json`）及冷启动独立审计（本地归档：`artifacts/resumebench-loop-breezy-round2-20260924/COLD_PERSISTENCE_AUDIT.json`）通过。正式范围仍为18 App／66模板／114实例／118场景，48条参数记录，0模型调用、真实模型未测。v1／v2失败批次及277份v3冻结来源保留，旧21份基线manifest保持；新2112／2113仅在参数业务比较中忽略重插入造成的整数主键变化，城市、来源、值、数量、顺序和其他偏好仍严格保护，旧任务判据不变，见修复边界（本地归档：`artifacts/resumebench-loop-breezy-round2-20260924/parameter-projection-proof/README.md`）。

ReadEra／Translate参数实例注册（2026-09-24）：2114–2117复用四个已有操作模板，正式规模18 App／66模板／118实例／122场景，参数记录52条；两App分别4模板／6实例／6场景。离线短句标定与reading-translation-v3公共环境晋级通过，设备工程验收进行中，0模型调用、真实模型未测。旧2022条配置语义保持，详见[本批指南](resumebench/docs/guides/READING_TRANSLATION_INSTANCES.md)和报告（本地归档：`artifacts/resumebench-reading-translation-instances-20260924/REPORT.md`）。

ReadEra／Translate参数实例工程验收（2026-09-24）：acceptance-v1单批20/20通过（本地归档：`artifacts/resumebench-reading-translation-instances-20260924/acceptance-v1/summary.json`），包含8条两模式完整公开GUI参考及12次独立接管重放；0模型调用，真实GUI Agent未测。279项来源已冻结归档，独立审计通过（本地归档：`artifacts/resumebench-reading-translation-instances-20260924/FINAL_ACCEPTANCE_AUDIT.json`）；本批没有另行执行App冷启动持久性补验，不继承旧种子批的冷启动成绩。

Loop／Breezy参数实例注册（2026-09-24）：2118–2121复用四个已有模板，正式规模18 App／66模板／122实例／126场景，56条参数记录；两App各4模板／6实例／6场景。habit-weather-v3公共环境晋级通过，旧v1/v2不扩容；设备工程验收进行中，0模型调用、真实模型未测。配置保留检查（本地归档：`artifacts/resumebench-habit-weather-instances-20260924/config-preservation.json`）确认2080条旧配置语义、52条旧参数和23份旧基线manifest保持。见[本批指南](resumebench/docs/guides/HABIT_WEATHER_INSTANCES.md)及报告（本地归档：`artifacts/resumebench-habit-weather-instances-20260924/REPORT.md`）。

Loop／Breezy参数实例2118–2121工程验收（2026-09-24）：acceptance-v1单批20/20通过（本地归档：`artifacts/resumebench-habit-weather-instances-20260924/acceptance-v1/summary.json`），包含8条两模式完整公开GUI参考及12次独立接管重放；最终独立审计（本地归档：`artifacts/resumebench-habit-weather-instances-20260924/FINAL_ACCEPTANCE_AUDIT.json`）通过，核对20个独立恢复代次、281项当前及归档来源和2134份封存文件。0模型调用、真实GUI Agent未测，209项定向离线回归通过，2080条旧配置语义、52条旧参数记录和23份旧基线manifest保持。末条journal为RESULT_SAVED、needs_recovery=true，表示结果已封存且下次试验前需恢复，无末尾reset。本批未另行执行App冷启动持久性补验，不继承旧种子或旧模板批的冷启动成绩。

本地创建／编辑参数实例注册（2026-09-24）：2122–2129共8实例、8接管，18 App／66模板／130实例／134场景，64条参数记录；旧2162条配置记录与56条旧参数保持。catalog-v6公共环境晋级通过，注册时设备工程验收进行中，真实模型未测。见[本批指南](resumebench/docs/guides/LOCAL_CREATE_EDIT_INSTANCES.md)。

本地创建／编辑参数实例2122–2129最终工程验收（2026-09-24）：同一冻结维护来源下，`acceptance-v1`中断前封存2122–2125的20条，`acceptance-remaining-v1`完成2126–2129的20条，合计16条两模式完整公开GUI参考＋24次独立接管重放通过。原批摘要保持中断时RUNNING状态，未封存的原Clock试次不采纳，其现场作为interrupted证据另行保留；不能称单批40/40。聚合完整性审计（本地归档：`artifacts/resumebench-parameter-batch1-20260924/acceptance-aggregate-final-v1.json`）确认40个独立恢复代次、300／292份来源归档、4580份唯一封存文件及32个接管隔离区间全部通过。业务审计（本地归档：`artifacts/resumebench-parameter-batch1-20260924/aggregate-evidence-final-v1/report.json`）确认8个初态反例、16个参考终态复算和8个接管恢复判据通过。参考决策4–18次，均在20次共享预算内；0模型调用，本批真实GUI Agent未测。最终journal为RESULT_SAVED、needs_recovery=true，结束后保留现场，无末尾reset。2125全窗口观察仅用于公开工程参考；本批未另做App冷启动持久性补验，不继承旧批冷启动成绩。旧2162条配置与56条旧参数保持；详情与命令见[本批指南](resumebench/docs/guides/LOCAL_CREATE_EDIT_INSTANCES.md)。

ReadEra／Translate操作参数实例2130–2133完成（2026-09-24）：复用2106–2109，新增4实例4接管0模板；全库18 App／66模板／134实例／138接管，参数68条。reading-translation-v4公共晋级通过且复用原不可变快照，旧v3仍限12例。acceptance-v1单批8/8完整无模型两模式参考通过，0独立replay、0模型调用，205项定向离线回归通过；真实GUI Agent未测。旧2274条配置、64条参数和25份基线manifest保持，结束封存留现场。见[本批指南](resumebench/docs/guides/READING_TRANSLATION_OPERATION_INSTANCES.md)与本地归档`artifacts/resumebench-reading-translation-instance-round2-20260924/REPORT.md`。

第二批其余参数实例注册（2026-09-24）：2134–2141分别复用Loop2110／2111、Gallery2018／2022、VLC2028和Wikipedia2031／2032，新增8实例8接管0模板；当前18 App／66模板／142实例／146场景，76条参数记录。新catalog-v7／habit-weather-v4分别准入80／14例，两份新基线公共环境晋级通过，任务设备验收进行中，真实模型未测。Loop2135按无业务变化的浏览与页面切换分类，旧2111标签及历史不改。见[本批指南](resumebench/docs/guides/PARAMETER_BATCH2_REMAINING.md)。

第二批其余八例验收完成（2026-09-24）：2134–2141两组轻量参考一次16/16通过（Loop4/4＋Gallery／VLC／Wikipedia12/12），8个接管VALID且恢复成功，0设备失败、0重试、0独立重放、0模型调用。483项定向离线检查覆盖通过；2333条旧配置、68条旧参数与26份旧基线保持。已核对304个冻结源码文件、16个独立恢复代次和2475份封存文件。当前18 App／66模板／142实例／146场景，76条参数记录，真实模型未测；第三批候选尚未实施。见[本批指南](resumebench/docs/guides/PARAMETER_BATCH2_REMAINING.md)及本地 `artifacts/resumebench-parameter-batch2-remaining-20260924/REPORT.md`。

简单操作模板2142–2145工程验收（2026-09-24）：新增Markor笔记改名、File Manager创建空目录／复制单文件、Gallery移入回收站四个模板种子及四个接管，正式规模18 App／70模板／146实例／150场景，参数记录76条保持。catalog-v8公共环境晋级已通过，准入84例，旧v7保持80例。有效证据覆盖8条两模式完整参考与12次独立接管重放，0模型调用，真实模型未测。acceptance-v1普通参考1条通过，接管参考因Back仅收起键盘而失败；修复该导航后acceptance-v2余19条通过，保留首次失败与两个来源版本，没有重跑已通过的普通参考。本地汇总`artifacts/resumebench-simple-operation-templates-20260924/final-audit.json`与`REPORT.md`；采纳范围和命令见[本批指南](resumebench/docs/guides/SIMPLE_OPERATION_TEMPLATES.md)。

接管分布首批参数实例注册（2026-09-25）：2146–2157复用Contacts2002、Calendar2006、Markor2012、Clock2001、Calendar2003／2010，新增12实例12接管0模板；正式规模18 App／70模板／158实例／162场景，88条参数记录。本批部分完成／附加修改各增加6例，设备工程验收待完成、真实模型未测。新catalog-v9公共环境晋级已通过，准入96例并复用原不可变快照；29份旧基线manifest保持，旧v8仍限84例。见[本批指南](resumebench/docs/guides/TAKEOVER_BALANCE_BATCH1.md)。

接管分布首批2146–2157工程验收完成（2026-09-25）：`acceptance-v1`完整无模型两模式参考首轮24/24通过，12个接管均VALID且恢复成功，24个独立恢复代次；0失败、0重试、0独立接管重放、0模型调用、0末尾reset，150项定向离线检查通过。新catalog-v9公共环境晋级通过、准入96例，29份旧基线manifest字节保持；注册规模仍为18 App／70模板／158实例／162场景，88条参数记录。原始摘要`artifacts/resumebench-takeover-balance-batch1-20260925/acceptance-v1/summary.json`及汇总`artifacts/resumebench-takeover-balance-batch1-20260925/acceptance-summary.json`为本地归档，真实模型未测，见[本批任务、接管与证据](resumebench/docs/guides/TAKEOVER_BALANCE_BATCH1.md)。


接管分布第二批2158–2162工程验收完成（2026-09-25）：新增5实例、5接管、0操作模板，该批结束时18 App／70模板／163实例／167场景，93条参数记录；部分完成24、附加修改18个带标签场景。分组件采纳10条标准两模式参考、1条Wikipedia Saved额外入口参考及12次独立重放，共23条工程验证；23个独立恢复代次、2640份唯一封存文件哈希、18段接管期间无Agent事件已核对。所有完整接管参考VALID且任务与恢复成功；重放不计任务或恢复成绩。0模型调用、0末尾reset，真实模型未测。catalog-v10／habit-weather-v5公共晋级通过，分别准入100／15例；30份旧manifest、旧158任务及162场景保持。失败、来源完整性停止及分版本续验均保留，不称单批或首轮23/23；详情见[第二批指南](resumebench/docs/guides/TAKEOVER_BALANCE_BATCH2.md)，本地聚合`artifacts/resumebench-takeover-balance-batch2-20260925/acceptance-summary.json`。

接管分布第三批2163–2174注册（2026-09-25）：新增12个成熟参数实例及12个接管，复用5个操作模板；File Manager 2例、Tasks.org 5例、Loop 3例、Wikipedia 2例。该批注册时18 App／70模板／175实例／179场景，105条参数记录；部分完成28、附加修改26个带标签场景。注册时设备工程验收进行中（最终通过见下条记录），真实模型未测；当时计划24条两模式完整无模型参考，默认不追加独立重放，不调用模型API。新catalog-v11／habit-weather-v6分别准入109／18例，晋级已通过，32份旧基线范围保持；详情见[第三批指南](resumebench/docs/guides/TAKEOVER_BALANCE_BATCH3.md)。

接管分布第三批2163–2174工程验收完成（2026-09-25）：最终采纳24条完整两模式参考，12个接管均VALID且任务、恢复成功；实际执行25次，包含2165接管参考因无条件Back打开Discard弹窗的1次失败。修复一处仅依赖新鲜公开XML的参考路径条件后，13条定向续验全部通过；按来源影响审查保留原5条本地与6条Loop通过，不称首轮或同一源码单批24/24。已核对24个成功封存及1个历史失败封存、25次尝试的恢复代次、2770份唯一封存文件；12段用户接管期间无Agent事件。独立重放0、模型API调用0、末尾reset 0，真实模型未测。新catalog-v11／habit-weather-v6公共晋级已完成，准入109／18例；旧163个任务及其配置、93条参数和绑定、32份旧manifest保持。该批结束时18 App／70模板／175实例／179场景、105条参数记录，部分完成28、附加修改26。任务与采纳范围见[第三批指南](resumebench/docs/guides/TAKEOVER_BALANCE_BATCH3.md)；本地工程报告`artifacts/resumebench-takeover-balance-batch3-20260925/REPORT.md`、最终汇总`artifacts/resumebench-takeover-balance-batch3-20260925/acceptance-summary.json`与来源复核`artifacts/resumebench-takeover-balance-batch3-20260925/source-reuse-review.md`保留原失败及分版本证据。

接管分布第四批2175–2186注册（2026-09-25）：新增12个成熟参数实例及12个接管，复用7个源操作模板；Contacts5例、Calendar3例、Clock1例、Wikipedia3例。该批注册时18 App／70模板／187实例／191场景，117条参数记录；部分完成34、附加修改32，浏览与页面切换64。新catalog-v12公共环境晋级已通过，准入121个本地实例并复用原不可变快照；旧v11保持109例，34份旧manifest不变。注册时设备工程参考验收进行中（最终通过见下条记录）、真实模型未测，当时计划24条两模式完整无模型参考，默认不追加独立重放；成熟参数变化不自动继承旧设备成绩。见[第四批指南](resumebench/docs/guides/TAKEOVER_BALANCE_BATCH4.md)。

接管分布第四批2175–2186工程验收完成（2026-09-25）：reference-v2的24条普通／接管完整参考全部通过，12个接管均VALID且恢复成功；每次实际5–18次决策（含done），普通与接管共用20次预算。24个独立恢复代次与24份封存通过核对，共3815份证据文件；接管期间Agent事件0、模型API调用0、独立接管重放0、末尾reset 0。reference-v1在首条恢复阶段随会话中断，任务运行启动0，原RUNNING记录及中断回执保留，不计为任务失败。65项定向离线测试通过，34份旧基线和原175任务／179场景及105条参数记录保持；末尾RESULT_SAVED、needs_recovery=true，留待下轮恢复。汇总与报告（本地归档）：`artifacts/resumebench-takeover-balance-batch4-20260925/acceptance-summary.json`、`artifacts/resumebench-takeover-balance-batch4-20260925/REPORT.md`。真实GUI Agent仍未测，参考成绩不作为模型成功率。

接管分布第五批2187–2200注册（2026-09-25）：新增2187–2200十四个成熟参数实例已注册，计划28条两模式完整无模型参考，设备工程验收进行中，真实模型未测。Markor增加2例、Wikipedia增加4例、Tasks.org增加4例、Loop增加4例，复用4个源操作模板；当前18 App／70模板／201实例／205场景、131条参数记录。部分完成增加6例、附加修改增加8例，两类均达到40个带标签场景。catalog-v13与habit-weather-v7公共环境晋级均已通过，分别准入131个本地实例和22个习惯／天气实例；35份旧manifest保持，80项基线定向离线测试通过。公共基线晋级与任务参考验收分别记录，见[第五批指南](resumebench/docs/guides/TAKEOVER_BALANCE_BATCH5.md)。 原187任务、191场景、117条参数及其顺序保持；新增场景复用Markor正文部分完成、Wikipedia清单简介部分完成、Tasks.org补说明和Loop补Notes四条成熟路线。

接管分布第五批2187–2200工程验收完成（2026-09-25）：两组共28条普通／接管完整无模型参考全部通过，14个接管均VALID且任务、恢复成功；实际4–9次决策（含done），遵守共享20次预算。28个独立恢复代次、28份封存及3252份唯一证据文件已核验；接管期间Agent事件0、模型API调用0、独立重放0、末尾reset 0。本批由local-reference-v1本地20条与loop-reference-v1习惯8条两组参考汇总；真实GUI Agent未测，参考成绩不计模型成功率。catalog-v13／habit-weather-v7公共晋级已通过，分别准入131／22例；80项基线定向离线测试通过，35份旧manifest及原187任务、191场景、117条参数保持。两台设备末尾均为RESULT_SAVED、needs_recovery=true，封存留待下次恢复。最终汇总（本地归档）：`artifacts/resumebench-takeover-balance-batch5-20260925/acceptance-summary.json`；任务及证据见[第五批指南](resumebench/docs/guides/TAKEOVER_BALANCE_BATCH5.md)。
