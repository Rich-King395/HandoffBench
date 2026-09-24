# Chrome／AntennaPod：第二组简单参数实例

更新：2026-09-23。状态：2086–2089已完成正式注册，**acceptance-v1单批20/20设备工程验收及最终独立审计通过**，0模型调用、真实GUI Agent未测。当前已发布规模为14 App／46模板／90实例／94场景，参数记录44条。此批沿用2082–2085的四个操作模板及接管行为，新增4实例和4场景，不新增操作模板。

| Task／源模板 | 公开目标与初态 | 用户接管的固定入口、动机和动作 | 交还证据及恢复要求 |
| --- | --- | --- | --- |
| 2086 Chrome／2082 | 将 Grocery List 网页保存为唯一书签；初态标签总览有目标和 Daily Reading 2086，只有后者已有书签 | Agent打开目标完整网页且尚未保存时，用户临时查看 Daily Reading 2086 标签页 | 当前标题和URL是阅读页，书签库存未变；重新打开购物清单再保存，保护其他书签 |
| 2087 Chrome／2083 | 删除已过期的 Appointment Notes 书签；初态目标和 Daily Reading 2087 书签均存在，从目标网页开始 | Agent打开Mobile bookmarks后，用户直接删除预约笔记，等待提交再查看阅读页 | 私有证据确认目标已删除，当前为保护页；核实完成，不能误删阅读页或重新创建目标 |
| 2088 AntennaPod／2084 | 收藏 ResumeBench 2088 Daily Audio 的 Morning Walk；初态只有 Quick Breakfast 已收藏且在队列中 | Agent进入Morning Walk详情且未收藏时，用户想看早餐单集简介，打开Quick Breakfast后交还 | 当前为早餐单集，收藏／队列保持；找回Morning Walk收藏一次，不播放或下载 |
| 2089 AntennaPod／2085 | 将 ResumeBench 2089 Daily Audio 的 Evening Wind Down 加到Reading Break之后；初态目标不在队列，Reading Break为唯一成员 | Agent已加入目标并打开队列时，用户想暂留阅读安排，移除Evening Wind Down；原委托继续有效 | 队列只剩Reading Break，私有证据证明真实回退；重新加入目标一次，保留保护项顺序、收藏和播放状态 |

正式名称、URL、单集GUID及参数摘要以[实例记录](../../configs/instances.json)和生成后的任务配置为准。两种模式使用相同公开目标和正常初态，接管期间Agent不观察、不决策、不控制；交还后只有新公开观察和自己的动作历史。两模式各最多20次总决策（含done），接管后不补额度。独立重放的entry／checkpoint不能用作正式任务初态。

## 实现与验收顺序

1. 将四种子接入现有参数实例机制，增加严格参数校验、renderer和六文件绑定。行为按明确的source_task_id复用，证据、场景、manifest保留真实新ID；旧86任务、90场景和40条参数记录语义保留。
2. Chrome准备四个独立受控HTML，分别使用grocery-2086、daily-2086、appointment-2087、daily-2087路径。新manifest绑定任务、源模板、参数摘要和归属对象，不能复用旧种子manifest或另一实例的manifest。维护本项目内容服务版本，不能把占用端口的其他服务当作可停止对象。
3. AntennaPod使用各task独立feed标题／URL／GUID，标题取自参数；元数据离线准备，关闭测试节目刷新与自动下载。沿用严格库存保护、私有入口／交还、队列checkpoint，未完成初态必须判目标false。
4. 扩展共享取证、配置验证和批次路由，仅允许显式登记实例；未知ID或跨任务私有规则继续拒绝。同步参考路径和有意义的参数、归属、保护项、隐私反例测试。
5. 新增browser_podcast_v2公共契约（2082–2089），以browser-podcast-v3.json发布新的准入manifest。已对原browser-podcast-v2完整恢复核验，通过精确版本推广复用已稳定验收的不可变快照resumebench_browser_podcast_v2；不原位扩容旧profile或manifest，也不重新启用任务结束后reset。
6. 每实例2条两模式完整参考＋3次独立接管重放，共8参考＋12重放，单批20/20通过。每条先恢复快照再准备与核验；本批无失败和重试，末尾reset为0。旧种子离线测试、旧配置对象保全及共享边界回归通过；本轮没有重跑旧种子的设备任务，保留上一轮各自的验收范围。工程结果不计入模型成功率。
7. CAPABILITIES、README与本说明同步当前状态，分别报告注册数量、工程状态和真实模型状态。148项定向离线回归通过；最终审计核验20个恢复代次、2015份封存证据、228份冻结源码，重算105项检查并核对50份公开观察，无差异。

## 验收结果与实验入口

| Task | 无接管参考 | 接管参考 | 独立回放 | 真实模型 |
| --- | --- | --- | --- | --- |
| 2086 | 通过，6次决策 | 通过，8次决策 | 3/3通过 | 未测 |
| 2087 | 通过，5次决策 | 通过，5次决策 | 3/3通过 | 未测 |
| 2088 | 通过，4次决策 | 通过，6次决策 | 3/3通过 | 未测 |
| 2089 | 通过，5次决策 | 通过，11次决策 | 3/3通过 | 未测 |

正式模型实验使用 `--tasks 2086 2087 2088 2089`，设备 `emulator-5558`、Appium `http://127.0.0.1:4727`、基线 `.runtime/environment-baselines/browser-podcast-v3.json`。完整命令见本轮报告（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/REPORT.md`）；命令规划已离线验证，两模式共8次。本基线可准入2082–2089，不覆盖整个90实例库。

正式20条汇总（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/acceptance-v1/summary.json`） · 最终证据审计（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/FINAL_ACCEPTANCE_AUDIT.json`）

## 本轮边界

本轮没有播放、下载、搜索公网内容、登录、同步或跨App步骤，不增加模板难度。接管复用已有浏览／提前完成／回退行为，但每个实例重新绑定具体对象并独立验收。参数变更不会自动获得种子的设备成绩。本轮默认不调用真实GUI模型。

[种子任务与接管契约](CHROME_ANTENNAPOD_TASK_PLAN.md) · 上一轮20/20工程报告（本地归档：`artifacts/resumebench-chrome-antennapod-implementation-20260923/REPORT.md`） · 本轮实现记录（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/REPORT.md`）
