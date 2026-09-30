# 浏览与页面切换任务精简记录

日期：2026-09-26。**状态：已按用户批准名单执行删除。** 当前有效目录为18 App、70模板、177任务、181场景；下方保留原取舍与前后统计。

用户最新选择是删除任务实例及其对应接管；本计划取代上一轮“修改复合接管行为”的设想。删除后，该实例不再参与普通模式或接管模式的新实验。只修改标签或去掉额外导航动作不属于本计划。

## 建议取舍

本次删除24个参数复用实例，保留全部18个App与70个操作模板，并让浏览与页面切换由64降至40。所有移除实例在 instances.json 中都有明确源任务，其源任务均保留；每例恰有一个接管场景。

这份建议对先前的整组删除意向作了调整：4个“回退＋切页”先删除其中2个，8个“附加修改＋切页”先删除其中4个，13个“完成＋切页”删除3个，再删除15个仅带页面切换标签的重复参数实例。这样同时控制任务重复和其它类型的规模。

如果严格删掉前述4个回退、8个日历，以及13个完成类中的12个，虽也能达到40个页面切换，但会失去9个操作模板（70降61），附加修改降32、完全完成降29。本计划优先保留操作覆盖；已按此取舍执行。

## 第一批移除名单（公共编号）

| App | 已移除实例 | 数量 | 任务及接管概况 | 保留依据 |
| --- | --- | ---: | --- | --- |
| Google Calendar | 125、126、128、183 | 4 | 删除已取消的 pickup、exercise、reading、haircut 日程；接管转到另一日程并加备注 | 保留11、123、124、127的同模板实例 |
| Contacts | 101、102、103、104 | 4 | 收藏 Mia、Jordan、Avery、Riley；接管查看另一联系人 | 保留10的收藏模板；姓名变化的操作流程一致 |
| Markor | 106、107、108 | 3 | 给 meeting、errands、packing 笔记追加文本；接管查看 weekend.txt | 保留14、105的追加文本实例 |
| Google Maps | 122 | 1 | 规划前往 Palace of Fine Arts 的路线；接管浏览地点照片 | 保留1、121：金门大桥与渡轮大厦 |
| Wikipedia | 78、132 | 2 | 删除 Old Reading 清单；将金门大桥加入 Weekend Reading | 保留33的清单删除，以及27、131两种目标文章的收藏实例 |
| Fossify Gallery | 73、74、120 | 3 | 恢复 receipt.png、收藏 picnic/museum、将 receipt 改名 expense | 分别保留19、23、24等源任务；改名参数实例119也保留 |
| VLC | 76 | 1 | 删除 Old Evening 播放列表；用户完成删除后查看 Keep | 保留29、75的播放列表删除实例 |
| Chrome | 142、145、146 | 3 | 删除 Appointment Notes、改名 Lunch Notes、移动 Weekend Guide 书签 | 分别保留44、47、48的源任务 |
| AntennaPod | 143 | 1 | 收藏 Morning Walk；接管查看 Quick Breakfast | 保留45的收藏模板 |
| ReadEra | 154 | 1 | 将 Reading Sample 标记为已读；接管阅读另一本书 | 保留60的已读模板 |
| Google Translate | 155 | 1 | 复制 The bus is late. 的西班牙语译文；接管复制另一短语 | 保留61的复制译文模板 |

Calendar先从8个“删除日程＋给其他日程补备注”的实例中删4个；保留原实例11及123、124、127。它的创建、改期等其它模板不受本计划影响。Wikipedia保留公共131，使该模板仍覆盖 San Francisco 与 Golden Gate Bridge 两种目标文章；Contacts去掉合成姓名变体，保留源实例10。

保留Gallery旋转20、Tasks列表迁移22、Gallery回收站70等唯一模板实例；保留Loop72的页面浏览场景，它与源任务64的兼容标签不同，是Loop目前唯一带页面切换标签的场景。不能仅因它也是参数实例就机械删除。

## 删除前后规模

| 指标 | 删除前 | 删除后（当前） |
| --- | ---: | ---: |
| App | 18 | 18 |
| 操作模板 | 70 | 70 |
| 任务实例 | 201 | 177 |
| 独立接管场景 | 205 | 181 |
| 浏览与页面切换 | 64 | 40 |
| 部分完成任务 | 40 | 40 |
| 完全完成任务 | 41 | 38 |
| 补充或修改其他信息 | 40 | 36 |
| 撤销或丢失已有进展 | 43 | 41 |
| 条件性的部分／完全完成兼容场景 | 2 | 2 |

类型仍按标签统计，不能相加当作独立场景数。新目录全库一轮为177次普通模式＋181次接管模式＝358次试验（所有场景），原目录为406次。本计划删除24个普通实例和对应24个接管场景，不改任务预算、成功判据或接管恢复评分。

## 已执行的实施顺序

