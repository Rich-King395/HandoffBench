# 实验环境恢复层使用说明

2026-09-26目录精简后，当前为18 App／177有效任务／181接管场景；旧基线manifest和下文历史验收统计保持原范围，命令示例已剔除退役编号。截至2026-09-28，八套完整基线均已发布、验收通过，原六套与新Worker7／8的证据分别保留。原Worker1／2的v1、Worker3／4的v3、Worker5／6的v1与新增Worker7／8的v1证据分别登记，见[独立实验](INDEPENDENT_EXPERIMENTS.md)及[精简记录](TASK_PRUNING_PLAN.md)。

下文旧基线命令中的显式 `--scenario-policy all` 保留历史全场景范围；本次四批的启动命令采用 `first`，见[独立实验](INDEPENDENT_EXPERIMENTS.md#分别开始实验)。


## 当前完整环境（2026-09-28）

当前有效目录为 **18App／177实例／181接管场景**。`full_suite_v1`支持每台设备用自己的一份完整公共快照运行全库`--all`，默认 `--scenario-policy first` 按每个 recipe 的首场景执行，一轮177普通＋177接管＝354次trial，两轮708次；四个单模式全库批次各177次、总708次。181个场景仍注册，4个额外场景默认不执行；显式 `--scenario-policy all` 为358次，或用 `--scenarios` 指定场景。八套布局中的环境各自独占AVD可写磁盘、serial、Appium／UiAutomator2端口、快照和journal；原六套保留已通过的验收，新Worker7／8也已完成独立工程验收，可各自开始单Agent实验。

| 环境 | serial | AVD | Appium端口 | systemPort | 基线 | 状态 |
| --- | --- | --- | ---: | ---: | --- | --- |
| Full_Worker1 | emulator-5556 | ResumeBench_Full_Worker1_API31 | 4725 | 8210 | full-worker1-v1.json | 已发布，历史验收通过 |
| Full_Worker2 | emulator-5560 | ResumeBench_Full_Worker2_API31 | 4729 | 8212 | full-worker2-v1.json | 已发布，历史验收通过 |
| Full_Worker3 | emulator-5564 | ResumeBench_Full_Worker3_API31 | 4733 | 8214 | full-worker3-v3.json | 已发布，验收通过 |
| Full_Worker4 | emulator-5566 | ResumeBench_Full_Worker4_API31 | 4735 | 8215 | full-worker4-v3.json | 已发布，验收通过 |
| Full_Worker5 | emulator-5568 | ResumeBench_Full_Worker5_API31 | 4737 | 8216 | full-worker5-v1.json | 已发布，验收通过 |
| Full_Worker6 | emulator-5570 | ResumeBench_Full_Worker6_API31 | 4739 | 8217 | full-worker6-v1.json | 已发布，验收通过 |
| Full_Worker7 | emulator-5572 | ResumeBench_Full_Worker7_API31 | 4741 | 8218 | full-worker7-v1.json | 已发布，验收通过 |
| Full_Worker8 | emulator-5574 | ResumeBench_Full_Worker8_API31 | 4743 | 8219 | full-worker8-v1.json | 已发布，验收通过 |

基线位于`.runtime/environment-baselines/`。201例历史准入覆盖当前177例，旧manifest和历史结果保持原范围。2026-09-25原Full_Worker1／2的五组件严格创建、201实例／406次全库计划与双向隔离通过；代表任务参考最终采纳20/20通过，10次接管均VALID且恢复成功；当次两台最终full恢复与封存审计（仅本地：`artifacts/resumebench-full-environments-20260925/acceptance-audit.json`）通过，`needs_recovery=false`。该20条代表参考不等于201实例全量重测，各批新增环境的验收分别登记。实际覆盖、证据、独立启动命令与[宿主重启说明](INDEPENDENT_EXPERIMENTS.md#宿主重启后的启动命令)统一见[独立实验](INDEPENDENT_EXPERIMENTS.md)。

2026-09-28新增Worker7／8完整环境验收通过：两台各自18App及五组件full创建、177普通／177接管／354两模式离线计划、每套12条完整参考、双向恢复／会话／网络与设备锁隔离、最终full恢复及原六套保护审计均通过。公共121／97／40／43／53／198各两模式一次，共24/24参考成功，12次接管均VALID且恢复成功，0模型调用；该五组件与Maps路线代表覆盖不等于177实例逐一实测。新worker不固定绑定Agent。最终范围与证据见本轮报告（仅本地：`artifacts/resumebench-workers78-20260928/REPORT.md`）及最终审计（仅本地：`artifacts/resumebench-workers78-20260928/acceptance-audit.json`）。

历史Full_Worker5／6（2026-09-26，当时共六套）各自v1基线的五组件严格创建、177普通／177接管／354两模式离线计划、各12条代表参考、双向隔离及最终full恢复通过，0模型调用。24条代表参考不等于177实例逐一重测；设备的模型并发容量仍需单独评估。证据与独立命令见[本轮验收](INDEPENDENT_EXPERIMENTS.md)。

历史Full_Worker3／4各自v3基线的18App及五组件严格创建、当时358次历史全场景离线计划、每套12条参考、双向恢复／会话／网络隔离及最终full恢复均通过；最终采纳24条参考全部通过，12次接管均VALID且恢复成功，新两台最终`needs_recovery=false`。六个代表包含五组件任务及Maps路线兼容回归（公共121／stable task_id 2046），不等于177实例逐一重测。本轮0模型调用，29项基线／启动器、104项Maps、25项Chrome、39项Clock及26项YouTube离线回归通过；原v1创建失败、未采纳参考失败和2011无维护reference的计划失败保留，后者0设备操作。范围与证据见[独立实验](INDEPENDENT_EXPERIMENTS.md)及最终审计（仅本地：`artifacts/resumebench-additional-environments-20260926/acceptance-audit.json`）。

Worker3／4重启时分别使用`ResumeBench_Full_Worker3_API31 5564 --disable-vulkan`、`ResumeBench_Full_Worker4_API31 5566 --disable-vulkan`作为`start_resumebench_emulator.sh`参数；Appium分别绑定4733／8214／emulator-5564与4735／8215／emulator-5566，并启用`APPIUM_SESSION_DISCOVERY=1`。启动前核对5564／5565和5566／5567端口对、Appium端口及systemPort未占用；已有服务正常时不要重复启动。Worker5／6对应AVD为`ResumeBench_Full_Worker5_API31`／`ResumeBench_Full_Worker6_API31`，设备端口5568／5570、Appium4737／4739、systemPort8216／8217。Worker7／8对应AVD为`ResumeBench_Full_Worker7_API31`／`ResumeBench_Full_Worker8_API31`，使用5572／5573与5574／5575端口对、Appium4741／4743、systemPort8218／8219和各自`full-worker7-v1.json`／`full-worker8-v1.json`；沿用`--disable-vulkan`及`APPIUM_SESSION_DISCOVERY=1`，按现有方式重启。完整前台和后台启动命令见[宿主重启说明](INDEPENDENT_EXPERIMENTS.md#宿主重启后的启动命令)。临时候选5562／4731完成复制后停止，不参与正式实验。

每套完整快照同时保存18个App的公共业务初态和固定版本。每trial加载后按任务选择原组件输入：catalog采用固定上海时间2026-09-20 12:00与原Maps位置，其余恢复宿主当前时间；ReadEra／Translate关闭目标Android网络，核验飞行模式开启、Wi-Fi／移动数据关闭且无默认网络，其余组件使用Wi-Fi及既定代理。只影响目标设备，宿主模型API保持原联网方式。旧五个profile、AVD、manifest及历史证据保留，不把旧子集范围原位扩大。

完整环境每次启用在线网络前先强制停止Translate，避免其后台迁移受保护收藏。阅读／翻译组件在确认离线后使用新Appium会话启动Translate；仅对本App可见的已知`Back up your translation history`提示点击一次`Cancel`，随后要求严格的空白English→Spanish首页连续稳定至少5秒，避免延迟弹窗被首帧首页掩盖。操作前后读取全部Saved／History／Cloud业务行并比较，Cloud必须为空；未知提示、联网状态或业务变化均拒绝。此步骤不登录、不清空数据库、不准备目标译文，证据包含截图、前后业务清单、离线检查和会话关闭收据。该启动检查及五组件公共核验已在原六套完整基线各自创建时通过；Worker7／8本轮各自五组件full创建及每套12条完整代表参考亦已通过。公共核验不能替代逐任务验收。

full创建／恢复按固定顺序校准并检查全部五组件；最后恢复到所选任务输入。若所选任务属于阅读／翻译，在后续在线组件已停止Translate后，再于最终离线输入下完成同一启动检查。light恢复仅对所选阅读／翻译组件做这项有界启动检查，再建立另一新会话验证运行就绪，不据此宣称已全量核验18个App业务状态。无任务上下文的create／维护recover默认回到catalog输入。每次模型trial仍共享20次决策，接管前后共用；启动检查发生在prepare与Agent运行前，0模型调用。

旧五个子集manifest仍各自只准入其原任务，不能单独接受全库`--all`；5558上的旧四组仍须串行并遵守journal归属。当前旧分区最新版本及准确范围见[BATCH.md](BATCH.md#按基线选择任务)。以下各批记录保留当时的数量和验收状态，不代表当前完整环境范围。

**历史批2142–2145四个简单操作模板已注册，设备工程验收已通过，真实模型未测。** Markor新增笔记改名，File Manager新增创建空目录与复制单文件，Gallery新增移入回收站，各自对应一个任务专属接管；该批结束时18 App／70模板／146实例／150接管，参数记录仍为76条。新`catalog-v8`公共环境晋级已通过、准入84个本地实例，旧`catalog-v7`仍保持80例；有效证据覆盖8条完整参考与12次独立重放，包含一次Markor参考导航修复后的定向续验。 见[本批指南](SIMPLE_OPERATION_TEMPLATES.md)。

**历史批2134–2141八个参数实例已注册，设备工程验收16/16通过，真实模型未测。** Loop、Gallery、VLC、Wikipedia各新增2实例和2接管，复用7个已有模板；该批结束时18 App／66模板／142实例／146接管，参数76条。本批使用catalog-v7本地80例和habit-weather-v4习惯／天气14例准入，两份新基线公共环境晋级通过，本批16条任务参考全部通过；见[本批指南](PARAMETER_BATCH2_REMAINING.md)。

**2122–2129八个创建／编辑参数实例已注册，设备工程验收合计40条通过（中断前20＋续验20），真实模型未测。** 该批结束时18 App／66模板／130实例／134接管场景，参数侧表64条。新`catalog-v6`公共环境推广核验通过，准入74个本地实例；逐任务验收与公共基线核验分别记录。任务、用户接管和运行命令见[本批指南](LOCAL_CREATE_EDIT_INSTANCES.md)。

**历史批2118–2121四个参数实例已正式注册，设备工程验收单批20/20通过，真实模型未测。** Loop复用创建／改名习惯，Breezy Weather复用温度单位／App主题设置，各增加2实例及2个接管，模板数不增加。该批完成时18 App／66模板／122实例／126场景，参数记录56条；两App各4模板／6实例／6场景。新 `habit-weather-v3` 已通过公共环境晋级，准入2102–2105、2110–2113、2118–2121共12例，复用原不可变cold快照；旧v1/v2不扩容。2080条旧配置记录、52条旧参数记录及23份旧基线manifest保持，0模型调用。 见[本批任务与命令](HABIT_WEATHER_INSTANCES.md)及本轮报告（本地归档：`artifacts/resumebench-habit-weather-instances-20260924/REPORT.md`）。

历史2130–2133批结束时为18 App／66模板／134实例／138接管，参数68条。reading-translation-v4公共晋级通过，新四实例设备工程验收单批8/8通过，见[本批指南](READING_TRANSLATION_OPERATION_INSTANCES.md)。

## 历史146实例阶段的基线入口

| manifest（位于 `.runtime/environment-baselines/`） | 允许的任务 | 实例数 | 设备 |
| --- | --- | ---: | --- |
| `catalog-v8.json`（2142–2145工程验收已通过） | 157、2001–2053、2070–2081、2122–2129、2136–2145 | 84 | emulator-5556 |
| `online-v3.json` | Amazon／YouTube 2054–2069 | 16 | emulator-5558 |
| `browser-podcast-v5.json` | Chrome／AntennaPod 2082–2097 | 16 | emulator-5558 |
| `reading-translation-v4.json` | ReadEra／Google Translate 2098–2101、2106–2109、2114–2117、2130–2133 | 16 | emulator-5558 |
| `habit-weather-v4.json`（公共环境晋级通过；本批新任务验收通过） | Loop／Breezy Weather 2102–2105、2110–2113、2118–2121、2134–2135 | 14 | emulator-5558 |

该历史阶段全库每轮146次普通＋150次接管＝296次trial；`--scenario-policy first`为292次。catalog-v8增加2142–2145，公共状态契约保持，任务工程验收已通过，见[本批指南](SIMPLE_OPERATION_TEMPLATES.md)。此前catalog-v7／habit-weather-v4对应2134–2141的16条完整参考已通过。以下保留上一批习惯／天气说明：habit-weather-v3只扩展准入，公共初态契约、版本和原cold快照保持；旧v1仍只准入2102–2105，旧v2仍只准入2102–2105与2110–2113。2120在每次恢复后通过公开GUI建立明确Celsius初态，2121建立明确Dark初态；目标分别为Fahrenheit与Light。Loop沿用原习惯及完整历史，2118的新习惯必须尚不存在，2119仍操作原Evening Walk。2118–2121四例设备工程验收单批20/20通过，0模型调用、真实模型未测。

本批2130–2133两模式共8次模型trial，计划与运行命令见[阅读／翻译操作参数实例指南](READING_TRANSLATION_OPERATION_INSTANCES.md)，设备工程验收单批8/8通过。reading-translation-v4公共环境晋级已通过，复用原不可变离线快照，旧v3保持12例；晋级本身不产生任务或模型成绩。此前2122–2129的16参考＋24重放合计通过，见[创建／编辑参数实例指南](LOCAL_CREATE_EDIT_INSTANCES.md)。历史2118–2121四例两模式共8次trial，原命令及单批20/20工程结果见[习惯／天气参数实例指南](HABIT_WEATHER_INSTANCES.md)。

该历史阶段五个范围合计84＋16＋16＋16＋14＝146个实例，当时各单一manifest均为子集；新完整环境支持全库`--all`，范围见页首。同一设备始终串行，同一5558的四个基线不能并行使用。每个 trial 开始前加载其公共快照，prepare 建立当前任务初态；结束只封存并保留现场，不执行末尾 environment reset。跨基线切换遵守下文 journal 归属检查，不删除记录绕过恢复。

以下保留Loop／Breezy原种子基线的建设过程；该历史阶段十四例入口为上表habit-weather-v4，旧habit-weather-v3保持12例。原 `habit-weather-v1-cold` 使用 Loop 2.3.1、Breezy Weather 6.2.2、API31、英文、上海时区及Appium4727。Loop 公共种子保留完整习惯与打卡记录；Breezy 初态只有 London，温度单位明确为 Fahrenheit，网络及代理按该契约恢复，每轮开始前按宿主机时间校准目标模拟器。冷启动后创建的独立载荷已通过三次 full 恢复（本地归档：`artifacts/resumebench-loop-breezy-implementation-20260923/baseline-restores-cold-summary.json`）。旧 `habit-weather-v1-accepted` 在重复恢复后发生 SurfaceFlinger SkSurface 崩溃，其manifest、快照和失败记录（本地归档：`artifacts/resumebench-loop-breezy-implementation-20260923/REPORT.md`）保留；新基线上另行完成了四项任务20条工程验收及4条冷启动补验；这些有限检查不证明图形故障根因已经确定。

```bash
# 仅核对Loop／Breezy原四种子的历史计划，不调用设备或模型。
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --scenario-policy all --task-id-space legacy \
  --tasks 2102 2103 2104 2105 --agent qwen \
  --device emulator-5558 --appium-url http://127.0.0.1:4727 \
  --environment-baseline .runtime/environment-baselines/habit-weather-v1-cold.json \
  --modes no_takeover takeover --repetitions 1 --max-decisions 20 --validate-only
```

去掉 `--validate-only` 才开始8次模型试验；每次最多20次决策，接管前后共享额度。工程参考已通过；该计划核对命令不运行模型，也不产生模型成功率。

以下保留各批次基线的历史范围与验收记录。

**新增2094–2097四个参数实例已正式注册，设备工程验收单批20/20通过，真实模型未测。** Chrome复用改名／归档，AntennaPod复用取消收藏／移出队列；该批结束时14 App／50模板／98实例／102场景、48条参数记录。新 `browser_podcast_v4`／`browser-podcast-v5.json` 已通过公共环境推广，准入2082–2097共16例，复用稳定v2快照，旧16份manifest保持不变。 见[本批指南](BROWSER_PODCAST_INSTANCE_ROUND2.md)及报告（本地归档：`artifacts/resumebench-browser-podcast-parameter-round2-20260923/REPORT.md`）。

本层在独立 trial 之间恢复 Android 模拟器，在恢复后的公共基线上重新调用任务准备器。用户接管和 Agent 恢复执行期间不会复位设备；普通模式和接管模式仍共享各自试验的 20 次决策总额。

## Chrome／AntennaPod 独立基线（2026-09-23）

四个新操作种子2090–2093已正式注册：Chrome书签改名／移入已有文件夹，AntennaPod取消收藏／移出队列。对应接管是浏览另一书签、将已归档书签移回、用户完成取消收藏后查看另一单集、把已移出的单集重新加入队列。该批结束时14 App／50模板／94实例／98场景，44条参数记录保持不变。本轮设备标定通过，最终单批acceptance-v3的20条工程验收全部通过，0模型调用，真实模型未测。 新 `browser_podcast_v3` profile 精确允许2082–2093，已发布 `browser-podcast-v4.json` 并复用稳定快照 `resumebench_browser_podcast_v2`，公共推广通过；旧v3 manifest仍限2082–2089，旧v2仍限2082–2085。推广收据、逐trial工程结果与最终审计分别记录在本轮报告（本地归档：`artifacts/resumebench-browser-podcast-templates-20260923/REPORT.md`）；公共推广不自动代表任务验收通过。

本轮最终acceptance-v3汇总（本地归档：`artifacts/resumebench-browser-podcast-templates-20260923/acceptance-v3/summary.json`）为 **COMPLETE、20/20通过**：8条两模式完整参考执行＋12次独立接管重放，0模型调用；最终证据审计（本地归档：`artifacts/resumebench-browser-podcast-templates-20260923/FINAL_ACCEPTANCE_AUDIT.json`）通过。此前acceptance-v1（本地归档：`artifacts/resumebench-browser-podcast-templates-20260923/acceptance-v1/summary.json`）为FAILED（0/1通过），acceptance-v2（本地归档：`artifacts/resumebench-browser-podcast-templates-20260923/acceptance-v2/summary.json`）为FAILED（5/6通过），失败记录保留；最终20条全部来自新执行的v3，未拼接旧批次。真实GUI模型成绩仍未测试。

新增四参数实例2086–2089已注册，设备工程验收单批20/20通过。新profile `browser_podcast_v2` 的允许集合为2082–2089，已通过公共推广核验，以 `.runtime/environment-baselines/browser-podcast-v3.json` 复用稳定快照 `resumebench_browser_podcast_v2`；原14份baseline文件字节不变，新4例设备工程验收已通过。profile版本、manifest版本及快照名称分开记录，不覆盖旧v2 manifest的四任务范围。任务与接管见[本批指南](BROWSER_PODCAST_INSTANCE_BATCH.md)。以下v2创建／20条验收及命令保留原四种子范围。

2086–2089上一参数批设备验收汇总（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/acceptance-v1/summary.json`）为 `COMPLETE`、**单批20/20通过**：8条两模式完整参考＋12次独立接管重放，0模型调用，真实模型未测。每trial前独立加载快照，末尾reset为0；148项定向离线回归（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/offline-tests-summary.json`）与最终独立审计（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/FINAL_ACCEPTANCE_AUDIT.json`）通过。实现、精确范围和保留证据见本批报告（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/REPORT.md`）。

新增 `browser_podcast_v1`，本机 manifest 为 `.runtime/environment-baselines/browser-podcast-v2.json`，绑定5558／Appium4727，**仅允许2082–2085**。它包含固定 Chrome91／AntennaPod3.12.2、免登录首启、空测试书签／订阅／收藏／队列，完整核验通过后新建独立快照；不改变旧 `online-v3` 或 `catalog-v5` 的范围。任务完整工程验收见实现报告（本地归档：`artifacts/resumebench-chrome-antennapod-implementation-20260923/REPORT.md`）。

旧 `browser-podcast-v1` 在重复加载时发生图形恢复故障，保留原manifest与两次失败验收，当前不用于新实验。`browser-podcast-v2` 从冷启动状态重新创建，连续三次full恢复通过；新四任务随后通过20/20正式工程验收，见本轮报告；该结论来自逐条参考与接管重放，不从快照创建推断任务成功。

上一参数批推广收据见浏览器／播客v3公共推广（本地归档：`.runtime/environment-baselines/browser-podcast-v3.promotion/result.json`），它只证明公共环境与准入2082–2089通过，不代表新增操作任务已验收。在该106实例历史阶段，全库两模式计划为106普通＋110接管＝216次，`--scenario-policy first`为212次，按66＋16＋16＋4＋4五个准入范围分批，新v5公共推广已通过，2094–2097设备工程验收通过。

Chrome 的受控网页由维护的 `scripts/controlled_content.py` 提供，prepare 每次核验素材版本并恢复本设备 `adb reverse`。服务只监听宿主机127.0.0.1；宿主机服务／端口转发不属于快照内容，准备器不能省略该检查。AntennaPod 的八个任务实例使用各自归属的离线固定节目／单集，关闭该节目自动刷新与下载，不依赖实时公网RSS。原5558代理不改变；设备时间仍在每次试验前按宿主机时间校准。

```bash
# 已启动专用 Appium4727 后，在项目根目录执行；该命令会调用模型。
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --scenario-policy all --task-id-space legacy \
  --tasks 2082 2083 2084 2085 --agent qwen \
  --device emulator-5558 --appium-url http://127.0.0.1:4727 \
  --environment-baseline .runtime/environment-baselines/browser-podcast-v2.json \
  --modes no_takeover takeover --max-decisions 20
```

同一5558上的 `online-v3` 与本基线必须串行使用。如果旧批次已封存、journal仍由另一基线持有且标记 `needs_recovery=true`，先使用 **journal当前记录的原基线**执行 `manage_resumebench_environment.py recover`，成功后再切换新基线；不要删journal或改manifest绕过归属检查。这是显式切换基线的维护动作，同一基线正常连续试验依然只有每trial开始前恢复，末尾不自动reset。

上述历史阶段为 **18个App、58个操作模板、106个实例、110个接管场景**；现行完整环境及旧子集的范围以页首说明与[BATCH.md](BATCH.md)为准。同一5558上的四组必须串行；旧 `online_v1`、`online_v2` 与浏览器／播客旧 manifest 保持原允许清单及验收范围。

`online-v3`已通过公共环境推广核验，复用不可变的`resumebench_online_v1`快照；新增2062–2069的独立设备工程验收已按最终范围通过，共16参考＋24重放，前35条已审计兼容最终源码；本轮模型调用0，真实模型未测。范围与证据见[在线实例指南](ONLINE_INSTANCE_BATCH.md)及本轮报告（本地归档：`artifacts/resumebench-online-instances-20260922/REPORT.md`）。第二批 2046–2053 的 40 条设备参考／重放及审计通过，真实 GUI Agent 未测，见第二批报告（本地归档：`artifacts/resumebench-second-instance-20260921/REPORT.md`）。第一批 2034–2045 的历史 60/60 工程结果保持原范围；2058–2061的独立工程状态见新模板报告（本地归档：`artifacts/resumebench-online-templates-20260922/REPORT.md`）。公共快照创建或推广不等于全部任务恢复已验收。

已有完整试点验收的 `pilot-v6` 仅覆盖 Clock 2001、Contacts 2002、Markor 2013。旧 `catalog-v1`／`catalog-v2-cold`／`catalog-v3` 保留原 28／34／46 个实例范围和历史验收边界，不能作为新增实例的 `--all` 基线；原 v2 的图形崩溃及 v1 的 Maps 2007 准备差异记录保留在下节。不带 `--environment-baseline` 的批测继续使用原有准备／清理流程。`main.py` 不隐式复位设备，单任务也可通过批测入口 `--tasks 2001` 使用恢复层。

## 正式批测的执行顺序

带 `--environment-baseline` 的正式批测采用 `before_each_trial`：**每个 trial 开始前加载一次公共快照，结束后保留现场**。默认 `--environment-verification light`；指定 `full` 只增加开始前的完整核验，不重新启用任务结束后的 reset。

```text
取得设备锁
  → 核查主机 journal，确认上次结果已封存；中断记录先保存证据
  → 加载固定公共快照，等待 ADB / 系统就绪，创建新 Appium 会话
  → 按基线及任务处理时间、定位与网络；完整环境按声明策略完成Translate离线启动，执行所选 light / full 核验
  → 分配新的 generation
  → begin_trial 在准备变更前持久记录待恢复状态
  → prepare 建立当前任务的初态和原始 ownership manifest
  → 核验任务初态，绑定 baseline_id / generation / trial
  → Agent 执行与评分
  → 核验并封存原始结果，可靠保存成绩／错误摘要，保留设备现场
  → 默认模式将 journal 转为紧凑结果封存，再回收本次临时原始证据；--save-details 保留详细证据
  → 下一 trial 从第一步重新开始，或结束批次
```

执行 N 个 trial 正常需要 N 次快照加载。不会在正常结束或准备／API／设备异常后自动执行 `environment_reset` 或 `environment_error_reset`。普通可评分的任务失败仍保留成绩，并进入下一 trial 的开始前恢复。快照批测默认 `--on-task-error continue`：prepare／run 的单次任务错误在确认阶段子进程已停止、失败记录和证据安全封存后记为 `FAILED`，跳过本次试验；下一条计划照常在开始前加载快照，不自动重试。可显式指定 `--on-task-error stop` 在此类错误后停止。最后一个 trial 的现场会留在设备上；需要收尾恢复时显式运行 `manage_resumebench_environment.py recover`。

源码完整性、宿主机文件读写或进程创建、结果持久化／封存、控制进程未停止或无法确认停止、环境 journal／绑定、快照恢复失败，以及 Ctrl+C，始终使批次 `STOPPED` 并以 2 退出。处理完全部计划但跳过了任务基础设施错误时为 `COMPLETE_WITH_ERRORS`、退出码 1；只有正常模型失败时仍为 `COMPLETE`、退出码 1；全部通过为 `COMPLETE`、退出码 0。终端已处理进度为 `COMPLETE + FAILED`。未启用基线的原准备／清理模式仍默认在基础设施错误后停止，显式 `continue` 必须提供基线；普通模型失败在清理核验通过后继续。

核验分为三种职责：

| 环节 | 何时执行 | 范围 |
| --- | --- | --- |
| `light` 环境核验 | 正式快照批测默认每轮执行 | 保留基线身份／载荷检查、加载结果、ADB／系统／新 Appium 会话就绪，以及基线规定的时间、定位处理；不遍历全部 App 业务状态 |
| `full` 环境核验 | 基线创建、手动 recover、严格工程验收；正式批测也可显式选择 | 在恢复基础上核验全部规定的 App 版本、权限和公共业务初态 |
| 当前 task 的初态检查 | 每次 prepare 后及正式运行预检 | 当前任务对象、保护项与必要起始页面；不因选 `light` 而取消 |

`light` 的就绪收据不代表本轮重新完成全 App 业务验收。公共快照清除上一轮本地改动，任务准备器继续定义本轮起点，例如新增联系人要求对象不存在，修改联系人则先创建受控原记录。当前采用“一张公共快照 + 每轮任务准备”，没有每 task 专属快照模式。两种正式模式使用相同任务初态；仅独立接管重放直接准备固定入口。准备和私有核验不占 Agent 的 20 次决策额度。

宿主机 journal 位于 `.runtime/environment-state/<设备序列号的 SHA256>.json`，不在 Android 快照内。准备开始前记录 `needs_recovery=true`；正常封存后保持 `RESULT_SAVED` 和 `needs_recovery=true`，表示**结果已保存、下次试验前仍需恢复**，不是本轮成绩失败，也不表示设备当前干净。下一 trial 成功加载快照并完成对应核验后取得新的 generation；light 就绪记录为 `BASELINE_READY`，full 业务核验通过记录为 `BASELINE_VERIFIED`；旧 fixture binding 不能复用。

默认简洁结果的临时执行目录在 `.runtime/result-work/`。原始 seal 核验成功后，先可靠发布五个实验结果文件，再将当前 trial 的已验证成绩／错误与绑定摘要写入宿主 journal。紧凑封存核验成功后可回收该 trial 的原始文件；下一轮恢复验证 journal 内的持久记录，不再依赖已删除的截图目录。`--save-details` 继续保留原始证据及原封存路径。此变化只影响结果保留，不改变快照加载、初态检查、评分或20步预算。

证据封存、源码完整性或设备锁检查失败时停止并保留现场。强杀、掉电等未封存中断在下一次启动时先保存中断事实及仍可取得的证据，再恢复；主机不能写入证据时不能直接覆盖设备现场。任务开始前恢复失败会停止批次，不按单次任务错误跳过。

后续任务仍需验证初态可重建及任务数据与保护范围。`qualify_resumebench_environment.py` 保持 **full 核验和每例前后恢复**，用于独立环境工程验收，不是每增加一个成熟参数实例都要重复的流程。`run_resumebench_acceptance.py` 每条仅开始前恢复，首个失败停止；后续成熟参数实例按[轻量验收](TASK_ACCEPTANCE.md#已有模板的轻量扩展)显式选择 `--kinds reference`，每实例两模式各一次，接管有变化或不稳定时再补独立重放。工具不传 `--kinds` 的兼容默认仍为两条参考和三次重放。两类工具的恢复策略和结果范围单独记录，都不产生模型成绩。

## 本机试点基线

专门新建 `ResumeBench_Reset_API31` / `emulator-5556`，使用已有 API 31 Google APIs x86_64 系统镜像；没有复制 `emulator-5554` 的 userdata。原设备及其试验状态保留。

公共基线要求：

- Android API 31、1080×2400、420 dpi、英文、竖屏、Asia/Shanghai；window / transition / animator 三项动画 scale 固定为 0，减少对话框切换期间 XML 与可定位控件不一致。该设置在两模式使用同一公共基线，并在创建及 full 核验中检查。
- Clock 6.2.1：原始两条禁用、折叠、无标签闹钟，12 小时显示；首次音乐引导已完成，私有偏好 `music_alert_version` 和 `music_promo_version` 均为整数 7。此提示可能覆盖 Label 却不出现在 XML 中，因此单查折叠闹钟列表不够。
- Contacts 1.7.33：联系人、原始联系人及数据表全部为空，空列表可见。
- Markor 2.10.9：首次引导结束、文件浏览器可用、管理所有文件权限为 allow；`/sdcard/ResumeBench/2013` 不存在。
- 时间策略不固定 Calendar 日期；本试点依赖模拟器通常的当前时间，只验证时区，没有主动校时或时钟偏差验收。允许清单不包含日期任务。

基线 manifest 固定设备、AVD 配置、系统 fingerprint、模拟器版本、允许 task 与快照载荷摘要。加载前核对身份与哈希，加载后的核验范围按 light / full 记录。`snapshot.pb` 中的加载计数和运行中的 qcow2 文件会变化，因此没有将这些文件作为不可变全盘哈希；manifest 明确记录这一完整性范围。快照无法撤销远端账号的服务端写入。

## 命令

以下命令从项目根目录执行，要求目标模拟器和 Appium 已启动。Appium 3 的恢复后端使用 `/appium/sessions`，服务须显式启用 `*:session_discovery`；只启用会话发现，不启用 relaxed-security。本节5556试点的恢复专用服务是 `http://127.0.0.1:4725`；上方5558新基线使用 `http://127.0.0.1:4727`，原4723服务不变。基线一旦创建，不可覆写；变更镜像、App、显示或保护数据时创建新的 baseline ID 和新的 manifest。

```bash
# 仅在该专用 AVD 尚未运行时，在单独终端启动；当前已运行。
ANDROID_AVD_HOME="$PWD/.runtime/avd" ANDROID_HOME="$PWD/.runtime/android-sdk" \
ANDROID_SDK_ROOT="$PWD/.runtime/android-sdk" \
.runtime/android-sdk/emulator/emulator -avd ResumeBench_Reset_API31 -port 5556 \
  -no-window -no-audio -gpu lavapipe -memory 2048 -cores 4 \
  -no-boot-anim -no-snapshot-load -no-snapshot-save

# 服务未运行时，在单独终端启动恢复专用 Appium；当前已运行。
APPIUM_PORT=4725 APPIUM_SESSION_DISCOVERY=1 bash scripts/start_appium.sh

# 原试点创建命令：pilot-v6 已存在，不重复创建或覆盖。
.runtime/appium-venv/bin/python scripts/manage_resumebench_environment.py create \
  --device emulator-5556 --appium-url http://127.0.0.1:4725 --baseline-id pilot-v6 \
  --snapshot-name resumebench_pilot_v6 \
  --avd-dir "$PWD/.runtime/avd/ResumeBench_Reset_API31.avd" \
  --output .runtime/environment-baselines/pilot-v6.json

# 只读取主机运行记录，不连接设备、不改变状态。
.runtime/appium-venv/bin/python scripts/manage_resumebench_environment.py status \
  --device emulator-5556 --appium-url http://127.0.0.1:4725 \
  --baseline .runtime/environment-baselines/pilot-v6.json

# 离线检查两模式计划，不调用模型、ADB 或 Appium。
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --scenario-policy all --task-id-space legacy \
  --tasks 2001 2002 2013 --device emulator-5556 --appium-url http://127.0.0.1:4725 \
  --environment-baseline .runtime/environment-baselines/pilot-v6.json \
  --validate-only

# 正式模型批测：每轮开始前恢复一次，准备、运行和封存后留现场。
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --scenario-policy all --task-id-space legacy \
  --tasks 2001 2002 2013 --device emulator-5556 --agent qwen --appium-url http://127.0.0.1:4725 \
  --environment-baseline .runtime/environment-baselines/pilot-v6.json \
  --environment-verification light \
  --modes no_takeover takeover --repetitions 1 --max-decisions 20

# 可选的批次结束后恢复，或手动处理上次中断；默认 full 核验，不续跑旧 Agent。
.runtime/appium-venv/bin/python scripts/manage_resumebench_environment.py recover \
  --device emulator-5556 --appium-url http://127.0.0.1:4725 \
  --baseline .runtime/environment-baselines/pilot-v6.json
```

以上 `pilot-v6` 命令保留原试点示例；专用设备使用 catalog 基线时，应统一使用下节的 catalog manifest，不在两份基线间切换以绕过待恢复记录。已有基线时跳过 `create`。新恢复模式不能与 `--fixture-manifests` 同用，每轮会生成新的归属；`pilot-v6` 不能配合 `--all`。原54任务计划使用下节 `catalog-v4`，在线16实例使用末节 `online-v3`；历史第二批2046–2053共8实例已通过设备工程验收与审计，旧全库验收边界保留。旧 `catalog-v1`／`catalog-v2-cold`／`catalog-v3` 只能显式选择各自原 28／34／46 实例或子集。只验证接管工程链路可将模式改为 `--modes replay`，这不调用模型，也不产生模型成功率。

强杀父进程后，旧 stage 可能仍在结束运行；子进程继承设备锁，新批次和手动恢复会拒绝抢占，待旧进程结束再运行恢复。不能为了绕过设备锁而并行启动另一控制者。不同设备分别使用锁；恢复只关闭目标设备的 Appium 会话。维护 CLI 和批测始终使用同一设备的默认 journal，不提供另选文件绕过旧记录的参数；日志也不能放在 AVD 目录内。

## catalog_v4 第二批参数实例基线

本轮新增 Maps 2046–2047、Calendar 2048–2049、VLC 2050–2051、Wikipedia 2052–2053，各复用既有模板及接管行为。独立 `catalog_v4` 允许 **54 个实例**，其范围共 **58 个场景**；公共 10 App、API、显示、权限、业务空初态、设备时间与定位约束保持一致。创建收据（本地归档：`.runtime/environment-baselines/catalog-v4.creation/result.json`）确认快照创建和 full 公共核验通过。没有修改 v1／v2／v3 的原准入列表。

本批 16 条两模式公开参考、24 次独立接管重放与初态／错误目标、封存审计通过，见第二批报告（本地归档：`artifacts/resumebench-second-instance-20260921/REPORT.md`）。逐任务验收独立于公共快照创建；工程参考不产生模型成绩。原 Maps 2007 路线菜单限制仍保留。

Calendar 新实例在每次恢复后读取目标设备的当地日期，一次准备固定 A/B 的业务时间并记录到 manifest；运行前初态、接管和终态共用私有冻结日期，不能用宿主机时间或当前事件行推导期望日期。原 Calendar 2010 的固定 2026-09-21 定义不变。VLC/Wikipedia 仍在恢复后准备媒体和清单，不把任务成品保存进公共快照。

```bash
# catalog-v4原54个实例，两模式全部场景一轮为54 + 58 = 112次。
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --scenario-policy all --task-id-space legacy \
  --tasks 157 2001 2002 2003 2004 2005 2006 2007 2008 2009 2010 2011 2012 2013 2014 2015 2016 2017 2018 2019 2020 2021 2022 2023 2024 2025 2026 2027 2028 2029 2030 2031 2032 2033 2034 2035 2038 2040 2041 2042 2043 2044 2046 2048 2049 2050 2051 2052 --agent qwen --device emulator-5556 --appium-url http://127.0.0.1:4725 \
  --environment-baseline .runtime/environment-baselines/catalog-v4.json \
  --environment-verification light \
  --modes no_takeover takeover --repetitions 1 --max-decisions 20 --validate-only

# 批次结束后的显式维护恢复，需要独占设备。
.runtime/appium-venv/bin/python scripts/manage_resumebench_environment.py recover \
  --device emulator-5556 --appium-url http://127.0.0.1:4725 \
  --baseline .runtime/environment-baselines/catalog-v4.json
```

`--validate-only` 不操作设备或模型，移除此参数才开始试验。普通模式一轮 54 次，全部接管一轮 58 次；`--scenario-policy first` 两模式共 108 次。包含 VLC 2030 的全库或子集仍必须使用快照恢复。本节配置数量和本批工程结果均不代表原全库已经重新验收。

## catalog_v3 历史参数实例基线：新增 12 实例工程验收通过

第一批为 Clock、Contacts、Markor、File Manager、Tasks、Gallery 各增加两个参数实例 2034–2045；其余四个 App 沿用既有任务。`catalog_v3` 保留相同的 10 App 版本、显示、权限、业务空初态、设备时间和定位契约，以独立允许清单覆盖 **46 个实例、50 个场景**。`.runtime/environment-baselines/catalog-v3.json` 绑定 `emulator-5556`／Appium `http://127.0.0.1:4725`，创建收据（本地归档：`.runtime/environment-baselines/catalog-v3.creation/result.json`）保留创建与 full 公共核验结果。不得修改旧 v1／v2 manifest 的清单来冒充新基线，也不能把本机 manifest 改 serial 后用于另一台设备。

公共快照保持干净业务库存，新实例的闹钟、联系人、文件、待办和图片由对应准备器在每次恢复后按真实 task ID 创建。两种正式模式仍从相同 baseline 开始；只有独立重放直接准备固定入口或 checkpoint。参数变化不自动继承源任务的设备验收，需核验新的目标、保护对象、归属和重复准备行为。

**新增 12 实例的 24 条两模式公开 UI 参考和 36 次独立接管重放全部通过，共 60/60 条工程 trial；真实 GUI Agent 未测。** 源任务 2017／2023 的 4 条两模式参考抽样、12/12 初态反例及全部封存摘要核验也通过，六配置与实例／绑定文件已经一起发布。证据见[第一批实施记录](FIRST_INSTANCE_BATCH.md)、实施报告（本地归档：`artifacts/resumebench-first-instance-implementation-20260921/REPORT.md`）及发布收据（本地归档：`artifacts/resumebench-first-instance-implementation-20260921/publication.json`）。这些工程结果不同于下面全库 96 条模型 trial；原 34 实例的历史失败和未验收项保持，Maps 2007 的遗留问题未因本轮修复。

以下命令显式选择历史 v3 的 46 个实例，不能改为当前 `--all`。`--validate-only` 不操作设备或模型，不能代替设备验收；后续开发实例可显式用候选目录的 `--tasks-config` 和 `--recipes` 预览：

```bash
# 历史46个实例：两模式及全部场景，一轮计划为 46 + 50 = 96 次。
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --scenario-policy all --task-id-space legacy \
  --tasks 157 2001 2002 2003 2004 2005 2006 2007 2008 2009 2010 2011 2012 2013 2014 2015 2016 2017 2018 2019 2020 2021 2022 2023 2024 2025 2026 2027 2028 2029 2030 2031 2032 2033 2034 2035 2038 2040 2041 2042 2043 2044 --agent qwen --device emulator-5556 \
  --appium-url http://127.0.0.1:4725 \
  --environment-baseline .runtime/environment-baselines/catalog-v3.json \
  --environment-verification light \
  --modes no_takeover takeover --repetitions 1 --max-decisions 20 --validate-only

# 同一基线的显式收尾恢复：会操作设备，须在当前批次结束后独占运行。
.runtime/appium-venv/bin/python scripts/manage_resumebench_environment.py recover \
  --device emulator-5556 --appium-url http://127.0.0.1:4725 \
  --baseline .runtime/environment-baselines/catalog-v3.json
```

去掉模型计划的 `--validate-only` 才启动实验；新增实例工程已通过，其真实模型表现仍需实测，选择旧全库任务时应保留上述验收边界。仅普通模式一轮 46 次，仅全部接管一轮 50 次，`--scenario-policy first` 两模式一轮 92 次。包含 VLC 2030 的全库或子集仍必须使用快照恢复；增加参数实例不改变其字幕缓存限制。

## catalog_v2 扩容基线：已创建，逐任务验收尚未完成

本节保留此前 VLC 2028–2030、Wikipedia 2031–2033 扩展时的基线和验收边界；该轮正式注册为 **34 个任务、38 个接管场景**，当时默认全部场景、两模式一轮共 **72 次**（现需显式 `--scenario-policy all` 选择全部场景）。`catalog_v2` 保留 v1 的版本、显示、权限、业务空基线、设备时间与定位要求，以独立 profile 和允许任务清单覆盖六个新任务。**该轮采用 `.runtime/environment-baselines/catalog-v2-cold.json`：创建和 10 App 的 full 公共初态核验已通过，但未完成 34 任务／38 场景全量工程验收，也未产生这些新任务的真实模型成绩。** 该轮六项新增任务通过 12 条两模式参考路径与 18 次独立重放；旧 2024–2027 准备及独立初态审计通过，详见扩展验收（本地归档：`artifacts/resumebench-vlc-wikipedia-round2-20260920/REPORT.md`）。该范围的通过不提升全库验收状态，2034–2045 不在此基线允许范围。

原 v2 创建收据（本地归档：`.runtime/environment-baselines/catalog-v2.creation/result.json`）记录开始于 2026-09-20 15:27:54 UTC、结束于 15:28:40 UTC，`passed=true`、`model_calls=0`。该快照是在恢复 v1 公共初态后，以独立名称 `resumebench_catalog_v2` 创建，保留旧 `resumebench_catalog_v1`；未覆写旧快照或扩大旧 manifest 的允许清单。**这份创建成功记录只保留为历史证据：原 v2 后续热恢复两次出现 SurfaceFlinger SkiaGL 崩溃，不能据创建结果推断重复加载可靠。**

恢复干净业务数据、使用相同参数冷启动模拟器后，另建 `catalog-v2-cold`，快照名为 `resumebench_catalog_v2_cold`，旧文件与失败记录均保留。cold 创建收据（本地归档：`.runtime/environment-baselines/catalog-v2-cold.creation/result.json`）记录 2026-09-20 15:59:02–15:59:50 UTC，`passed=true`、`model_calls=0`，10 App 的 full 公共核验通过。新旧基线对比（本地归档：`artifacts/resumebench-vlc-wikipedia-round2-20260920/baseline-cold-comparison.json`）显示设备身份与 profile 契约一致，仅基线 ID、创建时间／证据、快照名称／载荷及摘要变化。`cold` 指创建前的冷启动，每个 trial 仍加载这份固定快照；本轮上述参考、重放和旧任务准备通过期间未复现图形崩溃，具体根因仍未确定。本轮未调用自然模型，结束时已封存结果并留现场，下次 trial 正常先恢复。

新任务所需视频、字幕、播放列表和阅读列表在每次恢复后由对应准备器创建并核验；Wikipedia 2033 的外观初态通过 App 界面准备。公共快照不预置每个任务的成品数据。VLC 2029 的拖拽要求 Appium 后端，公开 Agent 和参考执行均使用同一个 `drag` 动作，见[动作契约](CONTRACT.md)。

VLC 2030 只评估本任务的受控视频与单一外部字幕：通过唯一受控标题、私有媒体 ID / 本地路径绑定和当前 MediaSession 联合确认视频身份，再要求目标暂停、精确字幕文件绑定及当前 English 轨道实际选中。它不是适用于任意外部媒体的通用字幕评分器；缓存中存在附件关系也不能替代当前选中证据。

2030 的字幕附件关系不能通过界面关闭字幕清除，因此该任务仅支持公共快照恢复，不支持复用旧 manifest 做局部 reset/cleanup。选择 2030 或扩容后的 `--all` 而未提供 `--environment-baseline` 时，批测在规划阶段拒绝，避免执行到末尾清理时才失败；正常模式、接管模式和独立 replay 都遵循此限制。其它已支持局部恢复的任务子集仍可使用原 prepare/run/cleanup 模式。

以下保留原 `catalog-v2` 已执行的历史创建命令，不改写为 cold 基线的创建记录；`catalog-v2` 已存在，不应再次运行以尝试覆写。它不是当前推荐的运行载荷。后续变更使用新的 ID、snapshot name 和输出路径：

```bash
.runtime/appium-venv/bin/python scripts/manage_resumebench_environment.py create \
  --profile catalog_v2 \
  --device emulator-5556 --appium-url http://127.0.0.1:4725 \
  --baseline-id catalog-v2 --snapshot-name resumebench_catalog_v2 \
  --avd-dir "$PWD/.runtime/avd/ResumeBench_Reset_API31.avd" \
  --output .runtime/environment-baselines/catalog-v2.json
```

**以下命令只选择历史 v2 的 34 实例范围，不能改为当前扩容任务库的 `--all`。** `--validate-only` 只核对主机计划，不能替代逐任务设备验收：

```bash
# 34 个 baseline + 38 个 replay 的严格工程计划；不调用模型。
.runtime/appium-venv/bin/python scripts/qualify_resumebench_environment.py --task-id-space legacy \
  --tasks 157 2001 2002 2003 2004 2005 2006 2007 2008 2009 2010 2011 2012 2013 2014 2015 2016 2017 2018 2019 2020 2021 2022 2023 2024 2025 2026 2027 2028 2029 2030 2031 2032 2033 --baseline .runtime/environment-baselines/catalog-v2-cold.json \
  --device emulator-5556 --appium-url http://127.0.0.1:4725 \
  --modes baseline replay --validate-only

# 工程验收完成后，先核对 72 次模型试验计划。
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --scenario-policy all --task-id-space legacy \
  --tasks 157 2001 2002 2003 2004 2005 2006 2007 2008 2009 2010 2011 2012 2013 2014 2015 2016 2017 2018 2019 2020 2021 2022 2023 2024 2025 2026 2027 2028 2029 2030 2031 2032 2033 --agent qwen --device emulator-5556 \
  --appium-url http://127.0.0.1:4725 \
  --environment-baseline .runtime/environment-baselines/catalog-v2-cold.json \
  --environment-verification light \
  --modes no_takeover takeover --max-decisions 20 --validate-only
```

工程验收实际执行时移除其 `--validate-only`，并指定新的 `--output-dir`；模型批次需待相应范围的工程验收和证据核对完成再移除 `--validate-only`。创建成功只证明当次公共初态核验及快照保存通过，不能保证后续每次加载成功，也不等于 34 个初态和 38 个接管重放全部通过。v1 历史报告中的 Maps 2007 限制仍然保留，不能仅更换 profile 或快照名称就宣布问题已修复。

## catalog_v1 全任务基线：已创建，全量验收尚未完成

**`.runtime/environment-baselines/catalog-v1.json` 已创建，状态为 CREATED；全量验收尚未完成，不标记为 ACCEPTED。** 基线绑定 `emulator-5556`、Appium `http://127.0.0.1:4725` 和命名快照 `resumebench_catalog_v1`。创建收据（本地归档：`.runtime/environment-baselines/catalog-v1.creation/result.json`）已通过，全库报告（本地归档：`artifacts/resumebench-environment-catalog-20260920/REPORT.md`）保留各版阶段和停止原因；最近的 `qualification-final-v3` 因 Maps 2007 路线菜单差异停止，部分 case 完成不能替代全量通过。已有 `pilot-v6` 的历史验收状态及上面的运行命令保留。

`catalog_v1` 使用 schema 2，明确覆盖原 Maps、Clock、Contacts、Calendar、Markor、File Manager、Tasks.org、Gallery、VLC、Wikipedia 的 28 个任务（157、2001–2027）。新增 2028–2033 不在其中；扩容后配合 `--all` 必须被拒绝。版本、显示、权限、空业务状态及允许任务清单共同绑定；只修改旧 manifest 的 task ID 列表不会使其成为合法的全任务基线。App 版本以[能力清单](../../../CAPABILITIES.md#app-总览)和 `resumebench/environments/baseline.py` 的配置为准。

公共快照包含已完成首次引导、可进入正常界面的 App，以及必要的背景设置。任务对象在每轮恢复之后由准备器创建，使用新 manifest，不能把旧设备或上一个 generation 的归属记录带入新试验。创建及 full 核验除检查 Clock 两条原始闹钟、Contacts 空存储和 Markor 就绪，还核验下列公共约束；light 不重新遍历这张表的业务库存：

| App / 数据 | catalog_v1 公共约束 |
| --- | --- |
| Maps | Miles、未登录、定位服务及精确/粗略权限可用，GPS/Fused 为旧金山 37.7749,-122.4194，100 米容差 |
| Calendar | 没有事件；日历容器为空或仅有受控 LOCAL ResumeBench 日历，时区 Asia/Shanghai |
| 共享任务文件 | `/sdcard/ResumeBench` 不存在或为空，各任务素材随后独立生成 |
| File Manager | 文件浏览器就绪、管理所有文件权限为 allow |
| Tasks.org | 唯一本地账户，仅允许内置 Default list，无待办及其附属业务记录 |
| Gallery | 符合标定数据库结构，媒体、收藏和私有回收站库存为空 |
| VLC | 播放列表及成员为空、没有任务媒体、播放停止 |
| Wikipedia | 仅保留规定的默认阅读列表，保存文章和待删除文章均为空 |

日期任务使用明确的外部环境准备：创建／恢复 `catalog_v1` 时，先关闭设备自动时间和自动时区，将设备时间设为 **2026-09-20 04:00:00 UTC，即上海时间 12:00**，再核验时区和时钟偏差。核验允许 120 秒误差并计入本次初始化后自然经过的时间；试验中时钟正常前进，不在用户接管或 Agent 执行时重设。每次试验重新从同一日期开始，服务于已标定的 Calendar 9 月 21 日及 Tasks 9 月 25 日日期选择器；这不代表任意任务日期都已支持。Tasks 与 Wikipedia fixture 的业务时间戳使用目标设备时钟，避免宿主机时间领先时造成 App 修改时间早于创建时间；宿主机日志仍使用宿主机时间。时钟与批次继续策略的修订范围和证据见本轮报告（本地归档：`artifacts/resumebench-clock-and-batch-continuation-20260920/REPORT.md`），不改变 catalog 的全量验收状态。

网络不属于可离线恢复的远端状态。Maps 和 Wikipedia 仍需在线服务可用；恢复核验只记录设备是否配置代理，不自动配置代理，也不把“代理已配置”当作网络可用证明。本机历史试验曾通过宿主机已有 7890 服务连接，使用该网络路径时，其服务必须持续可达。固定设备日期可能影响远端 TLS 证书或内容时效；这类失败应记录为环境／准备错误，不能通过关闭证书验证解决，公共快照也不能撤销远端账号写入。

以下为本轮已经执行成功的创建命令，保留用于说明版本契约。**现有 `catalog-v1` 不重复创建或覆写**；未来需要新快照时另取 baseline ID、snapshot name 和输出路径。

```bash
.runtime/appium-venv/bin/python scripts/manage_resumebench_environment.py create \
  --profile catalog_v1 \
  --device emulator-5556 --appium-url http://127.0.0.1:4725 \
  --baseline-id catalog-v1 --snapshot-name resumebench_catalog_v1 \
  --avd-dir "$PWD/.runtime/avd/ResumeBench_Reset_API31.avd" \
  --output .runtime/environment-baselines/catalog-v1.json
```

`create` 使用 full 核验公共状态并保存不可覆写快照；它不替代逐任务准备验收。该历史范围使用[无模型验收工具](../../../scripts/qualify_resumebench_environment.py)逐项验证 **28 个 baseline 初态和 32 个接管重放**，既不调用模型，也不计模型分数：

```bash
# 显式检查 v1 原 28 任务的工程计划；不会连接设备。
.runtime/appium-venv/bin/python scripts/qualify_resumebench_environment.py --task-id-space legacy \
  --tasks 157 2001 2002 2003 2004 2005 2006 2007 2008 2009 2010 2011 2012 2013 2014 2015 2016 2017 2018 2019 2020 2021 2022 2023 2024 2025 2026 2027 --baseline .runtime/environment-baselines/catalog-v1.json \
  --device emulator-5556 --appium-url http://127.0.0.1:4725 \
  --modes baseline replay --validate-only

# 原 28 任务的验收命令。历史 qualification-v1 已存在，重复验收须换新目录。
.runtime/appium-venv/bin/python scripts/qualify_resumebench_environment.py --task-id-space legacy \
  --tasks 157 2001 2002 2003 2004 2005 2006 2007 2008 2009 2010 2011 2012 2013 2014 2015 2016 2017 2018 2019 2020 2021 2022 2023 2024 2025 2026 2027 --baseline .runtime/environment-baselines/catalog-v1.json \
  --device emulator-5556 --appium-url http://127.0.0.1:4725 \
  --modes baseline replay \
  --output-dir artifacts/resumebench-environment-catalog-20260920/qualification-v1
```

**以下收尾恢复策略只属于严格工程验收工具。** 该工具保持 full 核验和每例前后恢复；也可分开运行 `--modes baseline` 和 `--modes replay`，分别指定新输出目录。baseline 模式的计划不包含 Agent run 阶段；replay 只执行已注册接管并核验零 Agent 决策。输出 scope 为 `environment_qualification`，`model_calls=0`，`task_success`、`recovery_success` 均为空；工程 case 的完成数量不算模型成功率。prepare 或 replay 失败先封存原错误和证据，尝试一次收尾恢复后停止；证据封存、源码完整性或未结束的控制进程异常保留现场。

原 28 任务工程验收及错误状态恢复通过、证据归档并更新能力状态后，才采用 v1 manifest 执行其范围内的模型批次。以下仅为 v1 原范围命令，**当前仍未标记原 28 任务全量验收通过**；检查计划可先添加 `--validate-only`：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --scenario-policy all --task-id-space legacy \
  --tasks 157 2001 2002 2003 2004 2005 2006 2007 2008 2009 2010 2011 2012 2013 2014 2015 2016 2017 2018 2019 2020 2021 2022 2023 2024 2025 2026 2027 --agent qwen --device emulator-5556 \
  --appium-url http://127.0.0.1:4725 \
  --environment-baseline .runtime/environment-baselines/catalog-v1.json \
  --environment-verification light \
  --modes no_takeover takeover --max-decisions 20
```

原冻结版本的环境 131 项、Maps 98 项离线回归（本地归档：`artifacts/resumebench-environment-catalog-20260920/offline-frozen-catalog-v1-result.json`）全部通过；前一组批测 109 项（本地归档：`artifacts/resumebench-environment-catalog-20260920/offline-batch-result.json`）也通过。离线回归覆盖契约、版本兼容和错误边界，不能替代上述设备验收。App 安装包与准备前置要求见只读审计清单（本地归档：`artifacts/resumebench-environment-catalog-20260920/LIFECYCLE_READINESS.md`）。

## 输出与指标

新模型实验默认在 `results/<实验名>/` 只保存 `plan.json`、`summary.json`、`metrics.json`、`trials.csv`、`report.md`。评分指标与分母保持；`--save-details` 保留每 trial 的详细运行布局。默认模式下，以下原始文件仅在临时工作目录中存在，完成可靠发布及 journal 紧凑封存后可回收：

- `environment_restore_before/`：本轮开始前恢复的收据、快照操作、新 Appium 会话及实际 light / full 核验范围。正常批测不生成末尾 `environment_reset/`；历史结果及严格工程验收仍可有该目录。
- `environment/fixture-binding.json`：原 ownership manifest 哈希及新一代环境绑定。
- `environment/result-seal.json`：原评分、错误及原始证据的封存；详细模式恢复时继续验证其完整性，简洁模式核验后转换成 journal 内的紧凑封存。
- 未封存中断证据：中断事实及恢复前仍可取得的证据。持久化失败或控制进程未确认结束时不回收，后续恢复须先处理这些证据。缺失证据不推断模型成功或失败。

`metrics.json` 兼容保留 `environment_reset` 名称，汇总实际开始前恢复及历史末尾恢复尝试；没有执行的末尾 reset 不算失败。封存数量、延后恢复数量及 `device_state` 描述设备结束状态，`initial_state_validity_rate` 独立记录准备有效率；这些指标不混入 Agent 接管恢复的 `recovery_success`。

结果另报批次总时长、试验总耗时、环境恢复、条件准备、Agent 控制、同步用户接管和 Runner 全程。Agent 控制时间排除预检、评估检查与接管，并非纯推理时延；缺失计时保留 `null`，每个均值附实际样本数，见[结果说明](../../../results/README.md)。

旧 prepare/run/cleanup 路径仍可能保留 `.runtime/fixture-manifests/<batch_id>.json` 及其依赖的必要归属文件，用于重复实验；这些运行状态不因精简截图日志而删除。历史结果、原封存路径和既有验收报告保持不变，专用环境验收工具继续保存详细工程证据。

历史 `pilot-v6` 验收在原前后恢复策略下通过 4 个场景的独立接管批测、8 次整机恢复及 141 项相关离线回归；该历史运行结束后设备保持已核验公共基线，没有调用真实模型。这不是简化策略结束状态的描述。全库回归被对话中断，未报告为全库通过。实测状态与限制见本轮报告（本地归档：`artifacts/resumebench-environment-reset-20260920/REPORT.md`）。设计依据和后续扩展顺序见[恢复层设计](ENVIRONMENT_RESET_DESIGN.md)。新增 App/task 需要补公共基线检查、版本和业务数据约束，并完成错误保存、额外对象、重复恢复以及任务准备验收，再扩大允许清单。


## 在线游客任务独立基线

### 历史在线种子基线：online-v1

Amazon / YouTube 种子任务 2054–2057 使用新增 `online_v1` 契约，绑定设备为独立 `ResumeBench_Online_API31` / `emulator-5558`。公共初态full核验、保存及四种子任务的分版本独立重复验收已通过，证据和范围见本轮报告（本地归档：`artifacts/resumebench-amazon-youtube-seeds-20260921/REPORT.md`）。旧 `catalog_v4` 仍只允许原 54 个实例，不能用它的 manifest 运行新任务或扩大后的 `--all`。

5558 是在关闭 5556 后离线复制得到的新 AVD，原 AVD、旧快照和 manifest 保留。新 AVD 启动增加 `-feature -Vulkan`，已实测测试快照保存与加载成功；Vulkan 的快照兼容限制及该启动参数见 [Android 官方排错说明](https://developer.android.com/studio/run/emulator-troubleshooting)。不要对运行中的 qcow2 做文件级克隆。

新契约只验 Amazon / YouTube 的版本、游客环境与公共首页，以及 YouTube Accessibility player 已启用、Hide player controls 为 Never 的公开设置；不把克隆设备中其他 App 的业务库存声明为已经恢复验收。在线任务在每个 trial 前恢复共用快照，再将**设备**时间设为宿主当前时间并记录实际时间，保证在线请求可用；旧 catalog 固定 2026-09-20 的策略不变。网络继续使用本机现有代理，宿主时钟不作修改。

远程商品目录、广告和视频不能由本地 Android 快照冻结，因此 prepare 仍验证当前目标和界面可用性。任务准备凭据只绑定 task/device/state，不是商品或视频所有权凭据。每 trial 结束后保存结果并留现场，下一个 trial 才恢复；不新增末尾 environment_reset。


已存在的在线 AVD 关闭后，可运行 `bash scripts/start_online_emulator.sh` 启动。该脚本固定5558与禁用Vulkan，不复制磁盘、不清数据、不自动加载快照；任务运行器负责恢复指定基线。不要在5558已启动时重复启动。Appium沿用支持会话发现的4725服务。

历史四种子基线manifest为`.runtime/environment-baselines/online-v1.json`，快照为`resumebench_online_v1`。当前运行命令与两个任务子集见[BATCH.md](BATCH.md#按基线选择任务)，在线16实例使用下节`online-v3`。

### 历史在线模板扩展：online-v2

2026-09-22 新增 `online_v2` 公共环境契约，允许 Amazon / YouTube 的 2054–2061，仍绑定专用5558。当前已生成 `.runtime/environment-baselines/online-v2.json`；它复用同一个不可变 `resumebench_online_v1` 快照，不修改旧 `online-v1.json` 的原四任务范围，也不扩大 `catalog-v4`。新任务的准备器负责品牌/颜色初态、搜索类型以及自动播放开关等任务条件。

仅在公共环境、App版本与游客初态完全相同的情况下，可以用受限 `promote` 扩展准入：持有设备锁、封存未完成试验、恢复原快照并执行 full 核验，重新检查原manifest和快照内容，然后写入新manifest。推广收据明确 `task_acceptance_performed=false`；逐任务的参考与接管重放另行验收。运行失败或证据封存失败不会生成可用的新manifest。

以下是本次已执行的维护命令，现有 `online-v2.json` 无需重新生成；命令拒绝覆盖已有文件：

```bash
.runtime/appium-venv/bin/python scripts/manage_resumebench_environment.py promote \
  --device emulator-5558 --appium-url http://127.0.0.1:4725 \
  --baseline .runtime/environment-baselines/online-v1.json \
  --profile online_v2 --baseline-id resumebench-online-v2 \
  --output .runtime/environment-baselines/online-v2.json
```

本次推广收据（本地归档：`.runtime/environment-baselines/online-v2.promotion/result.json`）核验通过；设备任务验收范围见新模板报告（本地归档：`artifacts/resumebench-online-templates-20260922/REPORT.md`）。正常批测继续每轮前恢复一次、结束封存留现场，不增加末尾reset。

### 当前在线参数实例基线：online-v3

2026-09-22 新增`online_v3`公共环境契约，允许Amazon / YouTube的2054–2069共16实例，继续绑定`ResumeBench_Online_API31` / `emulator-5558`及Appium `http://127.0.0.1:4725`。当前manifest为`.runtime/environment-baselines/online-v3.json`；它从`online-v2`推广，继续复用不可变快照`resumebench_online_v1`，未另存或覆盖快照。旧`online-v1`四种子、`online-v2`八实例和`catalog-v4`原54实例的manifest、允许清单与历史证据保持原范围。

v3推广收据（本地归档：`.runtime/environment-baselines/online-v3.promotion/result.json`）记录`passed=true`、`snapshot_saved=false`、`task_acceptance_performed=false`和`model_calls=0`，证明源快照恢复、full公共初态核验及新manifest发布通过。**新增2062–2069的独立设备工程验收现已通过，真实GUI Agent未测**；这是推广之后另行完成的16参考＋24重放，见最终采纳范围审计（本地归档：`artifacts/resumebench-online-instances-20260922/audit-final-adopted-scope.json`），不修改上述推广收据的`task_acceptance_performed=false`。参数变化不继承源实例成绩，详见[在线实例指南](ONLINE_INSTANCE_BATCH.md)及本轮报告（本地归档：`artifacts/resumebench-online-instances-20260922/REPORT.md`）。任务参数、目标身份及初态由每轮准备器独立建立和核验。

以下是本次已执行的维护命令；`online-v3.json`已存在，无需重新生成，命令拒绝覆盖已有文件：

```bash
.runtime/appium-venv/bin/python scripts/manage_resumebench_environment.py promote \
  --device emulator-5558 --appium-url http://127.0.0.1:4725 \
  --baseline .runtime/environment-baselines/online-v2.json \
  --profile online_v3 --baseline-id resumebench-online-v3 \
  --output .runtime/environment-baselines/online-v3.json
```

以下显式选择全部16个在线实例，仅离线检查32条两模式计划，不连接设备或模型；不能替换为当前全库的`--all`：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --scenario-policy all --task-id-space legacy \
  --tasks 2054 2055 2056 2057 2058 2059 2060 2061 2062 2063 2064 2065 2066 2067 2068 2069 \
  --agent qwen --device emulator-5558 --appium-url http://127.0.0.1:4725 \
  --environment-baseline .runtime/environment-baselines/online-v3.json \
  --environment-verification light \
  --modes no_takeover takeover --repetitions 1 --max-decisions 20 --validate-only
```

16个在线实例各有一个接管场景，普通模式16次、接管模式16次；只选择本轮2062–2069时两模式共16次。结合`catalog-v5`的66实例／70场景，该82实例阶段的全库两模式一轮为 **82＋86＝168次**，两轮336次；`--scenario-policy first`一轮164次，始终分两个基线批次运行。正常批测仍只在每轮开始前恢复一次，结束封存并保留现场；远端内容变化仍可能导致准备失败，公共快照不冻结网络内容。


## catalog_v6 创建／编辑参数实例基线

2026-09-24新增2122–2129，Markor、Contacts、Clock、Calendar各2例，复用7个模板。`catalog-v6.json`在5556上经过full公共环境推广核验，复用原`resumebench_catalog_v4`不可变快照；准入原66例及本批8例，共74实例／78接管场景，两模式全部场景共152次trial。旧catalog-v5仍仅准入原66例，不原位扩容。

每个trial仍在开始前恢复、prepare建立本实例初态、运行后封存留现场；新增8例的40条设备工程验收正在进行，真实模型未测。Calendar2128／2129准备时冻结设备日期，运行绑定已验证准备收据及SHA；prepare与run之间跨午夜则拒绝执行，运行期间不改目标日期。具体场景及命令见[本批指南](LOCAL_CREATE_EDIT_INSTANCES.md)。

## 历史catalog_v5 六App参数实例基线

2026-09-22新增2070–2081：Clock、Contacts、Calendar、Markor、File Manager、Tasks.org各2例。`catalog-v5.json`在专用5556完整恢复并核验catalog-v4后发布，公共环境、10App版本、时间定位和空业务状态契约保持一致，复用`resumebench_catalog_v4`快照，不覆盖载荷。准入范围是原54例＋本批12例，共66实例／70场景。旧v4及更早manifest保持不变。

推广收据（本地归档：`.runtime/environment-baselines/catalog-v5.promotion/result.json`）证明公共环境核验，不代替每个新实例的准备、参考路径与接管验收；本批24条两模式参考＋36次独立重放及最终证据审计通过，见报告（本地归档：`artifacts/resumebench-local-instances-20260922/REPORT.md`）。实际prepare仍按真实task ID创建独立数据，Calendar从恢复后的目标设备取日期。每次试验前restore，结束评分封存并留现场。

```bash
# 历史82实例阶段：66个本地实例两模式所有场景共136次；加在线32次，当时全库168次。
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --scenario-policy all --task-id-space legacy \
  --tasks 157 2001 2002 2003 2004 2005 2006 2007 2008 2009 2010 2011 2012 2013 2014 2015 2016 2017 2018 2019 2020 2021 2022 2023 2024 2025 2026 2027 2028 2029 2030 2031 2032 2033 2034 2035 2038 2040 2041 2042 2043 2044 2046 2048 2049 2050 2051 2052 2070 2071 2078 2079 2080 2081 --agent qwen --device emulator-5556 \
  --appium-url http://127.0.0.1:4725 \
  --environment-baseline .runtime/environment-baselines/catalog-v5.json \
  --modes no_takeover takeover --repetitions 1 --max-decisions 20 --validate-only
```

保留旧任务历史验收边界；本批通过也不等于原66例全部重新验收。在线Amazon/YouTube16例继续使用5558的online-v3，不能把全库`--all`交给任一子集基线。

本批2114–2117设备工程验收（2026-09-24）：acceptance-v1单批20/20通过（本地归档：`artifacts/resumebench-reading-translation-instances-20260924/acceptance-v1/summary.json`），8条两模式完整公开GUI参考＋12次独立接管重放，0模型调用，真实GUI Agent未测。279项源码冻结归档（本地归档：`artifacts/resumebench-reading-translation-instances-20260924/acceptance-v1-source-archive/source-freeze.json`）保留，独立审计通过（本地归档：`artifacts/resumebench-reading-translation-instances-20260924/FINAL_ACCEPTANCE_AUDIT.json`）。本批未另跑App冷启动持久性补验，不沿用旧种子批的冷启动成绩。

Loop／Breezy参数实例2118–2121工程验收（2026-09-24）：acceptance-v1单批20/20通过（本地归档：`artifacts/resumebench-habit-weather-instances-20260924/acceptance-v1/summary.json`），包含8条两模式完整公开GUI参考及12次独立接管重放；最终独立审计（本地归档：`artifacts/resumebench-habit-weather-instances-20260924/FINAL_ACCEPTANCE_AUDIT.json`）通过，核对20个独立恢复代次、281项当前及归档来源和2134份封存文件。0模型调用、真实GUI Agent未测，209项定向离线回归通过，2080条旧配置语义、52条旧参数记录和23份旧基线manifest保持。末条journal为RESULT_SAVED、needs_recovery=true，表示结果已封存且下次试验前需恢复，无末尾reset。本批未另行执行App冷启动持久性补验，不继承旧种子或旧模板批的冷启动成绩。

## catalog_v7 与 habit_weather_v4：第二批其余参数实例

2026-09-24新增2134–2141，Loop、Gallery、VLC、Wikipedia各2例，均复用已有模板。新`catalog_v7`仅在catalog_v6的74例基础上增加2136–2141，共80实例／84场景；`habit_weather_v4`仅在v3的12例基础上增加2134／2135，共14实例／14场景。两者公共环境、App版本和业务初态契约与直接前一版本相同，已通过full公共环境晋级核验并复用不可变快照；晋级过程不宣称新任务已通过，也不另存或覆盖快照。旧manifest保持原范围。

本批已注册，设备工程验收进行中，真实模型未测；每例普通／接管各一次完整参考，共16条，按实际问题补验。Loop受控新习惯及固定历史由每trial的prepare添加，Gallery图片、VLC媒体与Wikipedia清单也在准备阶段建立，不把目标成品写入公共快照。任务、准入与实际状态见[本批指南](PARAMETER_BATCH2_REMAINING.md)。

## catalog_v8：四个简单操作模板

2142–2145新增笔记改名、空目录创建、保留源文件的复制与图片移入回收站。catalog_v8在v7的80例基础上扩大至84例，仍采用原不可变公共快照；旧v7及更早manifest不扩容。每次恢复后，由各任务prepare创建其独立受控目录和原始manifest，不能把上次已改名、已复制或已删除的终态当初态。

本批设备工程验收已通过；有效证据覆盖8条普通／接管完整参考与12次独立接管重放，结果和命令统一见[本批指南](SIMPLE_OPERATION_TEMPLATES.md)。任务执行后只封存并留现场，下个trial再restore，仍不增加末尾reset。
