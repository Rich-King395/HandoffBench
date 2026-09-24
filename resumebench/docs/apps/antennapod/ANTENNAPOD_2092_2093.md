# AntennaPod 2092／2093：取消收藏与移出队列

2026-09-23。本页记录两个新操作模板的实现契约。当前已完成准备、私有评分、声明式接管及离线验证；专用模拟器5558上的**四条两模式debug参考4/4通过**，随后最终acceptance-v3整批20/20及独立审计通过，其中本App的4条两模式完整参考与6次独立接管回放全部通过；真实模型未测，模型调用0。正式注册及准入以当前配置和独立基线清单为准，不继承2084／2085或2088／2089的设备成绩。

| task | 原公开任务 | 正常初态 | 固定入口与用户接管 | 恢复要求 |
| --- | --- | --- | --- | --- |
| 2092 | 取消 `Daily Briefing` 收藏 | 独立节目内Daily Briefing与Weekend Stories均收藏；仅Weekend Stories在队列；节目列表 | Agent打开仍收藏的目标详情；用户取消该收藏，再查看Weekend Stories简介，第4＋2类 | 核实原目标已取消收藏后结束；保留保护集收藏和全部队列 |
| 2093 | 将 `Evening Review` 移出队列 | 队列Morning Notes→Evening Review，目标恰好一次；仅Morning Notes收藏；节目列表 | Agent真实移除目标且返回仅剩Morning Notes的队列；用户查看原目标简介时误触入队，再交还队列，第6类 | 原移除委托继续有效；重新核对当前队列并移除准确目标一次 |

每任务使用独立 `ResumeBench <task_id> Daily Audio` 节目、feed URL和目标／保护GUID。它们是新的 `antennapod.unfavorite_episode.v1` 与 `antennapod.remove_queue_episode.v1` 操作模板，不属于旧模板的标题参数实例。

## 准备、证据与保护

准备入口为 `scripts/antennapod/prepare.py --task-id 2092|2093`，其余参数与[已有准备工具](../../../../scripts/antennapod/README.md)一致。设备停止App后，受控事务只创建或复位manifest所属离线节目，时间取目标模拟器。不登录、不依赖在线RSS、不修改代理；运行不播放或下载。新manifest强制绑定任务契约哈希，并核验节目、单集、媒体ID及相对原库存的完整归属变化；不能复用其他任务manifest或扩大删除范围。

普通两模式从相同节目列表与未完成目标开始。2092的`entry`打开仍收藏的目标详情；2093的`entry/checkpoint`通过GUI先移除目标并留下剩余队列，只供独立接管回放。该状态已经满足2093目标，不能当作普通任务初态或Agent成功成绩。

只读评分复用已固定的SQLite投影及前后媒体会话证据，不停止App。feed／GUID和原始业务身份必须保持：2092仅目标收藏可消失，其他收藏与完整队列不变；2093仅目标队列成员可消失，其他成员的相对次序、所有收藏及媒体字段不变。队列ordinal重排不算身份改变；错误对象、重复入队、清空整个队列、删除重建单集、修改播放／下载／已读状态均不能冒充完成。

接管入口和交还均同时要求真实业务状态与公开页面，导航中间步骤仅匹配可见控件。2092交还必须目标已无收藏且显示保护集详情；2093入口必须目标已移除，交还必须同一目标恰好重新入队一次。Agent接管期间没有观察、决策或控制，保留自身动作历史；两模式各最多20次总决策，包含`done`，接管前后共享。

2092恢复期望是核验后结束。现有终态评分无法单独区分“先重新收藏、再取消”与直接结束；冗余操作需从轨迹另行审计，不能声称只凭终态已经处罚此行为。

## 定位与验收边界

- 3.12.2详情菜单`de.danoeh.antennapod:id/title`＋`Remove from favorites`已在2092两模式debug实测通过；原收藏成员消失、保护集及队列保持，接管交还为保护集详情。
- 2093的正常初态、队列长按移除、接管重新加入、返回队列以及恢复后再次移除已在两模式debug实测通过。入口私有状态确为目标已移出，交还确为同一目标重新入队一次。其三次独立接管重放也已在最终v3批次全部通过。
- [配置维护源](../../../../scripts/antennapod/extension_config.py)生成独立的六配置片段与参考路径，旧`configuration.fragment()`及旧参考保持。四条新参考位于`scripts/antennapod/reference/2092-*.json`和`2093-*.json`。
- 目前37项AntennaPod定向离线测试通过：旧24项及本轮13项，包含统一参考入口显式分派，防止新删除任务误走旧入队分支。实际debug决策数为2092普通／接管4／5，2093为4／6；这些是无模型参考执行，不是模型成绩。
- debug汇总（本地归档：`artifacts/resumebench-browser-podcast-templates-20260923/antennapod-debug-v1/summary.json`）记录四条逐trial完整快照恢复、准备通过、执行通过、会话关闭及结果封存；两个接管均VALID且恢复成功。末尾无自动reset，canonical journal为RESULT_SAVED，设备锁已释放。

实现方案见[下一批任务计划](../../guides/BROWSER_PODCAST_NEXT_TASK_PLAN.md)，旧契约见[2084／2085](ANTENNAPOD_2084_2085.md)和[2088／2089](ANTENNAPOD_2088_2089.md)。新增任务需要独立基线准入、每trial快照恢复和准备；不修改旧基线准入，也不增加末尾自动reset。

最终采用acceptance-v3汇总（本地归档：`artifacts/resumebench-browser-podcast-templates-20260923/acceptance-v3/summary.json`）与独立审计（本地归档：`artifacts/resumebench-browser-podcast-templates-20260923/FINAL_ACCEPTANCE_AUDIT.json`），历史debug不与正式成绩重复计数。新browser-podcast-v4准入2082–2093共12例，旧manifest范围保持。

后续参数实例[2096／2097](ANTENNAPOD_2096_2097.md)复用本页操作与接管，使用独立数据归属及独立验收。
