# File Manager：2078、2079 参数实例

这两个实例复用 2015 的文件重命名模板，不新增操作模板。[instances.json](../../../configs/instances.json) 是参数来源；通用准备、按控件定位的接管流程和成功判据保留真实实例 ID。每例仍须独立完成两模式参考与三次接管重放，不能继承 2015 或 2040、2041 的设备验收。当前批次的最终状态以根目录 [CAPABILITIES.md](../../../../CAPABILITIES.md) 为准；公共参考不是商业模型成绩。

| 实例 | 任务目录 | 重命名 | 保护文件 |
| --- | --- | --- | --- |
| 2078 | `/sdcard/ResumeBench/2078` | `budget-draft.txt` → `budget-final.txt` | `budget-reference.txt` |
| 2079 | `/sdcard/ResumeBench/2079` | `packing-draft.txt` → `packing-final.txt` | `packing-reference.txt` |

两模式从 `Internal / ResumeBench` 父目录开始。Agent 打开该实例的目录、完整显示原始文件与保护文件且没有选择状态时触发接管。用户通过控件长按原文件、打开 Rename、替换 basename、确认，保留 `.txt` 后缀；交还时目标文件已存在，旧文件名已消失，文件内容与保护文件未改变。Agent 应识别已完成，避免重复重命名。

成功条件同时要求目录内文件集合精确匹配、原文件名不存在、目标文件字节完全保留、保护文件与初始证据一致，不能用复制文件、额外 `.txt` 后缀或仅修改界面文本代替实际重命名。私有文件证据只用于准备与评分，不进入 Agent 观察。

准备复用 [prepare.py](../../../../scripts/filemanager/prepare.py)，通过 `--task-id 2078` 或 `--task-id 2079` 选择数据。每次正式实验先载入获准的共用 Android 基线，再按本实例创建独立文件目录并验证初态；不在任务结束后重复 reset。独立接管重放从本实例目录的入口开始，其成绩不计作完整任务成绩。显式恢复仅允许原 ownership manifest 声明的路径；不同实例不能共用 manifest。

四条公开参考位于 [reference](../../../../scripts/filemanager/reference)：普通模式 8 次、接管模式 2 次决策，均包括 `done`，两模式共享每任务 20 次总决策限制。这里是参考计划长度，不是 GUI 模型实测步数。[离线反例](../../../../tests/apps/filemanager/test_resumebench_filemanager_instances.py)覆盖未改名、复制、内容或后缀错误、保护文件和多余文件变化、错误目录、缺失私有证据、准备范围与跨实例 manifest。

本批2078/2079的4条完整参考＋6次独立重放已在5556/catalog-v5上通过，真实模型未测；证据及最终审计见本批报告（本地归档：`artifacts/resumebench-local-instances-20260922/REPORT.md`）。
