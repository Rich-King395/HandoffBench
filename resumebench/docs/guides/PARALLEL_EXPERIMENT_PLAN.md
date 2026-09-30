# 全库独立实验环境与评估计划

最后核对：2026-09-28。当前八套独立`full_suite_v1`完整环境均已发布、验收通过；原Full_Worker1–6保持，新增Full_Worker7／8分别使用自己的v1基线。Full_Worker1／2沿用原v1，Full_Worker3／4采用各自v3，Full_Worker5／6沿用各自v1，Worker7／8各自v1创建及验收通过。每套以完整基线支持18个App、177个有效实例及181个注册接管场景；默认 `--scenario-policy first` 选择每个 recipe 的首场景，一轮177普通＋177接管共354次trial，两轮708次。`full_suite_v1`的201例准入为包含当前目录的历史超集，旧manifest与旧验收证据保留原范围。一条单Agent命令在一台设备上执行全库。实际状态、证据和启动命令统一见[独立实验](INDEPENDENT_EXPERIMENTS.md)。

2026-09-25原两套基线的五组件严格创建、201实例／406次计划及双向隔离通过，代表任务参考最终采纳20/20通过，10次接管均VALID且恢复成功；两台当次最终full恢复与封存审计（仅本地：`artifacts/resumebench-full-environments-20260925/acceptance-audit.json`）通过。该20条代表参考不等于201实例全量重测，各批新增环境的代表参考单独登记；Worker7／8的24条完整参考通过，12次接管VALID且恢复成功。

运行方式固定为：**一条命令指定一个GUI Agent、一台Android模拟器、该设备的Appium服务和完整恢复基线；在不同终端或后台会话分别启动**。每个进程独立执行、保存进度与结果并结束。每台设备内部继续串行使用 `run_resumebench_batch.py`，无需集中调度多个Agent。

## 环境布局

| 环境 | serial | AVD | Appium端口 | systemPort | 完整基线 | 范围／状态 |
| --- | --- | --- | ---: | ---: | --- | --- |
| Full_Worker1 | emulator-5556 | ResumeBench_Full_Worker1_API31 | 4725 | 8210 | full-worker1-v1.json | 全18App／177有效实例，已发布、验收通过 |
| Full_Worker2 | emulator-5560 | ResumeBench_Full_Worker2_API31 | 4729 | 8212 | full-worker2-v1.json | 全18App／177有效实例，已发布、验收通过 |
| Full_Worker3 | emulator-5564 | ResumeBench_Full_Worker3_API31 | 4733 | 8214 | full-worker3-v3.json | 全18App／177有效实例，已发布、验收通过 |
| Full_Worker4 | emulator-5566 | ResumeBench_Full_Worker4_API31 | 4735 | 8215 | full-worker4-v3.json | 全18App／177有效实例，已发布、验收通过 |
| Full_Worker5 | emulator-5568 | ResumeBench_Full_Worker5_API31 | 4737 | 8216 | full-worker5-v1.json | 全18App／177有效实例，已发布、验收通过 |
| Full_Worker6 | emulator-5570 | ResumeBench_Full_Worker6_API31 | 4739 | 8217 | full-worker6-v1.json | 全18App／177有效实例，已发布、验收通过 |
| Full_Worker7 | emulator-5572 | ResumeBench_Full_Worker7_API31 | 4741 | 8218 | full-worker7-v1.json | 全18App／177有效实例，已发布、验收通过 |
| Full_Worker8 | emulator-5574 | ResumeBench_Full_Worker8_API31 | 4743 | 8219 | full-worker8-v1.json | 全18App／177有效实例，已发布、验收通过 |

manifest统一位于 `.runtime/environment-baselines/`。各环境独占可写AVD目录、设备serial、Appium／UiAutomator2端口、恢复journal、准备凭据与结果目录。源码、依赖、只读模型权重和冻结素材服务可共享；素材端口转发仍由prepare针对各自设备建立。

原5554开发环境、5558源环境、旧catalog AVD、五组旧manifest及历史报告保留。5556／5560切换为完整AVD后，旧manifest仍绑定旧AVD，不能在新AVD上使用；端口号相同不代表镜像或基线相同。5562／4731仅用于临时恢复制作候选，完成后停止，不作为独立实验环境。Worker3／4使用5564／5566及相邻ADB5565／5567、Appium4733／4735、systemPort8214／8215；Worker5／6使用5568／5570及相邻ADB5569／5571、Appium4737／4739、systemPort8216／8217；新增Worker7／8使用5572／5574及相邻ADB5573／5575、Appium4741／4743、systemPort8218／8219。重启前确认目标端口空闲；八套布局的服务配对与后台命令见[独立实验](INDEPENDENT_EXPERIMENTS.md)。

## 单一完整快照与既有契约

`full_suite_v1`沿用独立、固定的201例历史准入契约，合并以下范围；这是原基线创建范围，当前运行仅选择其中177个有效实例：

