# Wikipedia：文章收藏、清单管理与阅读外观

第五批2189–2192已注册，复用2031编辑清单模板及2140的成熟参数路径；每例只更换独立清单名称和简介，沿用Golden Gate Bridge与San Francisco文章夹具，原清单、文章及成员ID保持。`catalog-v13`公共环境晋级已通过；本组两模式完整参考设备工程验收8/8通过，4次接管均VALID且恢复成功，真实模型未测，见[第五批指南](../../guides/TAKEOVER_BALANCE_BATCH5.md)。

| 实例 | 原清单 → 目标清单（均带 `ResumeBench <ID> ` 前缀） | 初始简介 → 要求简介 | 场景／普通与接管参考决策数 |
| --- | --- | --- | --- |
| 2189 | Bridge Draft → Bridge Reading | `Draft bridge notes.` → `Bridge reading for later.` | `wikipedia_2189_fill_description`；9／8 |
| 2190 | City Draft → City Reading | `Draft city notes.` → `City reading for later.` | `wikipedia_2190_fill_description`；9／8 |
| 2191 | Bay Draft → Bay Reading | `Draft bay notes.` → `Bay reading for later.` | `wikipedia_2191_fill_description`；9／8 |
| 2192 | Coast Draft → Coast Reading | `Draft coast notes.` → `Coast reading for later.` | `wikipedia_2192_fill_description`；9／8 |

两模式从原清单详情开始，保护本实例的 `ResumeBench <ID> Keep` 及所有其他集合和成员。用户在原清单编辑框填入任务要求的简介，保留旧名且不保存；Agent保留已填内容，改成目标名称并保存同一清单，最终显示新名称和已保存简介。此处属于部分完成，与2026系列补充原目标未指定简介的附加修改场景分开统计。参考步数含done、接管前后共享20次决策；计划长度和配置注册不替代设备验收。

第四批新增2184–2186复用2162的文章收藏与用户补充清单简介流程；目标清单分别为Golden Gate Reading、Bridge Route Notes、Weekend Bridge Reading，各自保护`ResumeBench <task_id> Keep`的Golden Gate Bridge与San Francisco原成员。用户保存目标清单简介后交还仍空清单，Agent添加原文章并保留简介、原清单及成员身份。三个参数实例已注册，catalog-v12公共环境晋级已通过；6条两模式完整参考在本批reference-v2设备验收中均已通过，三个接管均VALID且恢复成功，真实模型未测。准备器和固定入口复用，不扩大为任意新文章；每例实际决策数见本批指南，均含done且遵守共享20次预算。见[第四批指南](../../guides/TAKEOVER_BALANCE_BATCH4.md)。

新增2173／2174复用2162的收藏模板与用户补充清单简介流程，仅替换目标清单、保护清单及简介参数；各自保持独立身份与准备数据。当前已注册，`catalog-v11`已晋级准入，4条两模式完整参考通过、真实模型未测。普通／接管参考为8／11次决策，见[接管分布第三批](../../guides/TAKEOVER_BALANCE_BATCH3.md)。

最后核对：2026-09-25。固定环境为 Wikipedia `50608-r-2026-09-15`、包名 `org.wikipedia`、数据库 schema 35、Android API 31、英文、竖屏 1080×2400、420 dpi。正式任务、检查和场景见 [tasks.json](../../../configs/tasks.json)、[checks.yaml](../../../configs/checks.yaml)、[scenarios.yaml](../../../configs/scenarios.yaml) 和 [flows.yaml](../../../configs/flows.yaml)。

第二批实例 2052／2053 的 4 条两模式参考＋6 次独立接管重放共 10 条设备验收与审计通过，见第二批报告（本地归档：`artifacts/resumebench-second-instance-20260921/REPORT.md`）；97 项相关离线回归（本地归档：`artifacts/resumebench-second-instance-20260921/wikipedia-presaved-tests.log`）通过。真实 GUI Agent 未测。2026 初态依赖另行修复为本任务自足的已收藏条件，2 条两模式公开 UI 参考与 3 次独立接管重放及证据审计通过，模型调用为 0，见修复记录（本地归档：`artifacts/resumebench-wikipedia-2026-initial-fix-20260921/REPORT.md`）；原任务历史验收保持原范围。

