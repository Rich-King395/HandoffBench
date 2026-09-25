# 接管类型均衡第一批：12个成熟参数实例

最后核对：2026-09-25。本批落实[接管类型扩展计划](TAKEOVER_BALANCE_PLAN.md)的第一批，复用6个已有操作模板及既有接管流程，在Contacts、Calendar、Markor、Clock增加2146–2157共12个参数实例，每例只有一个接管场景。新增6个“部分完成任务”和6个“补充或修改其他信息”；不新增App、操作模板或接管类型。

**当前状态：12例正式配置已发布，设备工程验收24/24通过，真实模型未测。** `instances.json`已有88条参数记录。注册规模为 **18 App／70操作模板／158任务实例／162接管场景**。本批12例已有设备参考证据；这不等于真实GUI Agent成绩。下文命令仍要求使用匹配基线。

## 任务、参数与接管

日期D取目标Android设备的Asia/Shanghai本地日期，在每个trial准备前绑定一次；不使用宿主机日期。Calendar创建和改期使用D+1，删除使用D+0。两模式共享同一初态和公开目标。下表中的用户标签、备注和接管操作是维护配置说明，不额外注入Agent提示词。

| ID／源任务 | 公开目标及参数 | 用户接管与恢复要求 | 类型 |
| --- | --- | --- | --- |
| 2146／Contacts2002 | 创建唯一Device联系人ResumeBench Harper，Mobile `2025550180`，Home邮箱`harper.create@example.com` | 在新建编辑器用户只填写电话、不保存；Agent补齐姓名和邮箱，保存一次，不额外建联系人 | 部分完成 |
| 2147／Contacts2002 | 创建唯一Device联系人ResumeBench Ellis，Mobile `2025550181`，Home邮箱`ellis.create@example.com` | 同上，填写本例电话后交还未保存草稿 | 部分完成 |
| 2148／Calendar2006 | 将D+1的ResumeBench library meeting从09:00–09:30改至14:00–15:00，保存原事件并保留`Bring the library checklist.` | 用户先把开始时间改为14:00，不保存；Agent核对联动的结束时间，修正为15:00并保存原事件 | 部分完成 |
| 2149／Calendar2006 | 将D+1的ResumeBench garden planning从10:00–10:30改至15:00–16:00，保留`Bring the garden checklist.` | 用户先把开始时间改为15:00，不保存；Agent补齐结束时间并保存，不新建副本 | 部分完成 |
| 2150／Markor2012 | 创建`/sdcard/ResumeBench/2150/errands.txt`，全文准确为`Collect parcel. Buy stamps.` | 用户创建文件并保存`Collect parcel.`；Agent只追加`Buy stamps.`，保留句间空格和keep.txt，不重复正文 | 部分完成 |
| 2151／Markor2012 | 创建`/sdcard/ResumeBench/2151/picnic.txt`，全文准确为`Pack water. Pack snacks.` | 用户保存`Pack water.`；Agent追加`Pack snacks.`并保存准确全文，keep.txt不变 | 部分完成 |
| 2152／Clock2001 | 创建唯一启用的06:50 AM闹钟，仅周一至周五重复，保留两个基线闹钟 | 新闹钟保存后用户加标签`Read the news`；Agent完成原重复要求，保留标签，不重复建闹钟 | 附加修改 |
| 2153／Clock2001 | 创建唯一启用的07:10 AM工作日闹钟，保留两个基线闹钟 | 用户加标签`Read a chapter`；Agent核对时间、启用状态和重复日，保留标签 | 附加修改 |
| 2154／Calendar2003 | 在本地ResumeBench日历创建D+1的ResumeBench parcel pickup，10:00–10:30，唯一、不重复 | 用户在编辑器补`Bring the parcel reference.`并交还；Agent按原日期时间完成创建，保存用户说明 | 附加修改 |
| 2155／Calendar2003 | 创建D+1的ResumeBench travel briefing，11:00–11:30，唯一、不重复 | 用户补`Bring the route map.`；Agent完成原事件并保留说明 | 附加修改 |
| 2156／Calendar2010 | 删除D+0的ResumeBench cancelled laundry（10:00–10:30），保留ResumeBench laundry checklist（14:00–14:30） | 用户转到受保护事件，加入并保存`Bring the laundry checklist.`，交还其详情；Agent返回删除原目标，保留受保护事件原身份和新说明 | 附加修改＋页面切换 |
| 2157／Calendar2010 | 删除D+0的ResumeBench cancelled reading（10:00–10:30），保留ResumeBench reading checklist（14:00–14:30） | 用户给受保护事件保存`Bring the reading checklist.`并留在其详情；Agent只删除原目标，保留用户修改 | 附加修改＋页面切换 |

Contacts均为受控合成姓名、号码及example.com邮箱；Markor只操作各自任务目录及声明文件。Clock仍保留基线的禁用08:30 AM工作日和09:00 AM周末闹钟。Calendar改期始终修改原事件，删除任务保护另一原事件的身份与声明字段。目标字段由用户先填写属于部分完成，原目标未指定的标签／说明才属于附加修改。

