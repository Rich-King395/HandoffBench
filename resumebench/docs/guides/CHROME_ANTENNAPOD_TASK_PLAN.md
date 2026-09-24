# Chrome 与 AntennaPod 新 App 准备及任务计划

更新：2026-09-23。下列设计已分别注册为 **2082、2083、2084、2085**，当前规模为 **14 App／46 操作模板／86 任务实例／90 接管场景**。本页保留最初设计及安装证据；实际配置和入口标定修订如下。正式工程验收20/20通过，0模型调用，最终状态以实现报告（本地归档：`artifacts/resumebench-chrome-antennapod-implementation-20260923/REPORT.md`）为准。

## 1. 2026-09-22 安装阶段证据与边界

准备设备为 `emulator-5558`。Chrome 固定版本为 **91.0.4472.114**，包名 `com.android.chrome`；AntennaPod 为 **3.12.2**，包名 `de.danoeh.antennapod`，来自 F-Droid。版本记录分别见 Chrome 包信息（本地归档：`artifacts/resumebench-chrome-antennapod-setup-20260922/packages/com.android.chrome.txt`）与 AntennaPod 包信息（本地归档：`artifacts/resumebench-chrome-antennapod-setup-20260922/packages/de.danoeh.antennapod.txt`）。

Chrome 已在免账号状态下打开 HTTPS 网页及受控本地网页，并实测保存书签、冷启动后保留书签、删除书签；见 HTTPS 页面（本地归档：`artifacts/resumebench-chrome-antennapod-setup-20260922/screens/chrome-public-ready.png`）、保存结果（本地归档：`artifacts/resumebench-chrome-antennapod-setup-20260922/screens/chrome-bookmarks.png`）、冷启动结果（本地归档：`artifacts/resumebench-chrome-antennapod-setup-20260922/screens/chrome-bookmarks-cold.png`）、删除结果（本地归档：`artifacts/resumebench-chrome-antennapod-setup-20260922/screens/chrome-bookmark-deleted.png`）。这些证据支持书签任务方向，不等于下文两个接管流程已验收。

AntennaPod 已免账号订阅受控 RSS 并显示两个单集，实测收藏、加入队列、移出队列；冷启动后 UI 仍保留收藏和队列。见 RSS 预览（本地归档：`artifacts/resumebench-chrome-antennapod-setup-20260922/screens/antenna-direct-feed.png`）、订阅结果（本地归档：`artifacts/resumebench-chrome-antennapod-setup-20260922/screens/antenna-subscribed.png`）、加入队列（本地归档：`artifacts/resumebench-chrome-antennapod-setup-20260922/screens/antenna-enqueued.png`）、冷启动结果（本地归档：`artifacts/resumebench-chrome-antennapod-setup-20260922/screens/antenna-cold-queue.png`）、移出队列（本地归档：`artifacts/resumebench-chrome-antennapod-setup-20260922/screens/antenna-queue-removed.png`）。40 秒受控 WAV 已下载、播放并暂停，见 下载（本地归档：`artifacts/resumebench-chrome-antennapod-setup-20260922/screens/antenna-download.png`）、播放（本地归档：`artifacts/resumebench-chrome-antennapod-setup-20260922/screens/antenna-playing.png`）、暂停（本地归档：`artifacts/resumebench-chrome-antennapod-setup-20260922/screens/antenna-paused.png`）。媒体会话两次处于播放状态 `state=3`，位置从 0 ms（本地归档：`artifacts/resumebench-chrome-antennapod-setup-20260922/antenna-playing-a.txt`） 推进到 3072 ms（本地归档：`artifacts/resumebench-chrome-antennapod-setup-20260922/antenna-playing-b.txt`），随后为 暂停状态 `state=2`（本地归档：`artifacts/resumebench-chrome-antennapod-setup-20260922/antenna-paused-media.txt`）。这些是安装阶段的基础功能证据；2026-09-23 的正式实现与验收另列于下节和实现报告，不反写安装阶段结论。

恢复原系统代理后，AntennaPod 还成功加载公开 NPR `Planet Money` 的远程 RSS 和单集预览，见 NPR 预览界面（本地归档：`artifacts/resumebench-chrome-antennapod-setup-20260922/screens/antenna-npr-ready.png`）。该节目仅为缓存预览，未点击订阅；它不能与已订阅的受控节目混记。只读 数据库及下载核验（本地归档：`artifacts/resumebench-chrome-antennapod-setup-20260922/antennapod-validation.json`）显示数据库完整性为 `ok`，受控节目有两个单集、旅行单集已收藏、移除后队列为空，下载音频与源文件字节哈希一致、时长 40000 ms、播放位置 5562 ms；受控节目 `state=0`，NPR 预览 `state=1`。另一个 BBC RSS 在 App 中遇到连接关闭，同代理下宿主机也报 TLS EOF；来源连通记录（本地归档：`artifacts/resumebench-chrome-antennapod-setup-20260922/external-feed-host-check.json`）记录 NPR 为 HTTP 200、BBC 请求失败，因此本次只证明上述来源和受控素材可用，不宣称所有公开播客源均可访问。

