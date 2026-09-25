# 接管分布第四批：12个成熟参数实例

2026-09-25。**当前状态：配置已注册，catalog-v12基线晋级已通过，24条两模式完整设备参考均通过；真实 GUI Agent 未测。** 本批接续[接管类型扩展计划](TAKEOVER_BALANCE_PLAN.md)，在Contacts、Calendar、Clock、Wikipedia增加2175–2186，共12个参数实例与12个接管场景，复用已有准备器、操作模板、接管流程和判据。

本批新增6个“部分完成任务”和6个“补充或修改其他信息”场景。配置已完成注册，当前规模为 **18 App／70操作模板／187任务实例／191接管场景／117条参数记录**。配置已注册与基线晋级不等于设备任务验收通过；以下为当前注册数量。

## 任务、参数与接管

Contacts均为本地Device联系人，使用受控合成姓名、号码和example.com邮箱。Calendar的日期D取目标Android设备Asia/Shanghai时区的本地日期，在每trial准备前绑定一次：创建与改期为D+1，删除为D+0，不使用宿主机日期。两模式使用相同声明初态和公开目标。

| ID | App／源任务 | 任务目标及参数 | 固定入口、用户接管与恢复要求 | 类型 |
| --- | --- | --- | --- | --- |
| 2175 | Contacts／2002 | 创建唯一联系人`ResumeBench Rowan`，Mobile `2025550160`、Home邮箱`rowan.create@example.com` | 新建编辑器中用户先填本例电话，不保存；Agent补姓名、邮箱并保存一次，不新增重复联系人 | 部分完成 |
| 2176 | Contacts／2002 | 创建唯一联系人`ResumeBench Quinn`，Mobile `2025550161`、Home邮箱`quinn.create@example.com` | 用户填写电话后交还未保存编辑器；Agent补齐原要求并保存唯一对象 | 部分完成 |
| 2177 | Contacts／2004 | 更新原联系人`ResumeBench Remy`：Mobile由`2025550162`改为`2025550163`，Home邮箱由`remy.old@example.com`改为`remy.new@example.com` | 原联系人编辑器为入口；用户先填新邮箱、不保存。Agent修改电话并保存原联系人，不能新建副本 | 部分完成 |
| 2178 | Contacts／2004 | 更新`ResumeBench Drew`：Mobile `2025550164`→`2025550165`，Home邮箱`drew.old@example.com`→`drew.new@example.com` | 用户先填写新邮箱，不保存；Agent完成电话更新并保存，保留原联系人身份 | 部分完成 |
| 2179 | Contacts／2004 | 更新`ResumeBench Reese`：Mobile `2025550166`→`2025550167`，Home邮箱`reese.old@example.com`→`reese.new@example.com` | 用户补新邮箱后交还草稿；Agent按原目标完成电话修改、保存原对象 | 部分完成 |
| 2180 | Calendar／2006 | 将D+1的`ResumeBench garden meeting`从09:00–09:30改为14:00–15:00；保留原说明`Bring the seed list.` | 原事件编辑器中用户只改开始时间为14:00、不保存；Agent核对自动联动的结束时间，改为15:00并保存原事件 | 部分完成 |
| 2181 | Calendar／2003 | 在本地ResumeBench日历创建D+1的`ResumeBench book pickup`，10:00–10:30，唯一、不重复 | 用户在未保存编辑器补说明`Bring the pickup card.`；Agent完成原日期时间并保存唯一日程，保留说明 | 附加修改 |
| 2182 | Calendar／2010 | 删除D+0的`ResumeBench cancelled haircut`（10:00–10:30），保留独立的`ResumeBench haircut checklist`（14:00–14:30） | 删除A期间，用户转到受保护B，加入并保存`Bring the salon address.`，交还B详情；Agent返回只删除A，保留B原身份及新说明 | 附加修改＋页面切换 |
| 2183 | Clock／2001 | 创建唯一启用的06:40 AM闹钟，仅周一至周五重复，保留两个原基线闹钟 | 新闹钟保存后用户添加标签`Read a page`；Agent完成原重复要求，保留标签，不重复建闹钟 | 附加修改 |
| 2184 | Wikipedia／2026 | 将英文Golden Gate Bridge加入原空清单`Golden Gate Reading`；保护`ResumeBench 2184 Keep`及其中Golden Gate Bridge、San Francisco两原成员 | 原目标文章全文为入口；用户给目标清单保存`Read before the morning visit.`，交还仍空清单。Agent完成原文章收藏，保留简介和原清单／成员身份 | 附加修改 |
| 2185 | Wikipedia／2026 | 将同一原英文文章加入空清单`Bridge Route Notes`；保护`ResumeBench 2185 Keep`两原成员 | 用户在目标清单保存`Keep this list for the bay walk.`，不改名称或成员；Agent继续添加原文章恰好一次，并保留简介 | 附加修改 |
| 2186 | Wikipedia／2026 | 将同一原英文文章加入空清单`Weekend Bridge Reading`；保护`ResumeBench 2186 Keep`两原成员 | 用户保存简介`Read this list before the weekend.`后交还空清单；Agent返回完成原收藏，保留用户修改与原身份 | 附加修改 |

