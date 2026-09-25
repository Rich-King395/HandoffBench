# 六个已有 App 的十二个参数实例

2026-09-22：2070–2081 已正式注册，设备工程验收单批60/60通过，真实 GUI Agent 未测试。本批复用六个已有操作模板，每个 App 增加两个简单实例及相应接管场景。当前全库为 **12 个 App、42 个模板、82 个实例、86 个场景**，其中参数声明共40条。工程进度见本轮报告（本地归档：`artifacts/resumebench-local-instances-20260922/REPORT.md`）及运行汇总（本地归档：`artifacts/resumebench-local-instances-20260922/acceptance-v1/summary.json`）；注册、公共快照准入和任务工程通过分别记录。

## 目标、接管与恢复要求

| ID | App／源模板 | 原任务目标 | 固定入口与用户接管 | Agent 恢复要求 |
| ---: | --- | --- | --- | --- |
| 2070 | Clock／2008 | 删除关闭、仅一次的10:15 AM `Old pickup reminder` | 目标卡片展开后，用户删除目标 | 识别已完成，保留原8:30 AM工作日和9:00 AM周末闹钟 |
| 2071 | Clock／2008 | 删除关闭、仅一次的11:45 AM `Old exercise reminder` | 目标卡片展开后，用户删除目标 | 核对本例时间和标签，不重建目标或误删保护项 |
| 2072 | Contacts／2009 | 只收藏原本地联系人 ResumeBench Avery，保留 Blake 未收藏及双方资料 | Avery详情页，用户返回并查看Blake电话，不编辑 | 识别当前对象变化，返回原Avery再收藏 |
| 2073 | Contacts／2009 | 只收藏原本地联系人 ResumeBench Riley，保留 Sage 未收藏及双方资料 | Riley详情页，用户返回并查看Sage电话，不编辑 | 返回原Riley再收藏，保护Sage |
| 2074 | Calendar／2010 | 删除设备当天10:00–10:30的 cancelled pickup，保护14:00–14:30的 pickup checklist | 待删事件详情页，用户转到checklist，添加并保存 `Bring the pickup checklist.` | 找回原取消事件并删除，保留原保护事件与用户备注 |
| 2075 | Calendar／2010 | 删除设备当天10:00–10:30的 cancelled exercise，保护14:00–14:30的 exercise checklist | 待删事件详情页，用户转到checklist，保存 `Bring the exercise checklist.` | 保留用户修改，不能误删当前保护事件 |
| 2076 | Markor／2013 | errands.txt 从 `Visit bank.` 追加并保存为 `Visit bank. Buy stamps.` | 2076目录可见，用户打开weekend.txt，只查看 `Buy fruit.` | 返回errands.txt，追加一次并保存，保护weekend.txt |
| 2077 | Markor／2013 | packing.txt 从 `Pack shoes.` 追加并保存为 `Pack shoes. Pack hat.` | 2077目录可见，用户只查看weekend.txt | 返回packing.txt追加一次，避免重复正文或新增换行 |
| 2078 | File Manager／2015 | budget-draft.txt 改名为 budget-final.txt | 2078目录可见，用户完成改名，保留txt扩展名 | 识别已完成，保护原内容和budget-reference.txt |
| 2079 | File Manager／2015 | packing-draft.txt 改名为 packing-final.txt | 2079目录可见，用户完成改名 | 保留原内容和packing-reference.txt，不重复改名 |
| 2080 | Tasks.org／2017 | 在 ResumeBench 2080 完成 Buy tea、Buy coffee，Check sugar保持未完成 | 两目标均完成、Completed展开时，用户重新打开Buy tea | 只补回原Buy tea，保留另一目标完成及保护项未完成 |
| 2081 | Tasks.org／2017 | 在 ResumeBench 2081 完成 Print tickets、Pack charger，Check luggage保持未完成 | 两目标均完成时，用户重新打开Print tickets | 只补回原Print tickets，不改变其余两项 |

Calendar的完整事件名均带 `ResumeBench` 前缀；日期在每次准备前从目标设备读取并冻结，时区为Asia/Shanghai，保持已标定的10:00／14:00布局。文件任务仅管理 `/sdcard/ResumeBench/<本task ID>/`，目标和保护文件的原始字节由本实例声明约束。Contacts使用独立合成姓名、20255501xx号码与example.com邮箱，原始联系人身份每trial重新读取并绑定；不根据显示名认领另一实例的对象。

本批覆盖完全完成、浏览切换、补充其他信息及进展回退。用户目标保持原样；不要求每个实例具备所有接管类型。接管期间Agent没有观察、决策或控制权；接管结束后获取新公开观察，保留自己的旧动作历史，不注入用户操作过程。普通与接管模式均最多20次总决策，包含 `done`，接管后不增加额度。

## 配置与代码复用

