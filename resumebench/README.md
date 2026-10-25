# ResumeBench 包与配置索引

本目录实现 ResumeBench 的任务执行、用户接管、设备通信、评分和模型适配。新用户从[根 README](../README.md)和[干净安装指南](docs/guides/CLEAN_INSTALL.md)开始；正式根入口是 [main.py](../main.py)。

当前注册 **18 App、70 个操作模板、177 个任务实例、181 个接管场景**。Qwen、DeepSeek、OpenAI、Claude、UI-Voyager、PhoneBuddy、GUI-Owl-1.5-4B 已接入；具体设备验收和模型结果按 [CAPABILITIES.md](../CAPABILITIES.md) 中的版本与范围理解，不从注册或接入状态推导全库成绩。

**2026-09-26 已移除24个重复参数实例及对应接管，当前为18 App／70模板／177实例／181场景，参数记录107条。** 公共编号保留1–201中的空缺，已退役编号不复用；`--all`只选177个有效实例。此前扩展批次和201实例模型结果保留原范围，不能作为当前177实例的新实验结果。 见[精简记录](docs/guides/TASK_PRUNING_PLAN.md)。

OpenAI（GPT-5.6 Luna）与Claude（Haiku 4.5）已完成接口和离线验证。2026-09-27 OpenAI通过用户指定中转完成文本和合成图片请求，动作解析及坐标映射通过；Claude本机覆盖Opus4.6的Messages和直接Chat Completions生成请求均返回504，默认Haiku尚未实测；两者均无真实Android任务验收。密钥及运行方式见[接入指南](docs/agents/OPENAI_CLAUDE.md)。

通用模型Qwen／DeepSeek／OpenAI／Claude使用[统一英文GUI框架](docs/agents/GENERIC_GUI.md)（`generic_gui_v2`：当前截图＋本任务全部自身动作文字历史），专用GUI Agent保留原生协议；新旧版本成绩分开解释。

## 执行入口

正式 CLI 使用固定编号 **1–201** 中177个有效编号（24个已退役编号报错）；例如 `--tasks 1 2` 选择 Maps 与 Clock。准备器、配置中的 `task_id` 和历史结果保留稳定 ID；旧编号命令添加 `--task-id-space legacy`。[编号约定与完整映射](docs/guides/INSTANCE_NUMBERING.md)。

所有命令从仓库根目录执行，使用已安装根 `requirements.txt` 的 Python：

```bash
python main.py --task-id-space legacy --help
python main.py --task-id-space legacy --mode no_takeover --validate-only
python main.py --task-id-space legacy --mode takeover --scenario clock_2001_label_alarm --validate-only
python scripts/run_resumebench_batch.py --task-id-space legacy --help
python scripts/manage_resumebench_environment.py --help
```

`--mode no_takeover|takeover` 显式必填；`--agent qwen|deepseek|openai|claude|ui_voyager|phonebuddy|gui_owl|holo` 默认选 Qwen。每次任务默认最多20次 Agent 决策，预算可配置，接管前后共享总额度，`done` 也计步。模型运行默认在 `results/` 创建按模型、模式、任务数和共享预算步数命名的独立目录，只保存计划、摘要、指标、逐试验 CSV 和简洁报告五个文件；`--save-details` 保留原始截图／轨迹／日志，`--output-dir` 修改输出位置。纯 replay／设备预检的预算标为 `0steps`。直接 `main.py` 的设备预检及接管重放仍保留详细工程证据。上述接管校验只选择 Clock 2001 场景；离线校验不访问设备或模型，也不证明设备验收通过。

当前五类接管及兼容标签见[接管设计规范](docs/guides/TAKEOVER_TYPES.md)。纯暂停不在范围内，历史编号2–6及 `3_or_4_progress_assistance` 保留。接管动作与私有评分证据不进入 Agent 观察或动作历史。

默认模型实验的原始证据临时写入 `.runtime/result-work/`，在评分／错误核验、结果持久写入及适用的 journal 封存转换完成后回收；持久化失败或未封存的中断会保留所需证据。环境恢复所需的少量运行状态和旧路径 fixture 归属记录继续保留。完整分组及评分分母不因简洁输出改变；结果中分别报告总时长、环境恢复、准备、Agent 控制、接管及 Runner 全程，缺失计时保持空值。详情见[结果说明](docs/guides/BATCH.md)。

## 正式配置

