# OpenAI 与 Claude

2026-10-01候选整理：Claude HTTP可靠性补丁继续保留为未合入候选，19项离线故障注入通过；旧副本会对完整端点再次追加 `/messages`，不得整份覆盖正式实现。后续只移植有限重试与诊断，并保留当前完整端点直用契约；本次不改变正式Claude重试策略。候选不代表已通过真实接口或设备验收，证据仅本地：`artifacts/legacy-consolidation-20261001/candidates/disposition.json`。

**2026-09-28 合并状态：** 独立副本修复已合入正式目录，OpenAI/Claude适配器均为v3 / `generic_gui_v3`。公共英文任务行为主体、完整自身动作文字历史及唯一JSON格式兼容同时适用于两者；API、图片像素协议和30步预算保持。合并前验证与合并后回归分列，不据此宣称真实模型成绩恢复。历史测试与失败记录保留原范围。

两个独立商业模型适配器共用现有 Runner、任务准备、接管及评分机制：

| CLI | 默认模型 | 官方接口 | 密钥变量 |
| --- | --- | --- | --- |
| `--agent openai` | `gpt-5.6-luna` | `https://api.openai.com/v1/responses` | `OPENAI_API_KEY` |
| `--agent claude` | `claude-haiku-4-5-20251001` | `https://api.anthropic.com/v1/messages` | `ANTHROPIC_API_KEY` |

2026-09-27 完成接口实现和离线契约验证。OpenAI本机已配置用户指定中转 `https://api.xcdw.us/v1`，通过文本JSON和合成按钮截图请求，动作解析与坐标映射通过：2次请求、0重试；该次未操作设备，未产生真实Android任务成绩。Claude本机配置已覆盖为 `claude-opus-4-6`，同一中转目录可访问但原生Messages生成请求最终返回HTTP504；图像和Android任务未测，默认Haiku未进行云端推理测试。随后用户更新为完整 `/v1/chat/completions` 地址，独立按Chat Completions协议直接请求也在约80.74秒返回504；记录见本地 `artifacts/claude-chat-smoke-20260927T054218Z/REPORT.md`。该次测试时Claude适配器只支持原生Messages且BASE_URL采用API根地址；2026-09-29起改为完整Messages端点（见下方配置）。使用Chat Completions须另行适配，不能仅替换地址。此前修复重复Messages路径及原生调用的记录保留在 `artifacts/claude-api-smoke-20260927T053432Z/REPORT.md`。OpenAI成功测试的安全记录保留在本地 `artifacts/openai-relay-smoke-20260927T052521Z/REPORT.md`，此前误用官方端点的401记录保留不改写。下面列出的接口和配置示例为官方默认值；中转地址按各适配器的配置规则填写。

2026-09-28 Claude历史复测（合并v3之前）：用户将 `CLAUDE_BASE_URL` 修正为 `https://api.xcdw.us/v1`，实际请求为 `/v1/messages`。本机 `claude-opus-4-6` 两次合成按钮截图请求均返回、0重试（约5.70秒／4.28秒）；一次严格JSON解析与目标定位通过，另一次因JSON外解释和代码块被当时的generic_gui_v2严格解析器拒绝。这里只确认API联通与一次有效动作，该次记录不能证明格式稳定或完整任务通过。证据：`artifacts/claude-api-recheck-20260927T161059Z/REPORT.md`。前述504、后来重复 `/messages/messages` 的404批次作为历史保留。

**2026-09-29 Claude地址修复：** `CLAUDE_BASE_URL` 现在采用完整Messages端点，正式适配器不再追加 `/messages`。本机配置 `https://api.xcdw.us/v1/messages` 原样保留；修复后通过正式 `ClaudeAgent.decide` 请求该地址返回HTTP200，约3.28秒、0重试，合成截图中的Continue按钮定位与围栏JSON解析通过。此前对同一完整端点的文本、合成图片请求也均返回200。三次请求未见认证或限流错误，仅验证当时接口与动作链路可用，未执行完整Android任务；证据见本轮报告（仅本地：`artifacts/claude-full-endpoint-fix-20260929/REPORT.md`）。

