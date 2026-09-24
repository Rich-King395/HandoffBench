# YouTube 种子任务工具

固定环境为 Android API 31、YouTube `20.10.41`、英文、1080×2400、420 dpi、游客状态。新在线基线启用公开设置 `Accessibility player`，并将 `Hide player controls` 固定为 `Never`，两模式共享这些设置，避免播放器控件在截图/决策期间自动消失。

- `2056`：从首页查找 Blender 的 `Big Buck Bunny 60fps 4K - Official Blender Foundation Short Film`，打开并暂停。接管发生在准确搜索结果可见时，用户打开目标并暂停。
- `2057`：从同一视频已打开、暂停且 `1.00x` 开始，改成 `1.50x` 并保持暂停。接管发生在 `1.50x` 倍速面板，用户临时改回正常速度并关闭面板，交还同一暂停视频。

`prepare.py` 通过 Appium 控件建立初态，不调用模型，不清除 App 数据，不操作登录、点赞、订阅、下载或播放列表。`--state entry` 只用于单独接管重放，不能当作完整任务的起点。每次输出目录必须为空。

```bash
.runtime/appium-venv/bin/python scripts/youtube/prepare.py \
  --task-id 2056 --state baseline \
  --device emulator-5558 --appium-url http://127.0.0.1:4725 \
  --tasks-config resumebench/configs/tasks.json \
  --output-dir artifacts/youtube-2056-prepare
```

输出 `result.json`、`final_state.json`、`preparation-receipt.json`、截图/XML 和仅限 YouTube 的媒体投影。Receipt 是准备凭据，不是账户或数据所有权声明；重复实验仍须从已验收的环境基线恢复。

`ui.py` 保存标定的控件与页面条件。旧服务端菜单布局曾不能提供文字和无障碍描述；准备器会拒绝这种布局，不按像素或不明行号猜测。已标定菜单提供 `Playback speed 1x`、`1.5, `、`1.0, Normal, `，以及选中速度的 `slider_seek_bar` 描述。

私有评分器在设备端过滤媒体会话，只读取本 App 的标题、频道、播放状态和速度。`20.10.41` 已用真实 `1.00x` / `1.50x` 选中滑块与暂停媒体会话互证；此语义不推广到其他版本。`2057` 的入口和交还还要核验同一视频与暂停状态，不能仅凭倍速面板即判接管有效。

`reference/` 是无模型公共 XML 工程轨迹，不是 GUI Agent 成绩。两模式使用相同最多 20 次总决策；当前参考长度分别为 `2056: 6/4`、`2057: 5/8`。搜索定位匹配固定标题、片长、频道前缀，忽略随网络变化的浏览次数；正式接管使用相同固定前缀。实际可用性及工程验收结果以本轮报告为准。

`environment.verify_guest_player_settings(device, directory)` 供在线基线验收调用：它导航公开辅助功能页，只读核验上述两个设置并返回首页，保存每步证据；不修改开关，也不在每次准备时自动修复环境。

`seed_config.py` 仅产生候选配置片段，不能替代设备验收和基线准入，也不会自动修改正式配置。

新增模板 `2060`（搜索 Type=Videos）和 `2061`（Settings → Playback → Autoplay next video=OFF）也使用同一个 `prepare.py` 入口，契约见 [YOUTUBE_2060_2061.md](../../resumebench/docs/apps/youtube/YOUTUBE_2060_2061.md)。`templates_config.py` 输出这两个任务的配置片段；不会修改注册表或自动获得设备验收资格。

2060 初态由准备器明确应用 Type=All；评分通过可逆 UI 读取真正 checked 的 Type，读取器不会选择任何选项或应用筛选。2061 准备器先启用并核验指定自动播放开关，再回 Home，并额外保留 `autoplay_enabled_evidence` 供准备阶段独立审计，避免把基线已关闭当成非平凡任务。任务完成后仍不执行局部 reset。

2060／2061各两模式参考与三次独立接管重放已通过，分别保留v4／v5任务范围并核验当前源码兼容。全部为无模型工程验收，详见本轮报告（本地归档：`artifacts/resumebench-online-templates-20260922/REPORT.md`）。

`instance_config.py` 为参数实例提供严格契约和六份配置渲染；`INSTANCE_RECORDS` 仅是本批注册输入，运行时以 `resumebench/configs/instances.json` 为参数来源。任务、场景、检查、flow、locator、recipe、参考计划和私有证据均使用实例自己的 ID。`2056/2057/2060/2061` 仍保留原目标与初态。

本批实例为 `2066`（同一暂停视频从 `1.00x` 改为 `1.25x`）、`2067`（改为 `2.00x`）、`2068`（同一查询从 Type=All 改为 Playlists，接管临时应用 Channels）、`2069`（Autoplay next video 从 OFF 改为 ON，用户在 OFF 的 Playback 页直接代为开启）。新倍速快捷项曾出现在旧菜单中；选择、媒体会话实际速度和整条任务仍须逐例设备验收，不能从旧实例继承通过状态。

`2069` 准备器在回 Home 前保留 `autoplay_initial_evidence`、`autoplay_initial_check`、`autoplay_initial_enabled=false` 及独立开关检查结果。审计必须重读该 OFF 页面证明；Home 截图本身不能证明开关初态。旧 `2061` 继续准备 ON，并保留旧 `autoplay_enabled_*` 字段。倍速实例的 `--state entry` 仍是仅供独立重放的目标倍速面板，使用自身 `youtube_<id>_checkpoint`，不能替代 `1.00x` 的完整任务初态。两模式参考计划分别保存在 `reference/<id>-<mode>.json`，每条仍共享 20 次总决策预算。
