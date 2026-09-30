# 多任务自动编排与统一报告

独立并行实验采用每条命令指定一个Agent、一台模拟器及其Appium服务和恢复基线，在不同终端或后台会话中分别运行。新`full_suite_v1`支持每台设备独立覆盖全18App／177有效实例，以一份完整基线执行`--all`；当前八套完整环境均已发布、验收通过，原Worker1–6及新Worker7／8的验收分别登记；Worker5／6的历史各12条代表参考、两模式354次离线计划和双向隔离保持，见[独立实验](INDEPENDENT_EXPERIMENTS.md)。历史5556／Full_Worker1与5560／Full_Worker2的完整manifest均已发布，五组件严格创建、全库计划及双向隔离通过，代表任务参考最终采纳20/20通过，10次接管均VALID且恢复成功；两台最终full恢复与汇总审计均**通过**。状态与命令见[独立实验](INDEPENDENT_EXPERIMENTS.md)，布局和验收边界见[并行实验计划](PARALLEL_EXPERIMENT_PLAN.md)。旧分区manifest仍只接受各自子集。

2026-09-28新增Worker7／8完整环境验收通过：两台各自18App及五组件full创建、177普通／177接管／354两模式离线计划、每套12条完整参考、双向恢复／会话／网络与设备锁隔离、最终full恢复及原六套保护审计均通过。公共121／97／40／43／53／198各两模式一次，共24/24参考成功，12次接管均VALID且恢复成功，0模型调用；该五组件与Maps路线代表覆盖不等于177实例逐一实测。新worker不固定绑定Agent。最终范围与证据见[本轮报告](../../../artifacts/resumebench-workers78-20260928/REPORT.md)及[最终审计](../../../artifacts/resumebench-workers78-20260928/acceptance-audit.json)。

批测 `--tasks` 默认接受固定编号1–201中的177个有效实例，例如 `--tasks 1 2`；下文保留的历史编号示例显式使用 `--task-id-space legacy`。新计划、结果和CSV用 `instance_id` 表示公共编号，`task_id` 保留稳定内部ID，历史报告保持原样。完整说明见[实例编号](INSTANCE_NUMBERING.md)。

当前注册18 App／70模板／177实例／181接管场景，107条参数记录；2026-09-26已按[精简名单](TASK_PRUNING_PLAN.md)移除24个任务与场景。默认 `--scenario-policy first` 两模式计划354次（177普通＋177接管），两轮708次；181个场景仍全部注册，4个额外场景默认不执行。显式 `--scenario-policy all` 的全场景计划为358次（177普通＋181接管）。存活任务配置未变；本次四份实际完整基线的[离线计划核验](../../../artifacts/resumebench-primary-scenarios-20260926/plan-validation.json)全部通过，每批177次、总708次，0设备操作、0模型调用。旧manifest、快照和模型结果保持原样，既有358次全场景计划仍按历史范围记录。

**历史批2142–2145四个简单操作模板已注册，设备工程验收已通过，真实模型未测。** Markor新增笔记改名，File Manager新增创建空目录与复制单文件，Gallery新增移入回收站，各自对应一个任务专属接管；该批结束时18 App／70模板／146实例／150接管，参数记录仍为76条。新`catalog-v8`公共环境晋级已通过、准入84个本地实例，旧`catalog-v7`仍保持80例；有效证据覆盖8条完整参考与12次独立重放，包含一次Markor参考导航修复后的定向续验。 见[本批指南](SIMPLE_OPERATION_TEMPLATES.md)。

**历史批2134–2141八个参数实例已注册，设备工程验收16/16通过，真实模型未测。** Loop、Gallery、VLC、Wikipedia各新增2实例和2接管，复用7个已有模板；该批结束时18 App／66模板／142实例／146接管，参数76条。本批使用catalog-v7本地80例和habit-weather-v4习惯／天气14例准入，两份新基线公共环境晋级通过，本批16条任务参考全部通过；见[本批指南](PARAMETER_BATCH2_REMAINING.md)。

**历史批2130–2133四个ReadEra／Translate参数实例已注册，设备工程验收单批8/8通过，真实模型未测。** 该批结束时18 App／66模板／134实例／138接管场景，参数记录68条；两App各4模板／8实例／8场景。`reading-translation-v4`公共环境晋级通过，准入旧12例及2130–2133共16例，复用原不可变离线快照；任务与命令见[本批指南](READING_TRANSLATION_OPERATION_INSTANCES.md)。

**历史批2122–2129八个创建／编辑参数实例已注册，设备工程验收合计40条通过（中断前20＋续验20），真实模型未测。** 该批结束时18 App／66模板／130实例／134接管场景，参数侧表64条。新`catalog-v6`公共环境推广核验通过，准入74个本地实例；逐任务验收与公共基线核验分别记录。任务、用户接管和运行命令见[本批指南](LOCAL_CREATE_EDIT_INSTANCES.md)。

**历史批2118–2121四个参数实例已正式注册，设备工程验收单批20/20通过，真实模型未测。** Loop复用创建／改名习惯，Breezy Weather复用温度单位／App主题设置，各增加2实例及2个接管，模板数不增加。该批完成时18 App／66模板／122实例／126场景，参数记录56条；两App各4模板／6实例／6场景。新 `habit-weather-v3` 已通过公共环境晋级，准入2102–2105、2110–2113、2118–2121共12例，复用原不可变cold快照；旧v1/v2不扩容。2080条旧配置记录、52条旧参数记录及23份旧基线manifest保持，0模型调用。 见[本批任务与命令](HABIT_WEATHER_INSTANCES.md)及本轮报告（本地归档：`artifacts/resumebench-habit-weather-instances-20260924/REPORT.md`）。

以下旧批次段落中的数量和成绩保留各批完成时的范围：

**新增2094–2097四个参数实例已正式注册，设备工程验收单批20/20通过，真实模型未测。** Chrome复用改名／归档，AntennaPod复用取消收藏／移出队列；该批结束时14 App／50模板／98实例／102场景、48条参数记录。新 `browser_podcast_v4`／`browser-podcast-v5.json` 已通过公共环境推广，准入2082–2097共16例，复用稳定v2快照，旧16份manifest保持不变。 见[本批指南](BROWSER_PODCAST_INSTANCE_ROUND2.md)及报告（本地归档：`artifacts/resumebench-browser-podcast-parameter-round2-20260923/REPORT.md`）。