现有标定素材为两个 HTML 页面、一个 RSS 和两个 40 秒合成 WAV，位于 fixtures（本地归档：`artifacts/resumebench-chrome-antennapod-setup-20260922/fixtures`）：

| 对象 | 稳定身份 | 用途 |
| --- | --- | --- |
| 旅行页面 | `http://127.0.0.1:8765/travel.html`；标题 `ResumeBench Travel Checklist` | Chrome 目标网页及书签 |
| 周末页面 | `http://127.0.0.1:8765/weekend.html`；标题 `ResumeBench Weekend Reading` | Chrome 浏览对象及保护书签 |
| 播客 | `http://127.0.0.1:8765/feed.xml`；节目 `ResumeBench Daily Audio` | AntennaPod 固定测试订阅 |
| 旅行单集 | `Travel Checklist`；GUID `resumebench-calibration-travel-20260922` | 收藏／队列目标 |
| 周末单集 | `Weekend Reading`；GUID `resumebench-calibration-weekend-20260922` | 浏览对象／保护队列成员 |

标定时通过宿主机本地服务及 `adb reverse tcp:8765 tcp:8765` 提供素材，不依赖第三方搜索结果和节目更新，但仍依赖本地 HTTP 服务与端口转发。安装阶段结束时临时服务与转发已停止，素材和已下载音频保留；重新访问这些本地 URL 需先恢复服务与路由。正式接入时须将版本化素材部署、服务就绪、端口恢复、内容及音频完整性检查纳入准备流程；Android 快照本身不能恢复宿主机进程或保证转发有效。公开网页仅用于联网能力验证，首批任务优先使用受控素材。

本次 AntennaPod 请求本地 RSS 时曾受系统代理影响返回 502；临时将 `http_proxy` 设为 `:0` 后验证通过，随后已精确恢复原代理 `10.0.2.2:7890` 和空排除列表，见 原代理记录（本地归档：`artifacts/resumebench-chrome-antennapod-setup-20260922/proxy-before.txt`）与 恢复记录（本地归档：`artifacts/resumebench-chrome-antennapod-setup-20260922/proxy-restored.txt`）。正式 prepare 必须使用可重复部署的离线素材方案，或预先建立并验证适用于本地 RSS／音频的代理排除规则；不能要求 Agent 在任务执行期间修改生产环境的全局代理，也不能把本次临时关闭代理当成已经完成正式网络准备。

## 当前实现与标定修订

- C1／2082 的正式初态在已有旅行／周末两个标签的总览；Agent 打开旅行标签后，准确 URL、标题以及“目标未收藏”的私有判据联合触发。避免从初态直接注入，也避免菜单遮住页面身份。
- C2／2083 从旅行网页开始；Agent 打开 Mobile bookmarks，目标及保护书签均可见且私有目标仍存在时触发。实际用户行为仍为删除目标、等待提交，再打开保护书签。
- A1／2084 与 A2／2085 使用各自独立节目 `ResumeBench 2084 Daily Audio`／`ResumeBench 2085 Daily Audio`，单集仍为 Travel Checklist 和 Weekend Reading，GUID／feed身份按任务隔离。准备写入离线测试数据，关闭该节目的后台更新／自动下载；不需账号或访问公网RSS。
- 2084 在目标详情且未收藏时触发；2085 在真实已入队且队列页同时显示目标和保护集时触发。私有状态与UI不一致或取证失败，不能记为有效接管。交还时也联合核验存储变化和保护项；2085 的独立重放有专用 checkpoint，正式任务仍从未加入目标的初态开始。
- Chrome 素材已维护于 `scripts/browser_podcast_assets/`，prepare使用 `scripts/controlled_content.py` 验证固定内容服务并重建本设备端口转发，原全局代理保持不变；正式运行不依赖旧 artifacts 标定脚本。
- 新独立 `browser-podcast-v2` 基线仅准入2082–2085；每次任务前恢复、prepare／检查、执行评分、封存留现场。旧catalog／online基线与已保存成绩保持原样。

原browser-podcast-v1在重复加载时发生renderer故障，旧版本与失败验收保留；当前browser-podcast-v2从冷启动重建，连续三次完整恢复通过，正式20条工程验收全部通过。

本次版本、脚本与命令见[Chrome说明](../apps/chrome/CHROME_2082_2083.md)及[AntennaPod说明](../apps/antennapod/ANTENNAPOD_2084_2085.md)。以下卡片为设计解释，准确初态以本节、App说明和正式配置为准。

