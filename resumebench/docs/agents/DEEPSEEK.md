# DeepSeek GUI Agent 配置

**2026-09-28 合并状态：** 独立副本修复已合入正式目录，当前为DeepSeek v4 / `generic_gui_v3`，恢复旧图片准备、先文本后图和API JSON mode，同时保留公共英文任务行为与本任务全部自身动作文字历史。合并前验证和合并后回归分列，不据此宣称全库成绩恢复。

ResumeBench 的 `no_takeover` 与 `takeover` 两种模式均可指定 `--agent deepseek`。省略 `--agent` 或指定 `--agent qwen` 使用 Qwen。根入口必须显式指定 `--mode`。运行适配器为 [deepseek.py](../../agents/deepseek.py)，API 客户端为 [models/api_method_deepseek.py](../../models/api_method_deepseek.py)。

## 密钥和模型

在项目根目录 `.env` 填写你自己的 `DEEPSEEK_API_KEY`，其余配置已有默认值：

```dotenv
DEEPSEEK_API_KEY=
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-flash
DEEPSEEK_TIMEOUT_SECONDS=120
DEEPSEEK_TOTAL_TIMEOUT_SECONDS=120
DEEPSEEK_PROXY_MODE=direct
```

**默认直连，无需在终端额外 export。** `DEEPSEEK_PROXY_MODE=direct` 是代码默认值，即使已有 `.env` 没有这一行也会生效。它仅让 DeepSeek 专属 HTTP 客户端忽略 `HTTP_PROXY`、`HTTPS_PROXY`、`ALL_PROXY` 等环境代理（含小写形式）；不修改 `os.environ`，因此不会改变 Qwen、PhoneBuddy、Appium 或模拟器的代理设置。`main.py` 和批处理均通过同一个客户端使用此默认值。

如需恢复沿用环境代理，在 `.env` 显式填写 `DEEPSEEK_PROXY_MODE=environment`；此时 HTTPX 遵循现有代理和 `NO_PROXY` 设置。仅接受 `direct`／`environment` 两种值。该选项随配置在启动时固定，并写入 Agent 描述的 `proxy_mode` 字段；原始代理地址和认证信息不进入结果。这里绕过的是客户端环境代理，不保证绕过操作系统的透明网络隧道。`direct` 使用 HTTPX 默认可信 CA 并保持 TLS 证书验证；该模式也不读取 HTTPX 的 `SSL_CERT_FILE`／`SSL_CERT_DIR` 环境配置。

这是 DeepSeek 平台的密钥，与 `DASHSCOPE_API_KEY` 分开。适配器按项目绝对路径加载 `.env`，已导出的环境变量优先；修改后重新启动运行命令即可。日志和配置快照不保存密钥。

