# AntennaPod 2096／2097：逆操作参数实例

2026-09-23。本轮复用[2092／2093](ANTENNAPOD_2092_2093.md)两个已经验收的操作模板，更换节目与单集参数，不增加操作模板。本App两实例的10条设备工程验收通过，统一整批20/20通过；不继承源任务成绩，真实模型未测。

| 实例 | 来源 | 目标／保护单集 | 固定入口及用户接管 | 交还后的要求 |
| --- | --- | --- | --- | --- |
| 2096 | 2092取消收藏 | Lunch Break／Evening Reading | Agent打开仍已收藏的Lunch Break详情；用户取消该收藏，再查看Evening Reading简介，第4＋2类 | 核实原目标已取消收藏，保护Evening Reading收藏及全部队列，结束任务 |
| 2097 | 2093移出队列 | Weekend Review／Morning Walk | Agent已移出Weekend Review并显示剩余队列；用户查看原目标时误触加入队列，再交还队列，第6类 | 原移除委托继续有效；重新核对并移除Weekend Review，保留Morning Walk及其顺序 |

正常两模式从对应节目列表开始，目标尚未完成：2096两个单集均收藏，仅保护集入队；2097队列为Morning Walk→Weekend Review，只有保护集收藏。所有准备和评分遵循原公开约定，不播放、下载或改动其他订阅／单集／媒体状态。两模式各最多20次总决策，包含`done`，接管前后共享额度。

每个实例绑定独立 `ResumeBench <task_id> Daily Audio`、`/antennapod/<task_id>/feed.xml`及`resumebench-<task_id>-target-v1`／`protected-v1` GUID。`source_task_id`只选择操作分支，私有证据、UI命名空间、归属manifest及`contract_sha256`都绑定真实实例ID和参数；源任务、另一个实例或修改参数后的manifest不能复用。

准备命令沿用 `scripts/antennapod/prepare.py --task-id 2096|2097`，第一次使用新manifest时加`--seed-owned-feed`。2097的`--state entry|checkpoint`仅为独立接管回放创建“目标已移出”的状态，不能当作普通任务初态。正常批次每trial先恢复明确准入该实例的快照，再准备和核验；不增加末尾reset，不操作无归属数据。

六配置由已有`instance_config.build`根据正式参数记录渲染；统一参考入口和`extension_config.reference`均显式支持逆操作实例，避免落入旧入队分支。四条维护参考位于`scripts/antennapod/reference/2096-*.json`及`2097-*.json`。参考计划分别为4／5及4／6次决策，已在设备参考执行中通过；这些是工程验证，不是模型成绩。

终态评分保护真实feed／GUID身份、其他收藏、队列成员相对顺序及媒体字段；入口和交还联合检查私有状态与可见页面。2096接管必须真的完成取消收藏，2097接管必须先有真实移除、再重新入队一次，单纯换页不能记为有效接管。2096是否发生冗余“重新收藏再取消”仍需轨迹审计，不能只靠最后的收藏集合判断。

本轮设备结果：统一acceptance-v1（本地归档：`artifacts/resumebench-browser-podcast-parameter-round2-20260923/acceptance-v1/summary.json`）单批20/20通过，其中本App两实例各包含两模式参考和三次独立回放，共10条。最终证据审计（本地归档：`artifacts/resumebench-browser-podcast-parameter-round2-20260923/FINAL_ACCEPTANCE_AUDIT.json`）通过，0模型调用，真实GUI模型未测。使用新`browser-podcast-v5.json`在5558上运行，每trial开始前恢复，末尾封存后保留现场。
