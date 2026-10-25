# 公开控制权与查证完成接口

`handoff_v1` 是面向外部 Agent 的可选公开协议。恢复方法、规划提示词和模型协作仍由外部项目实现；HandoffBench 负责观察采集、设备动作、接管流程、预算和独立评分。

接口定义见 [agent_protocol.py](../../core/agent_protocol.py)，执行入口为 [runner.py](../../core/runner.py) 的 `run_task()`。原有同步接口 `decide(observation, goal, history)` 保持不变。

## 显式启用

外部 Agent 声明：

```python
class MyAgent:
    public_protocol_version = "handoff_v1"
    retain_full_public_history = True  # 可选：请求完整的本任务自身文字动作历史。
```

未声明版本的既有 Agent 不会收到新增通知，其输入、接管触发、完成处理和预算行为不变。未知版本直接拒绝。协议不在 Benchmark 内注册某个恢复算法，也不为该算法提供专用评分。

回调只用于状态交接和计数同步：**不能在回调内调用模型、另行采集设备观察或执行 GUI 动作**。模型决策只发生在 `decide()`；每次调用最多返回一个动作或一个查证完成声明。此接口是执行约定和数据边界，不是对任意本地代码的沙箱。

## 回调与公开数据

各回调均可选；存在时必须可调用。参数均为 `resumebench.core.agent_protocol` 中的数据类。

| 方法 | 参数 | 时机及含义 |
| --- | --- | --- |
| `on_task_start(context)` | `TaskStart(task_id, goal, max_decisions)` | Runner 调用可选 `reset()` 并完成初态检查、公开日期绑定后，在任何决策或接管前发送。`goal` 与随后 `decide()` 的原始公开目标一致。 |
| `on_control_event(event)` | `ControlEvent(kind, observation, decisions_used, max_decisions)` | `kind="suspended"` 在用户接管执行前发送，`observation=None`；`kind="returned"` 仅在接管有效结束且获得新公开观察后发送，观察与下一次 `decide()` 相同。 |
| `on_decision_start(context)` | `DecisionContext(decision_number, decisions_used, decisions_remaining, max_decisions)` | 每次决策扣费前发送。`decisions_used` 不含本次；`decisions_remaining` 包含本次，取全任务与当前阶段可用预算的较小值。 |
| `on_action_result(result)` | `ActionResult(decision_number, success, state_changed=None, satisfied_conditions=())` | Runner 实际执行 GUI 动作后发送成功与否；恢复集成可选地提供 host 验证的状态变化和已满足条件 ID。旧版只传前两个字段即可。`done/fail` 和查证完成不操作设备，因此没有动作执行回调。 |

观察仍仅含 `xml`、`screenshot`、`width`、`height` 中已有的公开字段。专用视觉 Agent 可自行只使用截图。控制权通知不含接管场景名称、接管动作、间隔内截图、任务数据库、私有判据或评分结果。发送给通知的观察与随后决策使用的字典相互隔离，修改通知字典不会修改 Runner 的观察。

通知不会增加决策额度，也不会重置 Agent。任务开始后即触发接管时，可能尚无接管前自身截图；不能用私有初态取证替代。接管前最后一次自身观察可能早于最后一个自身动作的执行结果，图像差异不能全部归因于用户。

无效接管只产生暂停通知，不产生归还通知。仅做初态检查或无模型接管重放时，不调用此协议。

## 查证完成与原任务完成

普通动作仍返回原有动作字典。只有需要结束查证子任务时，返回：

```python
from resumebench.core.agent_protocol import SubtaskCompletion

# 原生模型认为查证已完成；reason 只是模型声明，不是经核验的证据。
return SubtaskCompletion(action={"action": "done", "reason": "Check complete."})

# 或者模型认为无法完成此次查证。
return SubtaskCompletion(action={"action": "fail", "reason": "Unable to inspect."})
```

Runner 只在显式启用协议、有效接管归还后的恢复阶段接受 `scope="verification"`。包装内必须为经过同一设备动作校验器验证的原生 `done` 或 `fail`；其他作用域、GUI 动作或在归还前使用包装均视为无效决策。

有效查证完成会：

- 消耗当前这一次决策；记录原生动作和 `completion_scope="verification"`。
- 不执行 GUI 动作，不伪造 `wait`，不将原任务设为完成或失败。
- 不调用原任务或恢复评分器；在预算允许时进入下一轮新公开观察和决策。

外部协调器可在下一次 `decide()` 内分析查证证据并请求一个本地决策，不能吞掉完成信号后在同一次调用中额外请求另一条本地决策。其云端分析开销由方法单独记录。

交付剩余目标后，本地 Agent 的普通 `{"action": "done"}` 或 `{"action": "fail"}` 仍按原任务结束处理，由 Benchmark 原有判据独立评分。Benchmark 不采信恢复模块自报的任务成功。

## 预算与边界情况

默认全任务共享 30 次决策，接管前、查证过程、查证完成和恢复执行均计入。Runner 是权威计数源；通知不会生成额外额度，也不存在恢复阶段或 EXECUTE/VERIFY 的独立 GUI 决策上限。外部方法若仅支持固定步数，应明确拒绝不兼容的总预算配置。

第 20 步为原任务 `done` 时仍独立评分；第 20 步为查证完成时原任务尚未完成，按预算耗尽结束，不再调用模型。动作执行失败或模型异常保持原有错误分类和预算规则。

原有 Runner 允许前缀阶段的待处理 `done` 后，在仍有额度且满足入口时触发接管。外部协调器必须区分“模型发出完成声明”和“宿主已结束原任务”，不能因先收到 `done` 就拒绝后续合法控制权通知。明确 `fail` 仍立即结束，不补插接管。

回调异常记录为 `agent_error`；暂停回调失败时不执行用户接管。设备动作已失败时，失败通知尽力发送，保留原始 `device_error`，避免通知异常覆盖设备故障。动作执行成功但通知失败时，仍保留已执行动作及其计数。

## 记录与比较口径

采用该协议的结果增加 `public_agent_protocol.version` 与 `subtask_completions`。逐次查证完成同时写入公开动作轨迹和事件记录；原有 `task_success`、`recovery_success`、终态判据及接管有效性规则保持不变。旧结果不会回写新增字段。

显式控制权通知是一项输入条件。报告恢复方法与既有无通知 Agent 的比较时，应同时标明通知协议、模型、原生提示词和历史、共享预算及额外云端调用成本，不能将新增通知视为所有历史基线都已具备的输入。若要单独归因恢复算法的收益，应另设同样获得控制权通知的对照；不能为公平比较而直接改写历史试验。

本接口的离线回归覆盖初态立即接管、待处理完成后接管、查证成功／失败、末步预算、隐私字段隔离、回调错误、设备反馈以及旧 Agent 不启用时的行为。测试见 [test_resumebench_agent_protocol.py](../../../tests/core/test_resumebench_agent_protocol.py)。真实模型流程验收属于外部恢复项目；接口存在不代表恢复效果已经得到验证。
