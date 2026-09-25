# Loop 2.3.1 设备夹具

2026-09-23 在开发模拟器 emulator-5558 标定生成。

- `edit_activity.txt`：当前 EditHabitActivity 和紧邻父 ShowHabitActivity 的真实 Android activity 栈，用于严格 ID 绑定与旧栈反例。
- `loop-rename-draft.xml`：Evening Walk 编辑为 Walk 15 Minutes 尚未保存。
- `loop-after-first-back.xml`：丢弃后仍为 Evening Walk 的详情。
- `loop-rename-saved.xml`：保存后为 Walk 15 Minutes 的详情。

这些 UI 页面采于新增两条打卡历史之前，因此截图的 Total 可能为0。正式判据使用完整 SQLite 历史，配置不把旧截图的 Total0 当作改名任务初态。测试通过不等于完成设备工程验收或真实 Agent 评测。

`loop-list-initial.xml` / `.json` 是正式准备器第一次验收的真实 Habits 初态；Appium activity 为 `org.isoron.uhabits/org.isoron.uhabits.MainActivity` 启动别名。来源及原始 XML SHA-256 保存在 JSON 中，测试不依赖 artifacts 路径。

2026-09-24 第二轮固定版本标定补充：

- `loop-selected`：仅 Evening Walk 名称 selected=true，action_mode_bar 的计数1，普通与选择工具栏各有一个 More options。
- `loop-archive-entry-ready`：真实 Archive/Delete 菜单，只暴露菜单、不再暴露目标身份，所以正式触发设在此前的单选状态。
- `loop-archived-ready`：归档后默认活动列表不显示目标，其他习惯可见。
- `loop-unarchive-menu-ready`：取消 Hide archived 后选中原对象，菜单出现 Unarchive；公开参考据此核验归档而不执行它。
- `loop-detail-menu-ready`、`loop-delete-confirm-ready`、`loop-delete-handoff-ready`：目标详情菜单、NO/YES 删除确认、取消后原目标与 Total2。
- 每页附 `.activity.json`；`delete_activity.txt` 来自真实确认框期间的 Android activity 栈，绑定当前 resumed ShowHabitActivity 的 habit/3。

原始来源：`artifacts/resumebench-loop-breezy-round2-20260924/calibration/screens/`。这里只复制稳定公开 XML 和身份取证文本作为离线回归夹具；正式执行不依赖 artifacts。两类 fixture 的旧文件原样保留。

2026-09-25 Notes-only新增输入已统一放入 [recorded_inputs/loop](../../../fixtures/recorded_inputs/loop/README.md)，与对应参数副本一起维护。旧夹具保留原位置。
