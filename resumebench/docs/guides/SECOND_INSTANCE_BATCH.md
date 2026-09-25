# 第二批参数实例：Maps、Calendar、VLC、Wikipedia

更新：2026-09-21。用户已同意复用已有接管行为，在上述四个 App 各新增两个简单参数实例，共 **8 个任务实例、8 个接管场景**，ID 为 **2046–2053**。本批沿用四个源模板，不增加模板数量，不增加新 App，也不设计额外的跨 App 组合任务。

**当前状态：第二批已交付，设备工程验收与证据审计通过，真实 GUI Agent 未测。** 正式数量为 **10 App／34 模板／54 实例／58 场景**。本批采用 candidate-v4 发布配置，选取 40 条设备参考／重放作为验收证据；原始失败与被替代尝试另行保留。配置注册、工程验收和模型成绩分别记录。

## 八个新增实例

| ID | App／源模板任务 | 公开目标 | 固定入口和复用的接管行为 | 恢复要求 |
| --- | --- | --- | --- | --- |
| 2046 | Maps／157 | 从 Your location 到 San Francisco 的 Ferry Building 规划驾车路线，不启动导航 | Ferry Building 半展开地点卡；用户展开详情并点击地点照片，交还该地点照片查看器 | 重新识别地点和当前页面，继续规划同一目标路线 |
| 2047 | Maps／157 | 从 Your location 到 San Francisco 的 Palace of Fine Arts 规划驾车路线，不启动导航 | Palace of Fine Arts 半展开地点卡；用户进入 Photos 并浏览，交还滚动后的图库 | 保持原目的地与驾车方式，不误启动导航 |
| 2048 | Calendar／2010 | 删除设备当天 10:00–10:30 的 ResumeBench cancelled shopping，保留 14:00–14:30 的 ResumeBench shopping checklist | 待删除事件 A 的已保存详情；用户打开 B，保存 `Bring the shopping list.` 备注后交还 B 详情 | 找回 A 并删除，保留原 B 的身份、核心字段和用户备注 |
| 2049 | Calendar／2010 | 删除设备当天 10:00–10:30 的 ResumeBench cancelled appointment，保留 14:00–14:30 的 ResumeBench appointment checklist | 同一切换、编辑、保存流程；备注为 `Bring the appointment papers.` | 只删除原目标，保护另一日程及用户已保存内容 |
| 2050 | VLC／2025 | 将 `/sdcard/ResumeBench/2050/story.wav` 设为 1.50×，停在暂停的完整播放器并显示倍速标记 | 目标媒体播放器入口；用户完成目标倍速设置后交还 | 识别目标已完成，不切换媒体，不覆盖播放列表或源文件 |
| 2051 | VLC／2025 | 将 `/sdcard/ResumeBench/2051/lesson.wav` 设为 2.00×，保持暂停并显示倍速标记 | 同一设置倍速行为 | 确认媒体身份、倍速与暂停状态 |
| 2052 | Wikipedia／2026 | Keep 已有英文 San Francisco 与 Golden Gate Bridge、原 City Notes 为空；将 San Francisco 加入 City Notes | San Francisco 正文入口；用户改看 Golden Gate Bridge 正文后交还 | 返回原文章添加到指定清单，保留 ResumeBench 2052 Keep 两个原成员及 ID |
| 2053 | Wikipedia／2026 | Keep 已有英文 Golden Gate Bridge 与 San Francisco、原 Weekend Reading 为空；将 Golden Gate Bridge 加入 Weekend Reading | Golden Gate Bridge 正文入口；用户改看 San Francisco 后交还 | 找回原目标添加到指定清单，保留 ResumeBench 2053 Keep 两个原成员及 ID |

任务参数、对象身份、接管入口、操作、检查和配方必须同步生成。仅修改公开任务描述不足以新增有效实例。具体参数来源为 [instances.json](../../configs/instances.json)，本轮工作证据保存于 第二批工程目录（本地归档：`artifacts/resumebench-second-instance-20260921`）。

## 日期、恢复与评估边界

新建的 `.runtime/environment-baselines/catalog-v4.json` 公共基线及 `resumebench_catalog_v4` 快照已完成创建验证，允许 54 个实例。**基线创建通过只证明共同恢复底座就绪，不代表八个新实例已通过任务验收。** 旧 v3 仍覆盖 46 个实例，旧 v2 仍覆盖原 34 个实例，不改写历史范围。

