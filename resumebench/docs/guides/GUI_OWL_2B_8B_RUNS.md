# GUI-Owl 2B／8B 四组独立实验启动

> 2026-10-01 更新：v3 已合入正式仓库，下文保留当时的设备分配与验收记录；新实验命令已改为从正式仓库执行。旧副本归档仅用于追溯，不再作为新实验入口。启动前重新确认设备、端口和模型服务空闲／可用。

核对日期：2026-09-29。仅准备命令，由用户手动启动。两款模型服务、四台模拟器及对应Appium已经在线。两组Claude使用5568／5570，本分配使用另外四台。当时实验读取同一v3副本、正式目录为v2；2026-10-01已合入。不得在这些批次运行期间修改副本源码。

| tmux会话建议 | 模型／模式 | Android | Appium | systemPort | 模型站点 | GPU |
| --- | --- | --- | --- | ---: | --- | --- |
| gui-owl-2b-no-takeover | 2B / no_takeover | emulator-5556 | http://127.0.0.1:4725 | 8210 | http://127.0.0.1:8005/v1 | 0 |
| gui-owl-2b-takeover | 2B / takeover | emulator-5560 | http://127.0.0.1:4729 | 8212 | http://127.0.0.1:8005/v1 | 0 |
| gui-owl-8b-no-takeover | 8B / no_takeover | emulator-5564 | http://127.0.0.1:4733 | 8214 | http://127.0.0.1:8006/v1 | 1 |
| gui-owl-8b-takeover | 8B / takeover | emulator-5566 | http://127.0.0.1:4735 | 8215 | http://127.0.0.1:8006/v1 | 1 |

GPU由已运行的模型服务绑定，客户端无需设置CUDA_VISIBLE_DEVICES。同尺寸两组共用一个模型服务，max_num_seqs=1，请求排队，不会加载第二份权重；不同尺寸分别使用两张GPU。模拟器、Appium及结果目录分开。

在普通SSH终端执行 `tmux new -s 会话名` 创建实验窗口；已有空闲tmux窗口也可复用。每个窗口先执行下方公共设置，再执行自己对应的一条实验命令。每组177次trial，四组合计708次；默认精简结果写回正式项目results，文件夹包含2b／8b和模式。

## 每个实验窗口的公共设置

先进入正式仓库根目录。以下命令固定正式代码的导入路径；`.runtime/` 为仅本地部署资产，新机器须先自行建立。

```bash
export RB_MAIN="$PWD"
# 保持在正式仓库；清除旧副本可能遗留的导入路径
export PYTHONPATH="$RB_MAIN"
export PYTHONUNBUFFERED=1
export GUI_OWL_API_KEY=EMPTY
export GUI_OWL_MAX_TOKENS=2048
export GUI_OWL_TIMEOUT_SECONDS=180
```

## 2B / no_takeover

```bash
GUI_OWL_MODEL=GUI-Owl-1.5-2B-Instruct \
GUI_OWL_BASE_URL=http://127.0.0.1:8005/v1 \
"$RB_MAIN/.runtime/appium-venv/bin/python" -u scripts/run_resumebench_batch.py \
  --all --agent gui_owl --scenario-policy first \
  --device emulator-5556 --appium-url http://127.0.0.1:4725 \
  --environment-baseline "$RB_MAIN/.runtime/environment-baselines/full-worker1-v1.json" \
  --adb "$RB_MAIN/.runtime/android-sdk/platform-tools/adb" \
  --modes no_takeover --repetitions 1 --max-decisions 20 \
  --on-task-error continue \
  --output-dir "$RB_MAIN/results/gui_owl_2b_no_takeover_177tasks_$(date -u +%Y%m%dT%H%M%S%N)"
```

## 2B / takeover

```bash
GUI_OWL_MODEL=GUI-Owl-1.5-2B-Instruct \
GUI_OWL_BASE_URL=http://127.0.0.1:8005/v1 \
"$RB_MAIN/.runtime/appium-venv/bin/python" -u scripts/run_resumebench_batch.py \
  --all --agent gui_owl --scenario-policy first \
  --device emulator-5560 --appium-url http://127.0.0.1:4729 \
  --environment-baseline "$RB_MAIN/.runtime/environment-baselines/full-worker2-v1.json" \
  --adb "$RB_MAIN/.runtime/android-sdk/platform-tools/adb" \
  --modes takeover --repetitions 1 --max-decisions 20 \
  --on-task-error continue \
  --output-dir "$RB_MAIN/results/gui_owl_2b_takeover_177tasks_$(date -u +%Y%m%dT%H%M%S%N)"
```

## 8B / no_takeover

```bash
GUI_OWL_MODEL=GUI-Owl-1.5-8B-Instruct \
GUI_OWL_BASE_URL=http://127.0.0.1:8006/v1 \
"$RB_MAIN/.runtime/appium-venv/bin/python" -u scripts/run_resumebench_batch.py \
  --all --agent gui_owl --scenario-policy first \
  --device emulator-5564 --appium-url http://127.0.0.1:4733 \
  --environment-baseline "$RB_MAIN/.runtime/environment-baselines/full-worker3-v3.json" \
  --adb "$RB_MAIN/.runtime/android-sdk/platform-tools/adb" \
  --modes no_takeover --repetitions 1 --max-decisions 20 \
  --on-task-error continue \
  --output-dir "$RB_MAIN/results/gui_owl_8b_no_takeover_177tasks_$(date -u +%Y%m%dT%H%M%S%N)"
```

## 8B / takeover

```bash
GUI_OWL_MODEL=GUI-Owl-1.5-8B-Instruct \
GUI_OWL_BASE_URL=http://127.0.0.1:8006/v1 \
"$RB_MAIN/.runtime/appium-venv/bin/python" -u scripts/run_resumebench_batch.py \
  --all --agent gui_owl --scenario-policy first \
  --device emulator-5566 --appium-url http://127.0.0.1:4735 \
  --environment-baseline "$RB_MAIN/.runtime/environment-baselines/full-worker4-v3.json" \
  --adb "$RB_MAIN/.runtime/android-sdk/platform-tools/adb" \
  --modes takeover --repetitions 1 --max-decisions 20 \
  --on-task-error continue \
  --output-dir "$RB_MAIN/results/gui_owl_8b_takeover_177tasks_$(date -u +%Y%m%dT%H%M%S%N)"
```

按Ctrl+B再按D离开tmux，使用 `tmux attach -t 会话名` 返回。模型服务已在线，不要重复启动服务或停止其tmux会话。

当前尚存Clock公共准备／评分问题；本命令没有修改相关判据，相关失败需结合可评分覆盖和错误信息报告。`--on-task-error continue` 允许已封存的任务错误后继续；设备恢复或隔离错误仍可能停止批次。统一协议设置及验收边界见[三尺寸评测规范](../agents/GUI_OWL_SCALE_COMPARISON.md)。
