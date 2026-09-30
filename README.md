# ResumeBench

ResumeBench 是评测 Android GUI Agent 在用户接管并交还设备后继续完成原任务的基准。它比较 `no_takeover`（无接管）和 `takeover`（有接管）两种模式：每次任务最多 **20 次 Agent 决策**，接管前缀和恢复阶段共享额度。

当前为**开发版源码整理阶段**，尚未发布正式 Release；项目整体许可仍待确认，来源与授权边界见 [许可状态](LICENSING.md)、[第三方说明](THIRD_PARTY_NOTICES.md) 和 [发布指南](resumebench/docs/guides/PUBLISHING.md)。仓库地址为 [Rich-King395/ResumeBench](https://github.com/Rich-King395/ResumeBench)。

## 当前范围

**2026-09-26 已移除24个重复参数实例及对应接管，当前为18 App／70模板／177实例／181场景，参数记录107条。** 公共编号保留1–201中的空缺，已退役编号不复用；`--all`只选177个有效实例。此前扩展批次和201实例模型结果保留原范围，不能作为当前177实例的新实验结果。 见[精简记录](resumebench/docs/guides/TASK_PRUNING_PLAN.md)。

| 项目 | 当前注册或接入范围 |
| --- | --- |
| Android App | **18** |
| 操作模板 | **70** |
| 任务实例 | **177**，包含复用模板的参数实例 |
| 任务专属接管场景 | **181** 个仍注册；默认批测选择每实例首场景，共 **177** 个 |
| Agent | Qwen（默认）、DeepSeek、OpenAI GPT-5.6 Luna、Claude Haiku 4.5、UI-Voyager、PhoneBuddy、GUI-Owl-1.5（2B／4B／8B Instruct）、Holo3.1-4B |

App 包括 Maps、Clock、Contacts、Calendar、Markor、Fossify File Manager、Tasks.org、Fossify Gallery、VLC、Wikipedia、Amazon Shopping、YouTube、Chrome、AntennaPod、ReadEra、Google Translate、Loop Habit Tracker 和 Breezy Weather。各 App 的模板、实例、接管、版本约束和验收边界统一维护在 [CAPABILITIES.md](CAPABILITIES.md)。

**历史批2187–2200十四个成熟参数实例已注册，设备工程参考验收28/28通过，真实模型未测。** 两组共28条普通／接管完整无模型参考全部通过，14个接管均VALID且任务、恢复成功；实际4–9次决策（含done），遵守共享20次预算。28个独立恢复代次、28份封存及3252份唯一证据文件已核验；接管期间Agent事件0、模型API调用0、独立重放0、末尾reset 0。Markor增加2例、Wikipedia增加4例、Tasks.org增加4例、Loop增加4例，复用4个源操作模板；该批结束时18 App／70模板／201实例／205场景、131条参数记录。部分完成增加6例、附加修改增加8例，两类均达到40个带标签场景。catalog-v13与habit-weather-v7公共环境晋级均已通过，分别准入131个本地实例和22个习惯／天气实例；35份旧manifest保持，80项基线定向离线测试通过。公共基线晋级与任务参考验收分别记录，见[第五批指南](resumebench/docs/guides/TAKEOVER_BALANCE_BATCH5.md)。

**历史批2175–2186十二个成熟参数实例已注册，设备工程参考验收24/24通过，真实模型未测。** Contacts增加5例、Calendar增加3例、Clock增加1例、Wikipedia增加3例，复用7个源操作模板；该批结束时18 App／70模板／187实例／191场景、117条参数记录。部分完成和附加修改各增加6例，reference-v2的24条两模式完整无模型参考全部通过，12个有效接管均恢复成功，0模型调用、0独立接管重放。catalog-v12公共环境晋级已通过，准入121个本地实例；34份旧基线保持，新参数实例均完成独立设备参考验收。见[第四批指南](resumebench/docs/guides/TAKEOVER_BALANCE_BATCH4.md)。

**历史批2163–2174十二个成熟参数实例已注册并通过设备工程验收，真实模型未测。** File Manager增加2例、Tasks.org增加5例、Loop增加3例、Wikipedia增加2例，复用5个操作模板；该批结束时18 App／70模板／175实例／179场景、105条参数记录。新增部分完成4例、附加修改8例。最终采纳24条两模式完整参考；实际25次尝试包含2165的一次参考Back失败，修正一处公开UI路径条件后定向续验13/13通过，原失败保留，不称首轮24/24。12个接管均VALID且恢复成功，独立重放0、模型API调用0、末尾reset 0。新catalog-v11（109本地例）及habit-weather-v6（18例）晋级已通过，旧163个任务配置及32份旧基线保持。见[第三批指南](resumebench/docs/guides/TAKEOVER_BALANCE_BATCH3.md)。

**历史批2158–2162五个代表实例已注册，设备工程验收通过：10条两模式完整参考、1条额外入口参考及12次独立重放；真实模型未测。** File Manager与Tasks各补一个部分完成参数实例，Tasks、Loop、Wikipedia各增加一例保留用户备注／简介的附加修改接管。该批结束时18 App／70模板／163实例／167场景，93条参数记录；新catalog-v10（100本地例）与habit-weather-v5（15例）公共环境晋级已通过。见[本批指南](resumebench/docs/guides/TAKEOVER_BALANCE_BATCH2.md)。

**历史批2146–2157十二个成熟参数实例已注册，设备工程验收24/24通过，真实模型未测。** Contacts与Markor各2例、Clock2例、Calendar6例，复用6个成熟模板；该批结束时18 App／70模板／158实例／162接管，参数记录88条。本批增加部分完成6例、附加修改6例，分别达到22／15个带相应标签的场景。新`catalog-v9`公共环境晋级已通过，准入96个本地实例并复用不可变`resumebench_catalog_v4`快照，旧`catalog-v8`保持84例；按轻量规范每例两模式完整参考各一次，首轮24/24通过，12个接管均VALID且恢复成功；0失败、0重试、0独立重放、0模型调用。见[任务、接管与验收](resumebench/docs/guides/TAKEOVER_BALANCE_BATCH1.md)。

**历史批2142–2145四个简单操作模板已注册，设备工程验收已通过，真实模型未测。** Markor新增笔记改名，File Manager新增创建空目录与复制单文件，Gallery新增移入回收站，各自对应一个任务专属接管；该批结束时18 App／70模板／146实例／150接管，参数记录仍为76条。新`catalog-v8`公共环境晋级已通过、准入84个本地实例，旧`catalog-v7`仍保持80例；有效证据覆盖8条完整参考与12次独立重放，包含一次Markor参考导航修复后的定向续验。 见[本批指南](resumebench/docs/guides/SIMPLE_OPERATION_TEMPLATES.md)。

**历史批2134–2141八个参数实例已注册，设备工程验收16/16通过，真实模型未测。** Loop、Gallery、VLC、Wikipedia各增加2实例和2接管，复用7个已有模板；该批结束时18 App／66模板／142实例／146接管，参数记录76条。新`catalog-v7`准入80例（增加2136–2141），`habit-weather-v4`准入14例（增加2134／2135）；两份新基线公共环境晋级通过；本批16条任务参考全部通过，旧manifest不扩容。见[本批指南](resumebench/docs/guides/PARAMETER_BATCH2_REMAINING.md)。

历史批ReadEra／Google Translate参数实例2130–2133，两App各4模板／8实例／8场景；该批结束时参数记录68条。`reading-translation-v4`公共环境晋级通过，四个新实例设备工程验收单批8/8通过，真实模型未测，见[本批指南](resumebench/docs/guides/READING_TRANSLATION_OPERATION_INSTANCES.md)。

此前新增本地创建／编辑参数实例2122–2129，16条完整参考＋24次独立接管重放合计通过，真实模型未测。内容、基线和验收状态见[本批指南](resumebench/docs/guides/LOCAL_CREATE_EDIT_INSTANCES.md)。

注册数量、设备工程验收、真实模型成绩分别统计。无模型参考执行和独立接管重放用于验证工程链路；已接入八个 Agent 不代表它们完成了全库评测。历史实验只适用于对应源码、设备与任务范围。

接管限定为五类：浏览与页面切换、部分完成任务、完全完成任务、补充或修改其他信息、撤销或丢失已有进展。纯暂停、改变目标和取消委托不在当前范围内。既有配置及历史结果继续使用编号 **2–6** 和 `3_or_4_progress_assistance`，不重新编号；详见 [接管设计规范](resumebench/docs/guides/TAKEOVER_TYPES.md)。

接管期间 Agent 无观察、无决策、无控制；交还后只取得新的公开观察及自身历史。接管操作、私有检查器与业务证据不进入模型输入，原公开目标保持有效。

## 从源码开始

以下命令在包含 `main.py` 的仓库根目录运行。Python 使用 **3.10–3.12**；现有安装脚本面向 **Linux x86_64**。统一的 [requirements.txt](requirements.txt) 包含 Appium、已注册模型客户端以及 UI-Voyager 的 PyTorch/vLLM 推理依赖，完整安装下载量较大。PhoneBuddy 的 Qwen3.5 推理使用独立环境，安装方式见 [PhoneBuddy 指南](resumebench/docs/agents/PHONEBUDDY.md)。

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

命令使用固定公共编号 **1–201** 中的177个有效编号；24个已退役编号会明确报错，不重排或复用。例如 Clock 实例 `2` 对应稳定 ID `2001`；准备器和场景名仍使用稳定 ID。旧命令需添加 `--task-id-space legacy`，完整对照见[能力清单](CAPABILITIES.md#任务清单)与[编号说明](resumebench/docs/guides/INSTANCE_NUMBERING.md)。

先按 [干净安装指南](resumebench/docs/guides/CLEAN_INSTALL.md) 配置 Appium 和模型。首次配置可复制 `.env.example` 为本地 `.env`，填写所选模型配置；不要覆盖已有密钥文件。模型默认配置以当前源码为准：

| `--agent` | 配置入口 | 运行方式 |
| --- | --- | --- |
| `qwen`（默认） | `.env` 的 `DASHSCOPE_API_KEY` 与 `QWEN_BASE_URL`；默认 `qwen3.8-flash`，见 [qwen_model.py](resumebench/models/qwen_model.py) | Token Plan OpenAI 兼容接口；已完成201实例普通模式批次（含不可评分项），见 [验收状态](CAPABILITIES.md#已接入商业模型) |
| `deepseek` | `.env` 的 `DEEPSEEK_*`；默认直连（无需 export），临时连接错误最多重试 2 次、共用默认 120 秒上限，见 [DeepSeek 指南](resumebench/docs/agents/DEEPSEEK.md) | API 客户端 |
| `openai` | `.env` 的 `OPENAI_API_KEY`、`OPENAI_*`；默认 `gpt-5.6-luna`，见 [OpenAI / Claude 指南](resumebench/docs/agents/OPENAI_CLAUDE.md) | Responses API；2026-09-27历史接口验收通过，该次仅测文本／合成图片，未含Android任务 |
| `claude` | `.env` 的 `ANTHROPIC_API_KEY`、`CLAUDE_*`；`CLAUDE_BASE_URL` 填完整Messages端点；默认 `claude-haiku-4-5-20251001`，见同一指南 | 2026-09-29去掉自动追加 `/messages`；本机Opus4.6正式适配器截图请求HTTP200、动作定位通过、0重试，见验收记录（仅本地：`artifacts/claude-full-endpoint-fix-20260929/REPORT.md`）；默认Haiku未云端实测 |
| `ui_voyager` | `.env` 的 `UI_VOYAGER_*`；见 [UI-Voyager 指南](resumebench/docs/agents/UI_VOYAGER.md) | 本地 vLLM 服务；适配器v3恢复30条原生Action历史与绝对步号，权重单独下载 |
| `gui_owl` | `.env` 的 `GUI_OWL_*`；见 [GUI-Owl 指南](resumebench/docs/agents/GUI_OWL.md) | 本地 vLLM 服务，支持2B／4B／8B Instruct；默认4B／8002，2B／8005、8B／8006按各终端 `GUI_OWL_MODEL` 和 `GUI_OWL_BASE_URL` 选择；固定官方提示词和权重版本 |
| `phonebuddy` | `.env` 的 `PHONEBUDDY_*`；见 [PhoneBuddy 指南](resumebench/docs/agents/PHONEBUDDY.md) | 本地 Transformers 服务，默认 `PhoneBuddy-4B`，端口8001；权重及官方提示词单独获取 |
| `holo` | `.env` 的 `HOLO_*`；见 [Holo指南](resumebench/docs/agents/HOLO_LOCAL.md) | 独立Transformers服务，`Holo-3.1-4B`，端口8003；本地Android工具桥接，3图与原生文字历史 |

**2026-09-30 GUI-Owl 4B v3重测配置完成：** 使用与8B相同v3副本、GPU1及Worker3／4两套环境，4B服务已在8002在线；保存服务的依赖版本和资源预算与8B一致（BF16／16K／5图／GPU预算0.60／并发1）。两份177任务离线计划通过，一次真实合成按钮图片请求通过，0次Android操作，正式批次待用户启动。副本SDK及剪贴板缓存已补齐，旧8B实例61的准备失败保留并需单列；未改源码或评分。原闲置8B服务已停止、权重保留，2B与Holo保持；主目录适配器仍v2。见[重测命令](resumebench/docs/guides/GUI_OWL_4B_V3_RETEST.md)及配置记录（仅本地：`artifacts/gui-owl-4b-v3-retest-setup-20260930/REPORT.md`）。

**GUI-Owl三尺寸一致性核对（2026-09-29）：** 2B／4B／8B共用同一适配器；answer兼容对三者同时生效，无2B专属解析／坐标缺陷证据。新增4项跨规模离线回归通过（54次模拟HTTP请求、0次真实调用），相同输入的请求除模型身份／端点外一致。七份生成／图像／模板／分词配置逐字节相同，BF16、上下文、图片及采样预算一致。v3仍在独立副本，正式目录v2未覆盖；4B服务未启动且尚未做v3设备重测。2B Clock公共准备／评分问题与Loop模型路径失败分列，不能据小样本排名。见[统一评测设置](resumebench/docs/agents/GUI_OWL_SCALE_COMPARISON.md)及核对报告（仅本地：`artifacts/gui-owl-scale-consistency-20260929/REPORT.md`）。

**GUI-Owl v3真实重测（2026-09-29，独立副本）：** 沿用Clock97／Loop64、两模式各一次共8次；8B四次全部成功、两次接管VALID且恢复成功，四个原生answer均正常结束；2B一次任务成功（接管未触发）、两次评分失败、一次准备失败。2B Clock普通的可见业务字段保持，但遭遇已知父节点描述匹配问题，分数未追改；Loop普通耗尽20步。7次真实运行共63次模型回复、57次GUI动作，0API错误／无效决策。answer兼容已通过真实流程验证，但不是全库成绩。正式代码尚未合并，后台Claude保持；详见重测报告（仅本地：`artifacts/gui-owl-answer-v3-device-retest-20260929T045438Z/REPORT.md`）。

**GUI-Owl完成动作兼容修复（2026-09-29，待合并）：** 原生answer是结束并回答，官方执行器收到后退出。独立副本`../D-GARA-gui-owl-answer-20260929`的adapter v3已支持answer→done并保留回答，成功仍由独立任务／恢复判据决定；102项离线回归通过，既有110条回复中18条answer得到兼容、其余92条映射不变。正式目录仍为v2，因两组Claude批次冻结全部适配器源码而暂未覆盖。详见修复报告（仅本地：`artifacts/gui-owl-answer-compatibility-20260929/REPORT.md`）；该离线修复阶段没有新增设备成绩；后续真实重测见上条，Clock问题另待修复。

**GUI-Owl 2B／8B设备冒烟（2026-09-29）：** 两尺寸在Clock97与Loop64各跑普通／接管，共8次：2成功、5失败、1准备失败。7次真实执行包含110次模型回复、90次设备动作、0次模型调用异常；基本链路已验证，但原生answer完成兼容、Clock准备和保护判据问题仍待处理，不能视为整体验收通过。见验收报告（仅本地：`artifacts/gui-owl-2b8b-device-smoke-20260929T041756Z/REPORT.md`）。

**Holo3.1-4B 已注册（2026-09-28）：** 新增 `--agent holo`，使用原生函数调用、全部自身文字历史与最近3张截图；不回放思考文本。独立GPU服务在8003，单任务／批量两模式共享20步额度；Worker8两任务四次设备试验均可评分，3次成功、1次模型任务失败；两次接管均有效且恢复成功，正式Agent增至8个。模型来源、移动端适配差异与命令见[Holo指南](resumebench/docs/agents/HOLO_LOCAL.md)。

**2026-09-28运行状态更新：** 按用户要求停止当时闲置的UI-Voyager、GUI-Owl、PhoneBuddy和Holo四个本地模型服务，8000–8003端口均已释放，模型权重、依赖与启动脚本保留；需重新启动服务后才能进行相应本地Agent实验。模拟器未停止，已接入能力和历史验收结论不变。随后为Holo接入验收仅重新启动了Holo服务（8003）；其余三个本地模型服务仍停止。 随后为双模式独立并行新增Holo第二实例（GPU1／8004、独立缓存与日志），双服务同时调用验证通过；GPU0／8003保持运行。

<a id="qwen-configuration"></a>
Qwen、DeepSeek、OpenAI、Claude 当前使用 **`generic_gui_v3`**（Qwen v6、DeepSeek v4、OpenAI/Claude v3），共用英文任务行为主体与本任务全部自身动作文字历史；模型适配独立。Qwen恢复0–999／固定分母1000及旧factor32图片，DeepSeek恢复旧图片、先文本后图与API JSON mode；OpenAI/Claude保持接口、图片及像素映射。四者共同接受可唯一确定的完整JSON动作，仍拒绝歧义、猜坐标或补必需参数。20步总预算与隐藏接管信息保持，专用GUI Agent原生协议不改。版本及历史比较边界见[通用框架说明](resumebench/docs/agents/GENERIC_GUI.md)；本轮合并验收（仅本地：`artifacts/generic-adapters-v3-merge-20260928/REPORT.md`）已通过388/388项离线测试（全Agent307项，Runner／CLI／评分与重置81项），0次新API请求、0次设备操作；历史成绩不改写，也不据合并或小样本宣称全库成绩恢复。

**2026-09-28正式目录真实GUI冒烟验证完成。** 当前Qwen `qwen3.8-flash`、DeepSeek `deepseek-flash`、Claude `claude-opus-4-6` 在Maps与VLC普通模式共6/6成功；三模型12次两模式试验共9次成功、1次Qwen恢复后误删保留列表、2次Maps接管期间Appium截图超时不可评分。VLC有效接管3次，DeepSeek和Claude恢复成功、Qwen失败；DeepSeek Maps接管未触发。54次设备模型请求均返回合法动作、无API错误；另7次合成图请求含Claude一次504，同图同提示唯一复测成功。结果证明当前接口与基本控制链路可用，不代表全库成功率或长期稳定性，见真实GUI测试报告（仅本地：`artifacts/commercial-gui-smoke-20260928/REPORT.md`）。

**Maps 接管入口修复（2026-09-28）。** 公共实例1（稳定157）的无PHOTOS布局改为在照片轮播中有界左划并点击末尾See all；保留PHOTOS直接入口、原照片网格及滚动判据。此前封面Photo打开单图页，15秒状态等待耗尽后仅剩约0.1–0.2秒的截图预算，才表现为Appium截图超时。状态超时现在保留最后检查与底层错误，明确报告未到达预期状态。8套正式环境均已从各自原快照验收通过：Worker4／7分别由真实Claude／Qwen有效接管并恢复成功（6／7次Agent决策），其余6套通过无模型设备重放；Worker2／6使用PHOTOS标签，其余使用轮播入口。独立审计确认共享代码一致且原网格／滚动判据通过；20步总额度和90秒接管上限未变。Maps121（稳定2046）的单图接管保持原两步。证据见修复与验收报告（仅本地：`artifacts/maps-screenshot-timeout-fix-20260928/REPORT.md`）；历史失败记录保留，本文的修复验收不替代全库成绩。

Qwen 当前本机使用 Token Plan 接口；`.env` 配置如下，密钥须与对应服务配套：

```dotenv
DASHSCOPE_API_KEY=你的密钥
QWEN_BASE_URL=https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1
```

设置 `QWEN_BASE_URL` 后使用 OpenAI 兼容请求，截图以 Base64 随请求传输；留空则沿用 DashScope 原生接口。已导出的同名环境变量优先于 `.env`，修改后须重启实验进程。密钥不写入结果；结果记录实际接口地址与协议。API 错误会以 `agent_error` 结束当前任务，不再空耗20次决策；批次仍遵守 `--on-task-error` 策略。接口要求的密钥类型见[阿里云 Token Plan 说明](https://help.aliyun.com/zh/model-studio/token-plan-team-quickstart)。

Qwen 和 PhoneBuddy 已分别完成201实例普通模式1轮，可评分193／196项，成功127／140项；均有准备或运行评估错误。这两次历史报告仍使用原汇总口径；现已修正新实验中20步失败被终态检查错误排除的问题，历史文件未回写，详见[能力清单](CAPABILITIES.md#已接入商业模型)。全库接管模式尚未测试；PhoneBuddy 的 Clock 实例97两模式接入验证另列。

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

**2026-09-29多尺寸部署：** GUI-Owl-1.5-2B／8B-Instruct均已下载校验并部署，分别GPU0／8005、GPU1／8006，独立tmux、缓存和日志。两步原生历史推理及双服务同时调用通过，未启动正式任务批次；使用方法见 [GUI-Owl 指南](resumebench/docs/agents/GUI_OWL.md)。4B默认配置保持，4B旧服务未重新启动。

GUI-Owl-1.5-4B 已于2026-09-27合入主目录，可用标准批测入口；当前适配器v2已修复宿主日期注入与合法工具标签文本误判，保留原生4张历史截图＋当前图，完成离线验证，尚无v2重测成绩。GUI-Owl 使用GPU0／8002，UI-Voyager 使用GPU1／8000；Worker5／6的独立配置和完整启动命令见[本地Agent实验准备](resumebench/docs/guides/LOCAL_AGENT_EXPERIMENTS.md)。GUI-Owl 历史177实例普通模式成绩为84/174可评分成功（48.3%，另3例不可评分），详见 [GUI-Owl 指南](resumebench/docs/agents/GUI_OWL.md)。

UI-Voyager适配器v3在任务内独立维护原生Action摘要，接管后保留历史，每个新任务清空；20次总决策额度保持不变。历史协议已完成定向离线验证，尚无v3重新评测成绩，旧实验结果保留原样。

这些命令会调用模型并操作设备。替换为 `--agent deepseek`、`--agent ui_voyager` 、`--agent phonebuddy` 或 `--agent gui_owl` 可选择已配置的其他 Agent。模型结果默认保存到 `results/` 下独立目录，只保留 `plan.json`、`summary.json`、`metrics.json`、`trials.csv` 和 `report.md` 五个文件。添加 `--save-details` 保留截图、动作轨迹和阶段日志；`--output-dir` 可指定结果位置。布局及耗时口径见 [results/README.md](results/README.md)。参考执行、接管重放与模型成绩应保留各自的运行类型。

## 批测与完整环境

批测入口是 [scripts/run_resumebench_batch.py](scripts/run_resumebench_batch.py)。默认 `--scenario-policy first` 按每个 recipe 的首场景执行，当前每轮为 **177 普通 + 177 接管 = 354 次试验**，两轮为708次。四个单模式全库批次各177次，总708次。181个场景仍注册，其中4个额外场景默认不执行；显式 `--scenario-policy all` 可运行177普通＋181接管＝358次，或用 `--scenarios` 选择指定场景。这些是计划数量，不是已通过数量。

| 分区 | 实例数 | 任务 ID | 现有本地基线名称 |
| --- | ---: | --- | --- |
| 本地任务 | 131 | 157、2001–2053、2070–2081、2122–2129、2136–2160、2162–2169、2173–2196 | `catalog-v13`（公共环境晋级已通过；旧v12保持121例） |
| 在线购物／视频 | 16 | 2054–2069 | `online-v3` |
| 浏览器／播客 | 16 | 2082–2097 | `browser-podcast-v5` |
| 阅读／翻译 | 16 | 2098–2101、2106–2109、2114–2117、2130–2133 | `reading-translation-v4` |
| 习惯／天气 | 22 | 2102–2105、2110–2113、2118–2121、2134–2135、2161、2170–2172、2197–2200 | `habit-weather-v7`（公共环境晋级已通过；旧v6保持18例） |

上表保留旧五个子集基线的名称与历史准入范围（不扣除退役编号），不是随仓库分发的快照。旧manifest仍按分区选择`--tasks`，不能单独接受全库`--all`；新`full_suite_v1`支持一台设备、一份完整基线执行全库。同一设备内部串行运行，基线须与该机器的AVD及serial匹配。批测示例见[BATCH.md](resumebench/docs/guides/BATCH.md)，旧分区维护规则见[恢复层说明](resumebench/docs/guides/ENVIRONMENT_RESET.md)。

**八套独立完整实验环境已验收通过（2026-09-28）。** 原Full_Worker1–6的已发布基线及历史验收保持；新增Full_Worker7（`emulator-5572`／Appium4741／systemPort8218，`full-worker7-v1.json`）和Full_Worker8（`emulator-5574`／4743／8219，`full-worker8-v1.json`）。每套均支持18App／177有效实例／181注册场景，默认每模式177次、两模式354次，接管前后共享20次决策。新两台五组件full创建、177／177／354离线计划、各12条两模式代表参考、双向隔离及最终full恢复均通过；24条参考全部成功，12次接管均VALID且恢复成功，0模型调用。代表公共121、97、40、43、53、198覆盖五组件与Maps路线，不表示177实例逐一实测；新worker不固定绑定Agent。见本轮报告（仅本地：`artifacts/resumebench-workers78-20260928/REPORT.md`）、最终审计（仅本地：`artifacts/resumebench-workers78-20260928/acceptance-audit.json`）和[独立实验命令](resumebench/docs/guides/INDEPENDENT_EXPERIMENTS.md)。

**历史验收（2026-09-26，Full_Worker5／6，当时共六套）通过。** 新增Full_Worker5（`emulator-5568`／Appium4737／systemPort8216，`full-worker5-v1.json`）与Full_Worker6（`emulator-5570`／4739／8217，`full-worker6-v1.json`）。每套均支持18App／177有效实例／181注册场景，默认每模式177次、两模式354次。新两台五组件严格创建、全库离线计划、各12条两模式代表参考、双向隔离及最终full恢复均通过；24条参考全部成功，12次接管均VALID且恢复成功，本轮0模型调用。原四组实验的冻结源码、既有基线和AVD配置保持，运行中的journal允许正常推进。代表参考不等于177实例逐一重测，六套设备也不表示可同时运行六个本地模型；本地推理仍受GPU显存与服务并发限制。见本轮审计（仅本地：`artifacts/resumebench-workers56-20260926/acceptance-audit.json`）和[独立实验命令](resumebench/docs/guides/INDEPENDENT_EXPERIMENTS.md)。

历史验收（2026-09-26，Full_Worker3／4）：Full_Worker1／2沿用`full-worker1-v1.json`、`full-worker2-v1.json`；新增Full_Worker3（`emulator-5564`／Appium4733／systemPort8214）与Full_Worker4（`emulator-5566`／4735／8215）分别使用`full-worker3-v3.json`、`full-worker4-v3.json`。每套均支持18App／177有效实例及181个注册接管场景；当前单Agent默认两模式一轮354次trial。新两套五组件创建、历史全场景358次计划、每套12条代表参考、双向隔离及最终full恢复通过；最终采纳24条参考全部通过，12次接管均VALID且恢复成功，本轮0模型调用。新增环境不增加任务数量，也不表示177实例已在每台设备逐一重测；Amazon2054未在新两台完成两模式验收，远端商品参考失败与撤回记录保留。证据见本轮审计（仅本地：`artifacts/resumebench-additional-environments-20260926/acceptance-audit.json`），独立启动命令及SSH断线后运行方式见[独立实验](resumebench/docs/guides/INDEPENDENT_EXPERIMENTS.md)。

历史验收（2026-09-25）：原两套独立完整基线已发布，验收通过：`emulator-5556`／Appium4725的Full_Worker1与`emulator-5560`／4729的Full_Worker2，原manifest各自准入18个App、201个历史实例，其中177个仍有效。当前一条单Agent命令使用各自`full_suite_v1`基线及`--all --scenario-policy first`规划两模式354次trial；每trial恢复同一完整快照后按任务校准时钟与网络，Translate保持离线，接管前后共享20次决策。基线为`full-worker1-v1.json`、`full-worker2-v1.json`，五组件严格创建、每套201实例／406次计划及双向隔离已通过；代表任务参考最终采纳20/20通过，10次接管均VALID且恢复成功；两台最终full恢复与封存审计（仅本地：`artifacts/resumebench-full-environments-20260925/acceptance-audit.json`）均通过。代表任务参考不等于201实例全量重测；本轮0模型调用，旧五组基线及历史报告保留。状态、证据与命令见[独立实验](resumebench/docs/guides/INDEPENDENT_EXPERIMENTS.md)。

新实验已统一失败评分：正常预算耗尽或 Agent 主动声明失败，末态核验错误不撤销失败成绩；执行中的 API／设备错误仍单列。精简 JSON／CSV 保留脱敏的关键错误文本和评分依据，默认仍为5个文件，见[结果说明](results/README.md)。

默认结果按模式、App 和接管类型呈现，并保留模板等权指标；逐任务／逐场景明细仍在 `metrics.json` 与 `trials.csv`。耗时区分试验总时长、环境恢复、准备、Agent 控制、用户接管和 Runner 全程；缺失计时不补零。评分核验与结果持久保存后回收临时截图日志，历史实验原样保留。需要复查原始证据的实验应添加 `--save-details`；接管重放、设备预检与专用工程验收保持各自的工程证据策略。

## 文档导航

| 目的 | 入口 |
| --- | --- |
| 查询实际支持范围、验收状态 | [能力清单](CAPABILITIES.md) |
| 分别启动单Agent实验并隔离并行环境 | [独立实验](resumebench/docs/guides/INDEPENDENT_EXPERIMENTS.md)、[并行实验计划](resumebench/docs/guides/PARALLEL_EXPERIMENT_PLAN.md) |
| 安装与设备重建 | [干净安装](resumebench/docs/guides/CLEAN_INSTALL.md)、[Appium](resumebench/docs/guides/APPIUM_SETUP.md) |
| 理解运行与评分边界 | [执行契约](resumebench/docs/guides/CONTRACT.md)、[任务验收](resumebench/docs/guides/TASK_ACCEPTANCE.md)、[无模型参考](resumebench/docs/guides/REFERENCE.md) |
| 修改代码、任务和模型 | [包与配置索引](resumebench/README.md)、[维护脚本](scripts/README.md)、[贡献说明](CONTRIBUTING.md) |
| 整理源码发布 | [发布指南](resumebench/docs/guides/PUBLISHING.md)、[第三方说明](THIRD_PARTY_NOTICES.md) |

**Grok 4.5 接入准备（2026-09-28）：** 为避免修改冻结源码而中断后台实验，本轮在独立代码副本 `../D-GARA-grok-integration-20260928` 开发与离线验收 `--agent grok`。正式目录仍有8个Agent，Grok待后台实验结束后合并；当前 `.env` 已追加 `GROK_API_KEY`、`GROK_BASE_URL` 等独立配置项，原模型配置保留。状态、测试和合并边界见本轮记录（仅本地：`artifacts/grok-integration-20260928/REPORT.md`），真实Grok接口与设备诊断结果见下方更新，尚无正式任务成绩。

**Grok 本机复测（2026-09-28）：** 用户配置的Chat Completions站点可正常返回（9次已完成请求未观察到认证／限流错误），但合成按钮落点偏移、图中文字R7K2被读成KIKI；Clock97真实诊断出现坐标缺失／控件定位错误后主动停止，无终态成绩。接口联通不等同GUI验收通过；代码仍在独立副本、80项离线测试通过，正式入口未改，详见诊断报告（仅本地：`artifacts/grok-integration-20260928/REPORT.md`）。

**Grok请求格式补测（2026-09-28）：** 按用户提供的text-first／JPEG／max_tokens1024格式、原站点与grok-4.5做2次独立图片请求，均HTTP200；文字R7K2返回RICK，按钮tap[240,400]位于控件上方10像素。该组合仍未通过视觉小样本，不能据此认定通道不支持图片；无源码或设备变更。见对照记录（仅本地：`artifacts/grok-user-format-20260928T132702_090969Z/REPORT.md`）。
