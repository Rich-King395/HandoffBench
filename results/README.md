# ResumeBench 实验结果

`main.py` 与 `scripts/run_resumebench_batch.py` 的新模型实验默认保存到项目根目录的 `results/`，每次实验只保留 **5 个结果文件**。需要截图、动作轨迹或详细排错日志时，在运行命令中添加 `--save-details`。

## 目录命名

目录格式为 `<模型名>_<接管模式>_<任务数>tasks_<UTC时间戳>_<随机尾码>/`，与启动命令所在的工作目录无关。

```text
results/
├── README.md
└── phonebuddy_no_takeover+takeover_2tasks_<时间戳>_<随机尾码>/
    ├── plan.json
    ├── summary.json
    ├── metrics.json
    ├── trials.csv
    └── report.md
```

- 模型名取 `--agent`：`qwen`、`deepseek`、`ui_voyager` 或 `phonebuddy`，默认 `qwen`。具体模型版本仍以记录中的 Agent 元数据为准。
- 模式为 `no_takeover`、`takeover` 或 `no_takeover+takeover`；包含 `replay` 时增加对应标记。模式按固定顺序组合。
- 任务数按实际选择的不同实例计算，不乘模式、场景或重复次数。时间戳和随机尾码避免覆盖同配置的重复实验。
- 纯接管重放使用 `no_model_replay`；`main.py --check-device` 使用 `no_model_check_device`，均不计模型成绩。

新结果的 `instance_id` 为公共编号（固定1–201，其中177个当前有效），`task_id` 为稳定内部 ID，例如实例2对应2001。历史结果不套用当前编号映射，见[实例编号说明](../resumebench/docs/guides/INSTANCE_NUMBERING.md)。

## 默认保存内容

| 文件 | 内容 |
| --- | --- |
| `report.md` | 模式、App、接管类型、模板等权成绩、错误、耗时与配对摘要；省略逐任务／逐场景长表 |
| `metrics.json` | 完整分组和配对指标，包括逐任务、逐场景、模板及覆盖；另计终态检查错误及其中保留失败成绩的数量 |
| `trials.csv` | 每次计划试验一行，包含身份、状态、成绩、评分依据、步数、分阶段耗时与关键错误文本 |
| `summary.json` | 每次试验的已验证成绩、失败原因、阶段状态、耗时和环境状态；保留未运行项 |
| `plan.json` | 冻结的任务／场景选择、实例／模板身份、预算、Agent 与来源摘要 |

`main.py` 默认也生成这五个文件，但仍只负责直接任务执行，不自动承担批测的环境恢复和条件准备。批测负责完整外围生命周期。离线 `--validate-only`／`--dry-run` 不创建结果目录。

显式 `--output-dir` 优先于自动命名：批测要求该目录尚不存在；默认简洁输出的 `main.py` 接受新建或空目录。终端给出的结果目录可直接用于查看报告。

## 失败评分与关键错误（2026-09-26）

新收集并验证的成绩记录 `scoring_policy_version=2` 和 `score_basis`。两种运行模式及直接 `main.py`、批测使用同一规则：

- 正常耗尽本次决策预算（默认20步，接管前后共享），或 Agent 主动声明失败，已有确定的失败结果。核对终止原因、预算、阶段计数及接管状态后，即使最后的截图／判据检查出错，仍计入可评分分母且记任务失败；有效接管时恢复也记失败。
- Agent 宣告完成后，仍须通过终态核验才能判定成功。完成时核验不可用，以及执行中的 API／设备错误、准备失败、无效接管，仍分别记录为不可评分；不能只凭计数达到20就改判模型失败。
- 终态检查错误继续计入 `evaluation_errors`；其中保留确定失败成绩的数量另记 `scored_evaluation_errors`，报告给出提示。未触发接管不计入条件恢复率分母。

文件数保持5个。`summary.json` 中保留错误类型、短消息、可用的阶段／错误码，以及 `task_check`／`resume_check` 的名称、状态和简短原因；`trials.csv` 增加 `score_basis`、`scoring_policy_version`、`run_error_type/message`、`task_check_name/status/reason`、`resume_check_status/reason`。准备失败也尽量保留底层 helper 的短原因，便于区分实际准备失败与上层收据校验失败。

