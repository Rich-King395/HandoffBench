# 安装与首次运行

[English](CLEAN_INSTALL.md) | **简体中文** · [返回首页](../../../README.zh-CN.md) · [实验指南](BATCH.zh-CN.md)

> **文档预览**：本分支仅包含文档，指南描述待发布的源码版本；当前代码见 [main](https://github.com/Rich-King395/ResumeBench/tree/main)。

## 1. 安装 Python 环境

先执行 [README 的安装命令](../../../README.zh-CN.md#-快速开始)。以下命令均在 HandoffBench 仓库根目录、已激活的 Python 环境中运行。

| 前置条件 | 需要准备 |
| --- | --- |
| 主机 | Linux x86_64、Python 3.10–3.12、JDK、Bash、curl、tar/xz、unzip |
| Android | 含 platform-tools、emulator 和兼容系统镜像的 SDK；支持快照的 AVD |
| App | 所选任务要求的版本、权限与初始数据 |
| 模型 | 兼容的商业 API，或单独部署的本地模型服务 |
| 本地推理 | 足够的 GPU 显存，以及对应模型的服务环境 |

当前任务 profile 使用 **Android API 31、1080 × 2400、420 dpi、en-US、竖屏、Asia/Shanghai**，创建模拟器时请对齐这些参数。

请使用专用测试模拟器。部分任务检查需要读取 App 私有数据，普通未修改的个人手机不能直接视为等价实验环境。

## 2. 启动 Android 与 Appium

先安装 Android SDK、创建 AVD，再将以下路径与名称改为自己的配置：

```bash
export ANDROID_SDK_ROOT=/path/to/android-sdk
export AVD_NAME=benchmark_demo
export ADB_PATH="$ANDROID_SDK_ROOT/platform-tools/adb"
export DEVICE=emulator-5554
export APPIUM_URL=http://127.0.0.1:4723

RESUMEBENCH_PYTHON="$(command -v python)" \
RESUMEBENCH_ANDROID_SDK="$ANDROID_SDK_ROOT" \
  bash scripts/setup_appium.sh
```

安装脚本配置项目本地的 Appium 和 UiAutomator2，复用已有 SDK；不会创建 AVD、安装全部 App 或准备业务数据。

在独立终端中使用相同 SDK、AVD 变量启动模拟器：

```bash
"$ANDROID_SDK_ROOT/emulator/emulator" -avd "$AVD_NAME" -port 5554 \
  -no-window -no-audio -gpu lavapipe -no-snapshot-load -no-snapshot-save
```

在另一个终端、仓库根目录启动 Appium：

```bash
APPIUM_PORT=4723 APPIUM_SYSTEM_PORT=8210 \
APPIUM_DEVICE_UDID=emulator-5554 APPIUM_SESSION_DISCOVERY=1 \
  bash scripts/start_appium.sh
```

回到任务终端检查服务：

```bash
"$ADB_PATH" devices -l
curl --fail "$APPIUM_URL/status"
```

Appium 使用服务根地址，不加 `/wd/hub`。服务 ready 只说明服务已启动，不能代替 App 版本和任务初态检查。

## 3. 准备 App 并保存基线

首次建议选择 **Clock 公共实例 `2`／稳定任务 ID `2001`**。按其 [App 版本和初态要求](https://github.com/Rich-King395/ResumeBench/blob/main/resumebench/docs/apps/clock/CLOCK_2001.md#%E6%A0%87%E5%AE%9A%E8%8C%83%E5%9B%B4%E4%B8%8E%E5%88%9D%E6%80%81)，准备英文竖屏界面、指定 Clock 版本以及两条受保护的原有闹钟。

其他任务需要各自的业务数据，参见[任务配置](https://github.com/Rich-King395/ResumeBench/blob/main/resumebench/configs/tasks.json)、[各 App 指南](https://github.com/Rich-King395/ResumeBench/tree/main/resumebench/docs/apps)和[准备工具](https://github.com/Rich-King395/ResumeBench/blob/main/scripts/README.md)。当前没有一条命令完成全部 18 个 App 的安装与初始化。

准备好所选 profile 要求的 App 后，在**自己的模拟器**上创建基线：

```bash
export AVD_DIR=/path/to/benchmark_demo.avd
export BASELINE="$PWD/.runtime/environment-baselines/demo.json"

python scripts/manage_resumebench_environment.py create \
  --device "$DEVICE" --adb "$ADB_PATH" --appium-url "$APPIUM_URL" \
  --profile pilot_v1 --baseline-id demo-v1 --snapshot-name demo_v1 \
  --avd-dir "$AVD_DIR" --emulator "$ANDROID_SDK_ROOT/emulator/emulator" \
  --output "$BASELINE"
```

`pilot_v1` 要求 Clock、Contacts、Markor 的初态，即使首次只运行 Clock 也需准备。全量 200 实例实验需要初始化全部相关 App，再用 `--profile full_suite_v6` 和新的基线／快照名称创建独立基线。创建操作检查已有状态，不会补齐缺失的业务数据。

基线绑定对应的设备、AVD 与快照，每个实验环境应分别创建。更多 profile 要求与恢复命令见[环境参考](https://github.com/Rich-King395/ResumeBench/blob/main/resumebench/docs/guides/ENVIRONMENT_RESET.md)。

## 4. 配置模型

创建本机配置，保留已有文件：

```bash
cp -n .env.example .env
```

编辑 `.env`，填写自己的配置。模型配置中，已存在的 Shell 环境变量优先于 `.env`。

| `--agent` | 主要配置字段 | 配置参考 |
| --- | --- | --- |
| `qwen` | `DASHSCOPE_API_KEY`、`QWEN_MODEL`、`QWEN_BASE_URL` | [.env.example](https://github.com/Rich-King395/ResumeBench/blob/main/.env.example) |
| `deepseek` | `DEEPSEEK_API_KEY`、`DEEPSEEK_MODEL`、`DEEPSEEK_BASE_URL` | [DeepSeek](https://github.com/Rich-King395/ResumeBench/blob/main/resumebench/docs/agents/DEEPSEEK.md) |
| `openai` | `OPENAI_API_KEY`、`OPENAI_MODEL`、`OPENAI_BASE_URL` | [OpenAI / Claude](https://github.com/Rich-King395/ResumeBench/blob/main/resumebench/docs/agents/OPENAI_CLAUDE.md) |
| `claude` | `ANTHROPIC_API_KEY`、`CLAUDE_MODEL`、`CLAUDE_BASE_URL` | [OpenAI / Claude](https://github.com/Rich-King395/ResumeBench/blob/main/resumebench/docs/agents/OPENAI_CLAUDE.md) |
| `phonebuddy` | `PHONEBUDDY_BASE_URL`、`PHONEBUDDY_MODEL`、可选 `PHONEBUDDY_PROMPT_PATH` | [PhoneBuddy](https://github.com/Rich-King395/ResumeBench/blob/main/resumebench/docs/agents/PHONEBUDDY.md) |
| `holo` | `HOLO_BASE_URL`、`HOLO_MODEL` | [Holo](https://github.com/Rich-King395/ResumeBench/blob/main/resumebench/docs/agents/HOLO_LOCAL.md) |
| `gui_owl` | `GUI_OWL_BASE_URL`、`GUI_OWL_MODEL` | [GUI-Owl](https://github.com/Rich-King395/ResumeBench/blob/main/resumebench/docs/agents/GUI_OWL.md) |
| `ui_voyager` | `UI_VOYAGER_BASE_URL`、`UI_VOYAGER_MODEL` | [UI-Voyager](https://github.com/Rich-King395/ResumeBench/blob/main/resumebench/docs/agents/UI_VOYAGER.md) |
| `qwen35` | `QWEN35_BASE_URL`、`QWEN35_MODEL` | 通用本地 VLM（源码发布后提供：`resumebench/docs/agents/GENERAL_LOCAL_VLM.md`） |
| `lfm25_vl` | `LFM25_VL_BASE_URL`、`LFM25_VL_MODEL` | 通用本地 VLM（源码发布后提供：`resumebench/docs/agents/GENERAL_LOCAL_VLM.md`） |

本地服务若启用认证，还需填写对应模型的 API key。配置的模型 ID 必须与服务实际名称一致；PhoneBuddy 还需要下载固定版本的上游提示词。不同模型的推理依赖可能需要独立虚拟环境。

端点格式以所选适配器要求为准：本地 SDK 客户端通常使用 `/v1` 基址，Claude 使用完整 Messages 地址。请选择支持图片输入的模型，并确认服务支持对应的图片接口。权重和凭据留在本机。

## 5. 单任务两模式运行

先生成离线计划，不连接 Android 或模型：

```bash
python scripts/run_resumebench_batch.py \
  --tasks 2 --agent qwen --modes no_takeover takeover \
  --scenario-policy first --repetitions 1 --max-decisions 30 \
  --device "$DEVICE" --dry-run
```

然后使用已验证的基线执行两次真实试验：

```bash
python scripts/run_resumebench_batch.py \
  --tasks 2 --agent qwen --modes no_takeover takeover \
  --scenario-policy first --repetitions 1 --max-decisions 30 \
  --device "$DEVICE" --adb "$ADB_PATH" --appium-url "$APPIUM_URL" \
  --environment-baseline "$BASELINE" --environment-verification light \
  --on-task-error stop --output-dir results/clock-first-run
```

将 `qwen` 替换为其他已配置的 Agent，每次使用新的结果目录。检查 `report.md`、`summary.json`；接管试验实际报告 `VALID`，才可作为恢复表现的观测。

下一步阅读[批量实验、结果与开发指南](BATCH.zh-CN.md)。