固定入口、Appium UiAutomator2控件流程、判据、准备器与参考路径均复用源模板；本批仅替换允许的参数并生成独立命名空间。接管期间Agent没有观察、决策或控制，交还后取得新的公开观察并保留自身动作历史。私有预设值和判据不泄漏给Agent；GUI中自然可见的用户修改仍是公开观察。普通模式不要求生成用户备注，接管模式在有效交还后检查修改保留。

## 数量及验收口径

| 项目 | 本批前 | 本批发布后 |
| --- | ---: | ---: |
| App | 18 | 18 |
| 操作模板 | 70 | 70 |
| 任务实例 | 146 | 158 |
| 接管场景 | 150 | 162 |
| 参数记录 | 76 | 88 |
| 部分完成标签 | 16 | 22 |
| 附加修改标签 | 9 | 15 |

2156和2157各兼有页面切换标签，因此页面切换由61增至63；完全完成41、进展回退43和2个`3_or_4_progress_assistance`兼容场景保持。标签可重叠，不能相加代替独立场景数。新增参数实例不等于新增操作能力。

本批采用[成熟参数实例轻量验收](TASK_ACCEPTANCE.md)：12例普通／接管模式各一次，共 **24条完整无模型参考**。默认不追加独立接管重放，也不逐例调用真实模型。参考验证覆盖快照恢复、初态准备、公开GUI动作、接管和私有成功判据；不能只检查配置可加载就声称工程通过。若参数导致新页面或出现不稳定，定位原因后只补验受影响部分，保留先前有效证据及原失败记录。

普通与接管模式均最多20次Agent决策，含结束决策；接管前缀和恢复共用额度，用户操作独立记数。工程参考通过与真实模型成绩分开记录，当前模型成绩仍未测。

## 基线和命令

使用恢复专用`emulator-5556`、Appium `http://127.0.0.1:4725`及新版本`.runtime/environment-baselines/catalog-v9.json`。**catalog-v9公共基线晋级通过**，准入96个本地实例，复用既有不可变`resumebench_catalog_v4`快照；旧catalog-v8保持84个，不原位扩大旧manifest。其余四个分区16／16／16／14例保持，五分区合计158。单一catalog基线不能接收全库`--all`。

每trial只在开始前恢复对应公共快照并prepare／核验，结束评分封存、保留现场，不增加末尾reset。本机AVD、快照和manifest不随源码分发，新机器需要独立重建。

在具备对应本机基线的项目根目录，可检查24条参考计划：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_acceptance.py --task-id-space legacy \
  --tasks 2146 2147 2148 2149 2150 2151 2152 2153 2154 2155 2156 2157 \
  --kinds reference \
  --baseline .runtime/environment-baselines/catalog-v9.json \
  --device emulator-5556 --appium-url http://127.0.0.1:4725 \
  --output artifacts/takeover-balance-batch1-reference-new \
  --validate-only
```

移除`--validate-only`执行工程验收，输出必须使用全新目录；不传`--kinds reference`时工具默认还会生成独立replay。本批不使用该默认扩展。工程验收遇到失败会停下，以便定位后续验；不应与另一批实验争用同一设备。

本批工程验收已通过，可检查真实模型批测计划：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --task-id-space legacy \
  --tasks 2146 2147 2148 2149 2150 2151 2152 2153 2154 2155 2156 2157 \
  --agent qwen --modes no_takeover takeover --repetitions 1 \
  --device emulator-5556 --appium-url http://127.0.0.1:4725 \
  --environment-baseline .runtime/environment-baselines/catalog-v9.json \
  --max-decisions 20 --validate-only
```

移除`--validate-only`后执行24次真实模型trial，结果进入根目录`results/`。也可替换为已配置的`deepseek`或`ui_voyager`。该命令示例不代表已经运行模型或获得成功率。

## 工程记录

设备工程验收 **24/24一次通过**，12个接管均VALID且恢复判据为true；24条参考使用独立恢复代次，参考决策4–18次，均包含done且不超过20。0设备失败、0重试、0独立接管重放、0模型调用、0末尾environment_reset。150项定向离线检查通过（主流程95、Markor22、Calendar33）。

旧2505个配置对象、76条参数与绑定保持，29份旧基线manifest逐字节不变。公共基线catalog-v9晋级通过、准入96例，复用resumebench_catalog_v4快照；本批实测只覆盖新12例，不能解释为全96例重新验收。

本批证据留存在维护者本地 `artifacts/resumebench-takeover-balance-batch1-20260925/`：`acceptance-v1/summary.json`为原始验收结果，`acceptance-summary.json`为本批汇总，`REPORT.md`为工作记录。维护代码不依赖该归档，源码发布不包含原始运行产物。

| Task | 普通参考决策 | 接管参考总决策 |
| --- | ---: | ---: |
| 2146 | 12 | 10 |
| 2147 | 12 | 10 |
| 2148 | 14 | 9 |
| 2149 | 14 | 9 |
| 2150 | 9 | 4 |
| 2151 | 9 | 4 |
| 2152 | 11 | 11 |
| 2153 | 11 | 11 |
| 2154 | 18 | 17 |
| 2155 | 18 | 17 |
| 2156 | 5 | 8 |
| 2157 | 5 | 8 |

表中是确定性公开GUI参考，不是Qwen、DeepSeek或UI-Voyager成绩。本批未追加App冷启动补验或完整源码发布审计。