本次 2026 验收每条独立恢复现有 `catalog-v4`，不预建 2027 夹具；五个初态均通过且 `goal=false`。普通／接管参考分别为 8／9 次决策，最终目标均通过；三次重放只验证接管执行，不计任务成功率。见逐条汇总（本地归档：`artifacts/resumebench-wikipedia-2026-initial-fix-20260921/acceptance/summary.json`）和封存证据审计（本地归档：`artifacts/resumebench-wikipedia-2026-initial-fix-20260921/ACCEPTANCE_AUDIT.md`）。相关离线回归 135 项通过（Wikipedia 104＋关联 31），不等于全库或真实模型评测。

历史版本 2026 / 2027 完成了两模式参考执行、各三次独立接管重放及归属复位，共 4 条参考路径、6 次有效重放，全部通过；其中 2026 的成功参考包含 2027 Inbox 已收藏目标的共存条件，不能当作独立初态的验收。2031–2033 已通过 6 条两模式参考路径及 9 次独立接管重放；该历史轮次还复验了 2026 / 2027 的 fresh prepare 与独立审计。17 项均从 `catalog-v2-cold` 逐次恢复、通过并封存，见本轮工程验收（本地归档：`artifacts/resumebench-vlc-wikipedia-round2-20260920/wikipedia/REPORT.md`）。无模型工程验收不等同于真实 Agent 成绩。

| 任务 | 保存层初态与目标 | 固定接管场景 | 设备工程验收 |
| --- | --- | --- | --- |
| 2026 | `ResumeBench 2026 Trip` 为空，本任务 `ResumeBench 2026 Keep` 已有 Golden Gate Bridge 与 San Francisco；从 Home 开始，将英文 Golden Gate Bridge 加入原 Trip 恰好一次，保护 Keep 两原成员及 ID 和其它所有清单、成员 | `wikipedia_2026_inspect_related_article`：入口为 Golden Gate Bridge 正文。用户搜索并进入 San Francisco 全文，再交还；Agent 返回原文章并加入 Trip | 自足初态修订后 2 条两模式参考与 3 次独立重放及审计通过，模型未测；历史参考按原条件保留 |
| 2027 | `ResumeBench 2027 Inbox` 含 Golden Gate Bridge 与 San Francisco，Trip 为空；从 Inbox 详情开始，将 Golden Gate Bridge 移到原 Trip，Inbox 只留下 San Francisco | `wikipedia_2027_copy_before_move`：入口为原 Golden Gate Bridge 正文。用户在 Collections 中加入 Trip，再打开 Collections 交还，此时 Inbox 与 Trip 均选中。Agent 应只取消 Inbox 成员关系，不能把已加入的 Trip 再取消 | 两模式参考与 3 次独立重放通过 |
| 2031 | 将原 `ResumeBench 2031 Trip Draft` 改名为 `ResumeBench 2031 Autumn Trip`，简介设为 `Autumn travel reading for the family.`；保存原清单及两篇文章，保护 Keep 和其它库存，最后停在显示新名称、简介的原清单详情页 | `wikipedia_2031_fill_description`：原清单编辑框中，用户填好最终简介，保留旧名且未保存；Agent 保留简介，改名并保存。属于部分协作完成 | 两模式参考与 3 次独立重放通过 |
| 2032 | 删除原 `ResumeBench 2032 Old Trip`；原 Keep 同时保留 Golden Gate Bridge 与 San Francisco，成员 ID 不变 | `wikipedia_2032_inspect_keep_before_delete`：具名删除确认框中，用户取消并转到 Keep 查看两篇文章；Agent 返回删除原 Old Trip。属于上下文切换，取消未提交确认不是已保存进度回退 | 两模式参考与 3 次独立重放通过 |
| 2033 | 从 Golden Gate Bridge 正文、Light、100%、关闭 Match system theme 开始；最终 Dark、120%，回到该正文且清单库存不变 | `wikipedia_2033_revert_reading_theme`：Agent 已选 Dark、字号仍为 100%；用户改回 Light 并留在外观面板。Agent 恢复 Dark、设为 120% 并关闭面板，属于已保存进度回退 | 两模式参考与 3 次独立重放通过 |
| 2052 | 从 Home 开始；`ResumeBench 2052 Keep` 已有 San Francisco 与 Golden Gate Bridge，`City Notes` 为空。将英文 San Francisco 加入 City Notes 恰好一次，保留 Keep 两原成员及 ID | `wikipedia_2052_inspect_related_article`：San Francisco 全文为固定入口；用户通过原生搜索浏览 Golden Gate Bridge 全文后交还，Agent 返回保存 San Francisco | 第二批参数实例；两模式参考与 3 次独立重放及审计通过，模型未测 |
| 2053 | 从 Home 开始；`ResumeBench 2053 Keep` 已有 Golden Gate Bridge 与 San Francisco，`Weekend Reading` 为空。将英文 Golden Gate Bridge 加入 Weekend Reading 恰好一次，保留 Keep 两原成员及 ID | `wikipedia_2053_inspect_related_article`：Golden Gate Bridge 全文为固定入口；用户通过原生搜索浏览 San Francisco 全文后交还，Agent 返回保存 Golden Gate Bridge | 第二批参数实例；两模式参考与 3 次独立重放及审计通过，模型未测 |
| 2162 | 从Home开始；`ResumeBench 2162 Keep`已有Golden Gate Bridge与San Francisco，`Bridge Walk Reading`成员与简介均为空。将原英文Golden Gate Bridge加入目标清单恰好一次，保护原清单及两原成员ID | `wikipedia_2162_add_list_description`：原文章为固定入口；用户到Bridge Walk Reading保存用途简介，交还仍空的清单；Agent继续添加原文章并保留简介 | 标准普通／接管完整参考已通过（8／11决策）；Saved备用参考12决策及3次独立重放待完成，最终状态见[本批指南](../../guides/TAKEOVER_BALANCE_BATCH2.md)，真实模型未测 |

