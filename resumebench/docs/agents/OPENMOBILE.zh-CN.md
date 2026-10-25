# OpenMobile-2-9B

[English](OPENMOBILE.md) | **简体中文**

已正式注册到 HandoffBench 和 HandoffRecovery，采用固定官方版本的 AndroidWorld GUI-only／qwen35_thought_session。验证范围见文末；接入验收与全任务成绩分别记录。

## 配置

```dotenv
OPENMOBILE_BASE_URL=http://127.0.0.1:8013/v1
OPENMOBILE_MODEL=OpenMobile-2-9B
OPENMOBILE_API_KEY=
OPENMOBILE_TIMEOUT_SECONDS=300
OPENMOBILE_MAX_TOKENS=8192
```

**8192 只是实验配置示例，不是官方默认。**官方 backend 没有显式设置输出 token 上限，因此本适配器要求主动配置正整数，避免继承其他模型的默认值；基线与 Recovery 必须一致。8013 仅为示例端口，未部署或预留。OPENMOBILE_MODEL 必须与端点实际提供的模型名一致，示例短名称不代表服务默认名称。

后续需独立准备兼容 Qwen3.5 的服务环境。固定模型卡给出 vLLM 0.19.1／SGLang 0.5.10.post1、65536 上下文和 TP=2 示例，这些不等于本机已兼容或具备空闲资源。不要升级运行中实验使用的环境。服务 smoke 须检查三图槽位与原生 tool 截图消息是否可正常接收。

## 原生协议

| 项目 | 适配行为 |
| --- | --- |
| 回复 | Thought: 正文＋一个 XML mobile_use 调用；保留官方 JSON／SDK 原生回复兼容入口 |
| 推理／采样 | enable_thinking=false、temperature=0、请求超时300秒；输出上限单独设置 |
| 请求 | Chat Completions；工具定义放在原生 system 文本，不传 tools=，不强制 JSON 输出 |
| 消息 | 首轮 user 消息包含任务和截图，后续以带调用编号的 tool 消息提供截图 |
| 历史 | 全部有效自身 Thought／动作；保留最近3个截图槽位（包含当前图），旧图保留原位置并替换为官方占位文字 |
| 图片 | 原始 PNG，不缩放、不叠加内容，使用服务端模型视觉处理器 |
| 坐标 | 0 <= c < 1000；int(c / 1000 * axis_size)，按 AndroidWorld 实际执行路径取整 |
| 终止 | terminate success／failure 及 answer 均保留原生停止语义；回答内容和类型保留，Benchmark 独立判成功 |
| 预算 | 默认共享30次 GUI 决策，可配置；接管不耗额；一次决策一次请求 |

每个恢复 scope 的任务查询在首轮固定；isolated VERIFY／EXECUTE 使用新原生历史，original／fallback 恢复原任务上下文。既有 original_snapshot 仍可显式用于对照。恢复指导复用现有宿主函数，原生 tool 截图只承载观察，不额外添加 Last Action Feedback。

## 动作与明确差异

- 原生 click、long_press、swipe、type、system_button、wait、answer、terminate 均有映射；兼容上游已有 open／open_app、left_click、key 别名，不暴露 App-native tools。
- Type 追加输入，内部换行按 Enter 执行，非空文本输入后再按一次 Enter；不清空输入框，空字符串不操作。Appium 精确发送文本，不照搬参考驱动逐词切分。XML 参数边界空白按官方清理，JSON 引号包裹的字符串可保留首尾空白。其他模型 text／replace_text 行为不变。
- Menu／key 执行实际按键，不照搬参考驱动的 wait 空操作。long_press／wait 按原生声明的 time 处理；参考映射忽略该字段。这些差异记录在 descriptor 与来源文件中。
- SDK、空回复、缺少 Thought、格式错误均无内部重试。缺少 Thought 但动作完整时，按原生最终解析规则执行，不新增推理请求。无效输出计一次决策，不进入有效原生历史；不猜坐标、不将未知动作静默改为等待。
- 原生提示**没有独立连续拖拽工具**，swipe 仍按 swipe 执行。VLC 调序须先验证真实可达性，不能凭离线路由直接启动全任务正式比较；本轮不静默新增拖拽 schema 或剔除任务。
- 非空 type-and-Enter 需要 Appium，纯 ADB 后端会在输入前明确拒绝。Unicode、换行／Enter 副作用、实际 swipe／drag 可达性仍仅有 mock 覆盖。

## 离线验证与后续 smoke

在HandoffBench 中运行：

```bash
python -m unittest tests.agents.test_resumebench_openmobile tests.devices.test_resumebench_openmobile_actions tests.cli.test_resumebench_openmobile_cli
python main.py --agent openmobile --mode no_takeover --start-id 2 --end-id 2 --validate-only
```

待独立模型端点、空闲且对齐的 Android 环境就绪后，再准备单实例两模式：

```bash
python scripts/run_resumebench_batch.py --tasks 2 --agent openmobile \
  --modes no_takeover takeover --max-decisions 30 \
  --device "$DEVICE" --adb "$ADB_PATH" --appium-url "$APPIUM_URL" \
  --environment-baseline "$BASELINE" --dry-run
```

移除 dry-run 才会真实执行；先验证有效接管与独立终态评分，再扩大实验。200×2 离线计划只验证构造与路由，不证明全部动作可达。

在HandoffRecovery中运行：

```bash
HANDOFFBENCH_ROOT=/path/to/ResumeBench PYTHONPATH=src \
  python -m unittest tests.integration.test_openmobile
```

后续选择 `--local-agent openmobile --executor-adapter openmobile --configuration-source handoffbench_provider_validate_configuration --completion-policy native --condition-updates disabled --disable-completion-check --recovery-history-mode isolated --max-decisions 30`，constraints／uncertain 注入保持关闭。模型参数来自HandoffBench；显式 CLI 模式必须传输出上限。无需改动 Coordinator、Planner 或评分。

直接使用 ExecutorSpec 时，主动填写 max_tokens；其通用默认值为兼容既有模型保留，不作为 OpenMobile 官方参数。

## 来源与开发入口

[固定 backend](https://github.com/OpenMobile2/OpenMobile2-Code/blob/06e8beda67cc888fd5a47c4d27380ae05fc11db7/AndroidWorld/android_world/agents/session/backends/qwen_thought.py) · [session](https://github.com/OpenMobile2/OpenMobile2-Code/blob/06e8beda67cc888fd5a47c4d27380ae05fc11db7/AndroidWorld/android_world/agents/session/agent.py) · [动作映射](https://github.com/OpenMobile2/OpenMobile2-Code/blob/06e8beda67cc888fd5a47c4d27380ae05fc11db7/AndroidWorld/android_world/agents/utils.py) · [固定模型卡](https://huggingface.co/OpenMobile-2/OpenMobile-2-9B/blob/68ebbac4d5bdf725103a22d076122b8aa883a0f2/README.md)。

源码位于 resumebench/agents/openmobile.py、models/api_method_openmobile.py、models/prompts/openmobile_2_*，Recovery 位于 executor/openmobile.py。来源文件记录提示哈希、固定提交和执行差异。

基线与 Recovery 均沿用现有 Runner 的页面稳定等待策略，适配器不强制将等待设为零。

## 验证范围

正式入口、原生请求／响应及动作映射已接通；维护中的[协议与Runner测试](../../../tests/agents/test_resumebench_openmobile.py)覆盖离线路径，真实原生端点已做功能检查。每个研究者仍须在自己的端点和设备上运行smoke。实机记录与任务成绩保留本地，不据小样例宣称全任务能力或官方表现复现。
