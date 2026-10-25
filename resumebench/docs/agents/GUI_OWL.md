# GUI-Owl-1.5（2B／4B／8B Instruct）

当前正式适配器为 **v4（2026-10-20）**。官方system prompt、原生工具名、坐标、图片处理、历史和采样保持；新增确定性的单键执行，范围为AOSP Android12/API31的289个KeyEvent常量。`clear`、`KEYCODE_CLEAR`、`28`均发出一个KEYCODE_CLEAR；它不是“清空文本框”的宏，字段是否响应由Android/App决定。数字编码与数字键名区分，例如`0`是UNKNOWN编码，`KEYCODE_0`才是数字0键。拒绝shell片段、按键组合、多键序列和未知编码，不自动重试或追加模型调用。按键仍计一次共享GUI决策。常量来源固定为[AOSP android-12.0.0_r1](https://github.com/aosp-mirror/platform_frameworks_base/blob/android-12.0.0_r1/core/java/android/view/KeyEvent.java)。

基线与Recovery共用严格原生映射：越过0–1000的坐标在两边均拒绝，不把像素坐标猜测为归一化坐标；PhoneBuddy的扁平points同样不再由Recovery单独修复。合法动作保持原格式。HandoffRecovery的显式native完成模式使用原生结束信号，不要求额外输出字段，任务成功仍取Benchmark独立评分。旧协议／历史成绩不重标为v4。

## 正式合入状态（2026-10-01）

2026-10-01完成语义修复时适配器为 **v3**，2B／4B／8B共享 `answer(text) → done(reason=text)`；完成仍由独立任务与恢复判据确认，不以回答文本算成功。已合入适配器和4份相关测试文件，152项定向离线回归通过，覆盖原生协议、三尺寸请求一致性、接管历史、30步预算、终态评分、批测与精简报告。本轮没有新增API请求、设备操作或模型成绩。

新实验直接在正式仓库运行 `scripts/run_resumebench_batch.py --agent gui_owl`。旧v3副本已归档到本机 `../_archive/20261001-legacy-consolidation/`，原目录名仅保留历史路径兼容链接；新实验不要从归档副本启动。以下按日期保留历史验收和部署记录，不表示当前服务在线或设备空闲。合并及归档证据仅本地：`artifacts/legacy-consolidation-20261001/summary.json`。

ResumeBench 的 `--agent gui_owl` 共用同一原生适配器，支持 GUI-Owl-1.5 的 2B／4B／8B Instruct 权重；默认仍为 [4B-Instruct](https://huggingface.co/mPLUG/GUI-Owl-1.5-4B-Instruct)。主机 GPU 推理、Android 执行动作，普通和接管模式共用现有运行器与30次总决策预算。它是专用 GUI 模型，不使用 Qwen 商业 API，也不需要商业密钥。

## 4B v3重测准备

2026-09-30已在GPU1／8002启动4B，复用与8B相同的v3副本及Worker3／4；两份177任务计划和一次合成界面真实请求通过，正式批次未启动。旧8B闲置服务已停止，权重保留。副本补齐SDK与剪贴板缓存，旧8B实例61的环境失败需单列比较；当时主目录为v2，2026-10-01已合入v3。请使用[本次完整启动命令](../guides/GUI_OWL_4B_V3_RETEST.md)，不要用下方旧4B默认GPU0示例覆盖当前配置。

## 三种规模的一致性核对（2026-09-29）

2B／4B／8B共用同一客户端和输出解析，v3的answer完成兼容同时适用于三者。新增4项跨规模回归通过，54次模拟HTTP请求验证共同输入／历史／采样与动作处理，0次新增真实模型调用。三份checkpoint的七个生成／图像／模板／分词文件逐字节一致；4B当前服务未启动，本轮只核对其历史服务配置，未做v3设备重测。当时v3在独立副本、主目录为v2；2026-10-01已合入，不要混用旧4B成绩和新v3结果。统一参数、失败归因与完整GUI能力的比较边界见[三尺寸评测规范](GUI_OWL_SCALE_COMPARISON.md)。

## v3真实设备重测（2026-09-29，独立副本）

同一Clock97／Loop64各普通／接管、两尺寸共8次重测已结束，约7分32秒。8B四次全部成功，两次接管及恢复有效，四个原生answer都正常结束；2B一次成功（接管未触发）、两次原始评分失败、一次Clock准备失败。2B Clock普通遭遇父节点描述判据问题，原始分数保持；Loop普通20步耗尽。共63次模型回复、57次真实GUI动作，无API异常／无效动作。完成兼容已验证，不能视为全库性能评估。

该历史执行来自独立v3副本，当时正式目录保留v2以保护后台Claude批次（2026-10-01已合入v3）；Clock准备和判据另待修复。详见逐次结果与隔离审计（仅本地：`artifacts/gui-owl-answer-v3-device-retest-20260929T045438Z/REPORT.md`）。

## 完成动作修复状态（2026-09-29）

原生`answer`明确结束任务并输出回答，原先当作不支持动作属于适配遗漏。独立副本`../D-GARA-gui-owl-answer-20260929`已实现adapter v3：合法answer→done，text原样保存为reason，随后运行独立任务及恢复评分；不把文字声明直接算成功，不继续请求或点击。terminate(success/failure)保持，提示词／历史／采样／30步预算保持。102项离线测试通过，18条历史answer已离线验证映射，其余92条动作不变；当时仅离线验证；随后真实重测见上节。

2026-10-01已将上述v3适配器与完成动作、跨规模回归选择性合入正式目录；未覆盖其他模型的后续修复。下方历史实验原样保留。补丁、导入证明和测试见修复报告（仅本地：`artifacts/gui-owl-answer-compatibility-20260929/REPORT.md`）。

## 2B／8B 独立服务（2026-09-29）

**两服务已完成部署与合成截图接口验收。** 两版本各两次合成截图推理（点击目标、带一条自身历史完成），随后双服务同时各一次推理均通过；50项离线回归、177实例／354次两模式离线计划检查通过。该部署阶段没有操作Android或产生正式任务成绩，详见部署报告（仅本地：`artifacts/gui-owl-2b8b-deployment-20260929/REPORT.md`）。新版本沿用现有 `mobile_use` 协议、截图／历史策略与决策预算，不修改正在运行的商业模型客户端，也不改 `.env` 的默认4B配置。

以下本机路径以正式仓库根目录为起点；`../../local-models/` 是维护者本地资产，不随源码分发。其他机器应先按部署指南建立自己的模型服务，并使用实际路径。

2026-10-01起，本机4B权重也统一位于 `../../local-models/gui-owl-1.5/4b/model/`，旧 `.runtime/models/GUI-Owl-1.5-4B-Instruct/` 保留兼容链接。中央启动入口 `bash ../../local-models/gui-owl-1.5/4b/start.sh` 复用已验收的4B v3本机服务配置（GPU1／8002、显存比例0.60），对应原 `.runtime/gui-owl-4b-v3/start-server.sh`；不改变通用启动脚本的默认资源设置。模型权重及服务运行环境无需重新下载。

| 版本 | 官方固定 revision | 本机模型目录 | GPU／端口 | 服务 tmux |
| --- | --- | --- | --- | --- |
| 2B-Instruct | `528ceaec795bbfbe6103bd79e03db849feadfb24` | `../../local-models/gui-owl-1.5/2b/model` | GPU0／8005 | `rb-gui-owl-2b-server` |
| 8B-Instruct | `06d5faecff74840bab2be2425e9c42667a5d04fc` | `../../local-models/gui-owl-1.5/8b/model` | GPU1／8006 | `rb-gui-owl-8b-server` |

模型目录分别约4.27GB和17.55GB；当前服务进程显存分别约11.4GiB和27.0GiB（含KV缓存），不是纯权重大小。固定文件清单由维护的 `scripts/gui_owl_snapshots.json` 提供，每个权重文件与官方LFS SHA256比对，配置文件与官方Git blob哈希比对。下载不隐式使用HF凭据；启动时再次离线校验完整manifest。

两服务分别使用各自 `runtime/` 下的缓存、日志和 `gui-owl-service.json`。复用已安装的 `.runtime/ui-voyager-venv/bin/python`（vLLM0.11.0／Transformers4.57.3／PyTorch2.8.0），不安装或升级共享环境。BF16、上下文16384、像素上限1572864、最多5张图、服务并发1与原4B本地设置一致；2B显存利用预算0.25，8B为0.60。这是本机资源配置，不是官方AndroidWorld评测配置。

本机服务启动器（前台，放入各自tmux中运行；已经启动时不要重复执行）：

```bash
# 2B
# 先进入正式仓库根目录；以下启动脚本仅存在于已部署的本机模型目录
bash ../../local-models/gui-owl-1.5/2b/start.sh
# 8B
bash ../../local-models/gui-owl-1.5/8b/start.sh
```

另开实验tmux后，在仓库根目录仅为该终端选择模型：

```bash
# 2B 实验终端
export GUI_OWL_MODEL=GUI-Owl-1.5-2B-Instruct
export GUI_OWL_BASE_URL=http://127.0.0.1:8005/v1

# 或在另一个实验终端选择 8B
export GUI_OWL_MODEL=GUI-Owl-1.5-8B-Instruct
export GUI_OWL_BASE_URL=http://127.0.0.1:8006/v1
```

随后沿用 `scripts/run_resumebench_batch.py --agent gui_owl`，为各实验显式指定空闲设备、Appium与对应基线。环境变量优先于 `.env`；不要把两组export依次粘贴到同一实验终端，否则以最后一组为准。两尺寸可以分别请求各自服务；单个服务同时收到多个实验的请求会排队。具体模型名记录于运行结果的Agent描述（批次plan本身只记录 `agent=gui_owl`）；结果目录前缀仍是 `gui_owl`，建议另用 `--output-dir` 标明2B／8B，避免人工混淆。仅检查部署或合成截图推理不产生ResumeBench任务成功率。

其它机器可在兼容推理环境下显式选择版本（默认不传variant仍为4B）：

```bash
python scripts/download_gui_owl.py --variant 2b --directory /your/models/gui-owl-2b
GUI_OWL_VARIANT=2b GUI_OWL_MODEL_DIR=/your/models/gui-owl-2b \
  GUI_OWL_RUNTIME_DIR=/your/runtime/gui-owl-2b GUI_OWL_PYTHON=/your/venv/bin/python \
  GUI_OWL_PORT=8005 GUI_OWL_GPU=0 bash scripts/start_gui_owl.sh
```

8B改为 `--variant 8b`／`GUI_OWL_VARIANT=8b` 并指定独立目录、端口与合适的显存预算。服务模型名自动对应所选尺寸；下载／启动脚本不会替换占用端口的已有进程。适配器descriptor中的 `default_checkpoint_revision` 仍表示默认4B版本；所选2B／8B的实际权重revision见其服务profile和manifest，评测归档时应同时保留这些元数据。

## 2B／8B 真实设备冒烟（2026-09-29）

预定8次试验全部结束：两模型分别执行Clock实例97与Loop实例64，普通／接管各一次、每次20决策。7次进入模型和终态评分阶段，1次Clock准备失败；共110次真实模型回复、90次设备动作、0次模型调用异常，3次有效接管。两批并行约13分14秒，未追加重试。

| 实例／模式 | 2B | 8B |
| --- | --- | --- |
| Clock 97／普通 | 准备失败，不可评分 | 失败；14次不支持的answer，另有保护判据匹配问题 |
| Clock 97／接管 | 成功，接管有效 | 失败；接管有效，3次不支持的answer，步数耗尽 |
| Loop 64／普通 | 成功 | 已达成数据目标，但未结束、步数耗尽，正式失败 |
| Loop 64／接管 | 未到接管入口，步数耗尽 | 接管有效，1次不支持的answer，终态失败 |

**基本截图→推理→设备动作→评分链路已实际运行，整体验收尚未通过。** 后续须复核原生answer完成语义，修复Clock标签保存时序和过严的父节点content-desc匹配；同时保留模型自身动作偏离及完成后未停止的失败。不能据这两任务比较尺寸优劣。125个受保护文件（含.env与运行代码）保持，未操作Claude使用的设备。原始成绩不改写；详见完整验收报告（仅本地：`artifacts/gui-owl-2b8b-device-smoke-20260929T041756Z/REPORT.md`）及其中逐步证据。

## 4B 历史接入记录

2026-09-27 原生协议兼容修复已更新为 **adapter v2**：默认直接使用公开任务说明，不再拼入服务器日期；合法 Action 描述中的 `<`／`>` 与JSON文本内的工具标签字面量可以解析。最近4张历史截图＋当前截图、较早Action摘要、坐标及30步预算保持不变。修复完成84项定向离线回归，尚未产生v2正式任务成绩。

后续使用主目录的 `scripts/run_resumebench_batch.py --agent gui_owl`。2026-09-28 已将本机快捷入口 `.runtime/gui-owl/run-worker5.py` 从历史v1隔离副本转到同一正式入口，沿用Worker5和模型服务参数，包含原生协议及Maps入口修复；两模式 `--validate-only` 校验通过。旧隔离副本仍保留。模型服务与权重未变，服务在线时无需为客户端修复重启。

2026-09-27 已在所有既有批次结束后，将验收通过的 GUI-Owl 接口合入主目录；现在可直接使用 `scripts/run_resumebench_batch.py --agent gui_owl`。2026-09-26 的隔离副本和历史实验保留。模型服务仍为本机GPU0／8002，实验准备与Worker5完整命令见[本地Agent实验准备](../guides/LOCAL_AGENT_EXPERIMENTS.md)。

## 固定来源与运行环境

| 项目 | 固定值 |
| --- | --- |
| 权重 | `mPLUG/GUI-Owl-1.5-4B-Instruct`，revision `3f061c2c562cc860c42bf32542a70e07a7ff4840` |
| 官方移动端协议 | `X-PLUG/MobileAgent`，commit `11cea575561fb7800b5fb6b6cafa56f7a91de11f`，`Mobile-Agent-v3.5/mobile_use/utils.py` |
| 原生提示词 SHA256 | `28235cbaf0bd969239f5cdd3f1fa67a59edf8de4a39c49e96011feac2fbf62fe` |
| 推理依赖 | vLLM0.11.0、Transformers4.57.3、PyTorch2.8.0；Python3.10–3.12 |
| 默认服务 | `http://127.0.0.1:8002/v1`，模型名 `GUI-Owl-1.5-4B-Instruct` |
| 本地资源设置 | GPU0、BF16、最多1个请求同时推理、最多5张图、16384上下文、GPU显存利用上限0.45 |
| 请求生成设置 | temperature0.6、top_p0.95、top_k40，最多2048输出token、超时180秒、不重试 |

模型14个文件共8,887,289,076字节（约8.9GB）。下载器不隐式使用 Hugging Face 凭据，固定14个官方文件并独立验证 Git/LFS 内容哈希，再生成本地 SHA256 manifest；启动前再次校验。移动端提示词保留官方 MIT 许可，完整来源见 [THIRD_PARTY_NOTICES.md](../../../THIRD_PARTY_NOTICES.md)。不复制官方仓库的云端 App 名称解析器。

新机器在包含 `main.py` 的仓库根目录执行：

```bash
bash scripts/setup_gui_owl.sh
.runtime/gui-owl-venv/bin/python scripts/download_gui_owl.py
GUI_OWL_GPU=0 bash scripts/start_gui_owl.sh
```

启动器以前台方式运行，适合独立 tmux 会话；不会停止占用端口的已有服务。日志写入 `.runtime/logs/gui-owl.log`，实际运行设置写入 `.runtime/gui-owl-service.json`。`GUI_OWL_PYTHON` 指定已兼容的 Python 时，安装脚本仅检查版本，不安装或升级该环境；`GUI_OWL_RUNTIME_DIR` 可指定共用的运行资产目录，`GUI_OWL_MODEL_DIR`、`GUI_OWL_PORT` 可单独覆盖。

服务的像素上限默认1572864、上下文16384，低于官方示例3072000／32768，属于明确的本地资源设置；可通过 `GUI_OWL_MAX_PIXELS`、`GUI_OWL_MAX_MODEL_LEN` 覆盖。本接入不宣称复现官方 AndroidWorld 成绩。GUI客户端另执行官方 factor28 截图缩放，最终视觉 token 处理由服务的模型处理器负责。2048输出上限是本地决策预算设置，官方移动端请求未显式指定输出上限。

## 使用方法

`.env.example` 中提供可选项，本地默认不用配置密钥：

```dotenv
GUI_OWL_BASE_URL=http://127.0.0.1:8002/v1
GUI_OWL_MODEL=GUI-Owl-1.5-4B-Instruct
GUI_OWL_API_KEY=
GUI_OWL_TIMEOUT_SECONDS=180
GUI_OWL_MAX_TOKENS=2048
```

在设备和基线空闲且已完成源码合入后，可执行单个代表任务两模式：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py \
  --tasks 97 --agent gui_owl \
  --device emulator-5556 --appium-url http://127.0.0.1:4725 \
  --environment-baseline .runtime/environment-baselines/full-worker1-v1.json \
  --modes no_takeover takeover --repetitions 1 --max-decisions 20
```

上述5556是示例，当前正式实验运行期间不得占用。实例97是 Clock 删除指定闹钟，稳定ID2034。`--all` 选择177个有效实例；默认首场景两模式354次 trial，`terminate` 也计一次决策。模型失败不增加尝试额度。精简结果沿用五文件格式；`--save-details` 才额外保留每步回复、截图与 `gui_owl_coordinates.json`。

自行完成初态准备后，也可以通过 `main.py --mode no_takeover --agent gui_owl --start-id 97 --end-id 97 ...` 启动；直接入口不负责恢复基线。批次开始前，需要为每个实验分配独立设备、Appium端口和对应基线。本地模型的显存与请求并发另外分配。

## 输入和动作协议

- 保留官方移动端原生 `Action:` 描述及一个 `mobile_use` JSON 工具调用，不改用 Qwen／DeepSeek 提示词。模型回复在终端显式显示。
- 只传任务公开说明、截图及模型自身历史。保留最近4个自身截图／回复和当前截图，较早历史保留自身 `Action:` 文本。每任务清空历史；接管期间不调用模型，交还后沿用自身历史并提供新截图，绝不加入接管操作、XML或私有判据。
- 公开任务中的日期约定原样传递；不读取宿主机日期，也不额外引入私有设备状态。Calendar／Tasks已在公共goal中给出实验日期时，沿用该约定，避免快照日期与服务器日期冲突。
- 原生坐标在0–1000范围内，映射到实际显示尺寸；1000端点对应最后一个像素。非法坐标、重复JSON键、非有限数、多工具调用和非法字段直接拒绝，不自动修复。
- `click`、`long_press`、`swipe`、`type`、`system_button`、`open`、`wait`、`terminate` 映射为既有受校验动作。遵守等待／长按时长，`terminate(failure)` 明确判失败；`terminate(success)` 仍由独立判据验证任务是否完成。
- `open` 使用公开 App 别名或 Android 包名，本地解析，不调用云端辅助模型。`answer(text)` 映射为 `done`，回答保留为 `reason`，随后由独立任务／恢复判据评分；v4支持单个API31原生`key`；`interact`仍明确报无效；不自行添加原生协议未定义的拖拽工具。文本与按键遵守共享设备校验限制。
- v2解析器读取Action前缀后解码一个完整JSON对象，再验证结束标签；JSON字符串里的 `<tool_call>`、`</tool_call>` 不再被误计为实际调用。多个真实调用、残缺JSON、重复键、非有限数与尾随说明仍判无效，不增加重试额度。
- 适配器 descriptor 记录官方来源、提示词哈希、历史策略、生成设置、坐标映射和上游差异；新增 `date_source=public_goal_only_no_host_date`。服务资源设置另见 `gui-owl-service.json`。因此评估应报告具体适配器／服务配置，不能只用模型名推导完全相同的实验条件。

## v2 修复依据与范围

已对固定上游 `mobile_use/utils.py` 独立比对：原生prompt字节完全一致，0–11条历史的消息布局与8组尺寸的截图缩放均匹配，因此保持当前移动端原生协议。该提交的 `android_world_v3.5/android_world/agents/gui_owl.py` 同样直接使用goal、不注入宿主日期；本次只采用这一适合benchmark的日期策略，没有混用AndroidWorld的其他历史或坐标格式。

离线测试覆盖日期冲突、显式公开日期的原生格式、合法标签文本、无效JSON及多调用拒绝、真实SDK的MockTransport序列化、接管历史和共享30步预算。测试：[兼容回归](../../../tests/agents/test_resumebench_gui_owl_compatibility.py)、[原有协议测试](../../../tests/agents/test_resumebench_gui_owl.py)。未运行真实模型任务；旧v1结果保留原样，不能直接作为v2成绩或推断修复带来的成功率增益。

## 验证记录

离线验证：17项 GUI-Owl 协议测试和45项相邻适配器／重置测试通过；另有8项下载完整性测试和3项入口选择／两模式实际分发测试通过。完整177实例两模式354次计划验证通过，未操作该计划所指向的正式设备。真实模型联调已完成，结果如下；单个代表任务不代表全库性能。工程证据存放于本机 `artifacts/gui-owl-integration-20260926/`，不会作为源码发布依赖。

实际设备为开发模拟器 `emulator-5554` / Appium4723，测试 Maps 公共实例12（稳定ID2011），Miles→Kilometers。持有原项目共享设备锁，未使用四套正式实验设备。

| 运行范围 | 决策 | 时间 | 结果 |
| --- | --- | --- | --- |
| 完整初态 no_takeover | 20 | 153.67秒 | 模型偏离目标并宣告完成；末态为路线预览，不支持距离单位取证，正式结果不可评分，不算成功 |
| 完整初态 takeover | 5 | 43.53秒 | 模型提前宣告完成，单位仍为Miles，任务失败，接管未触发 |
| 单独固定入口诊断 | 交还后5，前缀0 | 32.30秒 | 接管VALID，任务和恢复成功；只验证交还接口，不计为完整初态成功 |

三次共30次真实本地模型回复均被原生协议解析，无无效决策或API重试。完整初态模式各执行一次，未因失败重跑；入口诊断另列。由于完整接管运行没有到达入口，真实的接管前历史保留尚未由本次设备运行覆盖，已由离线历史隔离测试覆盖。时间为运行器区间，包含独立验证与接管，不含外部准备和模型加载。

模型服务已在GPU0运行，启动时约21GB显存，`http://127.0.0.1:8002/v1`；GPU1已有PhoneBuddy服务保持独立。本机服务停止后可执行 `bash .runtime/gui-owl/start-local.sh`，该本机启动器优先选择合入后的原目录，否则使用隔离副本。服务正在运行时不需要重复启动。