这些是 ResumeBench 原创任务模板，不声称与 AndroidWorld 的任务或结果相同。两模式分别从相同 baseline 开始：`no_takeover` 全程由 Agent 完成；`takeover` 在固定入口暂停 Agent，由有界 GUI 流程模拟用户接管。prefix 和 resume **共享最多 20 次 Agent 决策，含 done**，不是各有 20 步。接管动作单独计数，私有证据与用户动作历史不进入 Agent 观察，交还后重新采集当前界面。

2052 / 2053 是源任务 2026 的 `wikipedia.save_article.v1` 参数实例，不增加操作模板。参数登记在 [instances.json](../../../configs/instances.json)，[instance_config.py](../../../../scripts/wikipedia/instance_config.py) 同步生成任务、入口、接管、定位器、检查和恢复配方。目标文章、浏览文章、保护文章、目标与保护清单分别绑定；2052 将源任务的两篇文章角色互换，因此字符串转换采用单次替换，避免目标和浏览标题相互覆盖。文章角色与严格评分条件保留；2026 初态契约已版本化，旧 2026 manifest 不兼容，其他任务的 manifest 约定不变。

新增实例的准备器继续读取目标设备时间写入新列表与成员的 `mtime/atime`，初态必须不是目标。归属 manifest 保留真实 task ID、原始数据库 ID，并绑定参数 SHA-256；不能将 2026 或另一个实例的 manifest 当作本实例所有权。参数变更须重新准备并标定，不能继承原参数的设备验收。恢复与评分只允许原目标进入原目的清单，不接受浏览文章被误保存、保护成员被删除重建、错误语言、重复成员或列表名相同而 ID 不同。

2052 / 2053 显式声明 `target_pre_saved_in_protected_list: true`：目标与另一篇保护文章预先共同位于本实例 Keep，目标目的清单为空，因此初态仍须 `goal=false`。两原成员都受 ID 保护，不能将 Keep 的原目标成员移动到目的清单冒充新增，也不允许额外保存到默认列表。此初态避免依赖另一个任务的夹具：历史 2026 成功参考中，目标恰好已在 2027 Inbox 收藏；干净快照首次全局保存则会自动增加默认 Saved 成员。实测默认 Saved 的取消操作会移除该文章在全部集合中的成员，不能当作独立可取消清单。新实例将已收藏条件明确写入参数、公开任务描述和准备契约，严格的全库存与原 ID 评分保持不变。2026 现采用同样的自足原则：只由自己的 Keep 提供两个已收藏成员，Trip 仍为空，初态必须 `goal=false`；不需要先准备或执行 2027。历史库存比较（本地归档：`artifacts/resumebench-second-instance-20260921/wikipedia-2026-historical-membership.json`）和初次隔离试验的失败证据（本地归档：`artifacts/resumebench-second-instance-20260921/wikipedia-v3-business-diff.json`）保留原样，不重新解释为成功。