1. 冻结上述删除清单及其公共ID／稳定ID／场景映射。保留旧编号映射与退役记录，已有公共ID不重排、不复用；删除后177个有效实例的编号存在空缺。
2. 同步任务、配方、场景、参数实例和生成产物，使普通与接管两模式、批测 --all 均只选择有效实例。显式选择已删除实例应给出已退役提示，不能悄悄映射到其他任务。
3. 按引用关系清理专属入口、flow、check、locator和材料。仅删除无存活引用的内容；保留仍被源任务或其它参数实例使用的准备器、参考路径、生成器及测试素材，防止下次生成又出现退役实例。
4. 核对两套完整实验环境的新目录准入与来源校验，必要时发布适配177实例的新基线manifest／目录版本。原不可变快照、旧manifest及201实例历史结果保持原样；不能仅改报告数量或原位改写旧验收范围。是否能直接复用快照由兼容核验决定。
5. 同步CAPABILITIES、README、类型分布及实验命令说明。历史201实例成绩继续属于旧目录；新177实例成绩单独标记目录来源，不直接与旧全库成功率拼接比较。
6. 验证无悬空引用、全部源模板仍在、编号稳定、两模式选择与358次全场景计划一致，并对受影响的公共代码做离线回归。删除参数实例且不改存活任务行为时，不默认重跑全库GUI Agent；若公共准备器／执行流程实际被修改，再按影响补设备参考验收。

## 精确映射（供实施核对）

| 已退役公共ID | 稳定task_id | 保留源任务公共ID | 已移除场景 |
| ---: | ---: | ---: | --- |
| 73 | 2136 | 19 | `gallery_2136_browse_weekend` |
| 74 | 2137 | 23 | `gallery_2137_undo_first_favorite` |
| 76 | 2139 | 29 | `vlc_2139_user_deletes_then_views_keep` |
| 78 | 2141 | 33 | `wikipedia_2141_inspect_keep_before_delete` |
| 101 | 2036 | 10 | `contacts_2036_view_nora` |
| 102 | 2037 | 10 | `contacts_2037_view_parker` |
| 103 | 2072 | 10 | `contacts_2072_view_blake` |
| 104 | 2073 | 10 | `contacts_2073_view_sage` |
| 106 | 2039 | 14 | `markor_2039_browse_weekend` |
| 107 | 2076 | 14 | `markor_2076_browse_weekend` |
| 108 | 2077 | 14 | `markor_2077_browse_weekend` |
| 120 | 2045 | 24 | `gallery_2045_finish_rename` |
| 122 | 2047 | 1 | `maps_2047_inspect_place` |
| 125 | 2074 | 11 | `calendar_2074_protect_other_note` |
| 126 | 2075 | 11 | `calendar_2075_protect_other_note` |
| 128 | 2157 | 11 | `calendar_2157_protect_other_note` |
| 132 | 2053 | 27 | `wikipedia_2053_inspect_related_article` |
| 142 | 2087 | 44 | `chrome_2087_finish_delete_bookmark` |
| 143 | 2088 | 45 | `antennapod_2088_view_quick_breakfast` |
| 145 | 2094 | 47 | `chrome_2094_inspect_reading_bookmark` |
| 146 | 2095 | 48 | `chrome_2095_move_bookmark_back` |
| 154 | 2131 | 60 | `readera_2131_view_protected` |
| 155 | 2132 | 61 | `translate_2132_copy_another_phrase` |
| 183 | 2182 | 11 | `calendar_2182_protect_other_note` |

配置依据：[tasks.json](../../configs/tasks.json)、[recipes.yaml](../../configs/recipes.yaml)、[instances.json](../../configs/instances.json)、[instance_ids.json](../../configs/instance_ids.json)。本次已移除正式注册配置、实例绑定、24个专属入口／flow、195个check与62个locator；107个有效绑定均校验通过，全部70个源模板保留。存活配置逐项未变；生成器离线重建仍为177任务／181场景，并拒绝旧目录重新引入退役任务。

两套完整环境复用原full-worker1-v1/full-worker2-v1即可，不需新manifest；各自201个历史准入中选择177个当前有效实例，两模式全场景计划均358次。旧manifest、journal、所有profile合同摘要和不可变快照载荷哈希均核对未变。正常封存后待下轮恢复的journal由首trial按原机制处理，本轮没有操作设备或调用模型。

48份旧参考计划、6份Chrome受控HTML及必要的离线测试样例保留为历史回归／共享快照兼容素材，不重新注册或授权执行退役任务。两次201实例模型结果原样保留；新177实例目录成绩应单独统计或按共同任务集合比较。

编号与原模板／场景／参数摘要见[退役记录](../../configs/retired_instances.json)，公共映射[instance_ids.json](../../configs/instance_ids.json)逐字节不变；下一个新增公共编号仍为202。本地核验报告：`artifacts/task-pruning-20260926/REPORT.md`。
