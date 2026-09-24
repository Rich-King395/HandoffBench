# Calendar 删除事件参数实例

2048、2049 已作为第二批实例发布，复用 2010 的 `calendar.delete_event_preserve_other.v1` 模板；参数记录位于 `resumebench/configs/instances.json`，由 `scripts/calendar/instance_config.py` 同步生成任务、检查、控件定位、接管流程、场景和恢复配方。本 App 的 4 条两模式参考＋6 次独立接管重放共 10 条设备验收及审计通过，230 项离线回归通过；真实 GUI Agent 未测。详见[第二批指南](../../guides/SECOND_INSTANCE_BATCH.md)。

| 实例 | 删除目标 A | 受保护事件 B | 用户接管保存的备注 |
|---|---|---|---|
| 2048 | ResumeBench cancelled shopping，10:00–10:30 | ResumeBench shopping checklist，14:00–14:30 | Bring the shopping list. |
| 2049 | ResumeBench cancelled appointment，10:00–10:30 | ResumeBench appointment checklist，14:00–14:30 | Bring the appointment papers. |
| 2074 | ResumeBench cancelled pickup，10:00–10:30 | ResumeBench pickup checklist，14:00–14:30 | Bring the pickup checklist. |
| 2075 | ResumeBench cancelled exercise，10:00–10:30 | ResumeBench exercise checklist，14:00–14:30 | Bring the exercise checklist. |

2026-09-22 的 2074、2075 复用同一模板、控件流程和准备器，仅替换标题、用户备注及实例身份。本轮工程验收记录存于 local-instances 工件目录（本地归档：`artifacts/resumebench-local-instances-20260922`）；不得继承 2048、2049 的设备验收或将公开 UI 参考执行当作真实模型成绩。两条新实例均无需新 App、账户或更长决策额度。

两条事件均使用专用 LOCAL `ResumeBench` 日历、Asia/Shanghai 时区、非全天、不重复，初态备注为空。**日期取自恢复后目标 Android 设备的当天**，不使用宿主机日期。旧任务 2010 的固定 2026-09-21 日期和已有 manifest 语义保持兼容。

准备器在创建任何事件前读取目标设备时区及两次 epoch，检查读数顺序和日期未跨午夜，将日期冻结到本次 `fixture_manifest.json` 与准备报告。规则中的 `calendar_device_date` 显式声明 `device_today`；校验参考日期是 2026-09-21，运行时根据私有的冻结设备日期解析 Provider 毫秒时间、详情日期和编辑器日期条件。Provider 里已有的事件不能反过来定义“正确日期”。Prepare 验证和运行预检日期不一致时终止该 trial，避免跨午夜导致的目标漂移。

两模式均从 A、B 同时可见的日程列表开始。接管入口是 **A 的已保存详情**。用户关闭 A、打开 B、编辑并保存备注、重新打开 B 详情后交还。Agent 看不到接管的操作历史，需要识别当前是 B，返回原 A 执行删除；B 的原身份、标题、日期时间以及用户备注必须保留。接管沿用 2010 的 8 个控件操作，不为参数变化增加流程复杂度。

实测保存 B 后，日程列表会重新定位，使较早的 A 移出视口。因此参数实例仅在接管流程的 `schedule_after_save` 中间状态使用专属检查：要求精确的 B 行可见、编辑器已关闭，不要求 A 同时可见。初态的 A、B 同时可见要求、接管入口和终态原身份保护不变。公开参考在关闭交还的 B 详情后点击 `Jump to Today`，恢复完整当天列表，再打开 A；这是恢复后的 Agent 操作，未增加用户接管动作。相关实测 XML 已独立归档于 `tests/fixtures/calendar_instances_schedule/`；旧 2010 规则保持不变。

成功验证绑定预检中的两个原始 Provider ID：A 必须已物理删除或成为原 ID 的删除标记；B 必须仍为原 ID 且核心字段未变。普通模式要求 B 保持初始空备注；接管模式只有完整流程 `VALID` 后才授权精确备注。删除 B、同名重建 B、丢失备注、只改标题、日期不符、在初态直接结束均不能通过。UI 截图或“Delete”点击本身不算任务成功。

维护入口：

- 准备：`scripts/calendar/prepare_calendar_instance.py --task-id <2048|2049|2074|2075>`，复用同一双事件准备器与按原始 ID 清理的 fixture。
- 参数校验和设备日期：`scripts/calendar/instance_contract.py`。
- 动态日期规则：`resumebench/evaluation/apps/calendar_instance_date.py`。
- 公开 UI 参考：`scripts/calendar/reference/<task_id>-no_takeover.json`、`<task_id>-takeover.json`。普通模式 5 次决策、接管模式 8 次决策，均包含最终 `done`；仅使用公开界面控件，不使用私有 Provider 数据执行操作。
- 离线反例：`tests/apps/calendar/test_resumebench_calendar_instances.py`。转换旧录屏结构的合成测试不冒充新增实例设备实测。

每次独立 trial 先加载已验收快照，再创建该实例的两条事件；下一 trial 再次加载快照，因此不依赖上次模型是否成功。不要向 Agent 提供原始 ID、fixture manifest、日期解析证据或接管流程记录。

本次修订来自 v1 中 Calendar 2048 接管保存 B 后的视口差异；原普通模式通过及接管失败记录都保留，普通结果由 v2 重测替代，不重复计入最终集合。Calendar 选取版本见 candidate-v2-config（本地归档：`artifacts/resumebench-second-instance-20260921/candidate-v2-config`），已核对的设备结果见 acceptance-v2（本地归档：`artifacts/resumebench-second-instance-20260921/acceptance-v2/summary.json`）。离线日志见 230 项回归（本地归档：`artifacts/resumebench-second-instance-20260921/calendar-offline-v3.log`）；这不是模型成绩。

本批新增两实例的4条完整参考＋6次独立重放已在5556/catalog-v5上通过，真实模型未测。最终证据与审计见本批报告（本地归档：`artifacts/resumebench-local-instances-20260922/REPORT.md`）。
