# 实例编号

命令与[当前任务清单](../../../CAPABILITIES.md#任务清单)使用固定编号 **1–224** 中的200个有效公共实例编号。24个退役编号保留空缺，见[退役记录](../../configs/retired_instances.json)。编号按此次调整时 `tasks.json` 的既有顺序固定，由 [instance_ids.json](../../configs/instance_ids.json) 保存；筛选、按 App 分组或重排配置不改变编号。已新增202／203（Maps单位回退）及204–210（Gallery接管）；已新增211–217（Chrome接管）；已新增218–224（Breezy接管）；以后新增实例从225继续，已有编号不复用。

| 公共实例编号 `instance_id` | 稳定内部 ID `task_id` | 对应实例 |
| ---: | ---: | --- |
| 1 | 157 | Maps：Golden Gate Bridge 驾车路线 |
| 2 | 2001 | Clock：创建工作日 7:30 AM 闹钟 |
| 157 | 2118 | Loop：参数化创建习惯 |
| 201 | 2200 | Loop：创建习惯并保留用户补充说明 |
| 202 | 2201 | Maps：Kilometers目标被用户回退为Miles |
| 203 | 2202 | Maps：Miles目标被用户回退为Kilometers |

此调整只规范选择和展示。任务内容、场景名、fixture目录、准备器参数、参考计划及恢复基线中的 `task_id` 保持原值；已有实验报告、封存证据和快照不改写。当前实例、模板、场景数量为 **200／70／204**；固定映射包含224个历史身份，其中24个已退役。

## 命令

单任务主入口的 `--start-id`／`--end-id`、批处理及工程验收入口的 `--tasks` 默认接受公共编号。下例只做离线校验，不操作设备或调用模型：

```bash
# 公共实例2：Clock；等价于旧任务2001。
.runtime/appium-venv/bin/python main.py \
  --mode no_takeover --start-id 2 --end-id 2 --validate-only

# 公共实例1与2：Maps和Clock。
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py \
  --tasks 1 2 --agent qwen --device emulator-5556 \
  --environment-baseline .runtime/environment-baselines/catalog-v13.json \
  --modes no_takeover --max-decisions 20 --validate-only

# 兼容旧任务编号，含有真实歧义的旧157必须显式指定legacy。
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py \
  --task-id-space legacy --tasks 157 2001 --agent qwen --device emulator-5556 \
  --environment-baseline .runtime/environment-baselines/catalog-v13.json \
  --modes no_takeover --max-decisions 20 --validate-only
```

完成对应设备／初态准备后，去掉 `--validate-only` 才会执行。单任务入口仍不自动准备 fixture；批处理按配方先恢复快照和准备数据。基线准入范围保持原样：公共编号先转换成稳定 ID 后再核对，不会因重新编号使一个分区接纳全库任务。

不能混用两个编号空间，也不会按数值大小猜测：默认 `157` 是 Loop 的公共实例157；`--task-id-space legacy --tasks 157` 才是 Maps。未知公共编号会报错。自定义任务库可选择已映射实例；未分配公共编号的任务使用 `legacy`，不会临时从1编号。

场景参数保持原名，例如 Clock实例2仍选择 `--scenario clock_2001_label_alarm`。准备器的 `--task-id` 和参考路径 JSON 内的 `task_id` 仍是稳定 ID；它们不使用公共编号。

显式选择退役公共编号或旧稳定ID（包括同起止单例及场景）会报 `retired`。范围选择会跳过空缺；`--all`只选择当前200例。底层生成器也拒绝重新注册退役实例；历史身份查询仍可解析原编号与模板。

## 结果与维护

新计划、结果与CSV同时记录公共 `instance_id` 和稳定 `task_id`，并记录编号版本；编号映射及退役记录均纳入来源哈希。汇总使用计划冻结的编号，不把当前映射套在旧计划上。历史计划没有公共编号时，继续按原 ID 展示。

新增任务时，在映射末尾增加唯一公共编号，同步能力清单。已有映射不得按旧ID重新排序：本次配置顺序并非旧ID的数值顺序。底层参数实例生成与绑定仍使用稳定ID，不改写旧fixture或旧基线manifest。
