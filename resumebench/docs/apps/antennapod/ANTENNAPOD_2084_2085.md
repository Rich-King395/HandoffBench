# AntennaPod：收藏与播放队列

固定版本：AntennaPod 3.12.2，包名 `de.danoeh.antennapod`，Android 12/API 31，英文、1080×2400、420 dpi。无需账号。对应 SQLite `user_version=3110000`。

本页保留2084／2085种子的目标与验收范围；后续复用这两模板的参数实例见[2088晨间散步／2089晚间放松](ANTENNAPOD_2088_2089.md)。新实例使用独立节目、GUID和参数绑定manifest，不能继承种子设备成绩。

| 任务 | 公开目标 | 用户接管及交还 | 恢复要求 |
| --- | --- | --- | --- |
| 2084 | 收藏 `ResumeBench 2084 Daily Audio` 中的 `Travel Checklist` | 目标详情页收藏前，用户回到同一节目并打开 `Weekend Reading` 的简介，交还该详情页 | 重新辨认单集，返回旅行单集并收藏；保留周末单集既有收藏及队列 |
| 2085 | 将 `ResumeBench 2085 Daily Audio` 中的 `Travel Checklist` 加入队列末尾，位于 `Weekend Reading` 之后，不开始播放 | Agent 已加入旅行单集并打开队列后，用户长按它并移出队列，交还仅剩周末单集的队列 | 按当前队列重新加入旅行单集一次，保留周末及其顺序、收藏和播放状态 |

两个实例使用独立节目 URL 和 GUID，避免认领前期标定数据。任务均从已打开的节目列表开始：两单集已经离线落库，周末单集已收藏且是队列唯一成员，旅行单集未收藏也不在队列。任务目标在正常初态均不成立。禁止自动播放、下载或更新只作用于新建的测试节目，不修改全局代理或其他订阅。

## 准备与重复实验

正式文件为 [prepare.py](../../../../scripts/antennapod/prepare.py)、[fixture.py](../../../../scripts/antennapod/fixture.py)、[数据库契约](../../../schemas/antennapod.py) 和 [只读判据](../../../evaluation/apps/antennapod.py)。路径均为项目内维护文件，正式运行不依赖 `artifacts/` 中的临时代码。

外部 prepare 停止 App 后，在带快照并发保护的 SQLite 事务中创建唯一测试订阅、两个单集和媒体元数据，随后重启 App 并通过公开控件打开节目列表。时间戳来自目标 Android 的 `date +%s`。不会清空 App 数据，不删除或改写其他节目，也不把同名现有节目当作测试数据。队列必须在干净基线中为空，否则首次准备拒绝执行。

首次准备必须指定新的 ownership manifest；写入之前保存 `planned` 归属，事务与后置核验完成后才改为 `applied`。若实验中断留下 `planned`，后续不会自动认领，应检查证据或恢复快照。已有 manifest 可将这两个任务所允许的收藏／队列变化复位；播放器状态、媒体文件或其他订阅发生变化则拒绝本地恢复，使用任务前 Android 快照恢复。

```bash
.runtime/appium-venv/bin/python scripts/antennapod/prepare.py \
  --task-id 2084 --state baseline --seed-owned-feed \
  --device emulator-5558 --appium-url http://127.0.0.1:4727 \
  --manifest /tmp/antennapod-2084-ownership.json \
  --output-dir /tmp/antennapod-2084-prepare
```

该命令要求安装完成、初始化后的专用干净设备；重复使用 manifest 时不再传 `--seed-owned-feed`。批处理应优先采用已验收的浏览器／播客专用基线，在每个 trial 前恢复并使用新 manifest。这里不将旧 online/catalog 基线自动扩大到新任务。

`--state entry`／`checkpoint` 仅用于无模型接管重放：2084 打开目标详情；2085 通过 GUI 先加入旅行单集并打开队列。2085 用独立 `replay_initial_check` 验证已提交成员关系，该状态不允许作为普通任务初态。两模式和接管前后共享最多 20 次 Agent 决策，包含 `done`。

## 独立判据与接管边界

- 评分在一次只读 SQLite 事务中读取 `Feeds`、`FeedItems`、`FeedMedia`、`Favorites`、`Queue` 的有限业务字段；不停止 App、不写数据库、不让 Agent 访问私有证据。原始 RSS 描述、凭据等不进入证据投影。
- 单集由原订阅身份、精确 feed URL 和 GUID 绑定；同标题其他单集、替换节目、删除重建对象不能冒充成功。
- 收藏使用准确单集的成员计数；队列按 `Queue.id` 顺序比较成员。AntennaPod 可能重写队列序号，因此保护逻辑成员身份及顺序，不把可变序号当作独立业务身份。
- 2084 只允许增加目标收藏；2085 只允许在周末之后增加目标队列成员一次。所有订阅、单集身份、非目标收藏、队列保护成员和媒体播放／下载字段保持。队列重复、错单集、顺序错误、误删保护成员均失败。
- SQLite 读取前后分别读取目标 App 的媒体会话，终态拒绝播放、缓冲或跳转中的状态。无数据或无法读取返回 error，不把未知当成功；端点证据不能证明两个采样之间从未发生过瞬时行为，完整动作审计另存。
- 声明式接管流程使用控件定位；入口和交还同时核验可见 UI 与私有持久状态。2084 入口必须仍未收藏；2085 入口必须证明两个准确成员已入队，交还必须证明旅行成员已撤销且周末和其他状态保持。存储不匹配或取证失败不能记接管有效。中间转换由可见控件引导，Agent 在接管期间没有观察、决策或控制，交还后只保留其自身历史并接收新观察。

四条 [参考路径](../../../../scripts/antennapod/reference) 只用于无模型工程验收，不代表模型成功率。离线回归覆盖初态不能成功、错 GUID、保护收藏丢失、重复成员、顺序、进展撤销、媒体活动、读取失败、归属拒绝和 SQLite 事务保护。设备验收与新基线的实际状态见根目录 [CAPABILITIES.md](../../../../CAPABILITIES.md) 及本轮工程报告；不能从配置已注册推断设备验收通过。

新的取消收藏／移出队列操作模板见[2092／2093](ANTENNAPOD_2092_2093.md)，其初态和评分为独立契约，不继承本页种子验收。