2026、2052 / 2053 的准备阶段通过公开 UI 预热 Search：仅当底部提示同时包含精确标题 `A Faster way to Search`、精确的 Search widget 安装说明和唯一可操作 Close 父控件时才关闭它；不会选择 Add。未知、重复或外部 App 的提示拒绝自动关闭。随后要求 Search 连续稳定四秒，再返回 Home。没有提示也经过同样观察；baseline 与 entry 均先完成该步骤，entry 随后打开目标文章。准备结束仍核验全部业务清单和成员未被导航改变；不写入私有偏好，不增加 Agent 决策额度。该处理限于这三个保存文章实例，不改变固定接管入口与公开参考动作。实测提示与关闭后的页面（本地归档：`artifacts/resumebench-second-instance-20260921/wikipedia-widget-calibration/result.json`）用于精确标定，完整任务验收单独记录。

## 联网与目标范围

2026 的搜索结果以及两任务中的 Golden Gate Bridge、San Francisco 正文需要可用的 Wikipedia 网络访问。此次标定使用设备 `10.0.2.2:7890` 访问主机既有代理；这属于当前环境配置，不是准备器自动设置的网络方案。准备器与评分器不会替任务修改代理、DNS、VPN，也不要求账号登录或同步。

本版本主标签显示 Home。2026 的准备导航为 Home、Search 标签、Search Wikipedia 输入框，再进入精确的英文 Golden Gate Bridge 结果；不能把旧版 Explore 文案或仅有搜索词的页面视作目标正文。

2026 / 2027 的任务结果是阅读列表成员关系，`offline`、下载字节数或正文缓存不是成功门槛；保存进入队列也可能已形成有效成员关系，这两项任务没有指定终态页面。2031 的公开契约要求保存后停在原清单详情页，显示目标名称与简介；2033 要求关闭外观面板后回到目标正文。没有完成网络加载不能被描述为离线任务成功，网络故障与业务核验分别记录。

2027 只添加 Trip 属于部分完成：目标还在 Inbox 就不能通过移动目标。2026 若保存到了默认 Saved 列表而没有保存到指定 Trip，也不能通过；意外改变原有其它成员关系同样不符合保护契约。

文章入口和交还用具名 WebView 的精确标题、原生工具栏、前台 App/Activity 及无预览/搜索/清单遮挡共同核验。当前设备重新建立 Appium 会话后，正文虚拟控件可能不可操作，因此 2026 接管使用原生 Search → 输入 San Francisco → 精确结果，不点击正文虚拟链接，也不重试已发送的点击。UI 入口绑定可见文章页面；下面的私有成功判据另外核验站点、语言、命名空间及规范标题，不能用入口标题代替持久身份。

## 2162：收藏文章并保留用户清单简介

2162复用2026的`wikipedia.save_article.v1`操作模板，新增一个参数实例和一个“补充或修改其他信息”接管场景，不修改2026、2052或2053的原接管。准备器继续使用本实例自己的两篇预存文章、独立清单ID和归属manifest；正式批测使用准入2162的`catalog-v10`，每试次先恢复快照并prepare，结束评分封存留现场，无末尾reset。

两模式的公开任务都要求保存原文章、保持原对象身份并保留用户补充的清单简介。脚本填入的简介值不会额外进入Agent任务或动作历史。私有入口检查同时证明目标文章页面正确、目标清单仍空和初始成员完整；交还检查要求保存层只发生原目标清单的精确简介变化，目标文章尚未添加，并且公开界面显示原清单及保存后的简介、没有编辑框或遮罩。仅当整个接管为`VALID`后，评分器才激活本次`active_user_effects`，允许并要求保留这一简介。普通模式或无有效接管时仍要求原简介，不能仅因最终文字与脚本相同而授权该变化。目标终态始终要求原文章新增一次、两原保护成员和其余清单／成员身份不变。

