# 独立启动全库实验

每条命令指定一个Agent、一台Android模拟器、对应的Appium服务和一份基线，在不同终端或后台会话中分别运行。每台环境独立支持全部 **18个App、177个实例、181个注册接管场景**；使用 `--all --scenario-policy first` 选择每个 recipe 的首场景，在该设备上规划177普通＋177接管＝354次trial，两轮708次。4个额外场景仍注册，默认不执行。

## 环境与验收状态

最后核对：2026-09-28。本机八套独立完整环境均已发布、验收通过；原Full_Worker1–6保持，新Full_Worker7／8使用各自v1基线。24个参数实例已退役；manifest、快照载荷及组件契约保留201例历史准入，当前默认计划为177普通＋177接管，共354次trial。原Worker1／2的201实例／406次、Worker3／4的358次全场景计划以及Worker5／6的24条代表参考均保留原验收范围，不继承为Worker7／8成绩。新两套最终覆盖与证据见本轮报告（仅本地：`artifacts/resumebench-workers78-20260928/REPORT.md`）。

历史创建验收（2026-09-25）：两套`full_suite_v1`基线均已创建并发布：各自18个App、五组件严格公共检查、201实例／406次全库计划及双向恢复隔离已通过。整体验收**通过**，代表任务参考最终采纳20/20通过，10次接管均VALID且恢复成功；两台最终full恢复与汇总审计均通过；创建通过不等于201实例已逐一重测。

| 环境 | Android设备 | AVD | Appium | systemPort | 全库基线 | 状态 |
| --- | --- | --- | --- | ---: | --- | --- |
| Full_Worker1 | emulator-5556 | ResumeBench_Full_Worker1_API31 | http://127.0.0.1:4725 | 8210 | full-worker1-v1.json | 已发布，验收通过 |
| Full_Worker2 | emulator-5560 | ResumeBench_Full_Worker2_API31 | http://127.0.0.1:4729 | 8212 | full-worker2-v1.json | 已发布，验收通过 |
| Full_Worker3 | emulator-5564 | ResumeBench_Full_Worker3_API31 | http://127.0.0.1:4733 | 8214 | full-worker3-v3.json | 已发布，验收通过 |
| Full_Worker4 | emulator-5566 | ResumeBench_Full_Worker4_API31 | http://127.0.0.1:4735 | 8215 | full-worker4-v3.json | 已发布，验收通过 |
| Full_Worker5 | emulator-5568 | ResumeBench_Full_Worker5_API31 | http://127.0.0.1:4737 | 8216 | full-worker5-v1.json | 已发布，验收通过 |
| Full_Worker6 | emulator-5570 | ResumeBench_Full_Worker6_API31 | http://127.0.0.1:4739 | 8217 | full-worker6-v1.json | 已发布，验收通过 |
| Full_Worker7 | emulator-5572 | ResumeBench_Full_Worker7_API31 | http://127.0.0.1:4741 | 8218 | full-worker7-v1.json | 已发布，验收通过 |
| Full_Worker8 | emulator-5574 | ResumeBench_Full_Worker8_API31 | http://127.0.0.1:4743 | 8219 | full-worker8-v1.json | 已发布，验收通过 |

manifest统一位于 `.runtime/environment-baselines/`，各自绑定设备、AVD、配置与快照载荷。八份manifest均准入相同的201个历史实例和18个固定App版本，包含当前177例有效目录；Worker7／8沿用同一`full_suite_v1`契约，已分别创建并验收自己的新快照及manifest。每套AVD使用自己的可写磁盘和公共快照；共同准备来源不表示共享可写磁盘、快照恢复状态或journal。

原 `ResumeBench_Reset_API31`、`ResumeBench_Catalog_Worker3_API31` 及其catalog基线保留；5558的四个旧分区、原manifest和历史报告也保留原范围。5556／5560端口切换至新AVD后，不能把旧catalog manifest直接交给新AVD。原5554开发环境保持独立。

## 一份全库快照如何运行不同任务

每次trial执行：**恢复本设备的同一份全库快照 → 按任务校准设备输入 → 就绪检查 → 准备并核对初态 → Agent运行与接管 → 评分、封存并保留现场**。全库快照同时保存18个App的公共业务初态；准备器仍在恢复后建立各任务自己的对象与凭据。

| 沿用的组件契约 | 历史准入实例 | App | 每次trial的设备输入 |
| --- | ---: | ---: | --- |
| catalog_v13 | 131 | 10 | 固定上海时间2026-09-20 12:00及原Maps位置；Wi-Fi与既定代理 |
| online_v3 | 16 | 2 | 宿主当前时间；Wi-Fi与既定代理 |
| browser_podcast_v4 | 16 | 2 | 宿主当前时间；Wi-Fi与既定代理；prepare核验素材服务及本设备端口转发 |
| reading_translation_offline_v4 | 16 | 2 | 宿主当前时间；Android飞行模式开启、Wi-Fi／移动数据关闭且无默认网络；保留固定翻译离线资源 |
| habit_weather_v7 | 22 | 2 | 宿主当前时间；Wi-Fi开启、移动数据关闭与既定代理 |
| 合计 | **201** | **18** | 仅改变目标Android的输入；宿主模型API保持原连接方式 |

当前有效子集分别为113、16、12、14、22例，共177例；原manifest仍保留上表历史准入，不改写旧验收。

