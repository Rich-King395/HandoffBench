# 通用本地视觉模型：Qwen3.5-2B 与 LFM2.5-VL-3B

2026-10-20：新增两个独立 Agent 入口，可用于 Benchmark 的 no_takeover／takeover，并经同一适配器用于 HandoffHarness。当前是外部模型服务推理、Android 执行动作；没有完成手机端推理部署。代码注册、离线验证和真实模型成绩分别记录。

| Agent | 默认模型 ID | 默认服务地址 | 环境变量前缀 |
| --- | --- | --- | --- |
| `qwen35` | `Qwen/Qwen3.5-2B` | `http://127.0.0.1:8007/v1` | `QWEN35_` |
| `lfm25_vl` | `LiquidAI/LFM2.5-VL-3B` | `http://127.0.0.1:8008/v1` | `LFM25_VL_` |

默认地址是接入配置，不表示服务已经部署；不覆盖商业 `qwen` 及其 QWEN_*／DASHSCOPE 配置。

## 请求与动作协议

两模型使用 OpenAI-compatible `POST /v1/chat/completions`，单次非流式请求。当前截图以 Base64 PNG 传入 user 消息，顺序为图片、任务文本。客户端不缩放、不裁剪、不画标记；视觉切图、归一化及 chat template 由对应权重的模型服务执行。服务部署时须保留官方 processor、tokenizer、chat template 并记录 revision；不能用商业 Qwen 的 factor32 图片处理替代。

两者是通用 VLM，没有固定的官方 GUI 动作 schema。本接入复用 `generic_gui_v3` 英文 GUI 策略，要求一个 JSON 动作；这是 Benchmark 定义的任务协议，不声称是模型官方 GUI Agent 协议。没有强制启用 JSON mode、工具解析器或另一专用模型的工具 schema。

坐标使用实际提交截图的整数像素：`0 <= x < width`、`0 <= y < height`。原图与请求图同尺寸，所以映射保持像素值；不猜测或自动修正归一化坐标。动作包含 tap、text、swipe、back、home、wait、done、long_press、drag；字段、输入字符和时间参数沿用公共校验器。一次动作或一次非法输出占一次共享 GUI 决策，done 同样计步，独立评分决定成功。

响应只读取唯一 assistant choice 的 content，不合并 reasoning_content。沿用公共唯一完整 JSON 解析，允许无歧义的围栏或说明包装，但拒绝重复对象、重复字段、未知动作字段、越界或非整数坐标，不修复动作、不补调用。当前未请求 tools，因此收到工具调用按不可执行输出处理，不动态执行函数文本。

## 生成参数与历史

| 设置 | qwen35 | lfm25_vl |
| --- | --- | --- |
| temperature | 0.7 | 0.2 |
| top_p | 0.8 | 保留服务／权重默认 |
| top_k | 20 | 50 |
| min_p | 0.0 | 保留服务／权重默认 |
| presence_penalty | 1.5 | 保留服务／权重默认 |
| repetition_penalty | 1.0 | 1.0 |
| thinking | `chat_template_kwargs.enable_thinking=false` | 非思考模型，不发送 Qwen 模板参数 |
| 输出上限 | 默认2048，可显式配置 | 默认2048，可显式配置 |

Qwen 采用官方非思考视觉任务设置；LFM 采用其3B权重的 generation_config.json，不能套用1.6B型号的采样配置。服务必须支持所发送参数，不支持时保留请求错误，不静默丢弃或重试。descriptor 记录显式生成参数及实际配置；未覆盖的默认值仍需在部署时通过固定权重与服务版本记录。

