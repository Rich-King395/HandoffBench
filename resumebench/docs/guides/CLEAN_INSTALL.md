# 从干净源码安装 ResumeBench

本指南面向新机器或干净 checkout。ResumeBench 当前为开发版；正式 Release 与整体许可状态见[发布指南](PUBLISHING.md)和[许可状态](../../../LICENSING.md)。历史机器上的安装、快照或模型成绩不会随源码迁移。

## 1. 获取源码并安装统一依赖

从仓库根目录运行后续命令。现有 bootstrap 面向 Linux x86_64，Python 版本为3.10–3.12；完整统一清单包含 PyTorch/vLLM，本地模型服务还需要匹配的 GPU 运行环境。

```bash
git clone https://github.com/Rich-King395/ResumeBench.git
cd ResumeBench
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip check
```

根 [requirements.txt](../../../requirements.txt) 是唯一正式 Python 依赖清单，覆盖 Appium、Qwen、DeepSeek、UI-Voyager 客户端及本地推理。两个安装脚本也使用该清单；不要把 CI 的离线测试环境当作完整运行环境。更新源码不会自动升级已有虚拟环境。

首次设置模型时复制模板，已有 `.env` 则直接编辑，不覆盖：

```bash
cp -n .env.example .env
```

`.env` 只保留在本地。离线步骤无需填写密钥；真实运行前填写所选 Agent 的配置。

## 2. 验证源码与配置

```bash
.venv/bin/python main.py --task-id-space legacy --help
.venv/bin/python main.py --task-id-space legacy --mode no_takeover --validate-only
.venv/bin/python main.py --task-id-space legacy --mode takeover --scenario clock_2001_label_alarm --validate-only
.venv/bin/python -m unittest discover -s tests -t . -p 'test_resumebench_*.py'
```

`--validate-only` 不连接 ADB、Appium 或模型；上述接管命令只选择 Clock 2001 场景。回归也不运行真实设备／模型；结果只说明相应离线检查的状态。CLI 校验、完整离线回归、依赖安装、设备验收与模型评测应分别记录，不能由任一项推导其余项通过。

## 3. 重建 Android 与 Appium 环境

源码不携带 Android SDK、系统镜像、AVD、APK、App 数据、快照或 `.runtime/`。按所选任务的环境字段和[能力清单](../../../CAPABILITIES.md)安装对应版本 App，准备语言、分辨率、密度、时区、权限及初始数据。部分任务需要可读取其私有业务数据的受控设备；普通个人手机不能被默认视为兼容环境。

安装 Appium bootstrap 前，先准备已有 `platform-tools/adb` 的 Android SDK，以及 Bash、curl、tar/xz、校验工具、JDK 和受支持的 Python。下面假设 SDK 已安装到本仓库的 `.runtime/android-sdk`；若 SDK 位于别处，将 `RESUMEBENCH_ANDROID_SDK` 改为你的实际 SDK 路径。

```bash
RESUMEBENCH_PYTHON="$(command -v python3)" \
RESUMEBENCH_ANDROID_SDK="$PWD/.runtime/android-sdk" \
  bash scripts/setup_appium.sh
.runtime/appium-venv/bin/python -m pip check
```

[setup_appium.sh](../../../scripts/setup_appium.sh) 安装本地 Node、Appium、UiAutomator2、build-tools 与 Python 依赖，并复用给定 SDK。它不会下载完整 Android 系统镜像、创建全部 AVD、安装18个 App 或建立任务基线。

在单独终端启动 Appium：

```bash
bash scripts/start_appium.sh
```

任务终端确认服务和已启动设备：

```bash
export ADB_PATH="$PWD/.runtime/android-sdk/platform-tools/adb"
"$ADB_PATH" devices -l
curl --fail http://127.0.0.1:4723/status
```

服务器 ready 只说明 Appium 已启动，不证明任务设备可用。端口变更时，将 `APPIUM_PORT` 与运行命令中的 `--appium-url` 保持一致。版本与启动细节见[Appium 指南](APPIUM_SETUP.md)。[start_online_emulator.sh](../../../scripts/start_online_emulator.sh) 只启动已创建的指定 AVD，不能用来从零创建在线评测环境。

## 4. 选择任务并准备基线

先从一个任务开始，例如[Clock 2001](../apps/clock/CLOCK_2001.md)。按文档建立固定版本、页面与两条受保护的原有闹钟；随后才可调用对应准备器和模型命令。准备器会拒绝未知数据或不符合约定的初态，不是通用清空 App 工具。

[维护脚本索引](../../../scripts/README.md) 列出各 App 的准备、fixture、恢复及参考计划。必需且可分发的维护素材应来自源码中的 `scripts/`，不要从维护者本地实验归档拼凑运行依赖。

批测快照需要按[环境恢复指南](ENVIRONMENT_RESET.md)在目标机器创建与核验。管理工具的实际参数可离线查看：

```bash
.runtime/appium-venv/bin/python scripts/manage_resumebench_environment.py --help
.runtime/appium-venv/bin/python scripts/manage_resumebench_environment.py create --help
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --task-id-space legacy --help
```

当前五个分区是66本地、16在线、16浏览器／播客、12阅读／翻译、12习惯／天气实例。现有 manifest 名称及精确任务范围见[根 README](../../../README.md)和[批测指南](BATCH.md)。这些 manifest 绑定本机 AVD、快照和环境状态，不随源码提供；没有一键重建全部18 App基线的脚本，也没有一份基线准入全库 `--all`。

对重建的环境先完成公共初态核验，再按[任务验收](TASK_ACCEPTANCE.md)运行无模型参考／重放。公共快照通过不代表每个任务通过；在线服务内容也不能被本地快照冻结。

## 5. 配置模型并运行

| Agent | 配置与准备 |
| --- | --- |
| Qwen | 设置 `.env` 中配套的 `DASHSCOPE_API_KEY` 与 `QWEN_BASE_URL`；Token Plan 配置见[根 README](../../../README.md#qwen-configuration)，代码默认模型见 [qwen_model.py](../../models/qwen_model.py) |
| DeepSeek | 设置 `DEEPSEEK_API_KEY`，其他 `DEEPSEEK_*` 见[接入指南](../agents/DEEPSEEK.md) |
| UI-Voyager | 按[接入指南](../agents/UI_VOYAGER.md)安装、下载权重并启动本地服务；客户端使用 `UI_VOYAGER_*` |

UI-Voyager 的现有维护命令如下，安装、权重下载与服务启动是不同步骤：

```bash
bash scripts/setup_ui_voyager.sh
.runtime/ui-voyager-venv/bin/python scripts/download_ui_voyager.py
bash scripts/start_ui_voyager.sh
```

模型服务和 Appium 在各自终端保持运行。模型权重、许可证和使用条件按其来源单独核对；模型权重不会进入源码包。

完成设备和任务准备后，使用[根 README 的 Clock 两模式命令](../../../README.md#运行第一个模型任务)，或该 App 指南中的正式命令。两种模式均不超过20次 Agent 决策，接管前后共享预算。模型输出默认进入 `results/`；每次运行保持独立，记录配置、结果类型及证据，避免用一次无模型工程通过替代模型成绩。