任务恢复校准时钟、网络、代理和定位等声明输入，并在每次启用在线网络前先强制停止Translate，避免离线核验后留在后台的App联网迁移本地收藏；该操作发生在任务准备与Agent运行之前，不清空或修补App业务数据。完整核验分别在上述输入下复用五套既有严格检查器，最后回到所选任务的输入；普通批测默认light检查，每trial仍真实加载快照并执行prepare／初态核验。创建和维护recover使用full；未指定任务的维护恢复回到catalog输入。Translate不会因设备支持在线任务而改用在线翻译。冷启动时仅在确认离线后取消一次已知的历史备份提示，要求严格首页连续稳定至少5秒并比较操作前后全部Saved／History／Cloud业务行，Cloud须为空；未知提示或业务变化仍拒绝。该步骤使用独立新会话并保存启动证据，不登录、不清空数据。full在阅读组件核验前执行；最终所选组件为阅读时，在末次离线校准后再次执行；light在阅读运行就绪检查前执行。旧五个profile及其manifest不扩容。

## 2026-09-28八组手动启动分配

四个Agent各运行no_takeover和takeover两个独立批次，每批177次，合计1416次。由用户在对应tmux会话手动执行，模型服务会话与实验会话分别保留。

| tmux实验会话 | 设备 | Appium端口 | 基线文件 |
| --- | --- | ---: | --- |
| qwen-no-takeover | emulator-5556 | 4725 | full-worker1-v1.json |
| qwen-takeover | emulator-5560 | 4729 | full-worker2-v1.json |
| deepseek-no-takeover | emulator-5564 | 4733 | full-worker3-v3.json |
| deepseek-takeover | emulator-5566 | 4735 | full-worker4-v3.json |
| claude-no-takeover | emulator-5568 | 4737 | full-worker5-v1.json |
| claude-takeover | emulator-5570 | 4739 | full-worker6-v1.json |
| holo-no-takeover | emulator-5572 | 4741 | full-worker7-v1.json |
| holo-takeover | emulator-5574 | 4743 | full-worker8-v1.json |

基线目录为`.runtime/environment-baselines/`，Appium地址为`http://127.0.0.1:端口`。Holo普通实验连接GPU0／8003，接管实验连接GPU1／8004，分别以进程环境变量HOLO_BASE_URL指定，不能让两组同时调用同一个单请求服务。两套Holo服务已通过并发合成截图调用，命令与服务参数见[Holo指南](../agents/HOLO_LOCAL.md)。其余三种Agent读取既有.env配置；每trial20步，--scenario-policy first，每组单独保存results目录。

## 分别开始实验

在项目根目录运行；以下四条命令对应本次指定批次，每条都会调用已配置的模型，在独立设备内串行执行177次trial，合计708次。终端A为Qwen接管，B为PhoneBuddy接管，C为DeepSeek普通，D为DeepSeek接管，分别绑定四套已验收的完整基线。每trial最多20次Agent决策，接管前后共享额度，终止动作也计入预算。

终端A：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --scenario-policy first \
  --agent qwen --all \
  --device emulator-5556 --appium-url http://127.0.0.1:4725 \
  --environment-baseline .runtime/environment-baselines/full-worker1-v1.json \
  --modes takeover --repetitions 1 --max-decisions 20
```

终端B：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --scenario-policy first \
  --agent phonebuddy --all \
  --device emulator-5560 --appium-url http://127.0.0.1:4729 \
  --environment-baseline .runtime/environment-baselines/full-worker2-v1.json \
  --modes takeover --repetitions 1 --max-decisions 20
```

终端C：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --scenario-policy first \
  --agent deepseek --all \
  --device emulator-5564 --appium-url http://127.0.0.1:4733 \
  --environment-baseline .runtime/environment-baselines/full-worker3-v3.json \
  --modes no_takeover --repetitions 1 --max-decisions 20
```

终端D：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --scenario-policy first \
  --agent deepseek --all \
  --device emulator-5566 --appium-url http://127.0.0.1:4735 \
  --environment-baseline .runtime/environment-baselines/full-worker4-v3.json \
  --modes takeover --repetitions 1 --max-decisions 20
```

模型可分别替换为已配置的 `qwen`、`deepseek`、`ui_voyager` 或 `phonebuddy`。用 `--tasks` 替换 `--all` 可选择公共编号1–201中有效编号的子集；不改变基线的全库准入。`--scenario-policy first`是默认值，只运行每实例 recipe 中的第一个接管场景，两模式合计354次。显式 `--scenario-policy all` 才选择全部181个场景，两模式358次；`--scenarios` 可显式选择指定场景，与显式 `--scenario-policy` 互斥。加入 `--validate-only` 可只检查本地计划，不操作设备或调用模型。

本次四批为177普通＋531接管＝708次；已使用上述四份实际manifest完成离线计划核验（仅本地：`artifacts/resumebench-primary-scenarios-20260926/plan-validation.json`），每批177次均通过，0设备操作、0模型调用，不表示已执行模型实验。若后续单Agent同时运行两模式，则一轮354次、两轮708次。

Appium的默认udid不是访问限制；每条命令仍须正确配对设备、服务与基线。同设备重复控制由设备锁拒绝。结果默认写入 `results/` 中各自带Agent、模式、任务数、时间和唯一标识的目录；显式 `--output-dir` 必须指定不同的新目录。每条命令独立显示进度、保存报告和结束。

## Worker5／6的独立实验示例

下列为两条独立命令示例，可以分别在自己的tmux或Screen会话执行；模型和模式按实验安排替换。它们不会自动启动其它批次。新增环境已在线时无需重复启动模拟器或Appium；每台同时只运行一个控制该设备的实验。2026-09-26交付时Worker5／6模拟器与Appium以独立后台进程常驻运行，没有预先创建tmux服务会话；下文tmux服务启动块仅供宿主重启或对应服务停止后使用。

Worker5示例（Qwen普通模式）：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py \
  --all --scenario-policy first --agent qwen \
  --device emulator-5568 --appium-url http://127.0.0.1:4737 \
  --environment-baseline .runtime/environment-baselines/full-worker5-v1.json \
  --modes no_takeover --repetitions 1 --max-decisions 20