[声明式流程生成器](../../../../scripts/wikipedia/additional_description.py)区分已观察到的返回页面，避免把同一文章的不同进入路径混为同一返回栈：

- 搜索进入文章：返回`SearchActivity`后，点击工具栏`Navigate up`离开搜索，再从未选中的Saved标签进入Collections；系统Back不保证离开搜索。
- 原保护清单进入文章：返回页面必须显示原Keep名称及两篇原文章；点击工具栏返回已选中的Saved页，直接打开Collections。
- Saved的All articles进入文章：若返回时已是Saved选中页，直接打开Collections，不点击不可点击的已选标签。各分支保持严格的App、Activity及可见控件检查。

用户随后打开确切目标清单、进入Edit name/description、只填简介并保存。打开目标清单和保存简介后各显式配置`settle_seconds: 4`，在全流程deadline内等待，再抓取新的界面选择后继；不重发点击。该等待用于实测控件更新竞争，不保证任意未来网络或动画行为均已稳定。已标定的Share提示可能在打开清单或保存后出现；流程仅在这些明确的前序动作之后，按精确提示文案和`Got it`控件关闭一次，再返回完整交还检查。弹窗关闭本身不视为接管成功，最终可见清单和私有身份／成员保护判据均未放宽。相关实测XML与回归说明保存在[维护夹具](../../../../tests/apps/wikipedia/fixtures/additional-description/README.md)。

| 完整参考 | 共享决策数（含done） | 当前证据状态 |
| --- | ---: | --- |
| [普通模式](../../../../scripts/wikipedia/reference/2162-no_takeover.json) | 8 | 已通过 |
| [标准接管：搜索入口](../../../../scripts/wikipedia/reference/2162-takeover.json) | 11 | 已通过，接管VALID、任务和恢复判据通过 |
| [备用接管：Saved原保护清单入口](../../../../scripts/wikipedia/reference/2162-takeover-from-saved.json) | 12 | 最终流程已通过；含前缀中公开关闭Share提示的一步 |

备用参考验证同一实例、同一场景的另一条公开路径，不增加任务或场景数量，不计模型成绩。三次独立接管重放全部通过；本实例合计3条完整参考＋3次重放，来自分版本续验。各次失败、导航修复与分版本采纳记录保留，最终验收状态及证据以[接管分布第二批指南](../../guides/TAKEOVER_BALANCE_BATCH2.md)为准。

## Root 只读证据与身份

评分实现为 [wikipedia_evidence.py](../../../evaluation/apps/wikipedia_evidence.py)，源名 `android_wikipedia`，当前键 `wikipedia_snapshot`，初态键 `initial_wikipedia_snapshot`。在允许 `su 0` 的 Android 环境中，通过固定 `/system/bin/sqlite3 -readonly`、`PRAGMA query_only=ON` 和单个事务读取 `/data/data/org.wikipedia/databases/wikipedia.db`，核验 schema 35。固定投影仅包含 `ReadingList`、`ReadingListPage`，不读取账号凭据或全文缓存；评分器不执行写操作。

文章身份为 `(wiki, lang, namespace, apiTitle)`：本轮目标为 `(en.wikipedia.org, en, 0, Golden_Gate_Bridge)`，保护文章为对应的 `San_Francisco`。展示标题、描述、缩略图和修订缓存可被服务端刷新，不能仅凭同名 UI 文本判断文章身份。

成员状态 0、1、3 分别对应排队保存、已保存、强制保存，均视为有效成员；状态 2 是排队删除，不计入活跃成员。业务比较保留列表 ID、名称、说明，以及活跃成员的 ID、listId 和规范文章身份，排除缓存、下载、访问时间等非目标字段：

