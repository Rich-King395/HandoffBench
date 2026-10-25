# UI-Voyager 本地 GUI Agent

ResumeBench 使用 `--agent ui_voyager` 调用本机 vLLM 服务，根入口同时必须显式指定 `--mode no_takeover` 或 `--mode takeover`。运行适配器为 [ui_voyager.py](../../agents/ui_voyager.py)，API 客户端为 [models/api_method_ui_voyager.py](../../models/api_method_ui_voyager.py)，原生提示词维护于 [models/prompts/](../../models/prompts/ui_voyager_qwen3vl_instruct.md)。模型为官方 [MarsXL/UI-Voyager](https://huggingface.co/MarsXL/UI-Voyager)，基于 Qwen3-VL-4B-Instruct；本次固定权重 revision 为 `c262b85f18f1c669b19bca544e0ee2eb71225ff3`。模型在电脑 GPU 上推理，Android 模拟器执行动作；这不是手机端模型推理部署。

## 安装与启动

在项目根目录执行：

```bash
bash scripts/setup_ui_voyager.sh
.runtime/ui-voyager-venv/bin/python scripts/download_ui_voyager.py
```

独立推理环境位于 `.runtime/ui-voyager-venv/`，新安装的默认权重路径为 `.runtime/models/UI-Voyager/`。本维护机自2026-10-01起将权重迁到 `../../local-models/ui-voyager/model/`，上述旧路径保留兼容链接；中央启动入口为 `bash ../../local-models/ui-voyager/start.sh`。另一份ResumeDroid历史副本保留在 `../../local-models/ui-voyager/legacy-resumedroid/model/`，不作为当前默认权重。安装脚本使用根 [requirements.txt](../../../requirements.txt) 中的完整依赖，与 Appium 环境安装使用同一份清单；包含 vLLM、PyTorch 等 GPU 推理依赖，完整安装下载量较大。环境和权重不提交到 Git。下载和服务细节以脚本 `--help` 或脚本内参数说明为准。执行 `setup_ui_voyager.sh` 不会升级 `.runtime/appium-venv/` 中的 Python 依赖。

本次还保存了完整官方源码到 `.runtime/src/UI-Voyager/`，固定 commit `67b65e2be093753ecaa2964f48739339b870813e`，包含原始 LICENSE。此目录供核对模型原生协议和查阅 AndroidWorld 实现；ResumeBench 通过自己的适配器调用模型，不依赖运行该目录的评测程序。源码归档来源和哈希见本轮报告。

模型服务和 Appium 分别在两个终端保持运行；已有服务时不要重复启动：

```bash
bash scripts/start_ui_voyager.sh
```

```bash
bash scripts/start_appium.sh
```

ResumeBench 客户端继续使用 `.runtime/appium-venv/bin/python`，模型服务使用 `.runtime/ui-voyager-venv/`。现有客户端环境需要补齐完整统一依赖时，运行 `.runtime/appium-venv/bin/python -m pip install -r requirements.txt`；已有环境可正常运行时，无需因清单合并而重新安装。更新仓库文件不会自动修改任一环境。`.env` 配置如下，本地服务不需要商用 API 密钥：

```dotenv
UI_VOYAGER_BASE_URL=http://127.0.0.1:8000/v1
UI_VOYAGER_MODEL=UI-Voyager
UI_VOYAGER_API_KEY=
UI_VOYAGER_TIMEOUT_SECONDS=120
UI_VOYAGER_MAX_TOKENS=2048
```

## Clock 2001 运行示例

离线检查命令行和任务契约，不需要下载权重或启动服务：

```bash
.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode no_takeover \
  --agent ui_voyager --start-id 2001 --end-id 2001 --validate-only
```

每次运行均先独立准备相同初态。该准备器只允许删除已知测试闹钟，遇到未知闹钟或不完整证据会拒绝修改：

```bash
.runtime/appium-venv/bin/python scripts/clock/prepare_clock_2001.py \
  --device emulator-5554 --state baseline --remove-test-alarm
```

无接管模式：

```bash
.runtime/appium-venv/bin/python main.py --task-id-space legacy \
  --mode no_takeover --agent ui_voyager --device emulator-5554 \
  --adb "$PWD/.runtime/android-sdk/platform-tools/adb" \
  --start-id 2001 --end-id 2001 --max-decisions 20
```

再次运行上述准备器后，运行用户接管模式：

```bash
.runtime/appium-venv/bin/python main.py --task-id-space legacy \
  --mode takeover --agent ui_voyager --device emulator-5554 \
  --adb "$PWD/.runtime/android-sdk/platform-tools/adb" \
  --scenario clock_2001_label_alarm --max-decisions 20
```

批测入口支持 `--agent ui_voyager`，当前正式目录为177个任务实例、181个注册接管场景。完整环境基线覆盖18个App，默认 `--scenario-policy first` 每种模式177次，两模式354次，无需按旧五分区拆开。注册范围不代表UI-Voyager已完成全库模型评测；详见 [BATCH.md](../guides/BATCH.md)。本机2026-09-27已按GPU1／8000重新启动服务，显存比例0.45、上下文8192、单请求；两模型独立环境及完整命令见[本地Agent实验准备](../guides/LOCAL_AGENT_EXPERIMENTS.md)。

## 输入、动作与公平性

- 每次决策发送当前原尺寸截图、公开任务及 Agent 自身最近最多 30 条原生 Action 摘要；不读取 XML、用户接管操作或 evaluator 私有证据。历史由 UI-Voyager 自己维护，不从公共运行器最近5条的 JSON 历史重建。
- 保留官方 `mobile_use` prompt 归档和解析，运行时追加 ResumeBench 本地 `mobile_drag` 工具签名；每次只接受一个 `<tool_call>` 动作块。原始 prompt、许可证及来源文件未改。模型原始回复会在终端显示，并保存至观察目录的 `ui_voyager_coordinates.json`。
- 两轴坐标按整数 `[0,999]` 解析，采用 `round(c * (size - 1) / 999)` 映射到设备首末像素。这是显式边界修订：原仓库使用 `round(c / 999 * size)`，会让 999 落到图像范围之外。不会猜坐标单位、裁剪非法预测或借助 XML 修正点击。
- 支持点击、长按、滑动、文本输入、Back/Home/Menu/Enter、等待和终止；持续拖动通过本地 `mobile_drag` 扩展表达，原有 `mobile_use` 的 swipe 仍为滑动。文本输入沿用现有可打印 ASCII 限制。当前任务不提供问答评分，`answer` 输出明确作为不支持动作记录，不假装任务完成。
- `terminate(success)` 交由独立检查器评分；`terminate(failure)` 主动终止并记失败，不能因当时页面碰巧满足判据而成功。
- 两种模式均最多 30 次决策，接管前后共享总额度，等待、非法动作和终止均计步。客户端不重试，不在适配器内执行多步任务；接管期间不调用模型。
- 使用原生采样 `temperature=0.7, top_p=0.8, top_k=20`。当前输出上限为 2048、历史上限为 30、请求重试次数为 0；官方评测配置分别为 16384、30、3。本轮仅恢复原生历史协议，输出预算、采样、坐标、图像和工具协议保持原配置。结果属于 ResumeBench 协议下的测试，不能直接当作 AndroidWorld 原论文复现。
- 记录的是发送的原图尺寸，模型内部 vision processor 的实际编码尺寸没有由 API 返回，审计中记为 null，不冒充已测尺寸。默认服务将 processor 最大像素面积限制为 2,621,440，运行配置由启动脚本及本轮报告留存。

本地拖动调用示例：

```text
<tool_call>
{"name":"mobile_drag","arguments":{"coordinate":[800,700],"coordinate2":[800,300],"hold_ms":600,"duration_ms":600}}
</tool_call>
```

两组坐标均遵守相同的整数 0–999 协议，适配器映射为公开 `{"action":"drag","coords":[x1,y1,x2,y2],...}`。`duration_ms` 是移动段时长（整数 1–60000ms），`hold_ms` 是移动前保持按下的时间（整数 0–60000ms）；两者缺省各 600ms，即时拖动柄可用 hold_ms=0。Appium 以一次持续触摸请求执行，按住＋移动必须适配截止时间和单命令超时；计一次 Agent 决策、一个 GUI 动作。纯 `AndroidDevice` 不提供此动作；正式运行使用 Appium。接管仍采用私有 target/destination 定位器，不把这些定位器或用户动作传给模型。

当前适配器记录 `adapter_version=3`、`drag_enabled=true`、`drag_backend=appium_w3c_touch`，并在 `upstream_differences.local_tools` 中列出 `mobile_drag`。`prompt_archive_sha256` 记录归档，`prompt_native_effective_sha256` 记录上游加载规则得到的原生正文，`prompt_effective_sha256` 记录追加本地工具后的实际系统提示。历史 adapter v1／v2 结果保留其原协议；本地扩展的解析、映射和执行接口已离线验证，本轮尚无自然模型选择／定位 drag 的成绩。

## 原生历史修复（2026-09-27，v3）

历史摘要、清理规则、用户提示布局及30条窗口依据固定上游 commit `67b65e2be093753ecaa2964f48739339b870813e` 的 `androidworld/eval/agents/qwen_agent.py` 与 `UI-Voyager.yaml`。原生历史使用自己生成且通过动作解析的 Action 描述，而非完整 Thought／Action 对话；按上游顺序尝试 action／conclusion 标签、`Action:` 后首行，缺少摘要时回退原回复前200字符。当前响应解析器的严格程度保持原样，不因历史提取支持标签而放宽动作解析。

例如，执行第8次决策时可以看到 `Step1` 至 `Step7`，不再只看到最近5条且重标 `Step1`–`Step5`。超过30条时保留真实序号，例如35条历史显示 `Step6`–`Step35`。正式实验仍最多30次决策，30仅是历史窗口上限。

每个任务开始时 `reset()` 清空自身历史；用户接管期间无模型调用，交还后保留接管前自身历史，结合新截图继续决策。用户操作不会补入历史；新的目标或直接调用中的空历史也视为任务边界。非法回复不加入有效动作历史，但仍消耗决策额度；执行错误会终止当前任务，不把未执行动作送入下一次决策。

描述符记录 `history_format=native_action_prose`、`history_limit=30`、`history_step_numbering=absolute_valid_own_action_index`。坐标审计额外记录本次输入的原生历史窗口、历史总动作数和起始步号。离线回归覆盖原生格式、窗口与编号、公共数据隔离、跨任务清理、接管连续性、预算及 SDK 请求；测试位于 [tests/agents/test_resumebench_ui_voyager_history.py](../../../tests/agents/test_resumebench_ui_voyager_history.py)。尚未用v3重新运行正式实验，不将旧成绩视为修复后成绩。

## 实测记录

下载校验、环境版本、离线回归及真实验证结果见 本轮接入报告（本地归档：`artifacts/ui-voyager-integration-20260919T044310Z/REPORT.md`）。服务启动、单次推理和完整任务成绩分别记录；接口接通并不保证每个任务成功。