| 文件 | 职责 |
| --- | --- |
| [configs/instance_ids.json](configs/instance_ids.json) | 固定公共实例编号与稳定 task_id 的一一映射 |
| [configs/tasks.json](configs/tasks.json) | 公开任务目标、App、环境、初态与成功判据引用 |
| [configs/scenarios.yaml](configs/scenarios.yaml) | 任务专属接管的固定入口、流程与恢复要求 |
| [configs/flows.yaml](configs/flows.yaml) | 声明式用户操作及状态等待 |
| [configs/locators.yaml](configs/locators.yaml) | Appium 控件定位器 |
| [configs/checks.yaml](configs/checks.yaml) | 初态、入口、交还、目标成功与恢复判据 |
| [configs/recipes.yaml](configs/recipes.yaml) | 批测准备、归属、恢复及场景选择 |
| [configs/instances.json](configs/instances.json) | 107 条参数实例声明及其源模板、参数和任务身份 |
| [configs/retired_instances.json](configs/retired_instances.json) | 24个已退役实例的固定编号、原模板／场景及参数摘要；阻止再次注册，不属于执行目录 |
| [configs/suite_bindings.json](configs/suite_bindings.json) | 参数声明与派生配置的语义绑定，加载时检测失配 |
| [schemas/](schemas/) | 私有业务证据的固定结构和白名单；不是任务注册文件格式的总定义 |

