# Loop Notes-only离线输入

2026-09-25 Notes-only新接管标定：

- `loop-add-note-entry.xml`：2161新建Read After Lunch，Question/Notes为空，输入框暴露hint。
- `loop-add-note-handoff.xml`：只增加Notes，Question仍空，仍为未保存Create habit草稿。
- `loop-add-note-provenance.json`：公开XML原始路径与SHA-256；来自2161完整接管参考（prefix3＋resume4），无模型。数据库原对象保持和终态新习惯Notes保存由独立SQLite判据证明，XML不冒充持久化取证。

`additional_note_instances.json` 是2161参数的离线测试副本，正式任务读取 `resumebench/configs/instances.json`。本目录不参与设备准备或Agent运行。
