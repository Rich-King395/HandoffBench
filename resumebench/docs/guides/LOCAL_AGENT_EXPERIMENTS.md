# GUI-Owl 与 UI-Voyager 独立实验

最后核对：2026-09-27。本机启动准备已完成，尚未启动本轮正式任务批次。默认准备方案为 GUI-Owl 接管模式、UI-Voyager 两种模式；可在启动前修改 `--modes`。

## 已准备的资源

| Agent | 模型服务 | GPU | Android设备 | Appium | systemPort | 基线 |
| --- | --- | --- | --- | --- | --- | --- |
| GUI-Owl-1.5-4B-Instruct | http://127.0.0.1:8002/v1 | 0 | emulator-5568 | http://127.0.0.1:4737 | 8216 | full-worker5-v1.json |
| UI-Voyager（Qwen3-VL-4B-Instruct微调） | http://127.0.0.1:8000/v1 | 1 | emulator-5570 | http://127.0.0.1:4739 | 8217 | full-worker6-v1.json |

GUI-Owl 已合入主目录，以下命令使用维护的正式批测入口。2026-09-28 起，本机旧快捷命令 `.runtime/gui-owl/run-worker5.py` 也转到正式入口，保留原模型服务、Worker5 和20步参数；不再执行旧隔离副本，从而使用当前 Maps 等修复。旧隔离副本和实验记录保留。DeepSeek 默认直连／有限重试也已应用到主目录。

两份基线覆盖当前18 App／177有效实例，默认首场景每模式177次。两台本轮完整恢复均通过，journal为`BASELINE_VERIFIED`、`verification_level=full`、`needs_recovery=false`，对应Appium无活动会话。正常批次仍在每次trial前恢复快照并执行任务准备；本次预检不替代这一流程。浏览器／播客内容服务8765健康，设备端口转发由相应任务prepare建立。

GUI-Owl服务沿用GPU0、显存比例0.45、上下文16384、最多1并发请求；UI-Voyager在GPU1使用0.45、8192、最多1并发请求，单图、BF16、eager模式。两者输出上限均2048，协议与采样沿用各适配器。已有闲置PhoneBuddy服务继续驻留GPU1；本轮就绪时GPU0空闲约23.5GiB、GPU1约10.8GiB。这里的分配针对当前两组实验，不据此推断可任意增加同卡模型。

## 启动两组实验

从项目根目录执行，每组使用独立tmux会话。已有模型服务、模拟器和Appium保持运行；不要重复启动同一设备的批次。

第一组创建会话：

```bash
# 先进入包含 main.py 的仓库根目录
tmux new -s rb-gui-owl-takeover
```

进入会话后执行（177次trial）：

```bash
GUI_OWL_BASE_URL=http://127.0.0.1:8002/v1 \
GUI_OWL_MODEL=GUI-Owl-1.5-4B-Instruct \
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py \
  --all --agent gui_owl --scenario-policy first \
  --device emulator-5568 --appium-url http://127.0.0.1:4737 \
  --environment-baseline .runtime/environment-baselines/full-worker5-v1.json \
  --modes takeover --repetitions 1 --max-decisions 20
```

按 `Ctrl+B` 再按 `D` 离开会话，实验继续运行。再创建第二组：

```bash
tmux new -s rb-ui-voyager
```

进入后执行（177实例、354次trial；同一设备内串行执行两种模式）：

```bash
UI_VOYAGER_BASE_URL=http://127.0.0.1:8000/v1 \
UI_VOYAGER_MODEL=UI-Voyager \
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py \
  --all --agent ui_voyager --scenario-policy first \
  --device emulator-5570 --appium-url http://127.0.0.1:4739 \
  --environment-baseline .runtime/environment-baselines/full-worker6-v1.json \
  --modes no_takeover takeover --repetitions 1 --max-decisions 20
```

只测单一模式时将 `--modes` 改为 `no_takeover` 或 `takeover`。GUI Agent 总决策预算为20，接管前后共享。两种模式各自独立恢复初态；接管按固定入口自然触发，不承诺100%触发。启动命令上的接口变量只作用于该进程，无需更改商用模型密钥。

输出使用默认精简格式，分别位于根目录 `results/gui_owl_takeover_177tasks_.../` 与 `results/ui_voyager_no_takeover+takeover_177tasks_.../`。两个目录独立，历史结果不覆盖。

## 服务管理与检查

UI-Voyager模型服务在tmux会话`rb-ui-voyager-server`中运行，它与上述实验会话不同。`tmux attach -t rb-ui-voyager-server`用于查看服务输出；离开用detach，保持服务运行。服务元数据为 `.runtime/ui-voyager-service.json`；GUI-Owl为 `.runtime/gui-owl-service.json`。

可在启动实验前只核验计划：为对应完整命令添加 `--validate-only`。它不调用模型、不控制设备。`/health`和`/v1/models`可检查模型服务，Appium使用`/status`。

本轮43项适配器／CLI检查通过，两模型各一次公共合成截图推理及实际适配器离线重放通过；Worker5与Worker6完整恢复、177／354次运行计划均通过。本轮未执行新的完整GUI任务，不产生新的任务成功率。报告和证据见启动准备报告（仅本地：`artifacts/gui-owl-ui-voyager-preflight-20260927/REPORT.md`）。