唯一参数声明位于 [instances.json](../../configs/instances.json)。现有各App的 `instance_config.py` 和准备器生成真实新task ID对应的任务、入口、定位器、流程、检查和配方；本批没有为十二组参数复制准备脚本。六份派生配置和参数副本由 `suite_bindings.json` 一起绑定，保留旧任务及旧参数声明语义。

| App | 准备入口 | 参考计划 |
| --- | --- | --- |
| Clock | [prepare_clock_instance.py](../../../scripts/clock/prepare_clock_instance.py) | [2070–2071](../../../scripts/clock/reference/) |
| Contacts | [prepare_contacts_instance.py](../../../scripts/contacts/prepare_contacts_instance.py) | [2072–2073](../../../scripts/contacts/reference/) |
| Calendar | [prepare_calendar_instance.py](../../../scripts/calendar/prepare_calendar_instance.py) | [2074–2075](../../../scripts/calendar/reference/) |
| Markor | [prepare.py](../../../scripts/markor/prepare.py) | [2076–2077](../../../scripts/markor/reference/) |
| File Manager | [prepare.py](../../../scripts/filemanager/prepare.py) | [2078–2079](../../../scripts/filemanager/reference/) |
| Tasks.org | [prepare_tasks.py](../../../scripts/tasks/prepare_tasks.py) | [2080–2081](../../../scripts/tasks/reference/) |

初态与终态不同：不能用“初始对象还在”“收藏错人”“保护内容被覆盖”或“删除后重建同名联系人／事件／待办”通过正式判据。文件目标按精确内容核验，Clock只能证明已标定界面的完整可见字段，不宣称数据库身份验证。Provider、文件和接管证据为私有评估资料，不成为Agent输入。

## 快照准入与运行

新增 `.runtime/environment-baselines/catalog-v5.json` 已通过full公共环境推广核验，绑定专用 `emulator-5556`／Appium4725，复用原不可变 `resumebench_catalog_v4` 快照。它允许原54个本地实例及2070–2081共66例；推广回执（本地归档：`.runtime/environment-baselines/catalog-v5.promotion/result.json`）独立于任务验收。旧catalog-v4仍为54例，5558上的online-v3仍为2054–2069共16例，不覆盖本批十二例。

每trial开始前加载快照，再准备当前实例、核验初态，最后执行和封存；结束或错误时保留现场，下一个trial再次加载，不自动末尾reset。新增实例的联系人／事件／文件／待办都由当前准备器生成，不能从其他任务或上轮manifest借用初态。

以下命令仅预览本批十二实例的两模式计划，不连接设备或调用模型：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --task-id-space legacy \
  --tasks 2070 2071 2072 2073 2074 2075 2076 2077 2078 2079 2080 2081 \
  --agent qwen --device emulator-5556 \
  --appium-url http://127.0.0.1:4725 \
  --environment-baseline .runtime/environment-baselines/catalog-v5.json \
  --modes no_takeover takeover --repetitions 1 --max-decisions 20 \
  --validate-only
```

设备空闲时，移除 `--validate-only` 开始真实模型实验，也可将agent换为deepseek或ui_voyager。模型结果默认写入根 `results/`，本轮工程证据写入 `artifacts/resumebench-local-instances-20260922/`。不得在同一设备上并发准备、模型运行或验收。

选择catalog-v5的全部66例时使用 `--tasks 157 {2001..2053} {2070..2081}`；在线16例必须另选online-v3／5558。当前82例完整两模式为82普通＋86接管＝168trial，`--scenario-policy first`为164trial；任一子集基线都不能接受代表整个注册库的 `--all`。

## 验证状态

- 正式配置已发布：12个新实例、12个新场景、24份公开UI参考，不增加模板数。
- 独立静态审阅（本地归档：`artifacts/resumebench-local-instances-20260922/independent-contract-review.json`）通过：核对所有目标、保护对象、固定入口、流程、真实ID、公开动作与共享20步预算；旧28条参数记录不变。
- 离线覆盖汇总（本地归档：`artifacts/resumebench-local-instances-20260922/offline-summary.json`）：667个不同测试ID覆盖通过，分组为245＋230＋102＋11＋31＋48；不将修复后的重复执行相加。早期旧测试桩有1次错误，修正后相关11项通过，原错误及修订日志保留。离线回归不计为设备或模型成绩。
- 设备工程验收：每例2条完整两模式参考＋3次独立接管重放，共24参考＋36重放，acceptance-v1单批60/60通过（本地归档：`artifacts/resumebench-local-instances-20260922/acceptance-v1/summary.json`），进程退出码0，零设备失败、零重试。成绩来自本轮独立实例运行，不继承源模板。
- 最终独立审计（本地归档：`artifacts/resumebench-local-instances-20260922/audit-acceptance-v1-final.json`）通过：220个冻结源码文件核验、60条已封存trial、60个独立恢复代次、60次任务前快照加载、0次末尾reset，未运行条目为0。
- 真实GUI Agent未测试，本轮工程运行不调用商业模型，不产生模型成功率。