[run_resumebench_batch.py](../../../scripts/run_resumebench_batch.py) 在一个设备上串行执行独立试验。带公共快照时流程为“开始前加载快照 → 准备及初态检查 → GUI Agent 运行 → 评分与证据封存 → 保留现场”；不带快照时保留原 prepare/run/cleanup 流程。正式 [recipes.yaml](../../configs/recipes.yaml) 覆盖 **18 个 App、70 个操作模板、177 个任务实例、181 个接管场景**。历史第一批 2034–2045 共 12 实例已发布，60/60 条设备工程验收通过，真实 GUI Agent 未测；不能把注册数量当作通过数量。每个模型每次试验仍共用最多 **20 次决策**。

第二批 2046–2053 已通过 40 条设备参考／重放与证据审计，真实模型未测；见[第二批指南](SECOND_INSTANCE_BATCH.md)及报告（本地归档：`artifacts/resumebench-second-instance-20260921/REPORT.md`）。第一批的历史 60/60 结果保留原范围。

本轮在线参数实例2062–2069已正式注册并通过独立设备工程验收：最终采纳16参考＋24重放，即A-v2全部20条、B-v1仅2064的5条、C-v1全部10条及D-v2全部5条；前35条已审计兼容最终源码。B-v1整批仍为FAILED，A-v1／D-v1失败历史保留；模型调用0，真实模型未测。`online-v3`公共环境推广及最终采纳范围审计（本地归档：`artifacts/resumebench-online-instances-20260922/audit-final-adopted-scope.json`）通过；任务范围与证据见[在线实例指南](ONLINE_INSTANCE_BATCH.md)及本轮报告（本地归档：`artifacts/resumebench-online-instances-20260922/REPORT.md`）。

编排能力、设备抽样验收与模型成绩分别记录。原编排范围和证据见历史批测验收记录（本地归档：`artifacts/resumebench-batch-20260920/REPORT.md`），历史第一批实例范围见[第一批实施记录](FIRST_INSTANCE_BATCH.md)，已通过的参考／重放、反例和发布收据见第一批报告（本地归档：`artifacts/resumebench-first-instance-implementation-20260921/REPORT.md`）。新增 recipe 不代表已经获得所有任务的真实模型成绩。

批测显式指定 `--environment-baseline <manifest.json>` 时，使用公共快照、主机 journal 和评分封存，每个独立试验仅在开始前恢复一次（`before_each_trial`）；与 `--fixture-manifests` 互斥。原 54 实例使用独立 `catalog_v4` 契约和 `catalog-v4.json`。旧三任务 `pilot-v6`、原 28 实例的 `catalog-v1`、原 34 实例的 `catalog-v2-cold`、原 46 实例的 `catalog-v3` 保留原清单及验收记录，不原位扩容。基线范围、公共初态核验、逐实例工程验收是三件独立的事；实际本机基线和版本约束见[恢复层使用说明](ENVIRONMENT_RESET.md)。不带该参数时保留下述受归属约束的准备／清理路径，其复位仍限准备器支持的状态。

历史六App参数批2070–2081已注册，单批24参考＋36重放通过，最终证据审计通过，真实模型未测；详见[本地实例指南](LOCAL_INSTANCE_BATCH.md)和证据报告（本地归档：`artifacts/resumebench-local-instances-20260922/REPORT.md`）。该批任务使用catalog-v5；普通模式12次、接管模式12次，运行示例：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --scenario-policy first --task-id-space legacy \
  --tasks 2070 2071 2078 2079 2080 2081 --agent qwen --device emulator-5556 \
  --appium-url http://127.0.0.1:4725 \
  --environment-baseline .runtime/environment-baselines/catalog-v5.json \
  --modes no_takeover takeover --repetitions 1 --max-decisions 20 --validate-only