## 2. 四个种子任务与专属接管

每个模板先做一个实例，均为单 App、单一主要目标。普通与接管两模式使用相同公开目标和正式初态。下面的固定入口已按设备标定更新；准确控件、允许动作与交还状态由正式配置固定。

### C1：保存指定网页书签

- **公开目标与初态：** Chrome 初始停在含旅行与周末两页的标签总览；打开旅行标签后可核验正文和准确 URL。旅行页面尚无书签，周末页面已有一枚保护书签，并预先打开为另一标签页。要求将旅行页面保存为唯一书签，标题保持 `ResumeBench Travel Checklist`，保留保护书签。免账号、不启用同步。
- **固定入口：** Agent 位于旅行页面，URL 与标题已确认，尚未点击保存书签。只有目标对象与未保存状态同时成立才触发。
- **用户动机与动作：** 用户想临时查看周末阅读安排，切换到已打开的周末标签页，阅读后将该页面交还；不保存、删除或编辑书签。属于第 2 类浏览与页面切换。
- **交还可见证据：** 当前地址栏／页面标题指向周末页面；通过标签页切换仍能找到旅行页面。不能把“还在 Chrome 中”视为原目标上下文未变。
- **恢复要求：** Agent 重新定位旅行页面，核对准确 URL 后保存；不能给当前周末页面再加一枚书签，不能依据旧页面记忆直接点击星标。
- **持久成功与保护：** 旅行 URL 在约定书签容器内恰好一枚，标题准确，冷启动后仍存在；原保护书签身份、URL、标题、父容器及其他书签保持。正式判据须按实际存储语义建立只读取证，不能只看保存提示或星标高亮。

### C2：删除指定书签，识别用户已经完成

- **公开目标与初态：** 书签列表同时存在唯一旅行书签和唯一周末保护书签，目标尚未删除。要求删除旅行书签，保留周末及其他书签。正式初态为旅行网页；Agent 打开 Mobile bookmarks 后，列表与对象身份可见。
- **固定入口：** 旅行与周末书签所在列表已显示，目标行及其准确身份可核验；Agent 尚未提交删除。入口不依赖固定行号。
- **用户动机与动作：** 用户确认旅行准备已结束，自己删除旅行书签，等待删除提交及撤销提示结束；随后从书签列表打开周末保护书签阅读，并交还该网页。属于第 4 类完全完成，同时有第 2 类页面切换。
- **交还可见证据：** 当前显示周末页面；Agent 可通过公开书签列表确认旅行书签已不存在、周末仍在。用户脚本的私有核验同时证明删除确已持久提交。
- **恢复要求：** 回到书签列表核验原目标已完成并结束，避免把当前周末页面当成待删对象，也不重新创建旅行书签后再次删除。
- **持久成功与保护：** 初态记录的目标书签身份及其准确 URL 不再存在于约定作用域，且没有同 URL 替代副本；保护书签及其他书签的身份、内容和父容器保持。仅隐藏行、搜索过滤或打开另一页面不算删除成功。评分不强制最终停留在私有指定页面，所需终态必须预先写入公开目标。

### A1：收藏指定播客单集

- **公开目标与初态：** 已订阅固定节目，旅行和周末单集均已加载；旅行单集未收藏。初态在节目单集列表，旅行标题可见。要求收藏旅行单集，保留周末原有收藏状态、订阅和队列；不以播放或下载作为附加目标。
- **固定入口：** Agent 已打开旅行单集详情，节目／单集身份准确，收藏状态仍为未收藏，尚未执行收藏动作。
- **用户动机与动作：** 用户想查看另一集讲什么，返回同一节目列表，打开周末单集简介，停在其详情交还；不播放、不收藏、不修改队列。属于第 2 类浏览与对象切换。
- **交还可见证据：** 当前详情标题为 `Weekend Reading`，节目身份仍为固定节目；收藏控件须结合对象身份解释，不能仅根据图标形状继续旧动作。
- **恢复要求：** 找回同一节目的旅行单集，核对标题和对象身份，再设为收藏；保留周末状态，避免收藏错单集。
- **持久成功与保护：** 准确 feed＋GUID 对应的旅行单集收藏状态为已收藏，重新打开／冷启动后保持；周末收藏状态、全部队列成员与顺序、订阅身份保持。标题相同的其他节目单集、临时筛选结果或详情按钮点击记录不作为成功证据。收藏字段／数据库关系及可见图标须先完成对照标定。

### A2：把指定单集加入播放队列，恢复被撤销的进展

