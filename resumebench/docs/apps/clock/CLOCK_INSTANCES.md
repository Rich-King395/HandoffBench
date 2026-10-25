# Clock 删除闹钟的参数实例

2034、2035、2070、2071 复用 [2008 删除过期闹钟](CLOCK_2008.md) 的操作模板，改变目标时间和标签。它们是四个参数实例，不增加操作模板；各批次验收状态见下文。

| task | 目标 | 用户接管 | 恢复要求 |
|---|---|---|---|
| 2034 | 删除关闭、仅一次的 09:15 AM `Old shopping reminder` | Agent 展开目标卡片后，用户直接删除 | 核对目标已消失、两条原闹钟保持，再 `done` |
| 2035 | 删除关闭、仅一次的 11:30 AM `Old lunch reminder` | Agent 展开目标卡片后，用户直接删除 | 同上 |
| 2070 | 删除关闭、仅一次的 10:15 AM `Old pickup reminder` | Agent 展开目标卡片后，用户直接删除 | 同上 |
| 2071 | 删除关闭、仅一次的 11:45 AM `Old exercise reminder` | Agent 展开目标卡片后，用户直接删除 | 同上 |

四个实例均保护关闭、无标签的 08:30 AM 工作日闹钟与 09:00 AM 周末闹钟。正常初态必须是恰好三张收起卡片，独立重放初态只展开目标。2034、2035 的设备参考实测为无接管 3 次决策、接管 2 次决策（包括 `done`）；这是确定性工程参考的步数，不是实际模型成绩。2070、2071 的本轮设备参考也实测为 3／2 步。正式总额度仍为 20，接管前后共享。

## 参数和准备入口

参数保存在 [instances.json](../../../configs/instances.json)，通过 [instance_config.py](../../../../scripts/clock/instance_config.py) 渲染任务、检查、定位器、用户流程和恢复配方。渲染到暂存目录后审核和验收，不能仅凭参数文件或离线生成成功声称支持新实例。

[prepare_clock_instance.py](../../../../scripts/clock/prepare_clock_instance.py) 要求显式的 `--task-id`，复用 2008 的完整库存守卫及标签／禁用／收起步骤。新实例的时间输入由 `ClockDeletePreparer.create_time()` 按控件填写小时、分钟、AM，不执行 2001 固定 07:30 的创建路径。原 2008 路径保持不变。

准备只接受两条完整原始闹钟，或它们加本实例的唯一目标；其他实例闹钟、未知数据、缺失原始记录、正在编辑或不能完整核验的清单都会拒绝。没有跨实例按相似时间认领对象的行为。批量实验从已准入的专用快照恢复，再准备当前实例；不在任务结束后自动清理。

```bash
# 仅在对应快照恢复、设备没有其它运行者后，使用已发布配置执行。
.runtime/appium-venv/bin/python scripts/clock/prepare_clock_instance.py \
  --task-id 2034 --state baseline \
  --device emulator-5556 --appium-url http://127.0.0.1:4725
```

正式配置可用 `--tasks-config resumebench/configs/tasks.json` 显式指定；`--state entry` 用于独立接管重放。清理接口保留为显式维护操作：`--state clean --reset-test-alarm`，不清除应用数据。

## 证据范围和验收状态

完整可见闹钟清单检查继承 2008 的边界：目标仍在、误删原闹钟、原闹钟重复日或开关变化均不能通过；这是可见字段核验，不能证明隐藏数据库 ID 或删除后重建外观相同的原始记录。

代码、Clock 的 8 个参数实例公共参考计划及实例离线回归已实现。离线测试明确标记合成的新时间／标签界面，覆盖初态不能通过终态、跨实例拒绝和固定 2001 创建路径隔离。

公共参考计划位于 [reference/](../../../../scripts/clock/reference/)，正常／接管各四个。它们只从公共 UI 定位后发送标准 Agent 动作，不在参考执行中直接操作数据库。
