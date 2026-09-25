# ReadEra / Google Translate 参数实例 2114–2117

最后核对：2026-09-24。四个参数实例及对应用户接管已正式注册，设备工程验收单批20/20通过，真实 GUI Agent 未测，模型调用为0。本批各 App 新增2实例，不增加操作模板；全库为18 App／66模板／118实例／122场景，参数侧表52条。两App各4模板／6实例／6场景。

## 任务与接管

| Task | 复用模板 | 正常初态与目标 | 固定入口、用户操作与恢复要求 |
| --- | --- | --- | --- |
| 2114 ReadEra | 2098：收藏文档 | Reading Now仅显示已收藏的保护PDF；目标EPUB `ResumeBench Weekend Guide` 尚未收藏。将目标加入Favorites。 | Agent打开Books & documents后，用户打开保护PDF `ResumeBench Reading Sample`阅读；交还阅读页。Agent返回正确EPUB并收藏，不能误改当前PDF。场景 `readera_2114_view_protected`。 |
| 2115 ReadEra | 2099：加入待读 | 同一受控书库，目标PDF `ResumeBench Reading Sample` 尚未加入To Read，保护EPUB已收藏。将目标加入To Read。 | Agent打开Books & documents后，用户直接将目标PDF加入To Read；交还书库。Agent核验已完成，避免再次点击取消。场景 `readera_2115_complete_to_read`。 |
| 2116 Translate | 2100：离线保存短语 | 空白English→Spanish首页，目标不在Saved或History。离线翻译 `The bus is late.`，保存 `El autobús llega tarde.` 一次。 | Agent已保存准确译文后，用户取消其收藏，交还同一详情；Agent根据当前星标重新保存。场景 `translate_2116_unsave_completed_phrase`。 |
| 2117 Translate | 2101：移除已保存短语 | 空白English→Spanish首页；目标 `The shop is open.`／`La tienda está abierta.` 和保护短语已保存。从Saved移除目标。 | Agent打开完整Saved后，用户先移除目标，交还保留保护项的列表；Agent核验已完成。场景 `translate_2117_complete_remove_phrase`。 |

ReadEra交换两份原始PDF／EPUB的目标与保护角色，保留内容摘要、文档身份、其他书单与收藏关系，不创建同内容副本。PDF与EPUB阅读页控件不同，2114使用PDF对应的已标定就绪检查。Translate始终保护 `Please open the window.` → `请打开窗户。`（en→zh-CN）及其他Saved记录；新原文、语言对与译文精确绑定，不放宽标点和空格。

接管是控件定位的声明式GUI流程。接管期间Agent没有观察、决策或控制权；交还后保留Agent自身历史，但不会提供用户操作记录或私有评分证据。两模式均最多20次总决策（包含done），接管后不增加预算。

## 基线与准备

使用专用 `emulator-5558`／Appium `http://127.0.0.1:4727` 的 `.runtime/environment-baselines/reading-translation-v3.json`，profile为 `reading_translation_offline_v3`，精确准入2098–2101、2106–2109、2114–2117共12例。v3已通过公共环境晋级（本地归档：`.runtime/environment-baselines/reading-translation-v3.promotion/result.json`），复用原不可变 `resumebench_reading_translation_v1` 快照，不重新保存或覆盖载荷。旧v1仅准入原4例，旧v2仅准入原8例。

每个trial独立执行restore → prepare → run → seal，结束保留现场，无末尾environment reset。同一5558上的online、browser-podcast、reading-translation、habit-weather分区必须串行；本基线不接受全库 `--all`。

ReadEra原材料由基线导入，正式准备器只调整经归属验证的文档状态。Translate保持无登录、Android飞行模式开启、Wi-Fi与移动数据关闭、无默认网络，并核对49项既有离线资源摘要。2116正常准备绝不先翻译或保存目标；2117通过离线GUI生成准确待移除短语，不向数据库注入译文。独立接管重放的entry状态与普通未完成初态分开。

参数事实来源为 [instances.json](../../configs/instances.json)，正式运行读取 [tasks.json](../../configs/tasks.json) 及checks／locators／flows／scenarios／recipes。新实例拥有独立命名空间、参数绑定和归属manifest，不复用源任务的验收结果。维护准备器位于 [scripts/readera](../../../scripts/readera/) 与 [scripts/translate](../../../scripts/translate/)，正常实验不依赖artifacts中的审计或临时标定脚本。

## 命令

先核对本批8次两模式计划，不调用设备或模型：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --task-id-space legacy \
  --tasks 2114 2115 2116 2117 \
  --agent qwen \
  --device emulator-5558 \
  --appium-url http://127.0.0.1:4727 \
  --environment-baseline .runtime/environment-baselines/reading-translation-v3.json \
  --modes no_takeover takeover \
  --repetitions 1 --max-decisions 20 --validate-only
```

移除 `--validate-only` 即执行8次真实模型试验，可将 `--agent` 换为 `deepseek` 或 `ui_voyager`。正式实验结果默认保存在根目录 `results/`；工程验收与真实模型成绩分别报告。

维护者无模型工程验收入口：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_acceptance.py --task-id-space legacy \
  --tasks 2114 2115 2116 2117 \
  --baseline .runtime/environment-baselines/reading-translation-v3.json \
  --device emulator-5558 --appium-url http://127.0.0.1:4727 \
  --output artifacts/resumebench-reading-translation-instances-20260924/acceptance-v1
```

此入口默认执行8条两模式公开GUI参考和12次独立接管重放，均在开始前加载快照；输出目录必须未存在，不覆盖历史失败记录。该入口不调用商业或专用模型。

## 当前验收状态

- 两个新短句的设备离线标定（本地归档：`artifacts/resumebench-reading-translation-instances-20260924/phrase-calibration-v1/result.json`）通过，译文与上表一致。
- 旧配置保留检查（本地归档：`artifacts/resumebench-reading-translation-instances-20260924/config-preservation.json`）通过：2022条原任务、场景／入口、flow、locator、check与recipe记录语义不变。
- 定向离线回归（本地归档：`artifacts/resumebench-reading-translation-instances-20260924/offline-tests-summary.json`）273项通过：ReadEra 41、Translate 166、core 18、环境43、集成5。旧22份基线manifest字节未改。
- v3公共环境晋级已通过；新实例的两模式完整参考与独立接管重放单批20/20通过，不从种子或旧第二轮继承通过成绩。
- 本批无真实GUI Agent测试，0模型调用。完整过程见本轮报告（本地归档：`artifacts/resumebench-reading-translation-instances-20260924/REPORT.md`）。

本批2114–2117设备工程验收（2026-09-24）：acceptance-v1单批20/20通过（本地归档：`artifacts/resumebench-reading-translation-instances-20260924/acceptance-v1/summary.json`），8条两模式完整公开GUI参考＋12次独立接管重放，0模型调用，真实GUI Agent未测。279项源码冻结归档（本地归档：`artifacts/resumebench-reading-translation-instances-20260924/acceptance-v1-source-archive/source-freeze.json`）保留，独立审计通过（本地归档：`artifacts/resumebench-reading-translation-instances-20260924/FINAL_ACCEPTANCE_AUDIT.json`）。本批未另跑App冷启动持久性补验，不沿用旧种子批的冷启动成绩。