截至 2026-09-19，官方推荐以 `deepseek-flash` 调用 DeepSeek-V4.1-Flash，并明确支持图像输入，见[官方调用说明](https://api-docs.deepseek.com/)及[视觉接口](https://api-docs.deepseek.com/guides/vision/)。GUI Agent 依赖截图理解，替换模型或兼容端点时需要确保其支持图像输入。服务端别名可能更新，实验记录保留实际配置的模型名。

本机 `.runtime/appium-venv` 已安装 OpenAI 兼容 SDK 2.2.0 和 python-dotenv 1.1.1。当前 Appium 安装脚本会安装根 [requirements.txt](../../../requirements.txt)，其中统一包含 DeepSeek 客户端、其他运行依赖及 UI-Voyager GPU 推理依赖。已有环境需要补齐或更新完整统一依赖时，在项目根目录运行：

```bash
.runtime/appium-venv/bin/python -m pip install -r requirements.txt
```

完整安装包含 vLLM、PyTorch 等大体积依赖。已有环境可正常运行时无需重复安装；更新仓库文件不会自动安装或升级依赖。

SDK 向配置的 DeepSeek 地址发送请求。本适配器显式关闭思考模式、不自动切换模型或服务。传输策略 v2 对临时连接错误最多重试 2 次，即一次决策最多 3 次 API 请求；SDK 内置重试仍为 0，避免两层重试叠加。退避依次为 1 秒、2 秒。截图、任务和动作历史在这三次尝试中保持相同。

`DEEPSEEK_TIMEOUT_SECONDS` 保留 SDK 单次网络操作超时设置；`DEEPSEEK_TOTAL_TIMEOUT_SECONDS` 是整个决策请求过程的总时间上限，默认 120 秒，包含所有请求与退避。总预算耗尽会取消未完成的异步请求并关闭客户端，不启动后台请求线程。该预算约束 API 等待和退避，不是操作系统级进程强杀；极端 DNS 阻塞、调度或取消清理可能造成额外耗时，批处理仍保留自身阶段超时。没有足够时间等待下一次退避时提前结束，不保证一定用完三次尝试。总时间设置必须为有限正数。

仅 SDK 连接/超时错误及其临时网络原因进入重试；证书验证、本地配置/协议错误不重试。HTTP 401/402/429/5xx、已有响应的空回复、非法 JSON 和坐标均不重新请求。重试全部发生在 `agent.decide()` 内、GUI 动作执行前，不重复点击、不重跑 trial、不重新观察界面，不增加 30 次决策总额度。

终端显示每次重试的次数、退避和剩余时间。配置/结果中的 Agent 描述记录 `transport_policy_version=2`、`max_retries=2`、`sdk_max_retries=0`、退避、总上限与 `proxy_mode`；详细结果中 `deepseek_transport.json` 记录该决策的实际请求/重试次数、耗时、截止状态及脱敏异常类型，坐标审计也保留 `transport`。精简结果继续保留策略元数据和失败错误摘要；不会额外保存逐决策文件。新策略只适用于新启动且冻结了新源码的实验，不能与旧零重试结果混淆。

传输实现通过离线故障注入验证，包括真实 SDK 的模拟传输、请求取消及 runner 决策/动作计数；不据此宣称真实长期网络故障已消除。API 密钥和全局网络设置不因该功能改变。

## 操作命令

在项目根目录运行，Appium 服务、模拟器和任务初态的准备方式与原任务相同：

```bash
source .runtime/appium-venv/bin/activate
export ADB_PATH="$PWD/.runtime/android-sdk/platform-tools/adb"

# 完全离线：不读取密钥，不连接设备或调用模型。
python main.py --task-id-space legacy --mode no_takeover --agent deepseek --validate-only
python main.py --task-id-space legacy --mode takeover --agent deepseek \
  --scenario maps_157_inspect_place --validate-only

# 填好密钥、启动 Appium，并准备 Maps 157 初态后：
python main.py --task-id-space legacy --mode no_takeover --agent deepseek --device emulator-5554 \
  --start-id 157 --end-id 157 --max-decisions 20

# 再次独立准备相同任务初态后，运行接管模式：
python main.py --task-id-space legacy --mode takeover --agent deepseek --device emulator-5554 \
  --scenario maps_157_inspect_place --max-decisions 20
```

每次正式运行最多 20 次 Agent 决策；接管前缀与恢复共用总额度，用户接管动作不计入。无效模型回答也计一步；API/设备错误单独记录，不补充尝试额度。密钥缺失或本地配置非法时，在开始设备操作前停止。

外部批测同样支持 `--agent deepseek`，例如在已准备好 Appium 和设备时运行已登记的 Clock 2008 recipe：

```bash
python scripts/run_resumebench_batch.py --task-id-space legacy --tasks 2008 --device emulator-5554 \
  --modes no_takeover takeover --agent deepseek
```

## 观察和记录

模型仅接收当前公开截图、原任务描述与公开约定，以及本任务全部自身动作文字历史（按旧到新；仅 `action`、`target`、`input_text` 字符串字段）。XML、接管流程、用户意图、私有截图和成功判据不进入请求。

每次 API 返回后，终端会立即打印带 `DeepSeek 完整模型回复` 标记的原始回复；空回复显示 `[空回复]`。打印发生在动作解析前，不改变返回值、解析规则或调用次数，也不输出请求头和密钥。这里的 `coords` 是下文说明的输入图片像素坐标，映射后的设备坐标仍保存在坐标审计文件中。

当前正式适配器为 **v4 / `generic_gui_v3` / `image_pixels`**，使用[公共英文任务行为主体与模型附录](GENERIC_GUI.md)。图片恢复旧factor32缩放，像素预算1,310,720，不加网格；1080×2400截图得到768×1696。请求恢复先文本后图及 `response_format={"type":"json_object"}`。模型输出仍是当前输入图片上的绝对整数像素坐标，每轴要求 `0 <= x < model_width`、`0 <= y < model_height`，再映射：

```text
device_x = image_x * device_width // model_width
device_y = image_y * device_height // model_height
```

例如，1080×2400的设备截图对应768×1696的输入图片，输入点 `[500,500]` 映射为设备点 `[703,707]`。因为各轴的取整缩放可能不同，不能只用同一个比例或固定分母 1000。验证在映射前后分别执行；不根据坐标大小猜测协议，不裁剪越界点，不使用 XML 修正，不为无效回答补发请求。非空间动作的 `coords` 应为空列表。

这是ResumeBench对DeepSeek声明的输出协议，不是官方“原生坐标系”的断言。四个通用模型共用英文任务行为主体和自身动作文字历史；Qwen v6恢复0–999／固定分母1000协议，OpenAI/Claude v3保留各自既有图片准备和像素协议，不能混用坐标规则。共同格式兼容只提取唯一完整JSON对象；附带解释或围栏不导致自动重采样，多对象、歧义、截断及字段错误仍拒绝，不猜坐标、不补参数。服务端JSON mode不替代本地校验。

`config.json` 中的 `metadata.agent` 包含 `name=deepseek`、`adapter_version=4`、`framework=generic_gui_v3`、`coordinate_space=image_pixels`、模型和适配器设置。观察目录中的 `deepseek_coordinates.json` 保存原始文本及解析结果、原设备和模型图片尺寸、具体有效坐标范围、每轴缩放的分子/分母及比例、映射结果和验证原因。评估器、接管执行器及成功判据与模型选择独立。

## 历史验证与当前版本

历史DeepSeek v3随generic_gui_v1/v2统一了图片与消息顺序，并取消仅DeepSeek启用的JSON mode。合并后的v4恢复这些模型适配契约，公共任务行为与完整自身文字历史继续使用英文。合并前独立副本已做离线、真实API定位及Maps/VLC两模式小样本验证；DeepSeek的4次任务均成功，其中Maps接管模式未触发，VLC接管有效且恢复成功。这是合并前小样本记录，不是全库成绩或本轮正式目录回归。下面v1/v2的真实测试均按当时协议保留，不能算作v4验收。

初始 DeepSeek 适配器 v1 使用 `normalized_1000`。既有日志仍按该版本解释，不能把旧坐标套入 v2 重新评分，也不能将两个版本的普通/接管模式拼成同版本配对。图片像素协议自 v2 起成为正式默认值，无需新增 `.env` 开关。

接入开发阶段使用模拟 API 响应进行离线测试。`--validate-only` 只检查任务配置及命令行参数，不调用服务。

2026-09-19 的 v1 阶段完成一次真实 API 简单测试：使用合成图片调用 `deepseek-flash`，鉴权、图片请求和 JSON 动作解析通过；模型识别了目标按钮，但返回坐标未命中。没有操作 Android 设备，也没有重复请求，详见 单次真实测试记录（本地归档：`artifacts/deepseek-api-smoke-20260919T030824Z/REPORT.md`）。

随后完成 48 次真实定位对照试验（本地归档：`artifacts/deepseek-grounding-20260919T031213Z/REPORT.md`）：12 个目标、两种坐标协议、各两次预定重复。旧归一化协议命中 19/24，输入图片像素协议命中 23/24；四 App 的归档页面部分分别为 13/16 和 16/16。所有请求均返回合法 tap，但有几何未命中；独立审计（本地归档：`artifacts/deepseek-grounding-20260919T031213Z/AUDIT.md`）复算一致。该小样本支持选择图片像素协议，已据此切换为 v2；试验本身没有执行 Android 点击，不能等同 v2 的设备点击验收或完整任务成功率。它覆盖 8 张不同图片、单一分辨率，每个目标仅重复两次。

v2 已另外完成 10 次新页面真实点击验证（本地归档：`artifacts/deepseek-pixel-live-20260919T032757Z/REPORT.md`）：Maps、Clock、Contacts、Calendar 共 10 个目标、9 种起始页面布局，每例使用新截图并调用正式适配器一次。几何命中 **10/10**、实际后态核验 **10/10**，没有失败重试或 XML 坐标修正。Contacts 底部新增按钮返回输入图片坐标 `[684,1486]`，映射为设备 `[961,2102]`，实际打开空白表单后又通过模型点击取消。见截图画廊（本地归档：`artifacts/deepseek-pixel-live-20260919T032757Z/gallery.html`）和独立审计（本地归档：`artifacts/deepseek-pixel-live-20260919T032757Z/AUDIT.md`）。这一小样本只验证点击导航链路，不等于 20 步完整任务、文字输入/拖动或接管恢复能力。

v2 本轮运行 DeepSeek、Qwen 坐标/协议、CLI、runner、batch 六组离线回归，**114 项全部通过**，其中 DeepSeek 专项 21 项；包括动态图片尺寸、逐轴 floor、严格边界、非法坐标、隐私隔离和真实 SDK 本地模拟传输。具体执行命令见新页面报告。

初始 v1 接入时，共 126 项相关离线测试通过：DeepSeek 适配器与真实 SDK 模拟传输 14 项，批测 24 项，CLI/后端选择、现有 Qwen 与共享额度回归 88 项。这个历史数量不代表 v2 新改动已完成相同验收。真实 SDK 测试使用本地 `httpx.MockTransport`，验证了请求序列化和 HTTP 503 不重试；没有访问 DeepSeek 服务或读取真实密钥。

以下相关模块命令使用当前测试分类路径，历史用例数量仍以对应原始报告为准：

```bash
.runtime/appium-venv/bin/python -m unittest \
  tests.agents.test_resumebench_deepseek tests.cli.test_resumebench_batch \
  tests.cli.test_resumebench_appium_cli tests.cli.test_resumebench_cli \
  tests.cli.test_resumebench_cli_evidence_backend tests.agents.test_resumebench_qwen_coordinates \
  tests.agents.test_resumebench_qwen_protocol tests.core.test_resumebench_runner
```

2026-09-19 文件管理扩展补充：ResumeBench 适配器显式启用长按提示，记录 `action_protocol_version=2` 与 `long_press_enabled=true`。`long_press` 使用同一图片像素坐标，持续时间可通过 `duration_ms` 指定；两种模式能力一致。坐标适配版本仍为2，早期定位实验使用的默认提示与历史记录保留。

2026-09-20 持续拖动扩展：当时动作协议为 `action_protocol_version=3`，记录 `drag_enabled=true`、`drag_backend=appium_w3c_touch`，坐标适配仍为 v2／image_pixels。模型可输出 `{"action":"drag","coords":[x1,y1,x2,y2],"duration_ms":600,"hold_ms":600}`；四个坐标都属于当前输入图片，逐轴映射到设备，时长不缩放。duration_ms 为移动段（整数 1–60000ms），hold_ms 为移动前保持按下（整数 0–60000ms），缺省各 600ms；即时拖动柄可用 hold_ms=0。

公开 drag 和私有接管 drag 共用一次 Appium W3C 持续触摸请求，但模型不接收私有 target/destination 定位器。按住＋移动受截止时间和单命令超时约束，一个公开 drag 计一次决策、一个 GUI 动作；纯 `AndroidDevice` 会报需要 Appium。该扩展覆盖接口、映射与离线执行测试，本轮尚未验证 DeepSeek 自然选择拖动及定位两端的能力；历史点击命中率不适用于拖动。参考路径格式见 [REFERENCE.md](../guides/REFERENCE.md)，完整约束见 [CONTRACT.md](../guides/CONTRACT.md)。

### 2026-09-28 合并验收与历史边界

共享解析器在副本设备试验后升级为 `unique_json_action_v2`，最终格式边界做了定向回归与保存回复回放，没有重写原结果或重跑完整设备试验；详细范围见[通用框架](GENERIC_GUI.md)。合并后正式目录388/388项离线测试通过（全Agent307项，Runner／CLI／评分与重置81项），0次新API请求、0次设备操作，见本轮合并验收报告（仅本地：`artifacts/generic-adapters-v3-merge-20260928/REPORT.md`）。本轮不更改30步总预算、隐藏接管信息、评分规则或专用GUI Agent。所有历史成功、失败和不可评分记录保持原协议身份。
