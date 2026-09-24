# Calendar 日程视口回归证据

本目录是 Calendar 2048 的实测公开 XML 副本，离线测试不读取动态运行目录。

- `before.xml`：保存受保护事件 B 备注后的日程列表，只有 B 在视口中。
- `jump-today.xml`：点击 `Jump to Today` 后，A、B 同时可见。
- `open-B.xml`：从完整当天列表打开含用户备注的 B 详情。
- `close-B.xml`：关闭 B 后仍保留完整当天列表。

设备是 emulator-5556，设备当天为 2026-09-20，时区 Asia/Shanghai；文件完整性见 `manifest.json`。原始标定归档于本轮工程材料 `calendar-scroll-calibration`。这些录制只证明所述界面转移，不代表完整任务验收或模型成绩。2049 的同构反例通过替换任务标题和备注生成并明确视为合成测试；测试中的时钟绑定由离线夹具构造。