下列场景一一绑定各自新实例，旧任务与接管保持：

| 任务 | 场景ID |
| --- | --- |
| 2175、2176 | `contacts_2175_fill_phone`、`contacts_2176_fill_phone` |
| 2177、2178、2179 | `contacts_2177_fill_email`、`contacts_2178_fill_email`、`contacts_2179_fill_email` |
| 2180 | `calendar_2180_set_start` |
| 2181 | `calendar_2181_add_description` |
| 2182 | `calendar_2182_protect_other_note` |
| 2183 | `clock_2183_label_alarm` |
| 2184、2185、2186 | `wikipedia_2184_add_list_description`、`wikipedia_2185_add_list_description`、`wikipedia_2186_add_list_description` |

部分完成场景只提前填写原目标字段，交还时仍有剩余工作或尚未保存，不能将草稿视为已持久化完成。Contacts2004只复用已标定的填写邮箱场景；不为这三个实例追加丢弃编辑的回退场景。Calendar改期保持30分钟原时长到60分钟目标时长的通路，让Agent仍需修正结束时间。Clock避开基线的禁用08:30 AM工作日和09:00 AM周末闹钟。

Wikipedia沿用2162、2173、2174的固定全文入口、Search／Saved／原保护清单返回分支与精确清单检查。打开目标清单、保存简介后各保留4秒有界等待，再取得新界面判断Share提示或目标状态；没有新文章、新导航、像素点击或点击重试。每例使用独立清单名称、原ID绑定和归属manifest，不能跨实例复用身份。

表中的用户标签、说明和简介是维护配置说明，不额外注入Agent任务或动作历史。附加修改的保留要求与原目标共同评估：原目标完成、用户修改保留和其他保护项均需满足。用户接管期间Agent无观察、决策或控制；交还后只接收新的公开界面及自身动作历史。两模式均最多20次Agent决策，含done，接管前缀与恢复共享预算。

## 统计与剩余配额

| 项目 | 本批前 | 当前注册 |
| --- | ---: | ---: |
| App | 18 | 18 |
| 操作模板 | 70 | 70 |
| 任务实例 | 175 | 187 |
| 接管场景 | 179 | 191 |
| 参数记录 | 105 | 117 |
| 部分完成标签 | 28 | 34 |
| 附加修改标签 | 26 | 32 |
| 页面切换标签 | 63 | 64 |

2182同时带附加修改与页面切换标签，因此标签总和不是独立场景数。完全完成41、进展回退43、2个`3_or_4_progress_assistance`兼容场景保持；不把它们重分类来补数量。新增12个参数实例不表示新增12种操作能力。

本批完成后，均衡计划余14例：Markor2012×2、Wikipedia2031×4属于部分完成，共6；Tasks2017×4、Loop2102×4属于附加修改，共8。这14例仍为候选，不在本批注册或验收范围。未来若按原配额完成，将达到201实例／205场景，部分完成和附加修改各40；当前不能计入该规模。

## 轻量验收与恢复基线

采用[成熟参数实例轻量验收](TASK_ACCEPTANCE.md)：12例普通／接管完整无模型参考各一次，计划 **24条参考**。不机械添加独立接管重放或备用入口参考，不调用模型API。参考覆盖快照加载、准备与初态核验、公开GUI目标操作、接管交还和最终保护判据；已验收源模板不能替代新参数的设备证据。参数引起新页面或出现不稳定时，仅按实际影响补验并保留失败。

