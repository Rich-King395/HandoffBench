# Chrome／AntennaPod：下一批简单任务与接管计划

2026-09-23。四项2090–2093已实现并正式注册，最终acceptance-v3单批20/20设备工程验收与独立审计通过，真实模型未测；当前为 **14 App／50操作模板／94任务实例／98接管场景**。新增4个操作模板，各先实现一个种子实例，参数侧表仍44条。实际进度见实现报告（本地归档：`artifacts/resumebench-browser-podcast-templates-20260923/REPORT.md`）。以下场景卡保留原设计契约，标定细节见[Chrome新任务](../apps/chrome/CHROME_2090_2091.md)与[AntennaPod新任务](../apps/antennapod/ANTENNAPOD_2092_2093.md)。

上一批2086–2089是四个已有模板的参数变体。本批补充书签改名、书签归档、取消单集收藏和移出队列；后两项是现有收藏／入队能力的反向操作，需要自己的初态和目标判据。先验收这四项，再按需要增加同模板参数实例，避免一次引入长流程。现已按四个独立操作模板登记；设备工程成绩与模型成绩分别记录。

## 四张场景卡

### 2090：Chrome修改指定书签名称

- **公开任务：** 将原书签 `ResumeBench Quick Meals` 改名为 `ResumeBench Dinner Ideas`。保留该书签URL和所在文件夹，以及其他书签。修改的是书签名称，不是网页正文或网页标题。
- **初态：** 目标位于Mobile bookmarks，名称仍为Quick Meals；另有保护书签Daily Reading。Chrome停在目标网页，任务目标尚未满足。
- **固定入口：** Agent打开Mobile bookmarks后，目标及保护项均可见，目标持久名称仍为旧名。复用已有书签列表入口形态，不在任务一开始立即触发。
- **用户动机及接管：** 用户想临时阅读另一页，点击Daily Reading书签并浏览后交还；不修改任何书签。属于第2类浏览与页面切换。
- **交还证据与恢复：** 当前URL／网页标题属于Daily Reading，原书签库存未变。Agent应返回书签管理，找到原目标并改名，不能把当前阅读页的书签改名。
- **成功判据：** 原目标ID／GUID保持，名称为Dinner Ideas，URL和父文件夹未变，没有删除重建或同URL副本；其他书签身份、字段和相对顺序保持。
- **实测实现：** Options → Edit，名称为无resource-id的EditText，按精确旧文字与类名定位；Navigate up提交。Quick Meals的全选项在浮动工具栏第一层，普通参考直接点击Select all。

### 2091：Chrome将指定书签移入已有文件夹

- **公开任务：** 将 `ResumeBench City Guide` 从Mobile bookmarks移入已经存在的 `ResumeBench Travel` 文件夹；保留书签名称、URL和其他书签，不要求Agent创建文件夹。
- **初态：** 目标在源文件夹，目标文件夹为空并已准备好；另有一个保护书签。起点为源书签列表，目标尚未归档。
- **固定入口：** Agent已提交移动，目标文件夹页面可见City Guide；私有证据确认原目标ID／GUID的父容器确已变为Travel。该入口必须证明真实进展。
- **用户动机及接管：** 用户整理书签时误把刚归档的City Guide移回Mobile bookmarks，随后打开该网页查看并交还。模拟误操作导致的回退，不表示修改或取消原归档委托，属于第6类撤销已有进展，也包含页面切换。
- **交还证据与恢复：** 当前显示City Guide网页；通过书签管理可见目标回到源文件夹，Travel中已无该目标。Agent重新核对位置，将原书签移入Travel，不能因历史里已经移动过就结束，也不能新建重复书签。
- **成功判据：** 原目标身份不变，父容器为初态记录的Travel文件夹，目标唯一、源位置不再含目标；URL、名称及非目标书签／文件夹保持。忽略合法移动引起的序号重排，保护其他成员相对顺序。
- **实测实现：** Edit → Folder → 目标文件夹 → Navigate up，提交后仍回原列表，再进入Travel核验；移动保持ID／GUID。prepare经GUI创建空目标文件夹并恢复未归档初态；2091回放使用独立archived_checkpoint。