```

历史Chrome／AntennaPod参数批2086–2089已注册，该批完成时参数侧表共44条：保存Grocery List、删除Appointment Notes、收藏Morning Walk、将Evening Wind Down入队；接管分别为切换标签页、用户完成删除后浏览保护书签、查看另一单集、移除刚入队目标。新实例已通过设备工程验收，不继承2082–2085四种子的20/20成绩，真实模型未测。契约与进度见[本批指南](BROWSER_PODCAST_INSTANCE_BATCH.md)。

2086–2089上一参数批设备验收汇总（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/acceptance-v1/summary.json`）为 `COMPLETE`、**单批20/20通过**：8条两模式完整参考＋12次独立接管重放，0模型调用，真实模型未测。每trial前独立加载快照，末尾reset为0；148项定向离线回归（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/offline-tests-summary.json`）与最终独立审计（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/FINAL_ACCEPTANCE_AUDIT.json`）通过。实现、精确范围和保留证据见本批报告（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/REPORT.md`）。

四个新操作种子2090–2093已正式注册：Chrome书签改名／移入已有文件夹，AntennaPod取消收藏／移出队列。对应接管是浏览另一书签、将已归档书签移回、用户完成取消收藏后查看另一单集、把已移出的单集重新加入队列。该批结束时14 App／50模板／94实例／98场景，44条参数记录保持不变。本轮设备标定通过，最终单批acceptance-v3的20条工程验收全部通过，0模型调用，真实模型未测。 见[场景计划](BROWSER_PODCAST_NEXT_TASK_PLAN.md)与本轮报告（本地归档：`artifacts/resumebench-browser-podcast-templates-20260923/REPORT.md`）。新 `browser_podcast_v3` profile 精确允许2082–2093，已发布 `browser-podcast-v4.json` 并复用稳定快照 `resumebench_browser_podcast_v2`，公共推广通过；旧v3 manifest仍限2082–2089，旧v2仍限2082–2085。

本轮最终acceptance-v3汇总（本地归档：`artifacts/resumebench-browser-podcast-templates-20260923/acceptance-v3/summary.json`）为 **COMPLETE、20/20通过**：8条两模式完整参考执行＋12次独立接管重放，0模型调用；最终证据审计（本地归档：`artifacts/resumebench-browser-podcast-templates-20260923/FINAL_ACCEPTANCE_AUDIT.json`）通过。此前acceptance-v1（本地归档：`artifacts/resumebench-browser-podcast-templates-20260923/acceptance-v1/summary.json`）为FAILED（0/1通过），acceptance-v2（本地归档：`artifacts/resumebench-browser-podcast-templates-20260923/acceptance-v2/summary.json`）为FAILED（5/6通过），失败记录保留；最终20条全部来自新执行的v3，未拼接旧批次。真实GUI模型成绩仍未测试。

## 按基线选择任务

`--all`选择全部177个有效实例。`full_suite_v1`把18个App的公共初态保存在本设备的一份新快照中，准入全库；每trial恢复后按任务校准对应组件的时钟、定位与网络，再prepare和核验初态。catalog保持固定日期，其余采用宿主当前时间；ReadEra／Translate运行时Android明确离线，其余组件使用Wi-Fi和既定代理。每次启用在线网络前先强制停止Translate，以保护离线收藏；阅读组件冷启动时，仅在确认离线后取消一次已知历史备份提示，要求严格首页连续稳定至少5秒并核验前后完整业务行不变、Cloud为空，不清空或修补业务数据库。full与light的启动检查及证据说明见[恢复层](ENVIRONMENT_RESET.md)。旧五组件的业务检查与App版本不放宽，旧manifest不扩容。

| 完整环境manifest（位于 `.runtime/environment-baselines/`） | 设备／Appium／systemPort | 实例／App | 状态 |
| --- | --- | --- | --- |
| `full-worker1-v1.json` | emulator-5556／4725／8210 | 177／18（历史准入201） | 已发布，新目录离线规划通过 |
| `full-worker2-v1.json` | emulator-5560／4729／8212 | 177／18（历史准入201） | 已发布，新目录离线规划通过 |
| `full-worker3-v3.json` | emulator-5564／4733／8214 | 177／18（历史准入201） | 已发布，历史验收通过 |
| `full-worker4-v3.json` | emulator-5566／4735／8215 | 177／18（历史准入201） | 已发布，历史验收通过 |
| `full-worker5-v1.json` | emulator-5568／4737／8216 | 177／18（历史准入201） | 已发布，历史验收通过 |
| `full-worker6-v1.json` | emulator-5570／4739／8217 | 177／18（历史准入201） | 已发布，历史验收通过 |
| `full-worker7-v1.json` | emulator-5572／4741／8218 | 177／18（历史准入201） | 已发布，创建、计划及工程验收通过 |
| `full-worker8-v1.json` | emulator-5574／4743／8219 | 177／18（历史准入201） | 已发布，创建、计划及工程验收通过 |

以下单Agent全库命令绑定验收通过的完整基线，显式选择默认首场景策略；两模式共354次trial：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --scenario-policy first \
  --agent qwen --all \
  --device emulator-5556 --appium-url http://127.0.0.1:4725 \
  --environment-baseline .runtime/environment-baselines/full-worker1-v1.json \
  --modes no_takeover takeover --repetitions 1 --max-decisions 20
```