```

Worker6示例（DeepSeek接管模式）：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py \
  --all --scenario-policy first --agent deepseek \
  --device emulator-5570 --appium-url http://127.0.0.1:4739 \
  --environment-baseline .runtime/environment-baselines/full-worker6-v1.json \
  --modes takeover --repetitions 1 --max-decisions 20
```

每条单模式命令为177次trial；添加另一模式则该设备串行执行354次。已核对两份实际manifest的普通、接管和两模式离线计划，证据见Worker5（仅本地：`artifacts/resumebench-workers56-20260926/worker5-offline-plans.json`）与Worker6（仅本地：`artifacts/resumebench-workers56-20260926/worker6-offline-plans.json`）。这些是环境工程验证；上述示例模型实验没有被自动执行。

八套正式环境提供八个独立的Android控制环境。云端调用仍可能共享账号额度；本地模型能否同时驻留和推理由GPU显存、模型大小及服务并发决定，不能从环境数量推出可同时加载八个本地模型。不同本地服务需要各自模型端口及明确的GPU分配；复用同一模型服务会排队。

## Worker7／8的独立实验示例

以下命令绑定已验收的Worker7／8完整环境。每个worker可以选择任一已配置Agent，不固定模型或模式；在各自终端设置`RB_AGENT`为本次Agent名称。每条命令内部串行执行两模式354次，仍共享每trial的20次决策预算。加入`--validate-only`仅验证本地计划，不操作设备或调用模型。已有模拟器或Appium正常时不用重复启动。

Worker7：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py \
  --all --scenario-policy first --agent "${RB_AGENT:?请先设置本次Agent名称}" \
  --device emulator-5572 --appium-url http://127.0.0.1:4741 \
  --environment-baseline .runtime/environment-baselines/full-worker7-v1.json \
  --modes no_takeover takeover --repetitions 1 --max-decisions 20
```

Worker8：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py \
  --all --scenario-policy first --agent "${RB_AGENT:?请先设置本次Agent名称}" \
  --device emulator-5574 --appium-url http://127.0.0.1:4743 \
  --environment-baseline .runtime/environment-baselines/full-worker8-v1.json \
  --modes no_takeover takeover --repetitions 1 --max-decisions 20
```

设备、Appium端口、systemPort、完整基线与设备锁必须成套使用；每台同一时间只运行一个控制进程，结果目录保持独立。参考验收与正式模型实验分开记录，当前不自动执行上述模型命令。

## SSH断开后继续实验

