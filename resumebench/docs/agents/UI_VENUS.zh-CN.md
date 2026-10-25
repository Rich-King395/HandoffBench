# UI-Venus-2-9B

[English](UI_VENUS.md) | **简体中文**

已正式注册到 HandoffBench 和 HandoffRecovery。离线回归及真实验证范围见文末；接入验收与全任务评测成绩分别记录。

## 配置模型

单独准备支持 Qwen3.5 且启用 reasoning 的模型服务环境，不复用正在使用的端点；服务须支持单轮 3 张图及完整推理历史所需的上下文容量，具体容量留待服务 smoke 验证。模型卡中的服务命令也标注需要验证部署版本；本次不安装或升级依赖。

```dotenv
UI_VENUS_BASE_URL=http://127.0.0.1:8012/v1
UI_VENUS_MODEL=UI-Venus-2-9B
UI_VENUS_API_KEY=
UI_VENUS_TIMEOUT_SECONDS=120
UI_VENUS_MAX_TOKENS=16384
```

8012 为示例端口，请配置自己部署的服务。凭据留在本地。替换输入、连续拖拽、定时双击需要 Appium；纯 ADB 后端会明确拒绝这三类操作。

## 离线检查与后续 smoke

在 HandoffBench 目录中执行：

```bash
python main.py --mode no_takeover --start-id 2 --end-id 2 --agent ui_venus --validate-only
python -m unittest tests.agents.test_resumebench_ui_venus tests.devices.test_resumebench_ui_venus_actions tests.cli.test_resumebench_ui_venus_cli
```

待独立模型服务和空闲、对齐的设备环境就绪后，再准备单实例两模式 smoke：

```bash
python scripts/run_resumebench_batch.py --tasks 2 --agent ui_venus \
  --modes no_takeover takeover --max-decisions 30 \
  --device "$DEVICE" --adb "$ADB_PATH" --appium-url "$APPIUM_URL" \
  --environment-baseline "$BASELINE" --dry-run
```

后续移除 `--dry-run` 才会实机执行；先确认有效接管和独立终态评分，再考虑 `--all`。

## 协议与实验参数

| 项目 | 适配行为 |
| --- | --- |
| 请求 | OpenAI 兼容 Chat Completions；每步一次请求、SDK 重试 0 |
| 输出 | 原生 `<think>…</think><action>Click(point=(x,y))</action>` 函数文本，不改为 JSON／工具 schema |
| 图片 | 原始 PNG，不缩放、不加覆盖层；服务端使用模型视觉处理器 |
| 坐标 | 数值 `0 <= c < 1000`；按 `int(c / 1000 * axis_size)` 映射 |
| 历史 | 保留全部有效自身推理／动作回复；历史最近 2 图＋当前图；跨任务清空 |
| 生成 | temperature=1.0、repetition_penalty=1.05、frequency_penalty=0.3；输出上限默认 16384，可配置 |
| 终止 | `Finished` 为 done；`CallUser`／`Answer` 为 fail／原生停止；Benchmark 独立评分 |
| Recovery | 共享请求／解析／映射；isolated 历史；native 终止；关闭条件更新与完成检查 |
| 预算 | 接管前后共享 30 次 GUI 决策，可配置；无效输出计一步，用户接管不计步 |

temperature 采用模型卡 agentic 建议；官方不同入口分别出现 0.0／0.1／0.6。两个 penalty 来自 mobile 示例，历史两图来自启动脚本。这是明确记录的配置组合，不宣称所有官方入口默认一致。服务端上下文溢出按请求错误处理，不静默裁剪推理历史。

## 动作与适配差异

原生提示中的 16 种动作全部映射，包括点击、双击、长按、滑动、拖拽、输入、启动 App、等待、截图、四个系统按键，以及 CallUser／Answer／Finished。

- `Drag` 使用单次连续 Appium 手势（按住 600 ms＋移动 1000 ms）。官方驱动将其合并为 ADB swipe；这里实现提示中描述的按住拖动语义。
- `Type` 清空当前焦点输入框，再通过 Appium 输入原字符串，支持 Unicode、空串和标点；不照搬官方半角转全角替换，不安装或切换输入法。旧模型 `text` 追加行为不变。
- `GetScreenshot` 在设备 `/sdcard/DCIM/Camera` 保存新 PNG 并触发媒体扫描，保留相册副作用。
- `LaunchApp` 复用公开 App 别名或显式 Android 包名，不增加名称解析模型调用。
- `CallUser`／`Answer` 按官方宿主停止语义结束本轮，不自动新增脚本接管、不伪造用户回答。
- 仅解析一个包含字面量关键字参数的函数调用；字符串内实际换行按官方解析器转义；不猜测或修复其他错误输出、不执行模型代码。解析／映射错误消耗一次决策；请求、集成、设备错误分别记录，无内部重试。

输入框清空、Unicode 输入、截图入相册及真实拖拽可达性仍**只有 mock 验证**。

## Recovery 与开发

后续实验使用：

```text
--local-agent ui_venus --executor-adapter ui_venus
--configuration-source handoffbench_provider_validate_configuration
--completion-policy native --condition-updates disabled --disable-completion-check
--recovery-history-mode isolated
```

Planner、设备、任务和评分沿用原配置；Coordinator 不变。直接使用 `ExecutorSpec` 时显式填写 `max_tokens=16384`，通用 spec 既有默认值不变。

在HandoffRecovery中运行：

```bash
HANDOFFBENCH_ROOT=/path/to/ResumeBench PYTHONPATH=src \
  python -m unittest tests.integration.test_ui_venus
```

源码入口为 `resumebench/agents/ui_venus.py` 和 `resumebench/models/api_method_ui_venus.py`；固定提示及来源放在 `resumebench/models/prompts/ui_venus_2_*`。

来源：[固定 mobile 示例](https://github.com/inclusionAI/UI-Venus/blob/1ffbaf653fb3d5d08e9ea14b013865496d68408e/models/mobile/mobile_example.py)、[固定模型卡](https://huggingface.co/inclusionAI/UI-Venus-2-9B/blob/90d6dfe13ece735f82793635b69bcc10c710e2ab/README.md)。

基线与 Recovery 均沿用现有 Runner 的页面稳定等待策略，适配器不强制将等待设为零。

## 验证范围

正式入口、原生请求／响应及动作映射已接通；维护中的[协议与Runner测试](../../../tests/agents/test_resumebench_ui_venus.py)覆盖离线路径，真实原生端点已做功能检查。每个研究者仍须在自己的端点和设备上运行smoke。实机记录与任务成绩保留本地，不据小样例宣称全任务能力或官方表现复现。