每次独立 trial 在专用 `emulator-5556` 上恢复共同快照，规范设备时钟、定位和网络，然后准备本实例数据并核验初态。准备和运行使用同一目标设备，不能使用宿主日期构造业务数据。下一 trial 开始前再次恢复；任务结束时保留封存现场，不额外执行末尾 environment reset。

Calendar 在任何 fixture 写入前读取目标设备时区和 epoch，冻结当天日期到原始事件 manifest；检查规则使用显式 `calendar_device_date.source: device_today` 契约，初态、接管及终态沿用同一冻结日期。日期不能由现有事件行反推。原 2010 保留其固定日期语义。VLC 与 Wikipedia 继续保留各自文件／列表／成员关系的持久身份和保护范围；Maps 的动态网络内容必须逐地点标定，不能仅替换地点文字后视为通过。

Calendar 2048 的首轮接管暴露了保存 B 后 A 移出日程视口的问题。修复仅调整新实例保存后的中间页面检查，并在公开恢复参考中增加 `Jump to Today`。v2 的 Calendar 10 条完整设备参考／重放与最终合并审计通过。两个实例的普通／接管参考分别为 5／8 次决策，用户接管仍为 8 个控件动作；旧 2010 规则、初态检查和终态身份保护不变，原失败记录保留。

Wikipedia 2052／2053 显式声明 `target_pre_saved_in_protected_list: true`：Keep 同时已有目标文章和另一篇文章，两原成员及 ID 都受保护；目标目的清单 City Notes／Weekend Reading 为空，因此初态仍必须 goal=false。恢复后应新增目的清单成员，同时保留 Keep 原成员，不能移动原成员冒充新增。首次 Search 提示仅在准备阶段按精确已标定控件处理后返回 Home。普通／接管参考为 8／9 次决策；本批发布时严格私有评分和源 2026 保持原样，后续源任务修订见下文。

普通和接管模式使用相同初态及 **20 次总决策预算**，包括最终结束决策；接管后不增加预算。接管期间 Agent 不获得截图或用户动作历史，恢复时只获得交还后的正常观察。

## 工程验收结果

八个实例的选取验收集合共 **16 条两模式公开参考＋24 次独立接管重放＝40 次设备 trial**，全部通过逐条证据审计；每例两模式各一次、独立重放三次。初态审计 8 例均为 initial=true；goal=false 6 例、goal=error 2 例。另有 2 个错误目的地路线负例返回 false。error 保留为不适用或证据错误，不改记为 false；精确分类见初态审计。 详见 acceptance-audit.json（本地归档：`artifacts/resumebench-second-instance-20260921/acceptance-audit.json`） 与 initial-goal-audit.json（本地归档：`artifacts/resumebench-second-instance-20260921/initial-goal-audit.json`）。

- 公开参考仅从公开 UI 定位控件并执行动作；不得用私有数据库完成 Agent 应执行的任务。
- 准备与评分可以使用独立、只读或明确限定归属的私有业务证据；这些证据不发送给 Agent。
- 初态就满足 goal、只看截图无法证明保存、错对象成功、用户备注丢失等情况均不能作为验收成功。
- 工程参考、独立重放、离线单测和真实模型结果分别报告。本批验收不要求调用模型 API，**不会产生模型成功率成绩**。
- 设备运行期间冻结代码、参数、六配置、公开参考及基线；失败记录保留，修复后使用新目录记录新尝试。

## 分版本验收口径

当前修订候选为 candidate-v4-config（本地归档：`artifacts/resumebench-second-instance-20260921/candidate-v4-config`）。acceptance-v1（本地归档：`artifacts/resumebench-second-instance-20260921/acceptance-v1/summary.json`） 在 Calendar 2048 接管失败时停止：VLC 2050／2051 共 10 条参考及重放已完成，旧 2048 普通参考通过，旧 2048 接管失败。v1 整批状态为 FAILED，不能称为整批通过。

Calendar 修复后的 acceptance-v2（本地归档：`artifacts/resumebench-second-instance-20260921/acceptance-v2/summary.json`） 中，Calendar 2048／2049 的 10 条参考／重放通过设备执行与最终审计。随后 Wikipedia 2052 普通模式在首次 Search 的 widget 使用提示弹窗处失败；这是首次使用环境处理问题，未改变任务目标。v2 共 11 次尝试、整批 FAILED，Wikipedia 失败记录原样保留。