| 组件契约 | 实例 | App | 两模式trial |
| --- | ---: | ---: | ---: |
| catalog_v13 | 131 | 10 | 266 |
| online_v3 | 16 | 2 | 32 |
| browser_podcast_v4 | 16 | 2 | 32 |
| reading_translation_offline_v4 | 16 | 2 | 32 |
| habit_weather_v7 | 22 | 2 | 44 |
| 完整环境历史准入 | **201** | **18** | **406** |

当前有效子集分别为113、16、12、14、22例，合计177例，完整接管目录为181个场景，默认首场景策略两模式共354次trial；4个额外场景仍注册、默认不执行，显式 `--scenario-policy all` 时才为358次；不通过修改旧契约复活退役实例。

每套环境保存包含18个App公共业务初态的真实新快照。完整验证在各组件对应的设备输入下依次调用原有严格检查器，并核对18个App版本、离线资源及业务清单；它不是给旧manifest追加任务编号，也不是在每个任务间换五份快照。

每trial加载同一份完整快照后，根据任务选择输入：catalog沿用固定上海时间2026-09-20 12:00及Maps位置，其余组件恢复宿主当前时间；ReadEra／Translate关闭目标Android网络并核验无默认网络，其余使用Wi-Fi和既定代理，移动数据关闭。Translate保留固定离线包；每次启用在线网络前先强制停止Translate，防止其后台迁移受保护收藏，业务数据库不清空或修补。所有设置仅作用于目标Android，宿主模型API与其它模拟器不随之断网。

Translate冷启动仅在确认离线后取消一次已知历史备份提示，核验严格首页连续稳定至少5秒及前后全部业务行不变、Cloud为空，并关闭独立检查会话；未知提示、联网或数据变化均拒绝。full在阅读组件核验前执行，最终选择阅读时再于最终离线输入下执行；light在阅读运行就绪检查前执行。之后沿用prepare／初态核验、Agent及接管、评分和证据封存。两种模式每trial最多20次总决策，包含done，接管前后共享。正式批测默认light；创建、维护recover和严格环境核验保持full，维护恢复默认回到catalog输入。完成后保留现场，下次trial前恢复，不增加自动末尾reset。

旧五个子集profile及manifest继续保持原范围：它们各自不能接受全库 `--all`；5558上的四个旧分区仍须串行并遵守原journal归属。完整环境通过各自新manifest直接接受 `--all`，两种运行方式的范围不得混写。

## 交付与验收

本轮Worker7／8已完成各自18App及五组件full创建、177普通／177接管／354两模式离线计划、公共121／97／40／43／53／198各两模式一次（每套12条、合计24条完整参考）、双向恢复／会话／网络及设备锁隔离、最终full恢复与原六套保护审计。24/24参考通过，12次接管均VALID且恢复成功，0模型调用。代表覆盖不等于177实例全量实测；实际覆盖与证据见本轮报告（仅本地：`artifacts/resumebench-workers78-20260928/REPORT.md`）及最终审计（仅本地：`artifacts/resumebench-workers78-20260928/acceptance-audit.json`）。Worker7／8不固定绑定Agent。

历史Worker5／6已完成各自五组件完整创建、177普通／177接管／354两模式离线计划、每套12条代表参考、双向隔离与最终full恢复；共24条参考通过、12次接管VALID且恢复成功，0模型调用。没有重测全部177实例，也不新增模型成绩。实际证据见[本轮验收](INDEPENDENT_EXPERIMENTS.md)。八套Android环境不保证八个本地模型能够同时驻留，模型并发另需核对GPU和服务容量。

以下交付表与后续说明保留Worker3／4增建时的历史范围。

| 步骤 | 交付 | 通过条件 |
| --- | --- | --- |
| 1 | 冻结完整环境代码、18个App版本与201例历史超集契约 | 旧profile语义不变；当前177例全库准入和任务输入绑定离线检查通过 |
| 2 | 建立干净完整候选 | 五组件公共业务初态全部通过；离线资产与受保护数据不变 |
| 3 | 新增Full_Worker3／4两套独立AVD | 独立可写磁盘、名称、serial与端口；保留源、原两套完整环境及旧AVD |
| 4 | 分别创建新full_suite_v1快照与manifest | 各自身份与载荷绑定正确；创建与full恢复证据通过 |
| 5 | 每新环境12条参考与新增两路隔离 | 五组件代表任务加Maps路线回归（公共121／stable task_id 2046）各两模式，合计24条／12次接管；时钟／网络、恢复、会话、准备、接管与证据归属正确；不影响原两套环境 |
| 6 | 发布四套单Agent全库命令与本机证据表 | 每套当前默认独立计划177普通＋177接管；历史全场景358次验证保留原范围；新增环境分别完成最终full恢复，验收状态和覆盖范围有对应证据 |

