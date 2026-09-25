# ResumeBench 实验结果

新实验的 `instance_id` 是公共实例编号（当前1–201），`task_id` 是稳定内部 ID；例如实例2的 `task_id` 为2001。两者同时写入新计划、结果和CSV。历史结果保留原编号，重建旧报告不会套用当前映射。详见[实例编号说明](../resumebench/docs/guides/INSTANCE_NUMBERING.md)。

`main.py` 和 `scripts/run_resumebench_batch.py` 的新实验默认保存在本目录。路径始终相对于项目根目录，与启动命令所在的工作目录无关。

目录格式：`<模型名>_<接管模式>_<任务数>tasks_<UTC时间戳>_<随机尾码>/`。

```text
results/
├── README.md
├── qwen_no_takeover_46tasks_<时间戳>_<随机尾码>/
├── qwen_takeover_46tasks_<时间戳>_<随机尾码>/
├── deepseek_no_takeover+takeover_2tasks_<时间戳>_<随机尾码>/
└── no_model_replay_6tasks_<时间戳>_<随机尾码>/
```

- **模型名**取命令中的 `--agent`：`qwen`、`deepseek` 或 `ui_voyager`，默认 `qwen`。具体模型版本以运行记录中的模型元数据为准，目录名不读取 API 密钥或替代模型版本记录。
- **接管模式**使用 `no_takeover`、`takeover`；同批两种模式使用 `no_takeover+takeover`。额外选择 `replay` 时加上 `+replay`。模式按固定顺序命名，与参数顺序无关。
- **任务数**为这次命令实际选择的不同 task ID 数目，不乘以模式数、场景数或重复次数。例如一次实验选择46个不同任务、安排96次试验，仍命名 `46tasks`。
- **时间戳和随机尾码**区分同样配置的多次实验，避免覆盖结果。时间戳使用 UTC；`plan.json`／`summary.json` 保留原始 batch ID。
- 仅做接管重放时使用 `no_model_replay`；`main.py --check-device` 使用 `no_model_check_device`。这两类结果不计模型成绩。

## 批量实验

使用 `scripts/run_resumebench_batch.py` 时，每个命名目录直接包含：

| 文件或目录 | 用途 |
| --- | --- |
| `report.md` | 可直接阅读的总体与分组指标报告 |
| `metrics.json` | 实例成功率、模板等权指标及覆盖、有效接管、恢复率、步数和耗时等结构化指标 |
| `trials.csv` | 每次试验一行，适合表格分析 |
| `summary.json` | 逐任务状态、错误、成绩与原始结果位置 |
| `plan.json`、`events.jsonl` | 批次计划、配置／源码摘要和执行进度 |
| `<trial>/run/results/<run_id>/` | 原始 `result.json`、Agent 轨迹、截图和 XML |
| `<trial>/prepare/`、`environment_restore_before/`、`environment/` | 准备、快照恢复及评分封存证据；具体布局以试验计划为准 |

指定 `--output-dir <目录>` 时，该目录直接作为批次目录，自动命名不再生效；它必须尚不存在。`--validate-only` 和 `--dry-run` 不创建结果目录。

## 单任务入口

使用 `main.py` 时，一次命令的所有选中任务放在同一个命名目录中，任务结果位于其中的 `<run_id>/result.json`。即使只选一个任务，也保留该层结构。其余文件包括 `config.json`、`events.jsonl`、`agent_trace.jsonl`、`observations/` 和 `private/`；是否产生 Agent 轨迹取决于实际是否执行了 Agent 决策。`main.py` 本身不生成批次统一指标，需要汇总时使用批测入口。

为兼容批测子进程，`main.py --output-dir <目录>` 仍把指定目录当作各个 `<run_id>/` 的父目录，不额外嵌套模型命名目录。终端打印的 `run_dir` 是实际结果位置。离线 `--validate-only` 不创建结果目录。

## 历史与工程记录

修改前的默认输出位置是 `artifacts/resumebench-batch/` 与 `LOGFINAL/resumebench/`。2026-09-24 已确认当前运行代码、测试及环境控制文件不再依赖 `LOGFINAL`，将其压缩归档到仅本地的 `.runtime/cleanup-backups/` 后移除根目录原件；归档前逐文件核对大小与 SHA-256，原始记录内容保持不变。备份文件为 `LOGFINAL-20260924T080144Z.tar.gz`，相邻的 `LOGFINAL-20260924T080144Z.manifest.json` 记录校验值和文件清单。需要查看早期结果时可将该备份解压到项目外的临时目录；新实验继续写入 `results/`。

开发报告、设备标定及专用参考／环境资格工具继续使用其工程归档目录或显式 `--output-dir`，见 [artifacts 索引](../artifacts/README.md)。这些工程验证不计入模型成功率。生成的实验数据被 Git 忽略，本说明文件保留在版本管理范围内。