参数实例不会在运行时自动注入配置。新增或修改实例后，用 [build_instance_suite.py](../scripts/build_instance_suite.py) 生成候选配置，核对参数副本、六份运行配置及绑定文件，再按[轻量验收](docs/guides/TASK_ACCEPTANCE.md#已有模板的轻量扩展)执行：成熟模板每例两模式完整无模型参考各一次，按实际改动补验，不机械重复独立重放和整套回归。参数变化不自动继承源模板的设备或模型成绩。

## Python 模块

| 路径 | 职责 |
| --- | --- |
| [cli.py](cli.py)、[paths.py](paths.py) | CLI 参数、运行分派与资源定位 |
| [core/](core/) | 配置加载、运行循环、共享预算、接管与用户变更 |
| [agents/](agents/) | Qwen、DeepSeek、OpenAI、Claude、UI-Voyager、PhoneBuddy、GUI-Owl-1.5-4B 的单次决策适配及无模型参考 Agent |
| [models/](models/) | 模型 API 客户端、模型设置与提示词 |
| [devices/](devices/) | Android/Appium 观察、动作、控件定位与基础取证 |
| [evaluation/](evaluation/) | 私有评分解释、UI 绑定与公共评分机制 |
| [evaluation/apps/](evaluation/apps/) | App 专属的持久化业务取证与检查 |
| [environments/](environments/) | 版本化公共基线、快照、核验、恢复 journal 与证据封存 |
| [batch/](batch/) | 批次规划、生命周期适配和有明确分母的报告 |

准备器在 Agent 循环外管理受控数据，接管通过公开 GUI 操作。evaluator 只在核验边界读取并封存私有证据；评分不能通过强停 App 或修改业务状态来制造成功。完整边界见[执行契约](docs/guides/CONTRACT.md)。

## 维护工具与资料

| 工作 | 入口 |
| --- | --- |
| App 初态、fixture、恢复与确定性参考计划 | [scripts/README.md](../scripts/README.md) 及 `scripts/<app>/` |
| 批测与五个环境分区 | [BATCH.md](docs/guides/BATCH.md)、[ENVIRONMENT_RESET.md](docs/guides/ENVIRONMENT_RESET.md) |
| 任务与参数实例验收 | [TASK_ACCEPTANCE.md](docs/guides/TASK_ACCEPTANCE.md)、[REFERENCE.md](docs/guides/REFERENCE.md)、[ReadEra／Translate新参数实例](docs/guides/READING_TRANSLATION_OPERATION_INSTANCES.md)、[四个简单操作模板](docs/guides/SIMPLE_OPERATION_TEMPLATES.md)、[接管分布首批12参数实例](docs/guides/TAKEOVER_BALANCE_BATCH1.md)、[第三批12成熟参数实例](docs/guides/TAKEOVER_BALANCE_BATCH3.md)、[第四批12成熟参数实例](docs/guides/TAKEOVER_BALANCE_BATCH4.md)、[第五批14成熟参数实例](docs/guides/TAKEOVER_BALANCE_BATCH5.md) |
| 模型适配 | [DeepSeek](docs/agents/DEEPSEEK.md)、[UI-Voyager](docs/agents/UI_VOYAGER.md)、[PhoneBuddy](docs/agents/PHONEBUDDY.md)、[GUI-Owl](docs/agents/GUI_OWL.md) |
| App 专属任务说明 | [docs/apps/](docs/apps/) |
| 后续简单任务扩展 | [EXPANSION_PLAN.md](docs/guides/EXPANSION_PLAN.md) |
| 离线测试 | [tests/README.md](../tests/README.md) |
| 新机安装与源码发布 | [CLEAN_INSTALL.md](docs/guides/CLEAN_INSTALL.md)、[PUBLISHING.md](docs/guides/PUBLISHING.md) |

任何 App、任务、接管、模型或验收状态变化，都须同步[能力清单](../CAPABILITIES.md)和受影响的 README 摘要。新任务优先采用单 App、单一主要目标、短流程；维护约定见 [collaboration guide](docs/guides/COLLABORATION.md)和[贡献说明](../CONTRIBUTING.md)。

当前批测有效范围为113个本地、16个在线、12个浏览器／播客、14个阅读／翻译、22个习惯／天气实例；默认 `--scenario-policy first` 选择每个 recipe 的首场景，两模式每轮354次（177普通＋177接管），两轮708次；四个单模式全库批次各177次、总708次。181个场景仍注册，4个额外场景默认不执行；显式 `--scenario-policy all` 为358次（177普通＋181接管），也可用 `--scenarios` 指定场景。旧基线manifest的历史准入不改写。历史批2187–2200十四个成熟参数实例已注册，设备工程参考验收28/28通过，真实模型未测。两组共28条普通／接管完整无模型参考全部通过，14个接管均VALID且任务、恢复成功；实际4–9次决策（含done），遵守共享20次预算。28个独立恢复代次、28份封存及3252份唯一证据文件已核验；接管期间Agent事件0、模型API调用0、独立重放0、末尾reset 0。Markor增加2例、Wikipedia增加4例、Tasks.org增加4例、Loop增加4例，复用4个源操作模板；该批结束时18 App／70模板／201实例／205场景、131条参数记录。部分完成增加6例、附加修改增加8例，两类均达到40个带标签场景。catalog-v13与habit-weather-v7公共环境晋级均已通过，分别准入131个本地实例和22个习惯／天气实例；35份旧manifest保持，80项基线定向离线测试通过。公共基线晋级与任务参考验收分别记录，见[第五批指南](docs/guides/TAKEOVER_BALANCE_BATCH5.md)。

历史批2175–2186十二个成熟参数实例已注册，设备工程参考验收24/24通过，真实模型未测；Contacts5例、Calendar3例、Clock1例、Wikipedia3例，复用7个源操作模板。reference-v2的24条完整两模式无模型参考均通过，12个有效接管均恢复成功，模型调用与独立重放均为0。新catalog-v12公共环境晋级已通过、准入121例，34份旧基线保持；基线通过不等于新任务参考通过，见[第四批指南](docs/guides/TAKEOVER_BALANCE_BATCH4.md)。

历史批2163–2174十二个成熟参数实例已注册并通过设备工程验收，真实模型未测；复用File Manager、Tasks.org、Loop与Wikipedia已有参数流程。最终采纳24条两模式完整参考；25次实际尝试包含2165的一次参考Back失败，修正一处公开UI路径条件后定向续验13/13通过，原失败及来源版本保留，并非首轮全过。12个接管均VALID且恢复成功，独立重放0、模型API调用0、末尾reset 0。新catalog-v11／habit-weather-v6分别准入109／18例，晋级已通过，旧163个任务配置及32份旧基线保持；见[第三批指南](docs/guides/TAKEOVER_BALANCE_BATCH3.md)。

历史批2158–2162设备工程验收已通过（10条标准参考＋1条额外入口参考＋12次独立重放），真实模型未测；新catalog-v10／habit-weather-v5公共环境晋级通过，见[第二批指南](docs/guides/TAKEOVER_BALANCE_BATCH2.md)。此前2146–2157为12个成熟参数实例，已注册，设备工程验收24/24通过、真实模型未测；catalog-v9公共环境晋级已通过、承接本地96例并复用原不可变快照，旧v8仍为84例，见[本批指南](docs/guides/TAKEOVER_BALANCE_BATCH1.md)。此前2142–2145四个新模板种子已通过设备工程验收，历史证据见[简单操作模板指南](docs/guides/SIMPLE_OPERATION_TEMPLATES.md)。此前2134–2141的16/16完整参考已通过，habit-weather-v4承接14例。阅读／翻译使用已完成公共环境晋级的 `reading-translation-v4`，准入2098–2101、2106–2109、2114–2117、2130–2133；两App各4模板／8实例／8场景，新增2130–2133设备工程验收单批8/8通过。各分区的本地 manifest、AVD 和快照不随源码分发，新机器需要独立重建与核验。历史原始实验保存在维护者的本地归档中，源码发布不包含这些运行产物。