新增Full_Worker3／4的独立v3基线已发布，五组件严格创建、当时各358次历史全场景计划、每套12条代表参考及最终full恢复全部通过；最终采纳24条参考全部通过，12次接管均VALID且恢复成功，双向恢复／会话／网络隔离通过。29项基线／启动器、104项Maps、25项Chrome、39项Clock及26项YouTube离线回归通过。首次v1创建失败、未采纳参考失败及2011缺少维护参考文件的计划失败均保留；后者0设备操作，正式参考采用Maps路线公共121／stable task_id 2046。完整证据见[新增环境验收](INDEPENDENT_EXPERIMENTS.md)及最终审计（仅本地：`artifacts/resumebench-additional-environments-20260926/acceptance-audit.json`）。本次仅增加两套环境，当前18App／177实例／181场景保持。

创建工具只核验当前初态并保存新快照，不自动安装或清理App；`promote`仍只用于已支持的同设备兼容profile晋级。复制旧manifest并修改serial不能发布新环境。改变镜像、AVD配置或渲染方式时须重新建立并验证基线；目标环境启动参数以[独立实验](INDEPENDENT_EXPERIMENTS.md)为准。

无模型参考用于环境工程验收，0模型调用不算任何GUI模型成绩。18App公共检查、代表任务链路与当前177例全量参考分别记录；不能以少数参考通过宣称所有任务已在新环境重测通过。新增环境与原两套历史验收的覆盖和证据分别登记于[独立实验](INDEPENDENT_EXPERIMENTS.md)。

旧catalog阶段完成过8/8两模式参考与两路隔离，范围为10App／131实例；原结果仍保存在 `artifacts/resumebench-parallel-environment-20260925/REPORT.md`。这份历史报告不改写为完整环境验收。

## 独立运行与模型配置

本次终端A选择 `qwen + takeover + emulator-5556 + full-worker1-v1.json`，终端B选择 `phonebuddy + takeover + emulator-5560 + full-worker2-v1.json`；终端C选择 `deepseek + no_takeover + emulator-5564 + full-worker3-v3.json`，终端D选择 `deepseek + takeover + emulator-5566 + full-worker4-v3.json`。四条命令均使用 `--all --scenario-policy first --repetitions 1 --max-decisions 20`，分别指定上述单模式。完整命令见[分别开始实验](INDEPENDENT_EXPERIMENTS.md#分别开始实验)。Agent与空闲环境可在下一轮重新绑定，各自仍只操作一台设备。

每个进程固定实际model ID、endpoint及采样参数，运行期间不改共享源码、任务、素材、依赖或`.env`。密钥不写入结果。显式输出目录必须不同且为空；默认结果目录包含Agent、时间和唯一标识。每个终端或tmux会话只负责自己的实验；停止其中一个不会主动停止另一个，当前batch没有跨批次 `--resume`。

同设备第二个控制者应被锁拒绝。当前锁与journal位于项目ROOT下，不用额外worktree绕过锁。Appium默认udid不是访问控制，命令仍显式指定设备。共享CPU、内存、磁盘、网络及同账号API额度意味着延迟可能相互影响；根据实测429、超时和资源占用调整并发。

商业API可各开一个实验进程；本地UI-Voyager共用单个推理服务时可能排队，需要独立推理时另设GPU和端口。Android环境数量、Agent数量及重复轮次各自选择，不要求固定三个Agent或三轮。

## 正式评估口径

| 范围 | 普通模式 | 接管模式 | 合计 |
| --- | ---: | ---: | ---: |
| 单Agent、两模式1轮 | 177 | 177 | 354 |
| 单Agent、两模式2轮 | 354 | 354 | 708 |
| 两Agent、各两模式1轮 | 354 | 354 | 708 |
| 三Agent、各两模式1轮 | 531 | 531 | 1062 |
| 四Agent、各两模式1轮 | 708 | 708 | 1416 |
| 本次四个单模式批次（1普通＋3接管） | 177 | 531 | 708 |

本次四份实际manifest的离线计划核验（仅本地：`artifacts/resumebench-primary-scenarios-20260926/plan-validation.json`）全部通过，每批177次、总708次，0设备操作、0模型调用；不增加真实模型成绩。

默认 `--scenario-policy first` 按 recipe 顺序选择177个首场景；当前四批各177次、总708次。181个场景仍注册，4个额外场景默认不执行，具体ID见[批测指南](BATCH.md#任务场景与次数)。显式 `--scenario-policy all` 可运行全部181个场景，此时单Agent两模式一轮358次；也可用 `--scenarios` 显式选择。一个实例的普通对照不因多个接管场景重复计算。多轮合并前核对模型、基线谱系、任务范围和纳入规则。

任务失败或达到20步是有效模型结果，封存后按既定策略继续，不通过自动重跑挑选成功。准备、快照、设备和证据异常单列；补跑保留原attempt、原因与采用规则。接管未触发／INVALID单列，不能当作已成功接管恢复。汇总使用原始分母，分别报告任务成功、有效接管恢复、触发覆盖、五类接管、普通／接管配对、App分组与当前有效模板等权口径。

正式排期采用各模型预跑的完整trial时长、P90及资源占用。历史少量任务耗时不能直接代表当前177实例；不同模型各占一台设备减少合计等待，但一条命令内部仍串行。扩大并发前先验证隔离、完整恢复和跨组件输入切换，再观察模型服务容量与恢复I/O。
