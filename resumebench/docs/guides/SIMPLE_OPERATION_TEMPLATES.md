# 四个简单操作模板：2142–2145

最后核对：2026-09-24。本批保持18个App，新增4个操作模板、4个种子任务及4个任务专属接管。正式注册规模为 **18 App／70模板／146实例／150场景**，参数记录仍76条。本批已注册，**设备工程验收已通过，真实模型未测**。此前2134–2141八个参数实例的16/16完整参考已完成，不重复计算为本批成绩。

## 任务与接管

| ID／模板 | 公开目标及保护项 | 固定接管入口、用户操作与交还证据 | 恢复要求／类型 |
| --- | --- | --- | --- |
| 2142／`markor.rename_note.v1` | 将任务2142的draft.txt改名meeting.txt，正文仍为`Meeting notes: bring the agenda.`；keep.txt保持不变，无旧名和额外副本 | Rename对话框已输入meeting.txt但未确认；用户取消改名、退出选择并打开keep.txt | 重新核对持久文件仍为draft.txt，再完成改名；未提交进展丢失＋页面切换 |
| 2143／`filemanager.create_directory.v1` | 在任务2143根目录创建唯一空目录Reports；keep.txt保持不变 | 完整路径可核对的2143根目录触发，用户打开Create new，Folder已选中，填Reports但不确认 | 复用已填名称，确认创建一次；部分完成 |
| 2144／`filemanager.copy_file.v1` | Inbox/receipt.txt复制到Archive/receipt.txt，保留源文件；保护Archive/keep.txt及Protected/keep.txt，不生成额外副本 | Select a folder页明确指向Archive；用户确认复制，然后仍在File Manager中打开Protected目录 | 检查Archive目标已存在，保留Inbox源与保护文件，不重复复制；完全完成＋页面切换 |
| 2145／`gallery.trash_image.v1` | 将RB2145Trash/travel.png移入回收站，保留可恢复原PNG；keep.png保持live、内容不变且未收藏 | travel.png删除确认框中Skip the recycle bin未勾选；用户确认，查看自动显示的keep.png | 核对travel.png已在回收站，不再次删除或误改keep.png；完全完成＋页面切换 |

任务限定在各自`/sdcard/ResumeBench/<task_id>`的合成数据内，不使用个人文件。四个任务是新的操作流程；后续更改文件名等参数才登记为这些模板的参数实例，当前没有提前增加派生实例。

场景ID依次为`markor_2142_discard_rename_draft`、`filemanager_2143_fill_folder_name`、`filemanager_2144_complete_copy`、`gallery_2145_complete_trash`。接管由Appium UiAutomator2按控件定位推进，不使用固定像素坐标。Agent接管期间无观察／决策／控制；交还后只得到新公开观察及自身历史。两模式均最多20次总决策，包含done，接管前后共享。

## 证据与准备

Markor终态要证明原路径消失、新路径内容与初态源文件一致，保护文件及完整目录不变；取消已输入名字不能算保存。创建目录必须证明准确新增的是空目录，文件同名、额外目录或保护项变化均失败。复制必须同时证明源和目标存在且字节相同，不能把移动当复制。Gallery同时核对数据库trash状态、回收站原图SHA256／RGBA像素及保护图片，单看原路径消失不能通过；永久删除和多余live副本均失败。

| App | 维护准备器 | 准备边界 |
| --- | --- | --- |
| Markor | `scripts/markor/prepare.py --task-id 2142` | baseline从父目录开始；entry为已输入目标名但未提交的重命名对话框 |
| File Manager | `scripts/filemanager/prepare.py --task-id 2143`或`2144` | 2143 baseline为ResumeBench父目录、entry为任务根目录；2144 baseline为任务根目录、entry为Archive目标选择框 |
| Gallery | `scripts/gallery/prepare_gallery_2145.py` | baseline为两张原始live PNG及Main文件夹页；entry为回收站确认框 |

