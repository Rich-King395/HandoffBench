# HandoffBench

[English](README.md) | **简体中文**

面向 Android GUI Agent 的用户接管基准，评估 Agent 在用户介入前后完成任务的能力。

**18 个 App · 200 个任务实例 · 5 类用户接管**

## 🧭 选择实验

| 目标 | 项目／模式 |
| --- | --- |
| 运行原始任务 | HandoffBench：`no_takeover` |
| 测试用户介入后原 Agent 的续做能力 | HandoffBench：`takeover` |
| 在用户介入后加入恢复辅助 | [HandoffHarness](https://github.com/Rich-King395/HandoffRecovery) |

HandoffBench 的两种模式均为无恢复辅助基线。默认每次试验 **30 次 GUI 决策**，可手动设置；用户接管操作不消耗额度。

在新服务器部署或参与维护，请先阅读[协作者部署指南](resumebench/docs/guides/COLLABORATION.zh-CN.md)。

## 🚀 快速开始

配套运行环境使用 Linux x86_64、Python 3.10–3.12。

```bash
git clone https://github.com/Rich-King395/ResumeBench.git
cd ResumeBench
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
python main.py --mode no_takeover --start-id 2 --end-id 2 --validate-only
```

以上仅离线检查一个任务的配置。实机运行请继续阅读[安装与首次运行](resumebench/docs/guides/CLEAN_INSTALL.zh-CN.md)，随后阅读[实验与开发指南](resumebench/docs/guides/BATCH.zh-CN.md)。

请自行准备 Android SDK、模拟器、规定版本的 App 及初始数据，并配置商业 API 或本地模型服务。这些资源不随源码提供；完整依赖安装包含 PyTorch 和 vLLM。

## 📱 App 与模型

| 类别 | App |
| --- | --- |
| 日常工具 | Clock、Contacts、Google Calendar、Tasks.org、Markor、Fossify File Manager |
| 媒体与阅读 | Fossify Gallery、VLC、Wikipedia、AntennaPod、ReadEra |
| 网页与在线服务 | Chrome、Google Maps、Amazon Shopping、YouTube、Google Translate |
| 习惯与天气 | Loop Habit Tracker、Breezy Weather |

| 模型类别 | `--agent` 选项 |
| --- | --- |
| 商业模型 | `qwen`、`deepseek`、`openai`、`claude` |
| 专用 GUI Agent | `phonebuddy`、`holo`、`gui_owl`、`ui_voyager`、`ui_venus`、`openmobile`、`mai_gym` |
| 通用本地视觉模型 | `qwen35`、`lfm25_vl` |

UI-Venus-2-9B（`ui_venus`）、OpenMobile-2-9B（`openmobile`）和 MAI-Gym-9B（`mai_gym`）已在两个项目中正式注册，保留各自原生协议。使用 native 终止，关闭条件更新与完成检查；OpenMobile 和 MAI-Gym 必须显式设置输出 token 上限。请配置自己的兼容模型端点，先做单任务 smoke，再进行全量实验。LFM2.5-VL 仍处于实验阶段。

## 🛠 扩展开发

- 复用已有模板，新增任务实例或用户接管场景。
- 接入其他模型，保留所需的原生模型接口。
- 先做离线检查，再做单任务两模式验证，最后扩大实验规模。

开发入口与验证命令见[开发与验证](resumebench/docs/guides/BATCH.zh-CN.md#开发与验证)。

## 文档导航

[安装与首次运行](resumebench/docs/guides/CLEAN_INSTALL.zh-CN.md) · [实验与开发](resumebench/docs/guides/BATCH.zh-CN.md) · [公开分发边界](PUBLIC_RELEASE.md) · [HandoffHarness](https://github.com/Rich-King395/HandoffRecovery)

[已知验证问题](resumebench/docs/guides/KNOWN_ISSUES.zh-CN.md)。当前为开发快照，请先在自己的环境完成 smoke。