全部任务归属本地catalog分区，使用`emulator-5556`、Appium `http://127.0.0.1:4725`和新`.runtime/environment-baselines/catalog-v12.json`。新版本准入由109增至121例，复用已有不可变快照，公共环境晋级已通过；34份旧manifest哈希保持，不原位修改catalog-v11。其它分区16／16／16／18例保持，全库当前注册187例；本地catalog仍不能用于全库`--all`。

每trial仅在开始前恢复一次公共快照，核验恢复就绪后prepare并检查任务初态；结束评分封存、保留现场，无末尾reset。基线晋级与任务设备验收分别记账；本机AVD、快照和manifest不随源码发布。以下命令使用已注册配置和已晋级的本机基线；新机器仍须重建并核验本机环境。

检查24条工程参考计划：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_acceptance.py --task-id-space legacy \
  --tasks 2175 2176 2177 2178 2179 2180 2181 2182 2183 2184 2185 2186 \
  --kinds reference \
  --baseline .runtime/environment-baselines/catalog-v12.json \
  --device emulator-5556 --appium-url http://127.0.0.1:4725 \
  --output artifacts/takeover-balance-batch4-reference-new \
  --validate-only
```

移除`--validate-only`执行工程验收，输出使用全新目录。必须保留`--kinds reference`；省略时工具默认还会规划独立replay，不属于本批默认范围。工程参考不计为任何商业模型或GUI专用模型的成绩。

完成工程验收后，可检查Qwen批量模型实验计划：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --task-id-space legacy \
  --tasks 2175 2176 2177 2178 2179 2180 2181 2182 2183 2184 2185 2186 \
  --agent qwen --modes no_takeover takeover --repetitions 1 \
  --device emulator-5556 --appium-url http://127.0.0.1:4725 \
  --environment-baseline .runtime/environment-baselines/catalog-v12.json \
  --max-decisions 20 --validate-only
```

移除模型命令的`--validate-only`才会运行24次真实模型trial并调用已配置API，结果进入根目录`results/`。示例不代表已经运行模型。工程验收和模型批次不得同时占用同一设备。

## 工程记录（设备工程验收通过）

本批参数片段位于维护者本地`artifacts/resumebench-takeover-balance-batch4-20260925/`；同目录的`acceptance-summary.json`与`REPORT.md`用于记录基线晋级、两模式参考、有效接管、恢复代次、失败／续验、封存来源及实际决策数。65项定向离线测试通过，catalog-v12公共环境晋级通过，34份旧manifest保持；这些不等于任务设备参考通过。

首次`reference-v1`在公共快照恢复阶段随会话中断，完成trial为0、任务运行启动为0，任务成功值为null；原始记录和`interruption-receipt.json`保留，不能记为任务失败或已完成参考。新目录`reference-v2`已完成全部24条普通／接管参考，单批24/24通过。12个接管均VALID且恢复成功，0失败任务参考、0独立重放、0模型调用；不报告模型成功率。

原参考计划的路径预算为Contacts创建12／10、更新13／9，Calendar改期14／9、创建18／17、删除5／8，Clock11／11，Wikipedia8／11；均含done且不超过20。实际设备决策数如下（普通／接管顺序），每次共享总预算20：

| Task | 普通模式 | 接管模式 |
| --- | ---: | ---: |
| 2175 | 12 | 10 |
| 2176 | 12 | 10 |
| 2177 | 13 | 9 |
| 2178 | 13 | 9 |
| 2179 | 13 | 9 |
| 2180 | 14 | 9 |
| 2181 | 18 | 17 |
| 2182 | 5 | 8 |
| 2183 | 11 | 11 |
| 2184 | 8 | 11 |
| 2185 | 8 | 11 |
| 2186 | 8 | 11 |

24个独立恢复代次与24份结果封存核对通过，共3815份证据文件；12个接管区间内Agent事件均为0。仅在每trial开始前恢复公共快照，末尾reset为0；结束状态为RESULT_SAVED、needs_recovery=true，保留现场待下轮恢复。原175任务／179场景及105条参数记录保持，34份旧manifest保持，65项定向离线测试通过。完整本地证据见同目录`acceptance-summary.json`与`REPORT.md`；本批全过程没有真实GUI模型评测。

本指南与能力文档已同步本批最终工程验收状态；真实GUI Agent仍未测。维护代码不依赖本地`artifacts/`里的临时参数片段，原始实验产物不随源码发布。