准备器生成并保存原始所有权manifest；局部reset/clean仍要求明确授权参数与对应原清单。批测采用公共快照时，每trial开始前restore并重新prepare，结束仅封存和留现场，不执行末尾reset。文件时间来自目标Android设备。

## 基线与运行

本批使用`emulator-5556`、Appium `http://127.0.0.1:4725`、`.runtime/environment-baselines/catalog-v8.json`（profile `catalog_v8`），准入84个本地实例：157、2001–2053、2070–2081、2122–2129、2136–2145。旧v7仍准入80例，不原位改写。其余四分区分别16／16／16／14例保持，合计146例；全库全部场景两模式计划296次，first策略292次，不能将全库`--all`传给单一子集manifest。

新基线公共环境晋级与新任务设备验收是不同阶段，最终状态须分别查看结果。先离线核对本批模型运行计划：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --task-id-space legacy \
  --tasks 2142 2143 2144 2145 --agent qwen \
  --device emulator-5556 --appium-url http://127.0.0.1:4725 \
  --environment-baseline .runtime/environment-baselines/catalog-v8.json \
  --modes no_takeover takeover --repetitions 1 --max-decisions 20 --validate-only
```

移除`--validate-only`执行8次模型试验；模型结果保存在根目录`results/`。可替换为已配置的`deepseek`或`ui_voyager`。本机manifest、AVD、快照与历史artifacts不随源码分发，新环境需独立重建和核验。

## 本批验收记录

**状态：设备工程验收已通过，真实模型未测。** 有效证据覆盖8条完整公开GUI参考（每任务普通／接管各一次）和12次独立接管重放（每场景三次），每条都有独立快照恢复与结果封存。普通／接管参考决策数分别为：

| 任务 | 普通模式 | 接管模式 | 独立接管重放 |
| --- | ---: | ---: | ---: |
| 2142 Markor改名 | 8 | 15 | 3/3 |
| 2143创建空目录 | 5 | 3 | 3/3 |
| 2144复制文件 | 10 | 9 | 3/3 |
| 2145移入回收站 | 9 | 8 | 3/3 |

两模式均在共享20次决策内，含结束决策；用户接管操作单独记数。工程结果不算模型成功率，也不能证明任意自然路径的触发率或任意重复次数下的稳定性。后续仅复用这些成熟模板的参数例仍采用每例两模式参考各一次的轻量验收，不机械重复本批新流程重放。

首次`acceptance-v1`完成2142普通参考后，接管参考在交还后按一次Back仅收起键盘，下一步找不到draft.txt而停止；接管本身VALID。修复公开参考为“收起键盘→退出保护笔记”后，`acceptance-v2`仅运行余19条并全部通过。沿用普通参考1条有效证据，保留首轮失败；这不是一个冻结版本首次20/20全过。两个版本间仅Markor接管参考JSON与其生成函数改变，任务、flow、判据和普通参考均未改变。

维护入口如下，输出目录必须尚未存在：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_acceptance.py --task-id-space legacy \
  --tasks 2142 2143 2144 2145 --kinds reference replay --replay-repetitions 3 \
  --baseline .runtime/environment-baselines/catalog-v8.json \
  --device emulator-5556 --appium-url http://127.0.0.1:4725 \
  --output artifacts/simple-operation-acceptance-new
```

本轮原始证据位于维护者本地`artifacts/resumebench-simple-operation-templates-20260924/`。`acceptance-v1/summary.json`保留首轮1通过／1失败，`acceptance-v2/summary.json`记录续验19/19通过；汇总见`final-audit.json`与`REPORT.md`，来源分别封存于`source-v1/`和`source-v2/`。公共基线晋级证据为`.runtime/environment-baselines/catalog-v8.promotion/result.json`。旧28份manifest、全部旧任务配置记录和76条参数记录保持。相关离线测试已通过；其中一项旧测试的snapshot-only名单漏掉上一批2130–2135，改为按注册App核对并定向复核通过，原失败日志保留。