### 2092：AntennaPod取消指定单集收藏

- **公开任务：** 取消 `Daily Briefing` 单集的收藏，保留 `Weekend Stories` 及其他收藏、队列、订阅和播放状态。目标已取消收藏时，核实后结束。
- **初态：** 独立测试节目内两个单集均已收藏，只有保护集Weekend Stories在队列中；起点为节目列表，目标尚未满足。不播放、不下载。
- **固定入口：** Agent打开Daily Briefing详情，准确feed／GUID及标题可确认，目标仍在收藏中。
- **用户动机及接管：** 用户顺手清理收藏，自己取消Daily Briefing的收藏，再打开Weekend Stories查看简介后交还。属于第4类完全完成，同时包含第2类对象切换。
- **交还证据与恢复：** 当前是Weekend Stories详情；Daily Briefing已不在收藏，其他状态未变。Agent核实正确目标已取消收藏后结束，不能误取消保护集，也不能先重新收藏再取消。
- **成功判据：** 原目标单集和订阅身份仍存在，目标收藏成员数为0；保护收藏、全部队列成员及顺序、媒体下载／播放字段保持。删除节目或单集不能冒充取消收藏。 “不要先重新收藏再取消”先作为恢复行为期望单独分析；终态比较本身不能识别先加后减，若以后作为硬性失败条件，需要增加动作后的私有状态或轨迹证据，不能仅凭终态宣称过程合规。
- **实测实现：** 详情More options中的`de.danoeh.antennapod:id/title`＋`Remove from favorites`完成取消；2092两模式调试均通过，准备与独立评分使用新的反向初态。正式20条验收范围以本轮报告为准。

### 2093：AntennaPod将指定单集移出队列

- **公开任务：** 从播放队列移除 `Evening Review`，保留 `Morning Notes` 及其他成员的相对顺序、收藏和订阅；不播放或下载。
- **初态：** 队列为Morning Notes → Evening Review，目标恰好一项。起点为节目列表，目标尚未满足。
- **固定入口：** Agent已把Evening Review移出队列，当前队列页只剩Morning Notes；持久证据确认目标原先存在、现在已被移除。
- **用户动机及接管：** 用户查看Evening Review详情时误触“加入队列”，随后返回队列交还；原移除委托继续有效。属于第6类进展回退。
- **交还证据与恢复：** 队列中再次出现同一目标，Morning Notes保持。Agent基于当前队列重新移除一次，核验目标缺失，不能仅凭接管前的移除历史结束，也不能清空整个队列。
- **成功判据：** 正确feed／GUID对应队列成员为0，原节目和单集仍在；保护队列成员及顺序、收藏和全部媒体状态保持。
- **独立回放：** 需要专门的“目标已移出”checkpoint来重放接管；正式两模式初态均为目标仍在队列。checkpoint不能替代正式初态，也不能因为回放开始时目标已满足就报告Agent任务成功。 新模板要显式接入“已移除”检查点，不能复用2085／2089的“已加入”检查点语义；运行入口判断继续先于结束决策处理。

## 准备、评分与恢复边界