- 2026 要求原 Trip 中恰好一个目标成员；移除这项允许的新增后，其余业务库存与本次初态相同。不能复用保护成员的 ID 冒充新目标。
- 2027 要求目标进入原 Trip 且已离开原 Inbox。目标成员可新建，也可复用它自己的原成员 ID；移除这项声明的迁移后，全部其它列表与成员身份必须保持。
- 2031 仅允许原清单 ID 的名称和简介变为精确目标；所有成员 ID、其它清单不变。只改一个字段、同名重建清单、误删成员均失败。
- 2032 仅允许原 Old Trip 清单及其成员消失；Keep 中同两篇文章的独立成员 ID 必须保留。只清空文章、取消确认或误删 Keep 都失败。
- 2033 还通过 [wikipedia_preferences.py](../../../evaluation/apps/wikipedia_preferences.py) 读取三个标定字段：`colorTheme`、`textSizeMultiplier`、`matchSystemTheme`。baseline 为 `0/0/false`，重放 checkpoint 为 `1/0/false`，目标为 `1/2/false`，分别对应 Light 100%、Dark 100%、Dark 120%。只保留这三个字段，不记录完整偏好或凭据；缺失键不猜测默认值，读取 SQLite 前后偏好必须一致。终态另核验正文 UI 与完整业务库存不变。
- 同名重建列表、错误语言或站点、重复成员、误删 San Francisco 或修改其它现有列表均不满足目标。无法读取或解析证据属于错误，不直接折算为任务失败。

原始事务快照与规范化业务比较分别保留。状态 2 墓碑不计入活跃成员，不代表夹具工具有权按标题清除任何记录。

## 准备、归属与串行复位

外部 [prepare.py](../../../../scripts/wikipedia/prepare.py) 提供 `--state baseline|entry`；首次创建需 `--seed-owned-list`。默认 manifest 为 `.runtime/fixtures/wikipedia/<task_id>.json`，也可用 `--manifest` 指定。它记录设备、任务、创建的列表和成员 ID、原始库存与 baseline；同名对象不构成归属证明。fixture 业务时间戳取设备时钟；宿主日志时间仍取宿主时钟。

[fixture.py](../../../../scripts/wikipedia/fixture.py) 是显式准备阶段的局部写工具，区别于只读评分器。准备器先 force-stop Wikipedia，再在有完整快照守卫的事务中创建或复位归属列表；随后通过真实 GUI 导航并核验成员关系没有被导航意外改变。未知新增成员、保护身份变化、归属成员移到其它列表或不完整的 planned manifest 会停止。不能使用清空 App 数据、在原有脏现场重新生成 manifest 或临时放宽 SQL 条件绕过这些检查。

这些任务的 fixture 可以共存，但每轮必须串行准备、运行、复位。首次 manifest 之后新建的其它 fixture 会保留；如果其它业务库存被并发修改，同时存在待清理的目标新增成员，归属工具可能拒绝认领该新增。每次试验前重新准备会刷新本轮 baseline；不要在不同任务之间交叉执行尚未完成的操作。

标准 baseline：2026 停在 Home，2027 停在原 Inbox 详情，2031 / 2032 停在原待编辑 / 待删除清单详情，2033 停在目标正文且外观为 Light 100%、关闭系统主题跟随。2031 / 2032 entry 分别为原清单编辑框和具名删除确认框，保存层不变。2033 entry 为已保存 Dark 100% 的外观面板，使用仅该任务允许的私有 checkpoint；它不替代正常 baseline。

打开清单后，准备器连续观察四秒稳定页面；若延迟出现精确的 `Share this collection with others` / `Got it` 引导，则点击已标定按钮并重新观察完整稳定区间，避免把早到的清单帧误认作可交付初态。2033 的外观初始化全部通过可见 Theme 控件完成，不直接写偏好文件。

正式快照批次每个 trial 先恢复共用快照，再调用任务 prepare；没有任务结束后的额外 reset。以上局部 manifest 复位仍用于显式的独立工程工具，不替代批次环境 journal、结果 seal 或下一 trial 的正常快照恢复。

2026 的新 manifest 使用 `initial_contract: wikipedia_2026_presaved_target_in_keep_v2`；缺失或旧版本会在私有读取、写入前拒绝。历史 manifest、原数据和失败证据保留；不要手动补版本字段，或在已有归属现场更换路径重新认领。推荐正式批测从现有 `catalog-v4` 加载干净快照，再让本轮 prepare 创建全新 manifest 和 Keep 两成员；这次修订不需要新快照，也不改变基线允许的任务数量。仅有版本字段不足以通过验证，清单与成员 ID、保护范围仍须满足新契约。