第二套使用 `emulator-5560`、Appium4729及 `full-worker2-v1.json`，独立启动自己的Agent命令。Worker3–8按表中设备、服务和基线成套替换；Worker7／8采用各自已验收的v1完整基线。每个worker可选择任一已配置Agent，服务启动仍沿用[现有前台／后台命令](INDEPENDENT_EXPERIMENTS.md#宿主重启后的启动命令)。`--tasks`仍按公共编号1–201中的有效编号选择子集；显式退役编号报错；`--validate-only`仅检查本地计划，须先有对应manifest。设备状态与验收证据见[独立实验](INDEPENDENT_EXPERIMENTS.md)。

下表保留原五个子集基线及其原设备绑定。它们仍需按基线选取任务，各自不能接受整个`--all`；同一5558上的四组必须串行并遵守journal归属。5556切换为完整AVD后，旧catalog manifest不能直接用于新AVD。

| 本机 manifest（均位于 `.runtime/environment-baselines/`） | 任务范围 | 实例数 | 设备 |
| --- | --- | ---: | --- |
| `catalog-v13.json`（公共环境晋级已通过；新增2187–2196参考20/20通过） | 157、2001–2053、2070–2081、2122–2129、2136–2160、2162–2169、2173–2196 | 131 | emulator-5556 |
| `online-v3.json` | Amazon／YouTube 2054–2069 | 16 | emulator-5558 |
| `browser-podcast-v5.json` | Chrome／AntennaPod 2082–2097 | 16 | emulator-5558 |
| `reading-translation-v4.json` | ReadEra／Google Translate 2098–2101、2106–2109、2114–2117、2130–2133 | 16 | emulator-5558 |
| `habit-weather-v7.json`（公共环境晋级已通过；新增2197–2200参考8/8通过） | Loop／Breezy Weather 2102–2105、2110–2113、2118–2121、2134–2135、2161、2170–2172、2197–2200 | 22 | emulator-5558 |

当前默认首场景策略每轮177普通＋177接管＝354次；显式 `--scenario-policy all` 为358次。上表是历史manifest准入（131＋16＋16＋16＋22＝201），其中当前有效113＋16＋12＋14＋22＝177；退役编号不可再选择。以下为旧基线的历史验收：catalog-v13在旧v12的121例基础上准入2187–2196，habit-weather-v7在旧v6的18例基础上准入2197–2200；两份新manifest的公共环境晋级已通过，80项基线定向离线测试通过，35份旧manifest保持原样。本批两分区合计28条任务参考全部通过，14次接管均VALID且恢复成功，模型调用0次；公共环境晋级与任务工程验收分别记录，见[第五批指南](TAKEOVER_BALANCE_BATCH5.md)。历史catalog-v12的第四批24条任务参考已通过，真实模型未测，见[第四批指南](TAKEOVER_BALANCE_BATCH4.md)。旧manifest不扩大准入。历史catalog-v8在旧v7的80例基础上增加2142–2145，任务工程验收已通过；此前2134–2141的16/16参考已通过，不能从计划数推导模型成绩。以下保留习惯／天气上一批初态与成绩：habit-weather-v3只扩展准入，公共初态契约、版本和原cold快照保持；旧v1仍只准入2102–2105，旧v2仍只准入2102–2105与2110–2113。2120在每次恢复后通过公开GUI建立明确Celsius初态，2121建立明确Dark初态；目标分别为Fahrenheit与Light。Loop沿用原习惯及完整历史，2118的新习惯必须尚不存在，2119仍操作原Evening Walk。2118–2121四例设备工程验收单批20/20通过，0模型调用、真实模型未测。

2134–2141每实例两模式完整无模型参考各一次，合计16条；执行和状态见[第二批其余参数实例指南](PARAMETER_BATCH2_REMAINING.md)，不机械追加独立重放。

历史2130–2133使用已完成公共环境晋级的reading-translation-v4，两模式共8次模型trial，命令见[阅读／翻译参数实例指南](READING_TRANSLATION_OPERATION_INSTANCES.md)；四个新实例设备工程验收单批8/8通过，计划核对不产生模型成绩。历史2122–2129使用catalog-v6，两模式共16次模型trial，命令见[创建／编辑参数实例指南](LOCAL_CREATE_EDIT_INSTANCES.md)。历史2118–2121四例命令及20/20工程结果见[习惯／天气参数实例指南](HABIT_WEATHER_INSTANCES.md)。

旧 catalog-v4/v5、online-v1/v2、browser-podcast-v2/v3/v4、reading-translation-v1/v2/v3 保留各自原准入范围和历史验收；新基线不会原位扩大旧 manifest。原 Maps 2007 的历史验收限制保持原报告范围。

以下为已验收的Loop／Breezy原四种子历史命令，可先离线核对；不会连接设备或调用模型。移除 `--validate-only` 后才执行普通／接管两模式共8次模型试验，最多每次20次决策。设备工程验收20/20及冷启动4/4已通过，结果见本轮报告；以下计划检查不产生模型成绩：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --scenario-policy first --task-id-space legacy \
  --tasks 2102 2103 2104 2105 --agent qwen \
  --device emulator-5558 --appium-url http://127.0.0.1:4727 \
  --environment-baseline .runtime/environment-baselines/habit-weather-v1-cold.json \
  --modes no_takeover takeover --repetitions 1 --max-decisions 20 --validate-only
```

该基线的三次独立 full 恢复（本地归档：`artifacts/resumebench-loop-breezy-implementation-20260923/baseline-restores-cold-summary.json`）通过。旧 `habit-weather-v1-accepted` 重复恢复出现 SurfaceFlinger SkSurface 崩溃，原快照、manifest 与失败证据（本地归档：`artifacts/resumebench-loop-breezy-implementation-20260923/REPORT.md`）保留；新 cold 载荷独立命名，已完成本轮20条工程验收及4条冷启动补验；这些有限验收不证明图形故障根因或长期稳定性。每个 trial 仅在开始前 restore，prepare 后运行并封存，末尾不做 environment reset。

此前六项 VLC／Wikipedia 新任务在 `catalog-v2-cold` 上通过 12 条两模式参考执行与 18 次独立接管重放，没有调用真实模型，见该轮扩展报告（本地归档：`artifacts/resumebench-vlc-wikipedia-round2-20260920/REPORT.md`）。这些历史成绩不延伸为 2034–2045 的验收结果。

原 `catalog-v2` 虽曾通过创建核验（本地归档：`.runtime/environment-baselines/catalog-v2.creation/result.json`），后续热恢复两次出现 SurfaceFlinger SkiaGL 崩溃，因此不再作为推荐运行载荷。旧 manifest、快照和失败证据保留；该轮恢复干净业务数据后，使用相同模拟器参数冷启动，再创建独立快照 `resumebench_catalog_v2_cold`。新旧对比（本地归档：`artifacts/resumebench-vlc-wikipedia-round2-20260920/baseline-cold-comparison.json`）确认设备身份与 profile 契约一致，变化限基线 ID、创建时间／证据、快照名称／载荷及摘要。`cold` 指该次创建方式，每个 trial 仍正常加载快照；该轮六任务参考／重放及旧媒体四任务准备期间未复现图形崩溃，这不证明已确定崩溃根因或全库长期稳定。

```bash
# 离线核对catalog-v4中4个存活任务的两模式子集，不调用设备或模型。
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --scenario-policy first --task-id-space legacy \
  --tasks 157 2001 2002 2003 --agent qwen --device emulator-5556 \
  --appium-url http://127.0.0.1:4725 \
  --environment-baseline .runtime/environment-baselines/catalog-v4.json \
  --environment-verification light \
  --modes no_takeover takeover --repetitions 1 --max-decisions 20 --validate-only
```

Amazon / YouTube 的16个在线游客任务使用另一组命令。原2054–2057的分版本工程验收（本地归档：`artifacts/resumebench-amazon-youtube-seeds-20260921/REPORT.md`）及2058–2061的新模板报告（本地归档：`artifacts/resumebench-online-templates-20260922/REPORT.md`）保留原范围；2062–2069的16参考＋24重放已按最终审计范围通过，真实模型未测、0模型调用。以下仅离线检查计划：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --scenario-policy first --task-id-space legacy \
  --tasks 2054 2055 2056 2057 2058 2059 2060 2061 2062 2063 2064 2065 2066 2067 2068 2069 --agent qwen --device emulator-5558 \
  --appium-url http://127.0.0.1:4725 \
  --environment-baseline .runtime/environment-baselines/online-v3.json \
  --modes no_takeover takeover --repetitions 1 --max-decisions 20 --validate-only
```

实际运行前，5558关闭时先运行`bash scripts/start_online_emulator.sh`。这16例必须使用快照恢复，输出准备凭据而不声明远端业务数据所有权。两种模式共32次trial；单独普通模式为16次；只选择本轮八个参数实例可使用 `--task-id-space legacy --tasks 2062 2063 2064 2065 2066 2067 2068 2069`，两模式共16次trial。当前`online-v3.json`复用不可变快照`resumebench_online_v1`；公共环境推广不等于逐任务验收。在线内容变化可能导致准备失败，不能由本地快照冻结。

Chrome／AntennaPod原独立基线历史准入16例，当前有效12例（两模式24次）。v5公共推广的原验收保持；以下只核对当前计划。2094／2095已退役，只选择该批剩余参数实例时使用 `--task-id-space legacy --tasks 2096 2097`；历史2082–2089中的6个有效实例可继续使用旧v3 manifest。

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --scenario-policy first --task-id-space legacy \
  --tasks 2082 2083 2084 2085 2086 2089 2090 2091 2092 2093 2096 2097 \
  --agent qwen --device emulator-5558 --appium-url http://127.0.0.1:4727 \
  --environment-baseline .runtime/environment-baselines/browser-podcast-v5.json \
  --modes no_takeover takeover --repetitions 1 --max-decisions 20 --validate-only
```

去掉 `--validate-only` 即执行模型批次；只测普通模式时使用 `--modes no_takeover`。历史第一批2034–2045共12实例已经完成工程验收，其真实模型表现需要由实际模型批次测量；选择全库时仍保留旧任务的验收限制。此模式每轮重新恢复公共快照、建立新的任务归属，不能添加 `--fixture-manifests`。原 `emulator-5554` 与旧所有权映射不会自动获得快照恢复能力。

`--environment-verification light|full` 仅适用于快照模式，默认 `light`：保留快照身份／载荷检查、加载成功、ADB／系统／新 Appium 会话就绪，以及基线规定的时间与定位处理；不逐项遍历所有 App 业务状态。`full` 在开始前追加完整公共环境核验，不改变“结束后留现场”的策略。每轮当前任务的 prepare 和初态检查始终执行，不占 Agent 决策预算。

正常结束后 journal 为 `RESULT_SAVED`、`needs_recovery=true`：结果已保存，设备等待下一 trial 开始前恢复。正常 N 次试验只加载 N 次快照，不再计划 `environment_reset`。快照模式默认 `--on-task-error continue`：prepare／run 的单次任务错误在确认阶段子进程已停止、错误与证据安全封存后记为 `FAILED`，跳过本次试验，下一条计划照常先加载快照；没有末尾 reset、error reset 或自动重试。可显式选 `--on-task-error stop`，在首个此类错误后停止并留现场。完整停止边界见下文。需要整批结束后恢复干净环境时显式运行：

```bash
.runtime/appium-venv/bin/python scripts/manage_resumebench_environment.py recover \
  --device emulator-5556 --appium-url http://127.0.0.1:4725 \
  --baseline .runtime/environment-baselines/catalog-v4.json
```

维护 recover 默认 full；基线创建和 `qualify_resumebench_environment.py` 的严格工程验收也保持完整核验，后者仍在每例前后恢复。其历史恢复次数和结束状态不能套用到本节的正式批测。

`catalog_v1`至`catalog_v13`及完整环境中的catalog任务，每轮开始前将设备时间设为上海时间 2026-09-20 12:00，试验内自然走时；该日期服务于已标定的 Calendar／Tasks 日期任务。Tasks 与 Wikipedia fixture 的业务时间戳取自目标设备时钟，宿主机日志仍使用宿主机时钟，避免准备器写入比 App 当前时间更晚的创建时间。时钟与继续执行策略的变更记录见历史报告（本地归档：`artifacts/resumebench-clock-and-batch-continuation-20260920/REPORT.md`）。Maps、Wikipedia 仍依赖网络，快照不能恢复远端服务；固定日期未来可能与 TLS 证书有效期不符，不关闭证书验证。[无模型工程验收](ENVIRONMENT_RESET.md#catalog_v1-全任务基线已创建全量验收尚未完成)独立报告准备和接管重放结果，任务／Agent 恢复成功率均不计入。

## 开始使用

以下保留原 prepare/run/cleanup 模式的子集命令，在项目根目录执行，使用已配置 Appium 客户端的 Python。批次使用同一个 `--agent qwen|deepseek|ui_voyager|phonebuddy`，默认 `qwen`；这些命令没有启用上面的快照恢复。**VLC 2030、在线2054–2069、ReadEra／Translate及Loop／Breezy Weather的2098–2121只支持快照恢复**：关闭字幕不会清除已保存的字幕附件关系，其准备器不能用旧 manifest 做局部 reset/cleanup。因此选择这些实例或扩容后的`--all` 时必须提供 `--environment-baseline`；缺少基线会在规划阶段拒绝，尚未运行任何任务。

```bash
# 离线核对可局部恢复的子集：不连接设备、不加载模型或创建运行目录。
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --scenario-policy first --task-id-space legacy \
  --tasks 2001 2026 --device emulator-5554 --validate-only

# 查看子集的完整固定计划；不会执行命令。
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --scenario-policy first --task-id-space legacy \
  --tasks 2001 2005 2008 --device emulator-5554 --dry-run

# Clock 三项任务、各自两个模式；受控原始两闹钟已就绪时可运行。
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --scenario-policy first --task-id-space legacy \
  --tasks 2001 2005 2008 --agent qwen --device emulator-5554 \
  --modes no_takeover takeover --repetitions 1 --max-decisions 20

# 已有持久测试数据时，显式提供其原始所有权记录。
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --scenario-policy first --task-id-space legacy \
  --tasks 2026 2027 --agent deepseek --device emulator-5554 \
  --fixture-manifests /absolute/path/to/device-fixtures.json \
  --modes no_takeover takeover --repetitions 3
```

`main.py` 继续负责单次 Agent 评测，批测入口负责外围生命周期。不要用单任务 CLI 的整个 ID 区间代替自动准备/恢复。

## 任务、场景与次数

- `--tasks ID ...` 按给定任务顺序执行；`--all` 选择全部 recipe，两者互斥。重复任务 ID 会报错，重复试验使用 `--repetitions N`。
- `--modes no_takeover takeover` 是默认值。每个实例每次 repetition 的普通模式只执行一次；接管模式默认只取该实例 recipe 中第一个场景。当前全库每轮合计 **177＋177＝354次**，两轮708次；单独普通模式和接管模式各177次，四个单模式全库批次总708次。完整`full_suite_v1`基线可用一条`--all`命令完成；使用旧五个子集基线时仍需分别运行，不能把`--all`交给任一旧子集manifest。
- `--scenario-policy first` 是默认值，以 recipe 顺序选择首场景，不按成绩选择。181个场景仍全部注册，其中4个额外场景默认不执行。显式 `--scenario-policy all` 才遍历所选实例的全部场景，当前全库两模式一轮 **177＋181＝358次**、两轮716次。
- `--scenarios ID ...` 指定场景，不能和 `--scenario-policy` 同时使用；场景必须属于所选任务，且每个需要接管/重放的所选任务至少保留一个场景。普通模式不因增加场景重复计数。
- `--modes replay` 只重放用户接管，每次先准备对应 entry/checkpoint；不调用 GUI 模型，结果明确排除在模型成功率和恢复率之外。它不是从 baseline 完成整个任务的成绩。

四个具有多个注册场景的实例按以下范围选择；其余173个实例各保留原单场景。额外场景配置、独立重放能力及历史结果继续保留。

| 公共实例 | 稳定 task_id | 默认首场景 | 默认不执行的额外场景 |
| --- | --- | --- | --- |
| 5 | 2004 | `contacts_2004_fill_email` | `contacts_2004_discard_update` |
| 7 | 2006 | `calendar_2006_set_start` | `calendar_2006_discard_reschedule` |
| 14 | 2013 | `markor_2013_browse_weekend` | `markor_2013_undo_tickets` |
| 15 | 2014 | `filemanager_2014_move_first_booking` | `filemanager_2014_return_flight_to_inbox` |

```bash
# 显式选择额外场景：对比 Contacts 2004 普通模式与“放弃更新”。
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --task-id-space legacy \
  --tasks 2004 --scenarios contacts_2004_discard_update \
  --device emulator-5554 --agent qwen --repetitions 3

# 可局部恢复的子集；已有 fixture 时必须准备有效的所有权映射。
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --task-id-space legacy \
  --tasks 2001 2026 2027 --device emulator-5554 --agent qwen \
  --fixture-manifests /absolute/path/to/device-fixtures.json \
  --max-decisions 20 --repetitions 1
```

`--max-decisions`（兼容别名 `--normal-max-decisions`）默认 20，只允许 1–20。接管前后共享总额，例如 prefix 已用 7 次，resume 最多剩 13 次。`--prefix-max-decisions`、`--resume-max-decisions` 默认各 20，只额外限制各自阶段，不相加也不重置总额。`done`、`wait` 和无效回答计入决策；准备、清理、私有核验与接管动作不计入 Agent 步数。

## 测试数据的归属与复位

以下所有权复用与清理规则适用于**未启用公共快照**的原准备／清理路径。快照模式每轮建立新的 generation 和归属，不接收旧 `--fixture-manifests`，也不在结束时运行局部 cleanup。

所有权映射是 JSON 对象，键为 task ID 的字符串，值为原准备器产生的 manifest 路径。例如已有 Wikipedia fixture：

```json
{
  "2026": "/absolute/project/.runtime/fixtures/wikipedia/2026.json",
  "2027": "/absolute/project/.runtime/fixtures/wikipedia/2027.json"
}
```

相对 manifest 路径相对于这个 JSON 文件所在目录解析。映射可以包含当前没选中的其他已注册任务，以便复用同一设备映射。`--validate-only` 检查文件存在和本地配置；真实阶段才核对设备、对象身份与当前内容是否匹配，离线通过不能证明现场已经就绪。

在没有 manifest 的新任务上，适配器只允许从其声明的空基线或未占用任务目录首次建立受控 fixture。存在同名数据不代表归属已知：准备器会拒绝未知或不兼容对象，而不是搜索历史目录、按标题认领或清空 App。已有数据的处理：

| 任务范围 | 所有权输入与每次运行后的处理 |
| --- | --- |
| Maps / Clock / Contacts / Calendar（157、2001–2011、2034–2037、2046–2049） | 批测包装器产生 `ownership.json`；保存原准备收据、真实实例 ID、设备和对象身份。清理后释放本批归属，下一次从公共基线重建。Clock 只证明完整标定 UI 清单，不声称具有数据库 ID 证据。参数实例不冒用源任务归属。 |
| Markor / File Manager / Tasks / Gallery / VLC / Wikipedia（2012–2033，除 2030；2038–2045；2050–2053） | 复用各准备器的 manifest；每次清理为受归属约束的 baseline 复位，保留夹具及其身份供后续重复使用。参数实例使用自己的 task ID、目录／清单及归属。 |
| VLC 2030 | 只支持快照恢复，每次试验从公共快照建立新归属；不支持以旧 manifest 执行局部 reset/cleanup。 |

旧版单任务 Maps/Clock/Contacts/Calendar 的原始 `result.json` 或 Calendar 2010 原生 `fixture_manifest.json` **不能直接替代新包装器的 `ownership.json`**。已有这些旧测试对象时，应按各任务原准备器及原证据清理至已标定公共基线，再交给新批测初始化。相关命令见[准备脚本索引](../../../scripts/README.md)。不会自动调用字段类型修复工具或清理不明归属的数据。

VLC 在新设备上先初始化 2024、再初始化 2025，使 2025 的原始播放列表保护清单包含 2024 Keep。默认全量顺序符合这一要求；已有 manifest 仍由原准备器严格核验，不能用新的 manifest 覆盖旧记录来绕过冲突。

使用 `--save-details` 时，批次目录的 `fixture-manifests.json` 保存已核验归属，可作为下次新批次的 `--fixture-manifests` 输入。默认简洁模式将仍需复用的映射保存到 `.runtime/fixture-manifests/<batch_id>.json`，只保留其依赖的必要 ownership 文件；这些文件可能仍位于 `.runtime/result-work/`，不随截图日志删除。已清理释放的 legacy 对象从映射移除；保留的 App fixture 继续记录原 manifest。失败阶段提出的归属不会自动认领，未安全完成的阶段保留恢复所需证据。以上规则仅适用于没有公共快照的旧路径，快照模式不跨 generation 复用归属。

## 终端与产物

终端实时显示任务、模式和阶段：快照模式包含开始前的 `environment_restore_before`、`prepare STARTED`、`run COLLECTED` 及结果封存；原准备／清理路径另有 `cleanup VERIFIED`。已处理进度按 `COMPLETE + FAILED` 计算，跳过的错误试验也占一条计划，不冒充成功或可评分结果。GUI 模型及准备器的 stdout/stderr 在执行期间写入各自阶段日志，批次终端不混排大量模型回复。默认结果核验并可靠保存后回收这些临时日志；需要长期保留时添加 `--save-details`。

省略 `--output-dir` 时使用项目根目录下的 `results/<模型>_<模式>_<任务数>tasks_<batch_id>/`，例如 `qwen_no_takeover_54tasks_<batch_id>`、`qwen_no_takeover+takeover_54tasks_<batch_id>`。模型名来自 `--agent`，模式按固定顺序组合；任务数为实际选择的不同实例 ID 数目，不是模板数或 trial 数，与场景、模式和重复次数无关。`batch_id` 保留 UTC 时间戳和随机尾码，避免同名实验覆盖。仅 `replay` 模式使用 `no_model_replay_<任务数>tasks_<batch_id>`，不算模型试验。显式指定的目录仍直接作为批次目录，必须尚不存在。`--validate-only`／`--dry-run` 不创建目录。旧批次保留原位置，完整说明见 [results/README.md](../../../results/README.md)。默认实验目录只保存以下五个文件，不创建逐 trial 子目录：

| 文件 | 内容 |
| --- | --- |
| `plan.json` | 任务／场景顺序、实例／模板身份、预算、Agent、来源摘要与恢复策略 |
| `summary.json` | 每次试验的状态、已验证成绩、失败原因、阶段耗时与环境状态；保留未运行项 |
| `metrics.json` | 完整结构化指标、任务／场景／模板分组与配对结果；每项率和均值保留分母／样本数 |
| `trials.csv` | 每次计划试验一行，包含身份、模式、场景、成绩、步数和分阶段耗时 |
| `report.md` | 模式、App、接管类型、模板等权指标、错误、耗时和配对摘要；不展开逐任务／逐场景长表 |

| 选项 | 保存策略 |
| --- | --- |
| 默认 | 五文件简洁结果；完整逐任务／逐场景指标仍在 JSON／CSV 中 |
| `--save-details` | 额外保留 `events.jsonl`、原有每 trial 的 prepare/run/cleanup 日志、截图、XML、轨迹、私有证据和环境收据；展开原详细报告 |

批测重放同样遵循此保存选项；需要调试接管工程链路时使用 `--modes replay --save-details`。直接 `main.py --check-device`／`--replay-takeover` 及专用工程验收工具继续保留详细证据。

默认执行期证据临时写入 `.runtime/result-work/<batch_id>/`。已完成评分／错误核验的试验，须先持久写入五个结果文件、回读核对指标一致，并在快照模式完成 journal 的紧凑结果封存转换，才删除对应临时原始证据。不会把整批原始截图日志转移到永久归档；已经删除的截图不能再用于重新评分。持久化／封存失败、进程未确认退出或中断尚未封存时保留恢复所需工作目录。无快照旧路径只额外保留重复实验必需的 fixture 归属。

报告每个阶段都会刷新，中途停止也可查看已保存部分。简洁结果保留成绩、覆盖与失败原因，不保留完整命令和证据路径；详细模式继续记录实际 argv、阶段原始报告与证据。模型输入和单任务评分逻辑不变，准备器的私有数据不进入 Agent。快照批测结束不等于设备已恢复公共初态；报告保留待恢复状态，环境加载与核验指标同 Agent 接管恢复率分开统计。

精简结果额外保留小量诊断：`summary.json` 中的 `task_check`／`resume_check` 摘要、底层错误类型／短消息／阶段，及 `trials.csv` 的相应错误列。消息最多2000字符，判据原因最多500字符，过滤常见凭据、截图数据和原始 XML；文件数量仍为5个。详见[结果保留说明](../../../results/README.md)。

## 指标及分母

普通模式和接管模式分别报告，按 App、task、scenario、设计类型进一步分组。总体按试验微平均，不把两个模式混成一个成功率。

| 指标 | 定义 |
| --- | --- |
| Task success rate | 已验证任务成功数 / 可评分模型试验数；成功仍要求 Agent 宣告完成且终态检查通过 |
| Template equal-weight task SR | 分模式对实例／场景内的可评分重复求平均，再依次对实例的场景、模板的实例、全部模板等权平均；使用 `task_success`，同时报告计划／可评分覆盖 |
| Scorable coverage | 可评分模型试验数 / 计划模型试验数，同时显示成功数/计划数，避免部分批次的高 SR 掩盖覆盖不足 |
| Trigger coverage | 实际触发数 / 已获得触发状态的接管试验数；另列触发数/计划接管数 |
| Takeover validity | `VALID` 数 / 已触发数，失效接管单列 |
| Conditional recovery SR | 恢复成功数 / `VALID` 且恢复可评分的试验数；`NOT_TRIGGERED` 不计入该分母 |
| Recovery / planned | 恢复成功数 / 计划接管数；另列恢复成功数/接管可评分数 |
| 成本 | 决策／动作数，以及单次试验总耗时、环境恢复、条件准备、Agent 控制、接管和 Runner 全程；各报均值与实际样本数 |
| 异常与覆盖 | 模型/API错误、准备/清理/设备/判据错误、预算耗尽、未触发、接管失效、不可评分及 `NOT_RUN` 数 |

2026-09-26起，新验证成绩附 `scoring_policy_version=2` 与 `score_basis`。正常预算耗尽／Agent主动声明失败，在核对预算、阶段计数、身份和退出码后已有确定失败结果，后续终态截图或判据错误不撤销该失败；有效接管的恢复结果同为失败。API／设备执行错误、准备失败、无效接管，以及 Agent done 后不可用的终态核验仍不可评分，即使恰好发生在第20次决策也不补成模型失败。`evaluation_errors` 继续记录终态错误，`scored_evaluation_errors` 单列其中仍有确定失败成绩的数量。旧诊断记录不自动转换为成绩，历史实验不改写。

`metrics.json.template_equal_weight` 保留原试验成功率之外的模板等权指标，避免增加某个模板的参数实例或场景就提高该模板的权重。同一实例／场景先按可评分重复计算成功率，然后对观测到的场景、实例、模板逐层等权；它不是条件恢复成功率，也不替代触发率与接管有效率。

该字段同时报告 planned／scorable 模板、实例、实例场景数量，`scenario_rates` 保留每组计划次数、可评分次数和成功率。不可评分重复或整个缺测分组不填成失败；覆盖不完整时，该观测平均不能称为全库成绩。模板和实例身份来自该次冻结的 `plan.json`；历史 plan 没有模板元数据时，各 task 保持独立分组，不从当前参数清单反推历史归属。reference／replay 不进入任何模型分母。

批次墙钟总时长为 `metrics.json.timings.batch_elapsed_seconds`。逐 trial 与各分组均值使用下列字段：

| 字段 | 耗时范围 |
| --- | --- |
| `total_seconds` | 单次试验全生命周期，包括外围处理 |
| `environment_restore_seconds` | 开始前的环境恢复阶段 |
| `preparation_seconds` | 当前任务条件准备阶段 |
| `agent_seconds` | Agent 截图、模型决策、动作和等待；排除初态、入口／终态评估检查及接管 |
| `takeover_seconds` | 同步用户接管流程 |
| `run_seconds` | 原 Runner `seconds`，包含预检、Agent 执行、接管与评估 |

这些时间均不能称为纯模型推理延迟，也不能把六项相加作为总时长。缺失的历史或未执行阶段计时保持 `null`，CSV 留空；每项均值只统计实际取得的有效值。已获得合法分数但后续清理失败的试验保留该分数，同时标记生命周期未完成。

配对比较要求相同 task、repetition 和完整 Agent 模型描述；按场景独立列出普通/接管成功率差及“失败→成功”“成功→失败”次数。多个场景可以各自对照同一普通试验，但不重复加入普通总体分母，不汇成重复加权的配对总率。这些差值是描述性比较，协作型接管可能降低剩余工作量，因此不能把差值直接当作恢复能力的因果提升。

设计类型标签不等于实测交还进度，多标签分组有重叠，不能相加。Clock 2005 的实际交还可能部分完成或全部完成，单列 `3_or_4_progress_assistance`，不同时计作已观测到两种结果。reference/replay 在独立工程验收栏中记录，模型分母中排除。

## 失败、超时与扩展

正常模型失败、预算耗尽和合法 `NOT_TRIGGERED` 保留原结果，并继续下一条计划，不自动重试；`--on-task-error stop` 不改变这一行为。快照模式封存后进入下一条的开始前恢复；原准备／清理路径仍在清理与业务核验通过后继续。

带 `--environment-baseline` 时，`--on-task-error continue` 为默认值。prepare／run 的准备、API、设备、评分、无效接管等任务错误，只有在阶段子进程已停止、失败记录及证据安全封存后才可跳过。下一条计划仍执行正常的 `environment_restore_before`，不增加末尾 reset、error reset，也不重试失败任务。显式 `--on-task-error stop` 会停止剩余计划；未启用基线的原准备／清理模式默认停止基础设施错误，显式 `continue` 必须同时提供基线。

源码完整性、宿主机文件读写或进程创建、结果持久化／封存、未结束或无法确认停止的控制进程、环境 journal／绑定、快照恢复失败，以及 Ctrl+C，始终停止整批并保留现场；剩余计划标记 `NOT_RUN`。阶段正常报告的设备错误仍按上述任务错误策略处理，宿主机原始 `OSError` 不按可跳过错误处理。下一次新批次或显式 recover 先验证旧结果／中断证据已封存，再加载快照；不会自动续跑旧目录。

| 批次结果 | 状态 | 退出码 |
| --- | --- | --- |
| 全部声明试验通过 | `COMPLETE` | 0 |
| 全部处理完，存在正常模型失败、预算耗尽或未触发 | `COMPLETE` | 1 |
| 全部处理完，存在已跳过的任务基础设施错误 | `COMPLETE_WITH_ERRORS` | 1 |
| 停止策略命中、致命错误、配置错误或中断 | `STOPPED`（运行中的批次） | 2 |

每个阶段有硬超时；超时会终止该阶段进程组并保存日志。一个本机设备锁避免两个 batch 同时控制相同 serial；它不能阻止人工或其他工具绕过锁，运行期间应保持独占。冻结源码和配置发生变化时停止，避免一个批次混用多个实现。

新增任务需在 [recipes.yaml](../../configs/recipes.yaml) 登记其场景和设计标签，并在 [batch 模块](../../batch/) 中添加可验证的准备/复位协议。不能把任意 shell 命令放进 recipe 代替审阅过的生命周期适配。当前保留 v1 Clock recipe 解析用于兼容，正式注册表使用 v2。准备器必须保存最终 UI/业务证据、完整归属与会话释放状态；回归至少覆盖重复运行、任务错误封存后继续与致命错误停止、原始身份传递和保护对象不被清理。

已有模板的参数变体先在 `configs/instances.json` 声明，由 `scripts/build_instance_suite.py` 离线输出独立候选目录；六份配置、参数副本与 `suite_bindings.json` 校验一致后一起发布。单任务加载器按当前模式校验实际读取的派生配置，普通模式不依赖接管场景／流程／定位器；批测规划再校验 recipe 绑定。参数文件与绑定文件进入配置冻结。旧 34 实例的独立配置不要求添加新实例绑定；新实例不能只修改判据或参数来绕过准备器契约。

历史第一批 12 实例由 `scripts/run_resumebench_acceptance.py` 独立编排的 24 条公开 UI 参考和 36 次接管重放全部通过；源任务 2017／2023 的 4 条两模式参考抽样、12/12 初态反例及全部封存摘要核验通过，见验收报告（本地归档：`artifacts/resumebench-first-instance-implementation-20260921/REPORT.md`）。这些工程结果不计入catalog-v4原范围的 112 条模型试验，该轮模型调用为 0。工具持有设备锁、冻结源码，每条开始前恢复并重新准备、核验及封存，首个失败停止；命令与发布流程见[脚本索引](../../../scripts/README.md#参数实例生成与工程验收)。

本批2114–2117设备工程验收（2026-09-24）：acceptance-v1单批20/20通过（本地归档：`artifacts/resumebench-reading-translation-instances-20260924/acceptance-v1/summary.json`），8条两模式完整公开GUI参考＋12次独立接管重放，0模型调用，真实GUI Agent未测。279项源码冻结归档（本地归档：`artifacts/resumebench-reading-translation-instances-20260924/acceptance-v1-source-archive/source-freeze.json`）保留，独立审计通过（本地归档：`artifacts/resumebench-reading-translation-instances-20260924/FINAL_ACCEPTANCE_AUDIT.json`）。本批未另跑App冷启动持久性补验，不沿用旧种子批的冷启动成绩。

Loop／Breezy参数实例2118–2121工程验收（2026-09-24）：acceptance-v1单批20/20通过（本地归档：`artifacts/resumebench-habit-weather-instances-20260924/acceptance-v1/summary.json`），包含8条两模式完整公开GUI参考及12次独立接管重放；最终独立审计（本地归档：`artifacts/resumebench-habit-weather-instances-20260924/FINAL_ACCEPTANCE_AUDIT.json`）通过，核对20个独立恢复代次、281项当前及归档来源和2134份封存文件。0模型调用、真实GUI Agent未测，209项定向离线回归通过，2080条旧配置语义、52条旧参数记录和23份旧基线manifest保持。末条journal为RESULT_SAVED、needs_recovery=true，表示结果已封存且下次试验前需恢复，无末尾reset。本批未另行执行App冷启动持久性补验，不继承旧种子或旧模板批的冷启动成绩。