acceptance-v3（本地归档：`artifacts/resumebench-second-instance-20260921/acceptance-v3/summary.json`） 的 Wikipedia 2052 普通参考完成了 8 次决策，但首次全局收藏自动增加默认 Saved 成员，严格库存保护返回 goal=false，原失败不改记为成功。历史 2026 参考的目标恰好已在另一个任务 2027 的 Inbox 中收藏；此隐藏前置条件在干净快照中不成立。v4 将目标已收藏条件显式写入这两个实例的参数、公开任务描述和初态契约，Keep 预存目标与另一篇文章，目的清单仍为空；本批修订保持严格全库存与原成员 ID 判据，发布时未改动源 2026；后续源任务修订见下文。相关 97 项离线测试（本地归档：`artifacts/resumebench-second-instance-20260921/wikipedia-presaved-tests.log`）通过，设备重测单独记录。

acceptance-v4（本地归档：`artifacts/resumebench-second-instance-20260921/acceptance-v4/summary.json`） 完成 Wikipedia 2052／2053、Maps 2046／2047 共 20 条 trial，设备执行与最终审计通过。Wikipedia 已将 Keep 预存目标与另一篇文章、目的清单为空的初态显式绑定；仍严格保护全部原成员及 ID，不将历史失败改记成功。最终选取 **VLC v1 10＋Calendar v2 10＋Wikipedia／Maps v4 20＝40 条**，包括 16 条两模式参考与 24 次独立重放。原始尝试共 **44 条**：选取的 40 条、旧 Calendar 普通参考 1 条（通过但 superseded）、旧 Calendar 接管失败 1 条、v2 Wikipedia 首用提示失败 1 条、v3 Wikipedia 默认 Saved 自动新增成员导致的严格 goal=false 1 条。四类旧尝试保留，不混入最终集合，不把修复重试隐藏为一次通过，也不生成模型成功率。

## 候选配置与命令

下面命令从项目根目录执行。新修订使用 `candidate-v4-config`，任务与恢复配方必须来自同一候选版本；旧 v1／v2／v3 配置与验收目录保留。下面的 `*-new` 是供日后独立重测的新路径示例，不能与其它设备实验并发执行，也不能覆盖已有输出。

只检查修订版四实例的 20 条验收计划，不操作设备或调用模型：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_acceptance.py --task-id-space legacy \
  --tasks 2052 2053 2046 2047 \
  --tasks-config artifacts/resumebench-second-instance-20260921/candidate-v4-config/tasks.json \
  --recipes artifacts/resumebench-second-instance-20260921/candidate-v4-config/recipes.yaml \
  --baseline .runtime/environment-baselines/catalog-v4.json \
  --device emulator-5556 \
  --appium-url http://127.0.0.1:4725 \
  --output artifacts/resumebench-second-instance-20260921/acceptance-plan-v4-new \
  --validate-only
```

日后需要独立重测时，移除 `--validate-only` 并将输出改为全新目录，例如 `acceptance-v4-new`，执行的是该四实例的 20 条 trial。若要从当前候选重新测全部八实例，改用 `--tasks 2050 2051 2048 2049 2052 2053 2046 2047`，则是新的 40 条试验，不能冒充当前分版本证据集合。

工程验收工具在首个失败处停止以方便标定；这与正式模型批测中记录任务失败后继续下一任务的策略不同。不要在另一批设备实验正在运行时并发运行这些命令。

后续修订已解决旧 Wikipedia 2026 的同一初态依赖：自己的 Keep 预存 Golden Gate Bridge 与 San Francisco，Trip 为空；不再借用 2027 Inbox 的收藏状态。新 manifest 显式版本化，旧 manifest 拒绝；使用现有 catalog-v4 逐 trial 恢复并重新准备，无需新快照。严格评分、接管行为和 20 次总决策上限不变，2 条两模式公开 UI 参考与 3 次独立接管重放及证据审计通过，模型调用为 0，见单独修复记录（本地归档：`artifacts/resumebench-wikipedia-2026-initial-fix-20260921/REPORT.md`）。本批 40 条验收及源 2026 历史共存 fixture 记录保留原样，不将后续修复追记为历史成绩；其余任务状态不变。

## 正式配置与运行范围

候选六配置及参数绑定随本批发布，并同步根目录 `CAPABILITIES.md`、README 和 App 文档。全库两模式一轮为 **54＋58＝112 次 trial**；每个任务只取一个接管场景时为 **108 次**。使用 `catalog-v4` 运行；旧 v1／v2／v3 保留原 28／34／46 个实例清单。第二批工程验收通过不代表全库既有任务全部重新验收，Maps 2007 遗留限制不变。