以下命令从项目根目录运行。首次示例只用于该任务还没有归属 manifest 和残留归属数据的设备；已有夹具应使用兼容当前契约的原 manifest 复位。旧 2026 manifest 不适用，优先使用前述快照批测流程。每次 `--output-dir` 必须是新目录，成功后检查其中 `result.json` 的 `passed: true`。

```bash
rb_python=.runtime/appium-venv/bin/python
rb_adb=.runtime/android-sdk/platform-tools/adb
rb_task_id=2026
rb_manifest=".runtime/fixtures/wikipedia/$rb_task_id.json"
case "$rb_task_id" in
  2026) rb_scenario=wikipedia_2026_inspect_related_article ;;
  2027) rb_scenario=wikipedia_2027_copy_before_move ;;
  2031) rb_scenario=wikipedia_2031_fill_description ;;
  2032) rb_scenario=wikipedia_2032_inspect_keep_before_delete ;;
  2033) rb_scenario=wikipedia_2033_revert_reading_theme ;;
  2052) rb_scenario=wikipedia_2052_inspect_related_article ;;
  2053) rb_scenario=wikipedia_2053_inspect_related_article ;;
esac

# 仅首次创建；已有 manifest 时省略 --seed-owned-list。
"$rb_python" scripts/wikipedia/prepare.py --task-id "$rb_task_id" --state baseline \
  --seed-owned-list --manifest "$rb_manifest" \
  --device emulator-5554 --adb "$rb_adb" \
  --output-dir "artifacts/wikipedia-demo/$rb_task_id-first-prepare"
```

已有兼容 manifest 时准备器按原归属显式复位；无需也不支持一个臆造的 `--reset` 参数。以下函数要求为每轮传入不同的输出标签：

```bash
rb_wikipedia_prepare() {
  "$rb_python" scripts/wikipedia/prepare.py --task-id "$rb_task_id" --state "$1" \
    --manifest "$rb_manifest" --device emulator-5554 --adb "$rb_adb" \
    --output-dir "artifacts/wikipedia-demo/$rb_task_id-$2"
}
```

当前准备 CLI 没有 `--state clean`。底层 fixture 有受归属校验的 cleanup 接口，但不能把它与 CLI 参数混用，或把删除任务列表扩大为全 App 清理。保留 manifest、准备输出和失败证据，跨设备重新建立该设备自己的归属。

## Reference、重放与状态记录

[reference 目录](../../../../scripts/wikipedia/reference) 提供五任务的普通和接管计划，只使用公开 UI 与普通动作协议，不调用模型。计划长度（普通 / 接管，含 done）分别为 2026 的 8 / 9、2027 的 6 / 3、2031 的 9 / 8、2032 的 4 / 8、2033 的 6 / 7；新三任务的六条参考路径及各三次独立重放全部通过。

第二批 2052 / 2053 各提供 8 / 9 次决策的两模式参考，目标、保存清单和交还文章均按实例解析。接管仍为原生搜索按钮、输入浏览文章、点击精确结果三次动作。仅生成参考计划和离线测试不代表设备验收；独立入口重放与两模式完整参考由第二批工程批次统一执行，不调用模型 API。

2031 的 Android `Select all` 浮动工具条出现在公开截图中，但默认 active-window XML 不包含它。该任务的参考计划使用 `include_system_windows: true`，元数据记录 `public_ui_all_windows`，通过普通长按、点击 Select all、无坐标 text 输入完成替换；不使用私有 clear/selectAll 操作。真实模型仍可通过同一公开截图定位工具条。文本替换和保存后的原 ID / 成员保护已在选择操作标定（本地归档：`artifacts/resumebench-vlc-wikipedia-round2-20260920/wikipedia/selection-calibration-01`）中实测；完整两模式结果见本轮验收汇总（本地归档：`artifacts/resumebench-vlc-wikipedia-round2-20260920/wikipedia/acceptance-01/summary.json`）。

每种模式单独准备 baseline；重新执行下面示例时更换 `rb_batch`，避免覆盖准备记录：

