# ResumeBench

ResumeBench 是评测 Android GUI Agent 在用户接管并交还设备后继续完成原任务的基准。它比较 `no_takeover`（无接管）和 `takeover`（有接管）两种模式：每次任务最多 **20 次 Agent 决策**，接管前缀和恢复阶段共享额度。

当前为**开发版源码整理阶段**，尚未发布正式 Release；项目整体许可仍待确认，来源与授权边界见 [许可状态](LICENSING.md)、[第三方说明](THIRD_PARTY_NOTICES.md) 和 [发布指南](resumebench/docs/guides/PUBLISHING.md)。仓库地址为 [Rich-King395/ResumeBench](https://github.com/Rich-King395/ResumeBench)。

## 当前范围

| 项目 | 当前注册或接入范围 |
| --- | --- |
| Android App | **18** |
| 操作模板 | **66** |
| 任务实例 | **122**，包含复用模板的参数实例 |
| 任务专属接管场景 | **126** |
| Agent | Qwen（默认）、DeepSeek、UI-Voyager |

App 包括 Maps、Clock、Contacts、Calendar、Markor、Fossify File Manager、Tasks.org、Fossify Gallery、VLC、Wikipedia、Amazon Shopping、YouTube、Chrome、AntennaPod、ReadEra、Google Translate、Loop Habit Tracker 和 Breezy Weather。各 App 的模板、实例、接管、版本约束和验收边界统一维护在 [CAPABILITIES.md](CAPABILITIES.md)。

注册数量、设备工程验收、真实模型成绩分别统计。无模型参考执行和独立接管重放用于验证工程链路；已接入三个 Agent 不代表它们完成了全库评测。历史实验只适用于对应源码、设备与任务范围。

接管限定为五类：浏览与页面切换、部分完成任务、完全完成任务、补充或修改其他信息、撤销或丢失已有进展。纯暂停、改变目标和取消委托不在当前范围内。既有配置及历史结果继续使用编号 **2–6** 和 `3_or_4_progress_assistance`，不重新编号；详见 [接管设计规范](resumebench/docs/guides/TAKEOVER_TYPES.md)。

接管期间 Agent 无观察、无决策、无控制；交还后只取得新的公开观察及自身历史。接管操作、私有检查器与业务证据不进入模型输入，原公开目标保持有效。

## 从源码开始

以下命令在包含 `main.py` 的仓库根目录运行。Python 使用 **3.10–3.12**；现有安装脚本面向 **Linux x86_64**。统一的 [requirements.txt](requirements.txt) 包含 Appium、三个模型客户端以及 PyTorch/vLLM 推理依赖，完整安装下载量较大。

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

先按 [干净安装指南](resumebench/docs/guides/CLEAN_INSTALL.md) 配置 Appium 和模型。首次配置可复制 `.env.example` 为本地 `.env`，填写所选模型配置；不要覆盖已有密钥文件。模型默认配置以当前源码为准：

| `--agent` | 配置入口 | 运行方式 |
| --- | --- | --- |
| `qwen`（默认） | `.env` 的 `DASHSCOPE_API_KEY`；默认模型见 [qwen_model.py](resumebench/models/qwen_model.py) | DashScope 客户端 |
| `deepseek` | `.env` 的 `DEEPSEEK_*`；见 [DeepSeek 指南](resumebench/docs/agents/DEEPSEEK.md) | API 客户端 |
| `ui_voyager` | `.env` 的 `UI_VOYAGER_*`；见 [UI-Voyager 指南](resumebench/docs/agents/UI_VOYAGER.md) | 本地 vLLM 服务，权重单独下载 |

下面以已配置好的 `emulator-5554` 和 Clock 2001 为例。设备必须先满足 [Clock 的固定版本及两条保护闹钟初态](resumebench/docs/apps/clock/CLOCK_2001.md)；准备器不会替你创建任意缺失的原始基线。Appium 需已在单独终端通过 `bash scripts/start_appium.sh` 启动。

```bash
export ADB_PATH="$PWD/.runtime/android-sdk/platform-tools/adb"

# 每次模型运行前，分别准备同一个任务初态。
.runtime/appium-venv/bin/python scripts/clock/prepare_clock_2001.py \
  --device emulator-5554 --state baseline --remove-test-alarm
.runtime/appium-venv/bin/python main.py \
  --mode no_takeover --agent qwen --device emulator-5554 \
  --start-id 2001 --end-id 2001 --max-decisions 20

.runtime/appium-venv/bin/python scripts/clock/prepare_clock_2001.py \
  --device emulator-5554 --state baseline --remove-test-alarm
.runtime/appium-venv/bin/python main.py \
  --mode takeover --agent qwen --device emulator-5554 \
  --scenario clock_2001_label_alarm --max-decisions 20
```

这些命令会调用模型并操作设备。替换为 `--agent deepseek` 或 `--agent ui_voyager` 可选择已配置的其他 Agent。模型结果默认保存到 `results/` 下独立运行目录，布局见 [results/README.md](results/README.md)；也可显式传入 `--output-dir`。参考执行、接管重放与模型成绩应保留各自的运行类型。

## 批测与环境分区

批测入口是 [scripts/run_resumebench_batch.py](scripts/run_resumebench_batch.py)。当前完整覆盖每轮为 **122 普通 + 126 接管 = 248 次试验**；`--scenario-policy first` 缩减为 244 次。这是计划数量，不是已通过数量。

| 分区 | 实例数 | 任务 ID | 现有本地基线名称 |
| --- | ---: | --- | --- |
| 本地任务 | 66 | 157、2001–2053、2070–2081 | `catalog-v5` |
| 在线购物／视频 | 16 | 2054–2069 | `online-v3` |
| 浏览器／播客 | 16 | 2082–2097 | `browser-podcast-v5` |
| 阅读／翻译 | 12 | 2098–2101、2106–2109、2114–2117 | `reading-translation-v3` |
| 习惯／天气 | 12 | 2102–2105、2110–2113、2118–2121 | `habit-weather-v3` |

这些名称描述当前维护环境，不是随仓库分发的快照。没有一份现有基线覆盖全库 `--all`；应按分区选择 `--tasks` 并使用该机器上已创建、核验且准入任务匹配的 manifest。同一设备串行运行。批测示例与恢复规则见 [BATCH.md](resumebench/docs/guides/BATCH.md) 和 [ENVIRONMENT_RESET.md](resumebench/docs/guides/ENVIRONMENT_RESET.md)。

## 文档导航

| 目的 | 入口 |
| --- | --- |
| 查询实际支持范围、验收状态 | [能力清单](CAPABILITIES.md) |
| 安装与设备重建 | [干净安装](resumebench/docs/guides/CLEAN_INSTALL.md)、[Appium](resumebench/docs/guides/APPIUM_SETUP.md) |
| 理解运行与评分边界 | [执行契约](resumebench/docs/guides/CONTRACT.md)、[任务验收](resumebench/docs/guides/TASK_ACCEPTANCE.md)、[无模型参考](resumebench/docs/guides/REFERENCE.md) |
| 修改代码、任务和模型 | [包与配置索引](resumebench/README.md)、[维护脚本](scripts/README.md)、[贡献说明](CONTRIBUTING.md) |
| 整理源码发布 | [发布指南](resumebench/docs/guides/PUBLISHING.md)、[第三方说明](THIRD_PARTY_NOTICES.md) |

## 来源

ResumeBench 从 [sen0609/D-GARA](https://github.com/sen0609/D-GARA) 演进而来，保留 D-GARA 的来源归属；项目与论文入口见 [D-GARA Project Page](https://sen0609.github.io/D-GARA/)。当前正式入口为 `main.py`，任务与接管协议以 `resumebench/configs/` 为准。

UI-Voyager 适配基于 [UI-Voyager 模型](https://huggingface.co/MarsXL/UI-Voyager) 的公开协议，随仓库保留的提示词及对应许可见 [prompts/](resumebench/models/prompts/)。本地适配差异见 [UI-Voyager 指南](resumebench/docs/agents/UI_VOYAGER.md)。上游来源归属不构成对整个 ResumeBench 仓库的统一授权；许可核对状态见 [第三方说明](THIRD_PARTY_NOTICES.md)。
