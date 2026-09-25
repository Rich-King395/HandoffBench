# ResumeBench

ResumeBench 是评测 Android GUI Agent 在用户接管并交还设备后继续完成原任务的基准。它比较 `no_takeover`（无接管）和 `takeover`（有接管）两种模式：每次任务最多 **20 次 Agent 决策**，接管前缀和恢复阶段共享额度。

当前为**开发版源码整理阶段**，尚未发布正式 Release；项目整体许可仍待确认，来源与授权边界见 [许可状态](LICENSING.md)、[第三方说明](THIRD_PARTY_NOTICES.md) 和 [发布指南](resumebench/docs/guides/PUBLISHING.md)。仓库地址为 [Rich-King395/ResumeBench](https://github.com/Rich-King395/ResumeBench)。

## 当前范围

| 项目 | 当前注册或接入范围 |
| --- | --- |
| Android App | **18** |
| 操作模板 | **70** |
| 任务实例 | **201**，包含复用模板的参数实例 |
| 任务专属接管场景 | **205** |
| Agent | Qwen（默认）、DeepSeek、UI-Voyager |

App 包括 Maps、Clock、Contacts、Calendar、Markor、Fossify File Manager、Tasks.org、Fossify Gallery、VLC、Wikipedia、Amazon Shopping、YouTube、Chrome、AntennaPod、ReadEra、Google Translate、Loop Habit Tracker 和 Breezy Weather。各 App 的模板、实例、接管、版本约束和验收边界统一维护在 [CAPABILITIES.md](CAPABILITIES.md)。

**第五批2187–2200十四个成熟参数实例已注册，设备工程参考验收28/28通过，真实模型未测。** 两组共28条普通／接管完整无模型参考全部通过，14个接管均VALID且任务、恢复成功；实际4–9次决策（含done），遵守共享20次预算。28个独立恢复代次、28份封存及3252份唯一证据文件已核验；接管期间Agent事件0、模型API调用0、独立重放0、末尾reset 0。Markor增加2例、Wikipedia增加4例、Tasks.org增加4例、Loop增加4例，复用4个源操作模板；当前18 App／70模板／201实例／205场景、131条参数记录。部分完成增加6例、附加修改增加8例，两类均达到40个带标签场景。catalog-v13与habit-weather-v7公共环境晋级均已通过，分别准入131个本地实例和22个习惯／天气实例；35份旧manifest保持，80项基线定向离线测试通过。公共基线晋级与任务参考验收分别记录，见[第五批指南](resumebench/docs/guides/TAKEOVER_BALANCE_BATCH5.md)。

**历史批2175–2186十二个成熟参数实例已注册，设备工程参考验收24/24通过，真实模型未测。** Contacts增加5例、Calendar增加3例、Clock增加1例、Wikipedia增加3例，复用7个源操作模板；该批结束时18 App／70模板／187实例／191场景、117条参数记录。部分完成和附加修改各增加6例，reference-v2的24条两模式完整无模型参考全部通过，12个有效接管均恢复成功，0模型调用、0独立接管重放。catalog-v12公共环境晋级已通过，准入121个本地实例；34份旧基线保持，新参数实例均完成独立设备参考验收。见[第四批指南](resumebench/docs/guides/TAKEOVER_BALANCE_BATCH4.md)。

**历史批2163–2174十二个成熟参数实例已注册并通过设备工程验收，真实模型未测。** File Manager增加2例、Tasks.org增加5例、Loop增加3例、Wikipedia增加2例，复用5个操作模板；该批结束时18 App／70模板／175实例／179场景、105条参数记录。新增部分完成4例、附加修改8例。最终采纳24条两模式完整参考；实际25次尝试包含2165的一次参考Back失败，修正一处公开UI路径条件后定向续验13/13通过，原失败保留，不称首轮24/24。12个接管均VALID且恢复成功，独立重放0、模型API调用0、末尾reset 0。新catalog-v11（109本地例）及habit-weather-v6（18例）晋级已通过，旧163个任务配置及32份旧基线保持。见[第三批指南](resumebench/docs/guides/TAKEOVER_BALANCE_BATCH3.md)。

**历史批2158–2162五个代表实例已注册，设备工程验收通过：10条两模式完整参考、1条额外入口参考及12次独立重放；真实模型未测。** File Manager与Tasks各补一个部分完成参数实例，Tasks、Loop、Wikipedia各增加一例保留用户备注／简介的附加修改接管。该批结束时18 App／70模板／163实例／167场景，93条参数记录；新catalog-v10（100本地例）与habit-weather-v5（15例）公共环境晋级已通过。见[本批指南](resumebench/docs/guides/TAKEOVER_BALANCE_BATCH2.md)。

**历史批2146–2157十二个成熟参数实例已注册，设备工程验收24/24通过，真实模型未测。** Contacts与Markor各2例、Clock2例、Calendar6例，复用6个成熟模板；该批结束时18 App／70模板／158实例／162接管，参数记录88条。本批增加部分完成6例、附加修改6例，分别达到22／15个带相应标签的场景。新`catalog-v9`公共环境晋级已通过，准入96个本地实例并复用不可变`resumebench_catalog_v4`快照，旧`catalog-v8`保持84例；按轻量规范每例两模式完整参考各一次，首轮24/24通过，12个接管均VALID且恢复成功；0失败、0重试、0独立重放、0模型调用。见[任务、接管与验收](resumebench/docs/guides/TAKEOVER_BALANCE_BATCH1.md)。

**历史批2142–2145四个简单操作模板已注册，设备工程验收已通过，真实模型未测。** Markor新增笔记改名，File Manager新增创建空目录与复制单文件，Gallery新增移入回收站，各自对应一个任务专属接管；该批结束时18 App／70模板／146实例／150接管，参数记录仍为76条。新`catalog-v8`公共环境晋级已通过、准入84个本地实例，旧`catalog-v7`仍保持80例；有效证据覆盖8条完整参考与12次独立重放，包含一次Markor参考导航修复后的定向续验。 见[本批指南](resumebench/docs/guides/SIMPLE_OPERATION_TEMPLATES.md)。

**历史批2134–2141八个参数实例已注册，设备工程验收16/16通过，真实模型未测。** Loop、Gallery、VLC、Wikipedia各增加2实例和2接管，复用7个已有模板；该批结束时18 App／66模板／142实例／146接管，参数记录76条。新`catalog-v7`准入80例（增加2136–2141），`habit-weather-v4`准入14例（增加2134／2135）；两份新基线公共环境晋级通过；本批16条任务参考全部通过，旧manifest不扩容。见[本批指南](resumebench/docs/guides/PARAMETER_BATCH2_REMAINING.md)。

历史批ReadEra／Google Translate参数实例2130–2133，两App各4模板／8实例／8场景；该批结束时参数记录68条。`reading-translation-v4`公共环境晋级通过，四个新实例设备工程验收单批8/8通过，真实模型未测，见[本批指南](resumebench/docs/guides/READING_TRANSLATION_OPERATION_INSTANCES.md)。

此前新增本地创建／编辑参数实例2122–2129，16条完整参考＋24次独立接管重放合计通过，真实模型未测。内容、基线和验收状态见[本批指南](resumebench/docs/guides/LOCAL_CREATE_EDIT_INSTANCES.md)。

注册数量、设备工程验收、真实模型成绩分别统计。无模型参考执行和独立接管重放用于验证工程链路；已接入三个 Agent 不代表它们完成了全库评测。历史实验只适用于对应源码、设备与任务范围。

接管限定为五类：浏览与页面切换、部分完成任务、完全完成任务、补充或修改其他信息、撤销或丢失已有进展。纯暂停、改变目标和取消委托不在当前范围内。既有配置及历史结果继续使用编号 **2–6** 和 `3_or_4_progress_assistance`，不重新编号；详见 [接管设计规范](resumebench/docs/guides/TAKEOVER_TYPES.md)。

接管期间 Agent 无观察、无决策、无控制；交还后只取得新的公开观察及自身历史。接管操作、私有检查器与业务证据不进入模型输入，原公开目标保持有效。

## 从源码开始

以下命令在包含 `main.py` 的仓库根目录运行。Python 使用 **3.10–3.12**；现有安装脚本面向 **Linux x86_64**。统一的 [requirements.txt](requirements.txt) 包含 Appium、三个模型客户端以及 PyTorch/vLLM 推理依赖，完整安装下载量较大。

```bash
git clone https://github.com/Rich-King395/ResumeBench.git
cd ResumeBench
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip check

# 仅核对源码、CLI 和配置；不连接 Android 或模型服务。
.venv/bin/python main.py --help
.venv/bin/python main.py --mode no_takeover --validate-only
.venv/bin/python main.py --mode takeover --scenario clock_2001_label_alarm --validate-only
```

离线回归：

```bash
.venv/bin/python -m unittest discover -s tests -t . -p 'test_resumebench_*.py'
```

接管校验示例只选择 Clock 2001 场景；上述检查通过不代表 Android 设备、App 初态、快照或模型服务已验收。完整新机流程见 [干净安装指南](resumebench/docs/guides/CLEAN_INSTALL.md)。

源码不包含 `.env`、`.runtime/`、SDK/AVD、模型权重、APK 或原始实验归档。新机器须另行安装 Android SDK、创建模拟器、安装规定版本的 App，并按任务契约准备数据。现有脚本没有一键创建完整 18 App 基线的能力；维护工具和必需的可分发素材从 [scripts/README.md](scripts/README.md) 查找。

## 运行第一个模型任务

命令默认使用实例编号 **1–201**。例如 Clock 实例 `2` 对应稳定 ID `2001`；准备器和场景名仍使用稳定 ID。旧命令需添加 `--task-id-space legacy`，完整对照见[能力清单](CAPABILITIES.md#任务清单)与[编号说明](resumebench/docs/guides/INSTANCE_NUMBERING.md)。

先按 [干净安装指南](resumebench/docs/guides/CLEAN_INSTALL.md) 配置 Appium 和模型。首次配置可复制 `.env.example` 为本地 `.env`，填写所选模型配置；不要覆盖已有密钥文件。模型默认配置以当前源码为准：

| `--agent` | 配置入口 | 运行方式 |
| --- | --- | --- |
| `qwen`（默认） | `.env` 的 `DASHSCOPE_API_KEY`；默认模型见 [qwen_model.py](resumebench/models/qwen_model.py) | DashScope 客户端 |
| `deepseek` | `.env` 的 `DEEPSEEK_*`；见 [DeepSeek 指南](resumebench/docs/agents/DEEPSEEK.md) | API 客户端 |
| `ui_voyager` | `.env` 的 `UI_VOYAGER_*`；见 [UI-Voyager 指南](resumebench/docs/agents/UI_VOYAGER.md) | 本地 vLLM 服务，权重单独下载 |

下面以已配置好的 `emulator-5554` 和 Clock 实例2（稳定 ID 2001）为例。设备必须先满足 [Clock 的固定版本及两条保护闹钟初态](resumebench/docs/apps/clock/CLOCK_2001.md)；准备器不会替你创建任意缺失的原始基线。Appium 需已在单独终端通过 `bash scripts/start_appium.sh` 启动。

```bash
export ADB_PATH="$PWD/.runtime/android-sdk/platform-tools/adb"

# 每次模型运行前，分别准备同一个任务初态。
.runtime/appium-venv/bin/python scripts/clock/prepare_clock_2001.py \
  --device emulator-5554 --state baseline --remove-test-alarm
.runtime/appium-venv/bin/python main.py \
  --mode no_takeover --agent qwen --device emulator-5554 \
  --start-id 2 --end-id 2 --max-decisions 20

.runtime/appium-venv/bin/python scripts/clock/prepare_clock_2001.py \
  --device emulator-5554 --state baseline --remove-test-alarm
.runtime/appium-venv/bin/python main.py \
  --mode takeover --agent qwen --device emulator-5554 \
  --scenario clock_2001_label_alarm --max-decisions 20
```

这些命令会调用模型并操作设备。替换为 `--agent deepseek` 或 `--agent ui_voyager` 可选择已配置的其他 Agent。模型结果默认保存到 `results/` 下独立运行目录，布局见 [results/README.md](results/README.md)；也可显式传入 `--output-dir`。参考执行、接管重放与模型成绩应保留各自的运行类型。

## 批测与环境分区

批测入口是 [scripts/run_resumebench_batch.py](scripts/run_resumebench_batch.py)。当前完整覆盖每轮为 **201 普通 + 205 接管 = 406 次试验**，两轮为812次；`--scenario-policy first` 缩减为402次。这是计划数量，不是已通过数量。

| 分区 | 实例数 | 任务 ID | 现有本地基线名称 |
| --- | ---: | --- | --- |
| 本地任务 | 131 | 157、2001–2053、2070–2081、2122–2129、2136–2160、2162–2169、2173–2196 | `catalog-v13`（公共环境晋级已通过；旧v12保持121例） |
| 在线购物／视频 | 16 | 2054–2069 | `online-v3` |
| 浏览器／播客 | 16 | 2082–2097 | `browser-podcast-v5` |
| 阅读／翻译 | 16 | 2098–2101、2106–2109、2114–2117、2130–2133 | `reading-translation-v4` |
| 习惯／天气 | 22 | 2102–2105、2110–2113、2118–2121、2134–2135、2161、2170–2172、2197–2200 | `habit-weather-v7`（公共环境晋级已通过；旧v6保持18例） |

这些名称描述当前维护环境，不是随仓库分发的快照。没有一份现有基线覆盖全库 `--all`；应按分区选择 `--tasks` 并使用该机器上已创建、核验且准入任务匹配的 manifest。同一设备串行运行。批测示例与恢复规则见 [BATCH.md](resumebench/docs/guides/BATCH.md) 和 [ENVIRONMENT_RESET.md](resumebench/docs/guides/ENVIRONMENT_RESET.md)。

## 文档导航

| 目的 | 入口 |
| --- | --- |
| 查询实际支持范围、验收状态 | [能力清单](CAPABILITIES.md) |
| 安装与设备重建 | [干净安装](resumebench/docs/guides/CLEAN_INSTALL.md)、[Appium](resumebench/docs/guides/APPIUM_SETUP.md) |
| 理解运行与评分边界 | [执行契约](resumebench/docs/guides/CONTRACT.md)、[任务验收](resumebench/docs/guides/TASK_ACCEPTANCE.md)、[无模型参考](resumebench/docs/guides/REFERENCE.md) |
| 修改代码、任务和模型 | [包与配置索引](resumebench/README.md)、[维护脚本](scripts/README.md)、[贡献说明](CONTRIBUTING.md) |
| 整理源码发布 | [发布指南](resumebench/docs/guides/PUBLISHING.md)、[第三方说明](THIRD_PARTY_NOTICES.md) |