**2026-09-30 Claude Opus 4.8接口验收：** 用户本机 `.env` 已设为 `CLAUDE_MODEL=claude-opus-4-8`，完整Messages端点沿用原值。使用该配置完成1次文本请求与1次正式 `ClaudeAgent.decide` 合成截图请求：文本HTTP200、约6.55秒；截图动作约4.80秒，Continue按钮点击 `[240,450]` 定位及唯一围栏JSON解析通过、0重试。本次未见认证或限流错误，未操作Android设备，也不构成完整任务成绩或长期稳定性验证。适配器、英文提示词、完整自身动作历史、2048输出上限与代码默认Haiku型号保持；Opus4.8由本机环境变量选择。证据仅本地：`artifacts/claude-opus48-api-smoke-20260930T133154_464365Z/result.json`。

## 配置

在仓库根目录 `.env` 填写密钥。已有 `.env` 不要用示例文件整体覆盖；只补充相应字段。不要把密钥加入 Git。

```dotenv
OPENAI_API_KEY=
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MODEL=gpt-5.6-luna
OPENAI_TIMEOUT_SECONDS=120
OPENAI_TOTAL_TIMEOUT_SECONDS=120
OPENAI_MAX_OUTPUT_TOKENS=2048
OPENAI_PROXY_MODE=environment

ANTHROPIC_API_KEY=
CLAUDE_BASE_URL=https://api.anthropic.com/v1/messages
CLAUDE_MODEL=claude-haiku-4-5-20251001
CLAUDE_TIMEOUT_SECONDS=120
CLAUDE_TOTAL_TIMEOUT_SECONDS=120
CLAUDE_MAX_OUTPUT_TOKENS=2048
CLAUDE_PROXY_MODE=environment
```

`OPENAI_BASE_URL` 是 `/v1` 根地址，OpenAI适配器会追加 `/responses`。`CLAUDE_BASE_URL` 从2026-09-29起填写**完整的Messages端点**（例如 `https://api.anthropic.com/v1/messages`），Claude适配器不再追加 `/messages`；中转有自定义路径时填写服务商提供的完整Messages地址。旧的Claude `/v1` 根地址配置需要补全为对应的Messages端点；不会自动推断路径或切换接口协议。进程已有环境变量优先于 `.env`；更新密钥后新启动实验进程。模型设置在配置校验时冻结，同一个 Agent 实例不会在任务中途重新读取密钥或切换型号。其他型号可配置，但必须支持图像和该请求格式；实际云端验收的模型及范围见各次记录。

两个新客户端默认继承当前进程的 HTTP(S) 代理环境，独立的 `*_PROXY_MODE=direct` 可关闭该客户端的环境代理。不会修改全局代理变量，DeepSeek 的默认直连策略仍独立。直连模式同时不读取 HTTPX 的环境证书变量。

仅临时连接错误最多重试2次，退避1秒、2秒；所有请求与退避共用120秒总时限。认证、HTTP状态、响应格式及坐标错误不重试。客户端不会重放GUI动作，也不会扩大20步额度。终端显示模型回复；安全错误摘要保留提供商、错误种类、HTTP状态及尝试次数，不写入认证头或密钥。

## 执行

先离线验证，不需要 API Key、设备或网络：

```bash
python main.py --agent openai --mode no_takeover --start-id 1 --end-id 1 --validate-only
python main.py --agent claude --mode takeover --scenario clock_2001_label_alarm --validate-only
```

以下为已准备好完整环境后的批测示例。将设备、Appium地址、ADB和基线设置成同一套空闲环境；真实执行需要有效密钥。选择另一个模型时只替换 `--agent`。

```bash
python scripts/run_resumebench_batch.py \
  --all --agent openai \
  --device emulator-5556 \
  --appium-url http://127.0.0.1:4725 \
  --adb .runtime/android-sdk/platform-tools/adb \
  --environment-baseline .runtime/environment-baselines/full-worker1-v1.json \
  --modes no_takeover takeover \
  --scenario-policy first --repetitions 1 --max-decisions 20
```