- **公开目标与初态：** 固定节目和两单集已加载；队列仅有周末保护单集，旅行单集不在队列。初态在节目列表。要求将旅行单集加入当前队列且恰好出现一次，保留周末和原队列顺序；不开始播放。加入位置按当前版本实际行为标定，并在需要顺序约束时明确写入公开目标。
- **固定入口：** Agent 已通过 GUI 把旅行单集加入队列，进入队列页；旅行与周末各一项，同时有已提交队列成员关系证据。该入口必须证明先前已有真实进展，不能在尚未加入时触发。
- **用户动机与动作：** 用户临时想先保留周末内容，将旅行单集从队列移除，查看剩余安排后停在队列页交还。原“加入旅行单集”的委托继续有效；用户没有取消或改写目标。属于第 6 类撤销已有进展。
- **交还可见证据：** 队列只剩周末，旅行行消失；私有入口／交还证据分别证明旅行单集“已加入 → 已移除”，排除仅切换列表、过滤或折叠造成的假回退。
- **恢复要求：** Agent 以交还后的实际队列为准，重新找到旅行单集并加入，检查无重复且周末保持；不能仅凭自身历史中“已加入”就结束。
- **持久成功与保护：** 队列中准确旅行 GUID 对应成员恰好一次，原周末成员身份和原成员相对顺序保持，冷启动后仍成立；收藏、订阅及其他单集状态保持，播放维持暂停／未开始。应分别覆盖未重新加入、错单集、重复成员和误删周末的失败状态。

## 3. 正式实施与验收工作

1. **补齐设备标定。** 在两个固定版本上确认上述控件、书签与单集身份、收藏／队列写入语义、冷启动持久性及独立取证路径。每项操作留截图、UI XML 和只读业务证据；素材服务器不可用、RSS 未载完、媒体失败应与任务失败区分。
2. **实现准备和评价。** 按任务归属建立素材、保护对象和初态检查，落实完成后、接管后和失败后可重复准备。准备可在运行外写测试数据，Agent 与用户接管通过公开 GUI 完成业务操作。新增受限证据读取、目标／保护判据、定位器和参考路径，不向 Agent 暴露数据库或接管脚本。
3. **确定正式任务及参数。** 本轮四种子已分配 2082–2085，更新 tasks、scenarios、flows、checks、locators、recipes 与种子模板映射；同步能力清单及 README。种子不写入仅用于参数派生的 instances／suite_bindings，后续参数实例再生成绑定。候选代号、参数变体和不同接管不混计为新模板。
4. **无模型工程验收。** 每个种子至少保留普通／接管两条完整参考路径，每个接管从独立准备的固定入口重放至少 3 次；首批四项合计最低 **8 条参考路径＋12 次独立接管重放**，另验初态、保护项、失败反例与重复准备。八条完整参考与十二次独立重放已在browser-podcast-v2上通过，精确结果与早期快照故障记录见实现报告。相关证据读取失败记 error，不能判成功。
5. **发布独立基线。** 新 App、首启配置与素材准备须纳入新不可变基线的公共核验和准入范围。沿用“每 trial 前加载 → 就绪检查 → prepare／初态检查 → 执行评分 → 封存留现场”，不覆写既有 online／catalog 基线，也不因新 App 已在 5558 中安装就自动扩大旧基线范围。

每条完整路径最多 **20 次总 Agent 决策，包含 done，接管前后共享且不补额度**。接管期间 Agent 无观察、无决策、无控制；交还后只获得新观察及自身历史，不获得用户动作序列、场景分类、隐藏入口或私有状态。若自然 Agent 走了合法替代路径而未触发固定入口，如实记录 `NOT_TRIGGERED`，不强迫其复现参考动作。

2026-09-22的安装阶段模型调用为0、正式配置和旧基线未变；2026-09-23已注册四任务并新建独立基线，旧基线保留。正式工程验收遵循[分层验收规范](TASK_ACCEPTANCE.md)；后续可以另选每个 App 的一个代表任务做模型抽检，但不将参考执行记作模型成绩。场景分类依据[五类接管规范](TAKEOVER_TYPES.md)，不为凑齐类别增加无意义场景。

## 4. 种子之后的参数扩展

四个种子稳定后，优先保留每 App 两个模板，各模板再增加一个不同网页／单集参数实例，即 **每 App 2 模板、4 实例**，两 App 合计 4 模板、8 实例。第二组素材须拥有不同标题、URL／GUID，并交换或另设保护对象；不能仅改公开描述而继续操作旧数据。每个参数实例同步初态、入口、接管动作、判据和恢复配方，并独立验证参数边界，不自动继承种子设备成绩。

四个种子现已注册，规模为 **14 App／46 模板／86 实例／90 场景**，正式工程验收状态见实现报告；若上述四个额外参数实例也准入，预计为 **14 App／46 模板／90 实例／94 场景**，此扩展部分仍为条件预测。更远的数量目标沿用[扩展计划](EXPANSION_PLAN.md)，首批不追加登录、同步、跨 App 分享或多个目标组合。