错误消息最多2000字符，单条判据原因最多500字符，每棵判据摘要最多12个节点、2层子节点。常见密钥、认证头和 Cookie 脱敏，截图数据与原始 XML 不进入摘要；不为此新增逐任务目录。需要完整定位证据时仍使用 `--save-details`。

历史实验文件保持原样。旧精简记录缺少完整核验依据，不自动根据 `budget_exhausted` 字样补分，也不会恢复已经删除的错误细节。

## 耗时口径

`metrics.json.timings.batch_elapsed_seconds` 按该次实验记录的开始／结束时间计算墙钟总时长。逐次 CSV 与指标均值分别记录：

| 字段 | 范围 |
| --- | --- |
| `total_seconds` | 单次试验的整个生命周期，包括执行和外围开销 |
| `environment_restore_seconds` | 本次任务开始前的环境恢复 |
| `preparation_seconds` | 当前任务的条件准备 |
| `agent_seconds` | Agent 的截图、模型决策、动作与等待；排除初态检查、评估检查和用户接管 |
| `takeover_seconds` | 同步用户接管流程 |
| `run_seconds` | Runner 全程，保留原 `seconds` 口径，包含预检、执行、接管及评估 |

这些字段均不是纯模型推理延迟。各均值附实际样本数；历史数据或未执行阶段没有计时就保持 `null`，CSV 留空，不补零。直接运行 `main.py` 未执行环境恢复／准备时，相应计时为空。阶段覆盖范围不同，不将上述六列相加当成总耗时。

## 保留详细证据

在原命令末尾添加 `--save-details`，即可保留完整运行布局，包括 `events.jsonl`、每个 trial 的准备／恢复日志，以及 `result.json`、`config.json`、Agent 轨迹、截图、XML 和私有评估证据。此时批测仍生成统一指标；直接 `main.py` 保留原来的 `<run_id>/` 布局，显式输出目录作为这些运行目录的父目录。

`main.py --check-device`、`main.py --replay-takeover` 和专用工程验收工具继续保留详细工程证据；批测重放需要原始证据时也应添加 `--save-details`。工程结果不计入模型成功率。

默认模式在 `.runtime/result-work/<独立运行标识>/` 临时生成原始证据。只有成绩／错误核验完成、五个结果文件可靠写入，并完成适用的环境 journal 紧凑封存转换后，才回收该试验的临时证据；不会将全部截图日志另移到永久归档。保留的摘要可重算指标，但不能重新检查已删除的原始截图。

如果持久化失败、控制进程未结束或中断证据尚未封存，相关临时目录可能保留，用于后续恢复；不要手动清空正在使用的 `.runtime/result-work/`。未使用快照的旧 prepare/run/cleanup 路径将仍需复用的归属映射保存到 `.runtime/fixture-manifests/<batch_id>.json`，可供下次 `--fixture-manifests` 使用；其依赖的必要 ownership 文件可能仍位于 `.runtime/result-work/`，用于重复实验，不随截图日志删除。

## 历史与工程记录

修改前的默认输出位置是 `artifacts/resumebench-batch/` 与 `LOGFINAL/resumebench/`。2026-09-24 已确认当前运行代码、测试及环境控制文件不再依赖 `LOGFINAL`，将其压缩归档到仅本地的 `.runtime/cleanup-backups/` 后移除根目录原件；归档前逐文件核对大小与 SHA-256，原始记录内容保持不变。备份文件为 `LOGFINAL-20260924T080144Z.tar.gz`，相邻的 `LOGFINAL-20260924T080144Z.manifest.json` 记录校验值和文件清单。需要查看早期结果时可将该备份解压到项目外的临时目录；新实验继续写入 `results/`。

开发报告、设备标定及专用参考／环境资格工具继续使用其工程归档目录或显式 `--output-dir`，见 [artifacts 索引](../artifacts/README.md)。这些工程验证不计入模型成功率。生成的实验数据被 Git 忽略，本说明文件保留在版本管理范围内。

2026-09-26目录已移除24个实例。已有201实例实验不回写、不重新编号；新实验的`--all`为177例，计划冻结配置、编号和退役记录。比较新旧成绩时应使用相同任务／场景交集，不能直接拼接两种全库分母。