本维护机已安装 GNU Screen 4.09；每组实验使用一个独立Screen会话，保存终端日志。Screen默认在连接断开时detach，会话中的程序继续执行，可重新连接查看；见[官方说明](https://www.gnu.org/software/screen/manual/html_node/Detach.html)。

以本次PhoneBuddy接管批次和Worker2为例，先在仓库根目录创建会话：

```bash
screen -S rb-phonebuddy bash
```

在新会话内执行（先保证所选模型、模拟器和Appium服务可用）：

```bash
mkdir -p results/console
set -o pipefail
PYTHONUNBUFFERED=1 .runtime/appium-venv/bin/python -u scripts/run_resumebench_batch.py --scenario-policy first \
  --all --agent phonebuddy \
  --device emulator-5560 --appium-url http://127.0.0.1:4729 \
  --environment-baseline .runtime/environment-baselines/full-worker2-v1.json \
  --modes takeover --repetitions 1 --max-decisions 20 \
  --on-task-error continue \
  2>&1 | tee "results/console/phonebuddy_$(date +%Y%m%d_%H%M%S).log"
```

这会真正启动全库模型评测。批测进度显示并保存在console日志中；模型逐步回复保存在各trial的 `run/stdout.log`，正式结果仍由程序创建在 `results/phonebuddy_.../`。`PYTHONUNBUFFERED=1`会传给准备器和Agent子进程，便于及时查看日志。`--on-task-error continue`依赖每个trial前的基线恢复；可封存的单任务失败会继续，设备恢复失败、锁冲突等影响后续可靠性的错误仍可能停止批次。

- 按 **Ctrl+A**，松开，再按 **D**：离开会话，实验继续；不要用Ctrl+C代替detach。
- `screen -ls`：列出会话。
- `screen -r rb-phonebuddy`：重新查看。
- 若断线后仍标记Attached，用 `screen -d -r rb-phonebuddy` 断开旧显示连接并重新附着；不会重启实验。
- 实验结束后在会话shell输入 `exit`，即可关闭这个会话。

其他实验使用不同名称，例如 `rb-qwen`、`rb-deepseek`，并绑定各自空闲的完整环境及对应Appium/基线。同一个设备不能承载两组同时控制的实验。只创建多个Screen会话不会自动完成设备隔离。

**依赖服务也必须脱离临时SSH终端。** Android模拟器、Appium、本地PhoneBuddy/UI-Voyager推理服务，以及Chrome/AntennaPod需要的受控素材服务，须在自己的Screen会话、独立后台进程或持久服务中运行。已有服务正常时不要重复启动；以下是PhoneBuddy未运行时的本机后台启动示例：

```bash
screen -dmS rb-phonebuddy-server bash .runtime/phonebuddy/start-local.sh
```

Screen解决SSH掉线造成的终端挂断，不会在宿主重启、进程崩溃后自动续跑。当前batch没有 `--resume`；发生实际中断后保留原结果，按报告选择未完成实例／场景补跑。长期无人值守服务可后续交给systemd管理，但不要将整批实验设置为无条件自动重启，以免重复执行已完成任务。


## 宿主重启后的启动命令

先确认设备serial、模拟器console端口及相邻ADB端口均未占用，并检查每套Appium和systemPort未被其它服务或ADB转发使用，再启动目标模拟器与对应Appium服务。Full_Worker3使用5564／5565、4733、8214，Full_Worker4使用5566／5567、4735、8215，Full_Worker5使用5568／5569、4737、8216，Full_Worker6使用5570／5571、4739、8217，Full_Worker7使用5572／5573、4741、8218，Full_Worker8使用5574／5575、4743、8219；不要重复启动已在运行的服务。5562／4731仅用于临时制作候选，不属于八套独立环境布局。下列启动器在前台运行，可各放一个独立Screen或tmux会话，要求对应AVD已创建。八套完整环境沿用创建时关闭Vulkan的配置；runner在trial开始前加载指定快照。

```bash
bash scripts/start_resumebench_emulator.sh ResumeBench_Full_Worker1_API31 5556 --disable-vulkan
```

```bash
bash scripts/start_resumebench_emulator.sh ResumeBench_Full_Worker2_API31 5560 --disable-vulkan
```

```bash
bash scripts/start_resumebench_emulator.sh ResumeBench_Full_Worker3_API31 5564 --disable-vulkan
```

```bash
bash scripts/start_resumebench_emulator.sh ResumeBench_Full_Worker4_API31 5566 --disable-vulkan
```

```bash
bash scripts/start_resumebench_emulator.sh ResumeBench_Full_Worker5_API31 5568 --disable-vulkan
```

```bash
bash scripts/start_resumebench_emulator.sh ResumeBench_Full_Worker6_API31 5570 --disable-vulkan
```

```bash
bash scripts/start_resumebench_emulator.sh ResumeBench_Full_Worker7_API31 5572 --disable-vulkan
```

```bash
bash scripts/start_resumebench_emulator.sh ResumeBench_Full_Worker8_API31 5574 --disable-vulkan
```

```bash
APPIUM_PORT=4725 APPIUM_SYSTEM_PORT=8210 \
APPIUM_DEVICE_UDID=emulator-5556 APPIUM_SESSION_DISCOVERY=1 \
bash scripts/start_appium.sh
```

```bash
APPIUM_PORT=4729 APPIUM_SYSTEM_PORT=8212 \
APPIUM_DEVICE_UDID=emulator-5560 APPIUM_SESSION_DISCOVERY=1 \
bash scripts/start_appium.sh
```

```bash
APPIUM_PORT=4733 APPIUM_SYSTEM_PORT=8214 \
APPIUM_DEVICE_UDID=emulator-5564 APPIUM_SESSION_DISCOVERY=1 \
bash scripts/start_appium.sh
```

```bash
APPIUM_PORT=4735 APPIUM_SYSTEM_PORT=8215 \
APPIUM_DEVICE_UDID=emulator-5566 APPIUM_SESSION_DISCOVERY=1 \
bash scripts/start_appium.sh
```

```bash
APPIUM_PORT=4737 APPIUM_SYSTEM_PORT=8216 \
APPIUM_DEVICE_UDID=emulator-5568 APPIUM_SESSION_DISCOVERY=1 \
bash scripts/start_appium.sh
```

```bash
APPIUM_PORT=4739 APPIUM_SYSTEM_PORT=8217 \
APPIUM_DEVICE_UDID=emulator-5570 APPIUM_SESSION_DISCOVERY=1 \
bash scripts/start_appium.sh
```

```bash
APPIUM_PORT=4741 APPIUM_SYSTEM_PORT=8218 \
APPIUM_DEVICE_UDID=emulator-5572 APPIUM_SESSION_DISCOVERY=1 \
bash scripts/start_appium.sh
```

```bash
APPIUM_PORT=4743 APPIUM_SYSTEM_PORT=8219 \
APPIUM_DEVICE_UDID=emulator-5574 APPIUM_SESSION_DISCOVERY=1 \
bash scripts/start_appium.sh
```

也可以在宿主重启后，从项目根目录将Worker5–8服务分别放到独立tmux会话。以下后台启动命令与前面的前台命令二选一，执行前确认服务尚未运行、会话名及端口空闲：

```bash
tmux new-session -d -s rb-worker5-services -n android \
  'bash scripts/start_resumebench_emulator.sh ResumeBench_Full_Worker5_API31 5568 --disable-vulkan'
tmux new-window -t rb-worker5-services -n appium \
  'APPIUM_PORT=4737 APPIUM_SYSTEM_PORT=8216 APPIUM_DEVICE_UDID=emulator-5568 APPIUM_SESSION_DISCOVERY=1 bash scripts/start_appium.sh'
```

```bash
tmux new-session -d -s rb-worker6-services -n android \
  'bash scripts/start_resumebench_emulator.sh ResumeBench_Full_Worker6_API31 5570 --disable-vulkan'
tmux new-window -t rb-worker6-services -n appium \
  'APPIUM_PORT=4739 APPIUM_SYSTEM_PORT=8217 APPIUM_DEVICE_UDID=emulator-5570 APPIUM_SESSION_DISCOVERY=1 bash scripts/start_appium.sh'
```

```bash
tmux new-session -d -s rb-worker7-services -n android \
  'bash scripts/start_resumebench_emulator.sh ResumeBench_Full_Worker7_API31 5572 --disable-vulkan'
tmux new-window -t rb-worker7-services -n appium \
  'APPIUM_PORT=4741 APPIUM_SYSTEM_PORT=8218 APPIUM_DEVICE_UDID=emulator-5572 APPIUM_SESSION_DISCOVERY=1 bash scripts/start_appium.sh'
```

```bash
tmux new-session -d -s rb-worker8-services -n android \
  'bash scripts/start_resumebench_emulator.sh ResumeBench_Full_Worker8_API31 5574 --disable-vulkan'
tmux new-window -t rb-worker8-services -n appium \
  'APPIUM_PORT=4743 APPIUM_SYSTEM_PORT=8219 APPIUM_DEVICE_UDID=emulator-5574 APPIUM_SESSION_DISCOVERY=1 bash scripts/start_appium.sh'
```

模拟器完成启动、对应Appium服务就绪后再启动实验；模型实验应使用另一个独立会话。`tmux ls`可查看会话，`tmux attach -t rb-worker5-services`可查看该套服务终端。


日志分别为 `.runtime/logs/emulator-<AVD>-<port>.log` 和 `.runtime/logs/appium-<port>.log`。正常结束保留 `RESULT_SAVED / needs_recovery=true`，下一trial开始前再恢复；需要维护收尾时，使用该设备当前完整基线执行 `manage_resumebench_environment.py recover`。不要删除journal或改用另一个checkout绕过设备锁。

## 新增Full_Worker7／8验收（2026-09-28）

两套v1完整基线已发布，工程验收通过。各自18App及五组件full创建、177普通／177接管／354两模式离线计划、每套12条完整两模式代表参考、双向隔离及最终full恢复通过。每台公共121、97、40、43、53、198（stable2046、2034、2061、2082、2100、2197）分别执行普通／接管一次，共24/24参考成功，12次接管均VALID且恢复成功，0模型调用。六个代表覆盖Maps路线、Clock、YouTube自动播放设置、Chrome、Translate与Loop，即五组件加Maps路线回归；该范围不等于177实例全量设备重测，也不提升任何GUI Agent成绩。

| 验收项 | Full_Worker7 | Full_Worker8 | 证据 |
| --- | --- | --- | --- |
| 独立可写磁盘、AVD／快照／manifest身份 | 通过，独立v1基线 | 通过，独立v1基线 | 最终审计（仅本地：`artifacts/resumebench-workers78-20260928/acceptance-audit.json`） |
| 18App及五组件严格公共创建 | 5/5通过 | 5/5通过 | Worker7创建（仅本地：`.runtime/environment-baselines/full-worker7-v1.creation/result.json`）、Worker8创建（仅本地：`.runtime/environment-baselines/full-worker8-v1.creation/result.json`） |
| 普通／接管／两模式离线计划 | 177／177／354通过 | 177／177／354通过 | Worker7计划（仅本地：`artifacts/resumebench-workers78-20260928/worker7-offline-plans.json`）、Worker8计划（仅本地：`artifacts/resumebench-workers78-20260928/worker8-offline-plans.json`）；计划不是设备实测成绩 |
| 六个代表任务两模式 | 12/12通过，6次VALID接管及恢复成功 | 12/12通过，6次VALID接管及恢复成功 | Worker7参考（仅本地：`artifacts/resumebench-workers78-20260928/worker7-reference-v1/summary.json`）、Worker8参考（仅本地：`artifacts/resumebench-workers78-20260928/worker8-reference-v1/summary.json`） |
| 双向恢复／会话／网络、重复控制锁隔离 | 通过 | 通过 | 双向隔离（仅本地：`artifacts/resumebench-workers78-20260928/isolation-v1/result.json`） |
| 最终维护full恢复 | 通过，needs_recovery=false | 通过，needs_recovery=false | Worker7恢复（仅本地：`artifacts/resumebench-workers78-20260928/worker7-final-recovery/result.json`）、Worker8恢复（仅本地：`artifacts/resumebench-workers78-20260928/worker8-final-recovery/result.json`） |
| 原六套保护与证据封存 | 通过 | 通过 | 最终审计（仅本地：`artifacts/resumebench-workers78-20260928/acceptance-audit.json`）；保留原基线、配置及历史验收，动态journal正常推进 |
| 模型调用与真实模型成绩 | 0模型调用，模型未测 | 0模型调用，模型未测 | 无模型工程参考不计模型成功率 |

最终采纳范围与证据见Worker7／8报告（仅本地：`artifacts/resumebench-workers78-20260928/REPORT.md`）。新worker不固定绑定Agent；原六套环境的以下历史验收保持原范围。

## 新增Full_Worker5／6验收（2026-09-26）

两套v1完整基线已发布，工程验收通过。每套18App及五组件严格创建，当前默认首场景策略的177普通／177接管／354两模式离线计划，每套12条两模式代表参考，双向恢复／会话／网络隔离与最终full恢复均通过。公共121、97、40、43、53、198（stable2046、2034、2061、2082、2100、2197）覆盖Maps及五组件；最终24条参考全部通过，12次接管均VALID且恢复成功，本轮0模型调用。代表任务参考不等于177实例逐一重测，也不新增真实模型成绩。

| 验收项 | Full_Worker5 | Full_Worker6 | 证据 |
| --- | --- | --- | --- |
| 独立完整基线、五组件严格创建 | v1，5/5通过 | v1，5/5通过 | Worker5创建（仅本地：`.runtime/environment-baselines/full-worker5-v1.creation/result.json`）、Worker6创建（仅本地：`.runtime/environment-baselines/full-worker6-v1.creation/result.json`） |
| 普通／接管／两模式离线计划 | 177／177／354，通过 | 177／177／354，通过 | Worker5计划（仅本地：`artifacts/resumebench-workers56-20260926/worker5-offline-plans.json`）、Worker6计划（仅本地：`artifacts/resumebench-workers56-20260926/worker6-offline-plans.json`） |
| 六个代表任务两模式 | 12/12通过，6次VALID接管 | 12/12通过，6次VALID接管 | Worker5参考（仅本地：`artifacts/resumebench-workers56-20260926/worker5-reference-v1/summary.json`）、Worker6参考（仅本地：`artifacts/resumebench-workers56-20260926/worker6-reference-v1/summary.json`） |
| 双向恢复、会话、网络与设备锁隔离 | 通过 | 通过 | 隔离验证（仅本地：`artifacts/resumebench-workers56-20260926/isolation-v1/result.json`） |
| 最终维护full恢复 | 通过，needs_recovery=false | 通过，needs_recovery=false | Worker5恢复（仅本地：`artifacts/resumebench-workers56-20260926/worker5-final-recovery/result.json`）、Worker6恢复（仅本地：`artifacts/resumebench-workers56-20260926/worker6-final-recovery/result.json`） |
| 源和原四组实验保护、证据封存 | 通过 | 通过 | 最终审计（仅本地：`artifacts/resumebench-workers56-20260926/acceptance-audit.json`） |

从停机Candidate冷复制，两套可写qcow2分别flatten，源文件未改动，新磁盘无backing。初次Worker5离线Translate冷启动被Gemini提示阻挡，原失败保留；随后仅在新设备精确识别Cancel／Got it提示并离线初始化，业务行前后一致，严格冷启动及full创建均通过，全局启动策略和原四台状态未被工程修改。详见本轮报告（仅本地：`artifacts/resumebench-workers56-20260926/REPORT.md`）。原四组正式实验的冻结源码、既有manifest和AVD配置保持；journal随原实验推进，不要求动态journal哈希不变。原Worker1–4的历史验收如下独立保留。

## 新增Full_Worker3／4验收（2026-09-26）

两套v3完整基线已发布，工程验收通过。每套18个App及五组件严格创建、当时177普通＋181接管的历史全场景离线计划、12条代表任务参考、双向恢复／会话／网络隔离和最终full恢复均通过。每套六个代表为公共121、97、40、43、53、198，分别覆盖Maps路线兼容回归、Clock、YouTube自动播放设置、Chrome、Translate与Loop；各执行普通／接管一次。本轮最终采纳24条参考全部通过，12次接管均VALID且任务、恢复成功，0模型调用。24条代表参考不等于当前177实例逐一重测，不增加App、任务数量或真实模型成绩。

| 验收项 | Full_Worker3 | Full_Worker4 | 证据 |
| --- | --- | --- | --- |
| 18App／五组件严格公共创建 | 5/5通过，v3已发布 | 5/5通过，v3已发布 | Worker3创建（仅本地：`.runtime/environment-baselines/full-worker3-v3.creation/result.json`）、Worker4创建（仅本地：`.runtime/environment-baselines/full-worker4-v3.creation/result.json`） |
| 历史全场景计划（177普通＋181接管） | 358次，离线验证通过 | 358次，离线验证通过 | Worker3计划（仅本地：`artifacts/resumebench-additional-environments-20260926/worker3-all-plan-validation-v3.json`）、Worker4计划（仅本地：`artifacts/resumebench-additional-environments-20260926/worker4-all-plan-validation-v3.json`） |
| 五组件与Maps路线代表任务两模式 | 12/12通过，6次VALID接管 | 12/12通过，6次VALID接管 | Worker3参考1（仅本地：`artifacts/resumebench-additional-environments-20260926/worker3-reference-v8/summary.json`）、Worker3参考2（仅本地：`artifacts/resumebench-additional-environments-20260926/worker3-reference-v9/summary.json`）、Worker3参考3（仅本地：`artifacts/resumebench-additional-environments-20260926/worker3-reference-v10/summary.json`）、Worker4参考1（仅本地：`artifacts/resumebench-additional-environments-20260926/worker4-reference-v8/summary.json`）、Worker4参考2（仅本地：`artifacts/resumebench-additional-environments-20260926/worker4-reference-v10/summary.json`） |
| 最终维护full恢复 | 通过，needs_recovery=false | 通过，needs_recovery=false | Worker3恢复（仅本地：`artifacts/resumebench-additional-environments-20260926/worker3-final-recovery/result.json`）、Worker4恢复（仅本地：`artifacts/resumebench-additional-environments-20260926/worker4-final-recovery/result.json`） |
| 新两台双向恢复／会话／网络隔离 | 通过 | 通过 | 双向隔离（仅本地：`artifacts/resumebench-additional-environments-20260926/isolation-v3/result.json`） |
| 四套可写磁盘及旧环境保留 | 四台共24个不同磁盘inode | 原两台manifest/config/journal哈希保持 | 最终审计（仅本地：`artifacts/resumebench-additional-environments-20260926/acceptance-audit.json`） |
| 共享代码离线回归 | 29项基线／启动器通过 | 104项Maps通过 | 基线／启动器日志（仅本地：`artifacts/resumebench-additional-environments-20260926/targeted-offline-tests.log`）、Maps回归（仅本地：`artifacts/resumebench-additional-environments-20260926/maps-home-regression.json`） |
| 准备器定向回归 | Chrome 25项、Clock 39项通过 | YouTube 26项唯一测试最终通过 | Chrome回归（仅本地：`artifacts/resumebench-additional-environments-20260926/chrome-tab-grid-fix/formal-regression.json`）、Clock回归（仅本地：`artifacts/resumebench-additional-environments-20260926/clock-initial-list-fix/formal-regression.json`）、YouTube回归（仅本地：`artifacts/resumebench-additional-environments-20260926/youtube-autoplay-initial-fix/offline-validation.json`） |
| 真实模型成绩 | 本轮未测 | 本轮未测 | 本轮工程验收0模型调用 |

最终审计（仅本地：`artifacts/resumebench-additional-environments-20260926/acceptance-audit.json`）核对24个独立参考恢复代次、2842份不同封存文件及每份文件哈希；两路参考执行重叠735.65秒。新两台最终full恢复及当前journal均通过核对，旧两台manifest、AVD配置与journal保持原状。四台使用各自磁盘、快照、设备与端口；本次增加环境数量，当前目录仍为18App／177实例／181场景。详细过程与采用范围见本轮报告（仅本地：`artifacts/resumebench-additional-environments-20260926/REPORT.md`）。

首次v1创建未发布manifest或快照：Maps正常首页动态搜索提示未被既有首页识别规则接受，Worker3出现截图超时，Worker4出现未知页面失败。兼容修复后曾创建独立v2；后续Translate轻量启动遇到Gemini信息提示，最终在新两台离线UI校准后采用独立v3；Worker3 v1创建失败（仅本地：`.runtime/environment-baselines/full-worker3-v1.creation/result.json`）与Worker4 v1创建失败（仅本地：`.runtime/environment-baselines/full-worker4-v1.creation/result.json`）仍保留失败状态。初次参考计划选择stable task_id 2011时发现缺少维护的reference文件，两个计划均在设备控制前终止，设备操作与模型调用均为0；正式改用现有Maps路线公共121／stable task_id 2046的两模式参考。计划失败记录见Worker3计划失败（仅本地：`artifacts/resumebench-additional-environments-20260926/worker3-reference-plan-failure.json`）、Worker4计划失败（仅本地：`artifacts/resumebench-additional-environments-20260926/worker4-reference-plan-failure.json`）。

两套v2的完整公共创建曾通过，后续Translate轻量启动在取消已知备份提示后出现独立的Gemini信息提示，原启动策略因此未通过；原失败证据保留。新两台先用v2的Clock上下文轻量恢复建立合法干净边界，再离线观察两帧精确提示并分别单次点击Cancel／Got it，完整Saved／History／Cloud业务前后相同且Cloud为空。随后原冷启动策略通过，创建新的v3并据此重验代表任务；旧两台基线与全局启动策略均未改变。校准证据见Worker3校准（仅本地：`artifacts/resumebench-additional-environments-20260926/translate-gemini-calibration/worker3-v3/result.json`）、Worker4校准（仅本地：`artifacts/resumebench-additional-environments-20260926/translate-gemini-calibration/worker4-v3/result.json`）。

Amazon公共35／stable2054未在新两台完成两模式验收：远端商品排序及广告使精确Mead目标未能稳定可见，失败尝试保留；实验性参考滚动改动已撤回并恢复原文件。最终online_v3代表改用现有YouTube自动播放设置公共40／stable2061，其实际通过范围见上表参考与最终审计。这不表示Amazon2054已通过，也不改变18App／177实例目录或完整基线的公共业务契约。见Amazon参考撤回（仅本地：`artifacts/resumebench-additional-environments-20260926/amazon-reference-withdrawal/result.json`）。

Chrome准备器的菜单就绪与标签页清单稳定性修复由25项离线测试及新v3实际参考核验，见Chrome回归（仅本地：`artifacts/resumebench-additional-environments-20260926/chrome-tab-grid-fix/formal-regression.json`）；早期菜单／标签页失败和原源码版本保留。

Clock在初次进入已知Alarm页时曾捕获到空列表，晚到的真实帧保留完整两条原始闹钟；初始准备只对该精确空页面最多等待5秒，受原总期限约束，不重复操作，非空错误库存仍拒绝。39项定向测试通过，见Clock回归（仅本地：`artifacts/resumebench-additional-environments-20260926/clock-initial-list-fix/formal-regression.json`）。

YouTube自动播放初态曾在准备后变化；准备器现先跨至少1秒读取两个稳定帧，以至多两次公开开关操作设定任务原有初值，并在冷启动后重新进入Playback确认持久化，再签发初态证据。26项唯一测试最终通过，测试脚本兼容问题及复验记录保留；原参考、任务、判据和公共ReferenceAgent均未修改。见YouTube回归（仅本地：`artifacts/resumebench-additional-environments-20260926/youtube-autoplay-initial-fix/offline-validation.json`）。

最终参考按审计列出的summary与具体trial分批采纳，每条均绑定新v3基线；旧v2参考不计入本轮24条，不称首轮全过。以下原尝试及未采纳trial保持原状态；失败原因和续验范围见本轮报告。

| 原参考摘要 | 原批状态 | 未采纳trial数 | 其中失败数 |
| --- | --- | ---: | ---: |
| worker3-reference-v2（仅本地：`artifacts/resumebench-additional-environments-20260926/worker3-reference-v2/summary.json`） | FAILED | 5 | 1 |
| worker3-reference-v3（仅本地：`artifacts/resumebench-additional-environments-20260926/worker3-reference-v3/summary.json`） | FAILED | 2 | 1 |
| worker3-reference-v4（仅本地：`artifacts/resumebench-additional-environments-20260926/worker3-reference-v4/summary.json`） | STOPPED | 1 | 1 |
| worker3-reference-v5（仅本地：`artifacts/resumebench-additional-environments-20260926/worker3-reference-v5/summary.json`） | FAILED | 1 | 1 |
| worker3-reference-v6（仅本地：`artifacts/resumebench-additional-environments-20260926/worker3-reference-v6/summary.json`） | STOPPED | 3 | 1 |
| worker3-reference-v8（仅本地：`artifacts/resumebench-additional-environments-20260926/worker3-reference-v8/summary.json`） | FAILED | 1 | 1 |
| worker3-reference-v9（仅本地：`artifacts/resumebench-additional-environments-20260926/worker3-reference-v9/summary.json`） | FAILED | 1 | 1 |
| worker4-reference-v2（仅本地：`artifacts/resumebench-additional-environments-20260926/worker4-reference-v2/summary.json`） | FAILED | 5 | 1 |
| worker4-reference-v3（仅本地：`artifacts/resumebench-additional-environments-20260926/worker4-reference-v3/summary.json`） | FAILED | 1 | 1 |
| worker4-reference-v4（仅本地：`artifacts/resumebench-additional-environments-20260926/worker4-reference-v4/summary.json`） | FAILED | 1 | 1 |
| worker4-reference-v5（仅本地：`artifacts/resumebench-additional-environments-20260926/worker4-reference-v5/summary.json`） | FAILED | 1 | 1 |
| worker4-reference-v6（仅本地：`artifacts/resumebench-additional-environments-20260926/worker4-reference-v6/summary.json`） | FAILED | 1 | 1 |
| worker4-reference-v7（仅本地：`artifacts/resumebench-additional-environments-20260926/worker4-reference-v7/summary.json`） | STOPPED | 1 | 1 |
| worker4-reference-v8（仅本地：`artifacts/resumebench-additional-environments-20260926/worker4-reference-v8/summary.json`） | FAILED | 3 | 1 |

## 本轮证据与适用范围

以下为2026-09-25原Full_Worker1／2全库环境的历史验收登记；本地证据位于 `artifacts/resumebench-full-environments-20260925/`。

| 验收项 | Full_Worker1 | Full_Worker2 | 证据 |
| --- | --- | --- | --- |
| 18个App版本与201实例准入 | 通过 | 通过 | Worker1 manifest（仅本地：`.runtime/environment-baselines/full-worker1-v1.json`）、Worker2 manifest（仅本地：`.runtime/environment-baselines/full-worker2-v1.json`） |
| 五组件公共业务初态、full创建 | 5/5通过 | 5/5通过 | Worker1创建（仅本地：`.runtime/environment-baselines/full-worker1-v1.creation/result.json`）、Worker2创建（仅本地：`.runtime/environment-baselines/full-worker2-v1.creation/result.json`） |
| 五组件代表任务普通／接管路径 | 10/10通过 | 10/10通过 | [Worker1 Clock复核](../../../artifacts/resumebench-full-environments-20260925/worker1-clock-fixed-v1/summary.json)、[Worker1续验](../../../artifacts/resumebench-full-environments-20260925/worker1-reference-continuation-v1/summary.json)、[Worker2参考](../../../artifacts/resumebench-full-environments-20260925/worker2-reference-v1/summary.json) |
| 最终维护full恢复 | 通过，已就绪 | 通过，已就绪 | [Worker1恢复](../../../artifacts/resumebench-full-environments-20260925/worker1-final-recovery/result.json)、[Worker2恢复](../../../artifacts/resumebench-full-environments-20260925/worker2-final-recovery/result.json)；两台 `needs_recovery=false` |
| 独立磁盘、双向恢复／会话／网络隔离 | 通过 | 通过 | [磁盘与契约](../../../artifacts/resumebench-full-environments-20260925/contract-and-disk-equivalence.json)、[正向](../../../artifacts/resumebench-full-environments-20260925/control-isolation.json)、[反向](../../../artifacts/resumebench-full-environments-20260925/reverse-isolation/control-isolation.json) |
| 全库201实例／406次计划 | 通过 | 通过 | [Worker1计划](../../../artifacts/resumebench-full-environments-20260925/worker1-all-plan-validation.json)、[Worker2计划](../../../artifacts/resumebench-full-environments-20260925/worker2-all-plan-validation.json)；仅本地计划验证 |
| 采用范围与封存审计 | 通过 | 通过 | [最终审计](../../../artifacts/resumebench-full-environments-20260925/acceptance-audit.json)：20个独立恢复代次、2090份不同封存文件 |
| 真实模型成绩 | 本轮未测 | 本轮未测 | 本轮环境工程验收0模型调用 |

首次Worker1参考中的Clock接管准备失败单独保留在 `worker1-reference-v1/`：保存标签后首帧遇到弹窗／键盘退出过渡，缺少目标闹钟展开控件；准备器严格拒绝，Agent尚未运行。已增加仅针对此已知不完整帧的有界只读重采集，14项Clock准备器测试通过；不重试UI修改、不放宽业务清单。Clock两模式定向复核2/2已通过。最终20条采纳范围为Worker1续验8条＋修复后Clock2条、Worker2首批10条；10次接管均VALID且恢复成功。首次Clock普通成功不重复计入，原接管准备失败单独保留，不改记为通过；该20条覆盖五组件各一个代表任务的两种模式，并非201实例全量任务重测。宿主回归收据（仅本地：`artifacts/resumebench-full-environments-20260925/regression-results-batch.json`）记录88项既有批测／验收／资格检查、9项全库绑定检查和60项catalog／VLC检查通过。

最终审计核对已采纳20条参考的独立恢复代次和2090份不同封存文件；两路参考执行重叠约542.47秒，两个方向的会话／恢复／网络隔离通过。两台末次维护full恢复均成功，`needs_recovery=false`，已可独立开始下一轮实验。本轮0模型调用。

创建通过说明公共基线符合契约；代表任务参考、全库任务验收和真实模型成绩分别表述。当次环境搭建时的任务目录为18 App／70模板／201实例／205场景；该轮环境搭建不增加任务数量，也不提升历史模型成绩。

此前catalog阶段的源Clock97两模式2/2、副本Clock97／Markor188／Tasks194两模式6/6、4次有效接管及约133.6秒并行重叠仍仅属于旧10App／131实例环境。其8个恢复代次、853份证据与原GPS创建失败记录保留在本地 `artifacts/resumebench-parallel-environment-20260925/REPORT.md` 和 `acceptance-audit.json`，不改写为新全库环境验收。

共享源码和依赖在实验期间冻结，各进程固定模型配置。CPU、内存、磁盘、网络及同账号API配额仍共享；独立设备不保证延迟完全互不影响。本地UI-Voyager共用推理服务时会排队，增加独立服务需分配不同GPU和端口。
