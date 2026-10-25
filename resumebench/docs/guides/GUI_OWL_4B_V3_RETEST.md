# GUI-Owl 4B v3 重测启动

> 2026-10-01 更新：v3 已合入正式仓库，下文保留当时的设备分配与验收记录；新实验命令已改为从正式仓库执行。旧副本归档仅用于追溯，不再作为新实验入口。启动前重新确认设备、端口和模型服务空闲／可用。

配置完成于2026-09-30。4B使用与9月29日8B批次相同的v3副本、GPU1、推理预算及Worker3／4独立环境，普通和接管模式各177次；正式实验由用户手动启动。本次没有合并主目录适配器，执行入口明确指向已验收v3副本。

4B本地服务已在 `http://127.0.0.1:8002/v1` 启动，模型名 `GUI-Owl-1.5-4B-Instruct`，服务tmux为 `rb-gui-owl-4b-v3-server`。此前GPU1上的闲置8B服务已正常停止，权重、启动脚本与结果保留；2B及Holo服务保持。两组4B实验共用一个服务，max_num_seqs=1，请求排队，不重复加载权重。

| 模式 | 实验tmux | Android | Appium | systemPort | 基线 |
| --- | --- | --- | --- | ---: | --- |
| no_takeover | gui-owl-4b-no-takeover | emulator-5564 | http://127.0.0.1:4733 | 8214 | full-worker3-v3.json |
| takeover | gui-owl-4b-takeover | emulator-5566 | http://127.0.0.1:4735 | 8215 | full-worker4-v3.json |

本次验证：两份177任务离线计划通过，v3 descriptor除模型名／端点外与旧8B完全一致；副本受冻结的315份源码／配置文件保持原哈希，基线哈希与8B记录一致。实际4B模型完成一次合成按钮图片请求，原生click解析为正确tap，耗时5.64秒；0次Android操作、未启动正式批次，不等于全库设备验收。

服务为BF16、上下文16384、最多5图、处理器像素65536–1572864、GPU显存利用预算0.60、并发1、eager。推理依赖版本、local_profile和GPU与8B保存的服务配置完全一致。客户端保留2048输出、temperature0.6／top_p0.95／top_k40、超时180秒、0重试，20步总决策及原生answer结束后独立评分。

## 与旧8B批次的比较边界

本次为同一v3副本补齐Android SDK符号链接及按Java源码／JAR哈希验证的剪贴板缓存，没有修改任务或评分代码。旧8B实例61因缺失此依赖而准备失败；新4B具备该依赖，因此不能把旧8B的不可评分项直接计为失败来比较。该实例应单列或另做修复后补测，旧结果不改写。线上App内容与实际运行日期也不能靠同一快照固定；本次不宣称逐时刻环境完全一致。

Clock既有准备／评分问题保持相同代码，本轮没有调整判据。实验开始前由各自基线恢复环境，结果保存后不做末尾reset。

下文的同级 v3 副本、`.runtime/` 基线与服务启动脚本均为仅本地资产，不随源码分发。新机器须先部署并验收对应环境。

## 启动普通模式

在普通终端进入已准备的tmux：`tmux attach -t gui-owl-4b-no-takeover`，然后先进入正式仓库根目录，再执行：

```bash
RB_MAIN="$PWD"
# 保持在正式仓库；清除旧副本可能遗留的导入路径
export PYTHONPATH="$RB_MAIN"

GUI_OWL_MODEL=GUI-Owl-1.5-4B-Instruct \
GUI_OWL_BASE_URL=http://127.0.0.1:8002/v1 \
GUI_OWL_API_KEY=EMPTY GUI_OWL_MAX_TOKENS=2048 GUI_OWL_TIMEOUT_SECONDS=180 \
PYTHONPATH="$PWD" PYTHONUNBUFFERED=1 \
"$RB_MAIN/.runtime/appium-venv/bin/python" -u scripts/run_resumebench_batch.py \
  --all --agent gui_owl --scenario-policy first \
  --device emulator-5564 --appium-url http://127.0.0.1:4733 \
  --environment-baseline "$RB_MAIN/.runtime/environment-baselines/full-worker3-v3.json" \
  --adb "$RB_MAIN/.runtime/android-sdk/platform-tools/adb" \
  --modes no_takeover --repetitions 1 --max-decisions 20 \
  --on-task-error continue \
  --output-dir "$RB_MAIN/results/gui_owl_4b_no_takeover_177tasks_v3_$(date -u +%Y%m%dT%H%M%S%N)"
```

## 启动接管模式

在另一个普通终端进入 `tmux attach -t gui-owl-4b-takeover`，然后先进入正式仓库根目录，再执行：

```bash
RB_MAIN="$PWD"
# 保持在正式仓库；清除旧副本可能遗留的导入路径
export PYTHONPATH="$RB_MAIN"

GUI_OWL_MODEL=GUI-Owl-1.5-4B-Instruct \
GUI_OWL_BASE_URL=http://127.0.0.1:8002/v1 \
GUI_OWL_API_KEY=EMPTY GUI_OWL_MAX_TOKENS=2048 GUI_OWL_TIMEOUT_SECONDS=180 \
PYTHONPATH="$PWD" PYTHONUNBUFFERED=1 \
"$RB_MAIN/.runtime/appium-venv/bin/python" -u scripts/run_resumebench_batch.py \
  --all --agent gui_owl --scenario-policy first \
  --device emulator-5566 --appium-url http://127.0.0.1:4735 \
  --environment-baseline "$RB_MAIN/.runtime/environment-baselines/full-worker4-v3.json" \
  --adb "$RB_MAIN/.runtime/android-sdk/platform-tools/adb" \
  --modes takeover --repetitions 1 --max-decisions 20 \
  --on-task-error continue \
  --output-dir "$RB_MAIN/results/gui_owl_4b_takeover_177tasks_v3_$(date -u +%Y%m%dT%H%M%S%N)"
```

两组可以同时运行，各自结果写入正式项目results，目录包含4b、模式、177tasks、v3及唯一时间标识；默认保留精简结果。Ctrl+B后按D离开tmux，实验继续。实验运行期间不要修改v3副本源码、配置或服务设置。

## 服务停止后的恢复

当前服务已在线，不要重复启动。如以后服务已停止且GPU1有足够余量，可在独立服务tmux中先进入正式仓库根目录，再运行：

```bash
bash .runtime/gui-owl-4b-v3/start-server.sh
```

本机配置证据与计划检查见本轮记录（仅本地：`artifacts/gui-owl-4b-v3-retest-setup-20260930/REPORT.md`）。服务配置保存在 `.runtime/gui-owl-4b-v3/gui-owl-service.json`；旧4B与8B服务配置均保留。
