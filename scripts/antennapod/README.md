# AntennaPod 任务准备

本目录维护 2084（收藏指定单集）和 2085（指定单集入队）的外部准备工具，以及这两种模板的显式参数实例。2088 的目标／保护单集为 `Morning Walk`／`Quick Breakfast`，2089 为 `Evening Wind Down`／`Reading Break`；接管分别沿用查看保护单集、移除刚入队的目标。2088／2089各2条完整参考＋3次独立重放已通过，所属四实例批次20/20通过，真实模型未测。[种子任务契约](../../resumebench/docs/apps/antennapod/ANTENNAPOD_2084_2085.md)及[2088／2089参数实例](../../resumebench/docs/apps/antennapod/ANTENNAPOD_2088_2089.md)说明固定入口和保护项。

- `prepare.py`：校验设备，停止 App 后准备归属明确的测试数据，通过公开控件导航到正常初态或接管重放入口，再独立读库核验。命令行参数包括 `--task-id`、`--device`、`--appium-url`、`--manifest`、`--output-dir`、`--state baseline|entry|checkpoint`；首次创建另加 `--seed-owned-feed`。
- `fixture.py`：带完整业务快照并发保护的 SQLite 事务，创建／复位／清理 manifest 所属节目和单集；不清空 App 或认领同名现有数据。时间戳读取目标模拟器。
- `configuration.py`：维护种子的声明式配置与参考路径生成定义；正式运行配置仍由 `resumebench/configs/` 提供，不在运行时覆盖它。
- `extension_config.py`：新增2092取消收藏与2093移出队列两个操作模板的独立配置生成器；旧种子输出保持。对应准备、评分、37项离线测试及四条两模式debug参考已通过，正式批次与独立接管重放待统一验收，详见[2092／2093契约](../../resumebench/docs/apps/antennapod/ANTENNAPOD_2092_2093.md)。
- `instance_config.py`：从已声明的实例参数渲染六份正式配置；标题参数只影响当前实例，节目 URL、GUID、私有检查、归属 manifest 始终使用真实 task ID。参数、场景或身份改变后不能复用旧实例 manifest。
- `reference/`：两模式各一条公开 GUI 无模型参考轨迹，用于工程验收，不能计为模型成绩。

收藏和队列任务的节目及单集元数据已在准备时离线落库。运行不依赖素材服务、不启用 RSS 更新，也不调整全局代理。普通与接管模式同样最多 20 次总 Agent 决策，包含 `done`；`entry` 和 `checkpoint` 仅供接管重放，不能代替普通初态。

每次正常批处理在任务开始前恢复已验收且明确允许当前 task 的独立基线，再建立新归属 manifest；旧基线不会因为新增实例自动扩展允许范围。单独调试时，已完成任务可在未发生播放／下载或额外数据变更的条件下，用原 manifest 安全复位；超出允许变更范围就必须恢复快照。

本批2086–2089设备验收汇总（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/acceptance-v1/summary.json`）为COMPLETE、单批20/20通过，包含8条完整参考和12次独立重放，每trial独立快照恢复、末尾reset为0；最终审计（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/FINAL_ACCEPTANCE_AUDIT.json`）通过。各App的两实例分别贡献其中10条，模型调用0、真实模型未测；详情见本批报告（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/REPORT.md`）。

2096（Lunch Break／Evening Reading取消收藏）与2097（Weekend Review／Morning Walk移出队列）复用2092／2093模板，使用独立feed／GUID／manifest；实现与离线验证见[实例契约](../../resumebench/docs/apps/antennapod/ANTENNAPOD_2096_2097.md)，本轮设备验收待独立完成，不能继承源任务结果。