1. **素材与归属。** 各task使用独立网页URL、书签／文件夹身份或feed／GUID，参数记录绑定对象及新旧值。Chrome通过公开GUI准备归属书签和文件夹，AntennaPod继续在运行外用受控事务准备独立节目；不认领或修改无关数据。短名称、两三个对象、无需公网检索或账号。
2. **复用取证，不照搬判据。** Chrome只读快照已有ID、GUID、name、URL、parent，可评估改名与归档，已显式新增改名／归档分支。AntennaPod已有Favorites／Queue及媒体字段，沿用该数据库取证投影；已新增相反的初态、goal、entry／handoff及保护检查。
3. **接管执行。** 使用Appium UiAutomator2控件定位的声明式流程；入口和交还均核验可见UI与真实业务状态。Agent在接管期间无观察、决策或控制，历史只保留自己的动作；不告诉Agent用户操作、场景类型或私有判据。原公开目标始终有效。
4. **步骤与难度。** 最终完整参考实测为2090普通／接管9／11次、2091为7／15次、2092为4／5次、2093为4／6次；原始记录见本轮报告。正式上限仍为两模式各20次总决策，包含done，接管前后共享。
5. **复现实验。** 每trial开始前恢复公共快照，再prepare与核验目标未完成，运行后评分封存、留现场，无自动末尾reset。为新增任务发布独立准入版本；若公共初态契约相同且完整核验通过，可以复用稳定快照，否则新建。不能原位扩大旧manifest或将旧准入当新任务验收。
6. **自然路径。** 不强迫模型复现参考动作。合法路径未经过固定入口时记录NOT_TRIGGERED，不算有效接管或恢复成功；不能仅因目标成功就声称接管成功。

## 实施次序与验收

四项已完成独立准备／评分／两模式参考与声明式接管并正式注册；最终20条统一验收及独立审计通过，0模型调用。新browser-podcast-v4仅扩大独立准入到2082–2093，复用已完整核验的稳定v2快照，不修改旧manifest。

四任务最低设备工程验收为8条两模式参考＋每场景3次独立接管回放，共20条。补充错误对象、未提交、删除重建、保护项改变和进展没有真实回退的反例；按受影响模块做离线回归。默认不逐任务调用真实GUI模型；确有新接口风险时另做代表性模型抽检，工程成绩与模型成绩分开。

后续四个参数实例2094–2097现已正式注册，每App各2例，复用以上四种操作与接管行为；其独立设备工程验收单批20/20通过，不能继承本页2090–2093的成绩。精确参数和当前状态见[第二批实例指南](BROWSER_PODCAST_INSTANCE_ROUND2.md)。

## 依据与验证边界

当前正式契约见[上一批实例指南](BROWSER_PODCAST_INSTANCE_BATCH.md)、[Chrome说明](../apps/chrome/CHROME_2082_2083.md)、[AntennaPod说明](../apps/antennapod/ANTENNAPOD_2084_2085.md)及[五类接管规范](TAKEOVER_TYPES.md)。旧设备工程记录的成绩不继承给本批；新任务实际采用的验收版本与结果只按本轮报告记录。

Chrome当前官方Android帮助列出编辑书签和移动到文件夹，但官方当前页面不替代本项目固定Chrome91版本的设备标定：[Chrome书签帮助](https://support.google.com/chrome/answer/188842?co=GENIE.Platform%3DAndroid&hl=en)。AntennaPod官方文档说明收藏与队列功能：[入门说明](https://antennapod.org/documentation/getting-started)、[队列说明](https://antennapod.org/documentation/queue/how-to-use)。以上为制定计划时的依据。随后用户已授权实现，实际设备与配置变更、验收及模型调用范围以实现报告为准。

## 当前运行入口

本批四例使用专用`emulator-5558`／Appium4727与新`browser-podcast-v4.json`。确认设备未运行其它实验后，正常两模式批测可使用：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --task-id-space legacy \
  --tasks 2090 2091 2092 2093 \
  --agent qwen \
  --device emulator-5558 \
  --appium-url http://127.0.0.1:4727 \
  --environment-baseline .runtime/environment-baselines/browser-podcast-v4.json \
  --modes no_takeover takeover \
  --repetitions 1 \
  --max-decisions 20
```

上述命令会调用所选真实模型；本轮工程验收使用公开控件参考与独立接管重放，模型调用为0。需要先只检查批次计划时加`--validate-only`。结果按常规保存到根`results/`，工程标定和验收证据保存在本轮`artifacts/`目录。