来源：[Qwen 官方模型卡](https://huggingface.co/Qwen/Qwen3.5-2B)、[LFM 官方模型卡](https://huggingface.co/LiquidAI/LFM2.5-VL-3B)、[LFM 生成配置](https://huggingface.co/LiquidAI/LFM2.5-VL-3B/blob/main/generation_config.json)、[LFM processor 配置](https://huggingface.co/LiquidAI/LFM2.5-VL-3B/blob/main/processor_config.json)。

Benchmark 发送当前截图与本任务全部合法自身动作的公开文字历史，仅保留 action／target／input_text；不回放原始回复、思考或旧截图，不加入用户接管私有事件。Recovery 复用 `CloudExecutor`、`ExecutorSpec`／registry 与同一 Benchmark Agent：默认 isolated 恢复阶段历史、阶段内保留、fallback 恢复 original snapshot，原任务保留。这里只复用执行层名称，不代表模型请求发送到了商业云端。

## 配置与离线检查

各前缀支持 MODEL、BASE_URL、API_KEY、TIMEOUT_SECONDS、TOTAL_TIMEOUT_SECONDS、PROXY_MODE、MAX_OUTPUT_TOKENS。API_KEY 默认使用无鉴权本地服务占位值；有鉴权时由环境或本地 .env 提供，不写入命令记录或文档。默认 direct、单请求120秒、总截止120秒、HTTP连接与模型输出重试均为0。token 统计将标准 prompt_tokens／completion_tokens 记为 input_tokens／output_tokens。

在 Benchmark 目录执行，以下命令只检查配置，不访问模型或设备：

```bash
.runtime/appium-venv/bin/python main.py --agent qwen35 \
  --mode no_takeover --start-id 3 --end-id 3 --validate-only
.runtime/appium-venv/bin/python main.py --agent lfm25_vl \
  --mode takeover --scenario contacts_2002_fill_phone --validate-only
```

takeover 的场景名以当前 recipes.yaml 为准；也可通过批测 dry-run 自动选择实例的首场景：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py \
  --agent lfm25_vl --tasks 3 --modes no_takeover takeover \
  --device emulator-5564 --dry-run
```

## Recovery 接入与消融

`--local-agent qwen35` 或 `--local-agent lfm25_vl`。实际 GUI 请求由 Benchmark 对应前缀的校验配置决定；显式使用 `--configuration-source handoffbench_provider_validate_configuration`，不把 `--local-model` 当作覆盖 Benchmark 配置的入口。smoke／batch summary 记录实际型号、地址、输出上限和配置来源。Planner 保持单独选择，可继续固定 Qwen3.8 MAX。

`--condition-updates enabled|disabled` 使用同一 JSON 条件字段，无需专用模型的 XML 后缀。推荐首轮显式固定：

```bash
--completion-policy native --condition-updates disabled \
--disable-completion-check --recovery-history-mode isolated \
--recovery-constraints disabled --recovery-uncertain disabled \
--condition-update-policy model_claim \
--configuration-source handoffbench_provider_validate_configuration
```

后续 B 组只切换 condition-updates 为 enabled。未指定开关时，这两个通用 JSON 适配器沿用共享执行层的旧默认语义，不能假定等同于关闭；每组必须显式记录。Last action feedback 不进入 GUI prompt。

非法／空／截断／拒绝／意外工具输出在两边均不执行，计一步后可继续，非法输出不追加执行器历史。Recovery 的这两个新入口将其分类为 native_parse_error；HTTP、超时、错误响应结构等为 request_error 并终止，不追加模型重试。旧商业模型的错误续做行为不因此改变。

## 验收与环境限制

离线测试使用真实 HTTP 请求构造、解析器、映射、公共 Runner 和 Recovery 桥接，模型与设备为替身。覆盖两模式、请求一致性、图片原尺寸、阶段隔离、有效历史、条件更新回执时序、末步完成、非法输出预算耗尽、错误分类、配置与 dry-run。验收数量见两个项目 README 的本批记录；通过替身测试不代表真实模型效果。

本批结果：新增 Benchmark 9个测试方法和 Recovery 6个方法均通过；Recovery 完整回归从210项通过变为216项通过，无跳过。Benchmark 70项定向检查保留与修改前相同的1个失败、2个报错子项，涉及既有 Qwen 围栏／说明文本提取及 Claude 显式 JSON 包装预期。另行补充的旧批测／CLI共37项检查有4个批测方法的9个失败子项：旧20步拒绝、分段额度、汇总计步及场景校验断言；这些测试和对应预算／场景实现未在本批修改，不将其隐藏为全套通过。新模型的两模式 CLI、配置前置校验、冻结源与 dry-run 用例通过。两条本指南 validate-only 命令及 Contacts 公共3的两模式 dry-run 均通过，未访问设备或模型。

离线复查：

```bash
.runtime/appium-venv/bin/python -m unittest \
  tests.agents.test_resumebench_local_vlm \
  tests.cli.test_resumebench_local_vlm_cli -v

# 从 HandoffRecovery 目录运行
PYTHONPATH=src HANDOFFBENCH_ROOT=/path/to/project \
  ../ResumeBench/HandoffBench/.runtime/appium-venv/bin/python -m unittest \
  tests.integration.test_general_local_vlm -v
```