默认每模式177次、两模式354次，结果写入 `results/`。首次真实接入建议先验证公共合成图片和少量任务，再做全库实验。`--save-details` 可保留每步模型回复、发送图片尺寸、映射和传输统计；默认精简五文件策略保持不变。

## 实验协议与实现

- 输入仅公开截图、原任务及公开约定、本任务全部自身动作文字历史（按旧到新，仅字符串字段 `action`、`target`、`input_text`）；不发送XML、私有判据、接管脚本或接管操作历史。
- OpenAI 显式 `reasoning.effort=none`、`store=false`；Claude 显式 `thinking.type=disabled`。不启用供应商的托管浏览器、computer-use循环或额外工具。
- 当前OpenAI/Claude适配器均为v3，使用 `generic_gui_v3` 的[公共英文任务行为主体](GENERIC_GUI.md)与本任务全部自身动作文字历史。两者维持现有接口、先图后文和图片像素协议：最长边1568像素、最大1,150,000像素、不放大，再按两轴分别向下取整映射到设备。Qwen和DeepSeek使用各自的图片、坐标与接口附录，不要求四者完整请求文字或图片尺寸相同。OpenAI/Claude本轮不新增API JSON mode。
- 两个适配器都使用共同格式兼容：仅从裸JSON、代码围栏或附带解释中提取唯一完整JSON对象；多对象、歧义、截断或非法JSON仍拒绝。提取后继续校验动作字段、必需参数及坐标；不猜坐标、不裁剪、不补参数。非法决策返回Runner计步；有效HTTP响应中的拒绝、输出长度耗尽或空回答也按无效决策计步，不执行截断内容。传输或外层响应协议错误保留为执行诊断。
- `tap`、`text`、`long_press`、`swipe`、`drag`、`back`、`home`、`wait`、`done` 使用公共动作契约。接管前后共享30次决策，模型不执行接管流程。
- 独立模块 [OpenAI客户端](../../models/api_method_openai.py)、[Claude客户端](../../models/api_method_claude.py)、[公共传输](../../models/cloud_common.py)、[公共适配](../../agents/cloud.py)。使用统一依赖中的HTTPX，不额外引入Anthropic SDK或升级本地GPU依赖。

合并前独立副本355项离线回归及最终解析器10项定向回归通过；OpenAI/Claude各1次合成截图真实请求定位通过，Claude围栏回复被正确解析。两者在该次验证中没有进行真实Android任务；这些是副本历史证据，不重复计作合并后回归。描述记录框架v3、提示词v3、动作协议v5、适配器版本、公共主体与模型协议附录哈希，详细审计另保存完整请求提示词哈希。

离线测试入口：`python -m unittest tests.agents.test_resumebench_cloud_transport tests.agents.test_resumebench_cloud_agents tests.cli.test_resumebench_cloud_cli`。测试使用合成图片、模拟HTTP响应与设备；既有本地模型CLI/接管历史契约另有定向回归。

官方协议依据（2026-09-27核对）：[GPT-5.6 Luna](https://developers.openai.com/api/docs/models/gpt-5.6-luna)、[OpenAI图片输入](https://developers.openai.com/api/docs/guides/images-vision)、[Responses API](https://developers.openai.com/api/docs/guides/migrate-to-responses)、[Claude Haiku 4.5](https://platform.claude.com/docs/en/models/haiku-4-5/overview)、[Claude Vision](https://platform.claude.com/docs/en/build-with-claude/vision)。

### 2026-09-28 合并验收与历史边界

合并前完整证据保留在独立副本 `D-GARA-generic-adapters-v3/.validation/REPORT.md`，解析器边界与小样本限制见[通用框架](GENERIC_GUI.md)。合并后正式目录388/388项离线测试通过（全Agent307项，Runner／CLI／评分与重置81项），0次新API请求、0次设备操作，见本轮合并验收报告（仅本地：`artifacts/generic-adapters-v3-merge-20260928/REPORT.md`）。本轮不更改OpenAI Responses或Claude Messages接口、图片准备、像素坐标映射、隐藏接管信息及专用GUI Agent；共同唯一JSON兼容对OpenAI也生效，不能把该版本变化只记作Claude修复。所有旧成绩、失败及不可评分记录仍按原版本解释。
