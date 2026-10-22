# 实验与开发指南

[English](BATCH.md) | **简体中文** · [返回首页](../../../README.zh-CN.md) · [环境配置](CLEAN_INSTALL.zh-CN.md)

> **文档预览**：本分支仅包含文档，指南描述待发布的源码版本；当前代码见 [main](https://github.com/Rich-King395/ResumeBench/tree/main)。

批测前先完成[单任务两模式运行](CLEAN_INSTALL.zh-CN.md#5-单任务两模式运行)。以下命令在仓库根目录运行，`DEVICE`、`ADB_PATH`、`APPIUM_URL`、`BASELINE` 均指向自己的已验证环境。

## 任务、场景与次数

| 参数 | 含义 |
| --- | --- |
| `--tasks 2` | 公共实例编号，此处为 Clock |
| `--task-id-space legacy --tasks 2001` | 使用稳定任务 ID，选择同一个实例 |
| `--all` | 全部 200 个有效任务实例 |
| `--modes no_takeover` | 没有用户接管的原任务 |
| `--modes takeover` | 用户接管后由原 Agent 继续，不加入 Harness 辅助 |
| `--scenario-policy first` | 每个任务的首个注册接管场景，默认策略 |
| `--scenario-policy all` | 包含全部已注册接管场景 |
| `--repetitions N` | 每条试验重复 N 次 |

当前覆盖 18 个 App、**200 个有效实例、204 个已注册接管场景**。公共编号范围为 1–224，其中 24 个已退役，编号空缺有意保留。

| 全量选择，重复 1 次 | 试验数 |
| --- | ---: |
| 仅 `no_takeover` | 200 |
| `takeover`，首个场景 | 200 |
| 两模式，首个场景 | 400 |
| 两模式，全部场景 | 404 |

五类接管为：浏览与页面切换、部分完成任务、完全完成任务、补充或修改其他信息、撤销或丢失已有进展。一个场景可能带多个标签，各类计数不能直接相加作为独立场景数。

## 运行全量基线

使用自己创建并通过验证的 **`full_suite_v6`** 基线。保留 `--dry-run` 检查计划，确认后移除该参数开始运行：

```bash
python scripts/run_resumebench_batch.py \
  --all --agent phonebuddy --modes no_takeover takeover \
  --scenario-policy first --repetitions 1 --max-decisions 30 \
  --device "$DEVICE" --adb "$ADB_PATH" --appium-url "$APPIUM_URL" \
  --environment-baseline "$BASELINE" --environment-verification light \
  --on-task-error continue --output-dir results/phonebuddy-baseline \
  --dry-run
```

切换模型时修改 `--agent` 与结果目录。`--max-decisions N` 接受正整数，默认 30；接管前后共用这份预算，用户接管操作不消耗或重置额度。

使用基线时，`--on-task-error continue` 在任务错误安全封存后继续下一条；`stop` 则停止批次。两者都不会重试失败任务。在线内容与 API 可用性仍可能随外部服务变化。

## 并行实验

每个 Worker 分别分配以下资源：

| 资源 | 隔离要求 |
| --- | --- |
| 模拟器 | 独立 AVD 数据目录与设备 serial |
| Appium | 独立服务端口、UiAutomator2 `systemPort`，绑定对应设备 |
| 基线 | 属于该 Worker 的 manifest 与快照 |
| 本地模型服务 | 需要独立推理时使用独立端点／进程，启动前预留显存 |
| 输出 | 独立结果目录，以及终端或 tmux 会话 |

比较组应保持 App 版本、任务数据、显示参数、语言、时间策略与基线 profile 一致。复用 Worker 前检查设备锁和活动会话；独立 API 客户端仍可能共享同一服务商额度。

长时间运行可先执行 `tmux new -s baseline-demo`，在会话内运行已检查的批测命令；按 `Ctrl-b d` 脱离，使用 `tmux attach -t baseline-demo` 返回。新增并行会话前先完成资源分配。

## 查看结果

| 文件 | 用途 |
| --- | --- |
| `report.md` | 可读的进度与指标 |
| `summary.json` | 各条试验结果与批次状态 |
| `metrics.json` | Benchmark 汇总指标 |
| `plan.json` | 任务选择、参数与源码指纹 |

默认输出位于 `results/`，可用 `--output-dir` 指定新目录；需要逐条详细证据时添加 `--save-details`。结果目录与原始截图留在本机。

分别检查任务结果、接管有效性、准备／API／设备错误和评分状态。未触发接管不属于有效恢复试验；不可评分也不能直接视为模型失败。报告筛选后的子集指标时保留原始记录。

## 开发与验证

| 修改方向 | 开始位置 |
| --- | --- |
| 任务实例／接管场景 | [任务配置](https://github.com/Rich-King395/ResumeBench/tree/main/resumebench/configs)、[任务验收](https://github.com/Rich-King395/ResumeBench/blob/main/resumebench/docs/guides/TASK_ACCEPTANCE.md) |
| App 准备与 fixture | [准备脚本](https://github.com/Rich-King395/ResumeBench/blob/main/scripts/README.md)、[App 指南](https://github.com/Rich-King395/ResumeBench/tree/main/resumebench/docs/apps) |
| 模型适配 | [Agent 适配器](https://github.com/Rich-King395/ResumeBench/tree/main/resumebench/agents)、[模型客户端](https://github.com/Rich-King395/ResumeBench/tree/main/resumebench/models) |
| 恢复方法 | 独立的 [HandoffHarness 仓库](https://github.com/Rich-King395/HandoffRecovery/tree/docs-preview) |

扩展任务时保留稳定 ID，公共编号在末尾追加、不复用退役编号，补齐准备、接管、评分与参考验证。接入模型时记录请求／图片／坐标格式、解析、错误与历史策略，保留必要的原生协议。

按 **离线测试 → 单任务两模式 smoke → 小批量 → 全量** 的顺序验证。开发时运行受影响的测试，发布前执行完整离线检查：

```bash
python main.py --mode no_takeover --start-id 2 --end-id 2 --validate-only
python main.py --mode takeover --scenario clock_2001_label_alarm --validate-only
python -m unittest discover -s tests -t . -p 'test_resumebench_*.py'
```

保留共享预算记账，Benchmark 评分与 Harness 指标独立。可分享的测试输入放在维护中的测试目录；凭据、下载模型、个人指导和实验产物不进入公开源码，详见[公开分发边界](../../../PUBLIC_RELEASE.md)。