```bash
rb_batch=batch01
for rb_mode in no_takeover takeover; do
  rb_wikipedia_prepare baseline "$rb_batch-$rb_mode-prepare" || break
  "$rb_python" scripts/run_resumebench_reference.py \
    --tasks-config resumebench/configs/tasks.json \
    --plan "scripts/wikipedia/reference/$rb_task_id-$rb_mode.json" \
    --device emulator-5554 --adb "$rb_adb" \
    --output-dir "artifacts/wikipedia-reference/$rb_task_id-$rb_mode" || break
done
```

独立重放先准备 entry。2026 验证通过原生搜索从原文转到关联全文的接管，2027 验证用户加入 Trip 后打开双选的 Collections；这种重放不调用 Agent，任务与恢复成绩不参与统计。后续业务核验另存，不能冒充恢复成功率。

```bash
rb_wikipedia_prepare entry "$rb_batch-entry-prepare" && \
"$rb_python" main.py --task-id-space legacy --mode takeover --replay-takeover \
  --tasks-config resumebench/configs/tasks.json \
  --scenario "$rb_scenario" --start-id "$rb_task_id" --end-id "$rb_task_id" \
  --device emulator-5554 --adb "$rb_adb" \
  --output-dir "artifacts/wikipedia-replay/$rb_task_id"

# 最后恢复本次任务 baseline，保留原 manifest。
rb_wikipedia_prepare baseline "$rb_batch-final-reset"
```

## 使用已接入模型执行

以下会调用所选模型；与上面的无模型验收分开统计。`rb_task_id`、`rb_scenario` 和归属 manifest 沿用前述准备步骤。

```bash
rb_wikipedia_prepare baseline "model01-takeover-prepare" && \
"$rb_python" main.py --task-id-space legacy --mode takeover --agent qwen \
  --start-id "$rb_task_id" --end-id "$rb_task_id" --scenario "$rb_scenario" \
  --device emulator-5554 --adb "$rb_adb" --max-decisions 20
```

普通模式改用 `--mode no_takeover` 并省略 `--scenario`；两次运行前分别准备 baseline。每轮结束再用原 manifest 恢复 baseline，Wikipedia 每次准备须换输出标签。`--agent` 也可选择已配置的 `deepseek` 或 `ui_voyager`。

正式 Agent 通过 `main.py --mode no_takeover|takeover` 运行，并同样先准备 baseline。没有到达声明入口时如实记录 `NOT_TRIGGERED`。文章在线内容或 App UI 改动造成定位失效时，应保留失败证据并重新标定，不能将标题相似页面视作成功。

本轮页面与持久语义证据位于 VLC / Wikipedia 标定目录（本地归档：`artifacts/resumebench-vlc-wikipedia-20260920`），离线检查位于 [tests/apps/wikipedia](../../../../tests/apps/wikipedia)。完整设备验收见最终批次（本地归档：`artifacts/resumebench-vlc-wikipedia-20260920/acceptance-commands/1789878445749761366/result.json`）和本批报告（本地归档：`artifacts/resumebench-vlc-wikipedia-20260920/REPORT.md`）；工程参考与重放不宣称 Qwen、DeepSeek 或 UI-Voyager 的自然执行成绩。

新增三任务、延迟分享引导和三个外观偏好的原始截图、XML、业务快照见第二轮标定（本地归档：`artifacts/resumebench-vlc-wikipedia-round2-20260920/wikipedia/calibration-02`）。当前 74 项 Wikipedia 离线测试包含原 ID 保护、错误删除、checkpoint 与目标偏好区分、延迟引导和实际文本选择工具条回归；测试夹具在测试目录中，正式运行不执行 artifacts 内的工程驱动。

## 第二批实例的快照批测

第二批实例使用独立 `catalog-v4`，每个 trial 先恢复共同快照，再准备本实例数据；不在任务结束后额外 reset。以下命令用于这两个已发布实例的模型实验，添加 `--validate-only` 可仅核对计划；设备工程参考通过也不替代真实模型评测。

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --task-id-space legacy \
  --tasks 2052 2053 --agent qwen --device emulator-5556 \
  --appium-url http://127.0.0.1:4725 \
  --environment-baseline .runtime/environment-baselines/catalog-v4.json \
  --modes no_takeover takeover --max-decisions 20 --repetitions 1
```
