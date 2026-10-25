# 协作者部署指南

[English](COLLABORATION.md) | **简体中文** · [首页](../../../README.zh-CN.md)

## 1. 拉取配套仓库

```bash
mkdir -p handoff-workspace
cd handoff-workspace
git clone https://github.com/Rich-King395/ResumeBench.git
git clone https://github.com/Rich-King395/HandoffRecovery.git
```

协作开发使用 `main`；复现本次源码快照时，两仓库统一选择 `collab-20261025` 标签。私有仓库需要接受维护者的 collaborator 邀请，并配置自己的 GitHub 认证。

```text
handoff-workspace/
├── ResumeBench/       # 根目录直接包含 requirements.txt、main.py
└── HandoffRecovery/   # 根目录直接包含 pyproject.toml、scripts/
```

ResumeBench 是仓库名，HandoffBench 是项目名；clone 后不要再嵌套一层 HandoffBench。

## 2. 安装依赖并配置模型

按[环境安装与首次运行](CLEAN_INSTALL.zh-CN.md)依次操作。控制器环境使用 Linux x86_64、Python 3.10–3.12；Appium 安装脚本固定 Node 22.23.2、Appium 3.7.0、UiAutomator2 8.7.0。不同本地模型的推理依赖放入各自环境，不为满足推理服务而替换控制器依赖。

```bash
cd ResumeBench
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
cp -n .env.example .env
python main.py --mode no_takeover --start-id 2 --end-id 2 --validate-only
cd ../HandoffRecovery
python -m pip install -e '.[cloud-agents]'
cp -n .env.example .env
```

分别填写本地 `.env`：GUI 模型参数在 ResumeBench，Planner 参数在 HandoffRecovery。仓库提供空密钥模板及原生协议，不包含维护者的凭据、私有服务地址或权重。按[模型指南](../agents/)部署自己的视觉模型服务；OpenMobile、MAI-Gym 必须显式设置正整数输出 token 上限。基线与恢复实验保留相同原生提示、采样、图片和坐标策略。

## 3. 建立 Android 实验环境

使用支持 root 和快照的专用 Android API 31 emulator；Google Play user 镜像不能代替任务所需的私有数据访问。配置 1080×2400、420 dpi、en-US、竖屏、Asia/Shanghai。可通过自己的 SDK 安装：

```bash
sdkmanager "platform-tools" "emulator" "platforms;android-31"   "system-images;android-31;google_apis;x86_64"
avdmanager create avd --name handoff_demo   --package "system-images;android-31;google_apis;x86_64" --device pixel_6
```

AVD 创建后仍需显式配置并核验分辨率、密度、语言和时区。按照[服务启动步骤](CLEAN_INSTALL.zh-CN.md)启动 Android/Appium；准备 App 私有数据前，确认专用镜像支持 `adb root`。不要使用个人手机或个人登录账户。

### App 版本

下表从正式任务配置整理。自行从应用官方或发行渠道获取兼容 APK；仓库不附带 APK 和登录账户。

| Android 包名 | 有效实例数 | 固定 App 版本 |
| --- | ---: | --- |
| `com.amazon.mShop.android.shopping` | 8 | `32.17.0.100` |
| `com.android.chrome` | 12 | `91.0.4472.114` |
| `com.android.contacts` | 12 | `1.7.33` |
| `com.google.android.apps.maps` | 6 | `11.129.0103` |
| `com.google.android.apps.translate` | 7 | `10.36.61.982514042.1-release` |
| `com.google.android.calendar` | 14 | `2021.23.2-379299120-release` |
| `com.google.android.deskclock` | 12 | `6.2.1` |
| `com.google.android.youtube` | 8 | `20.10.41` |
| `de.danoeh.antennapod` | 7 | `3.12.2` |
| `net.gsantner.markor` | 10 | `2.10.9` |
| `org.breezyweather` | 13 | `6.2.2` |
| `org.fossify.filemanager` | 11 | `1.6.1` |
| `org.fossify.gallery` | 13 | `1.13.1` |
| `org.isoron.uhabits` | 16 | `2.3.1` |
| `org.readera` | 7 | `26.05.20+2300` |
| `org.tasks` | 19 | `13.6.3` |
| `org.videolan.vlc` | 8 | `3.7.1` |
| `org.wikipedia` | 17 | `50608-r-2026-09-15` |

[App 指南](../apps/)列出业务初态和核验范围，[准备工具](../../../scripts/README.md)建立任务数据。创建 baseline 是核验已存在的环境，不会自动安装或初始化全部 App。

首次运行先建立 `pilot_v1` 所需的 Clock、Contacts、Markor 公共初态，再为本设备创建 baseline。完整 200 实例需要建立 `full_suite_v6` 的全部五组组件并另建基线。不要复制其他服务器的 baseline JSON：其 AVD 路径、快照哈希及设备身份不适用于你的服务器。步骤见[基线管理](ENVIRONMENT_RESET.md)。

Chrome/AntennaPod 的受控内容由 `python scripts/controlled_content.py --device "$DEVICE" --adb "$ADB_PATH"` 核验／按需启动；该工具使用宿主机 8765 端口，并为所选设备建立 ADB reverse，使声明的 localhost URL 可达。参数见 `--help`。在线任务需要网络，Translate/ReadEra 则使用离线 Android 状态；按 profile 分别校准时间和网络，不要强制所有任务共享同一策略。


### 全库网络契约

当前完整 profile 的在线组件固定要求 Android HTTP 代理 `10.0.2.2:7890`，这是版本化环境契约中的 emulator 宿主别名与端口。新服务器需要提供自己的、可被 emulator 访问的 HTTP/CONNECT 转发服务，并确认相关在线 App 可访问其网站；不分发维护者的代理凭据或订阅。即使宿主能直接联网，缺少该服务也不能视为当前 profile 已就绪。读取／翻译组件由正常生命周期切换为离线，宿主模型 API 使用独立的网络设置。

## 4. 从 smoke 到全任务

1. 为 Clock 公共实例 `2` 生成两模式离线计划。
2. 在本机 baseline 上各运行一次，确认接管确实 `VALID` 且终态可评分。
3. 按 [Harness 使用指南](https://github.com/Rich-King395/HandoffRecovery/blob/main/docs/USER_GUIDE.zh-CN.md)，用稳定任务 ID `2001` 做恢复 smoke。
4. 排除环境／服务错误后，依次扩大到小批次和全任务。

命令见[首次运行](CLEAN_INSTALL.zh-CN.md)与[实验指南](BATCH.zh-CN.md)。默认首场景策略下，每个模型有 200 次 no_takeover＋200 次 takeover 基线；恢复实验为 200 次 takeover。默认共享 30 次 GUI 决策，接管动作不扣额度，阶段切换不补充预算。

本地专用模型先使用 native 终止、关闭 condition_updates 和 host completion check、isolated 恢复历史；constraints/uncertain 注入关闭，条件权威使用 `model_claim`。显式记录全部开关，基线／恢复使用一致的 GUI 模型配置。

## 5. 并行与协作开发

每组实验单独分配 AVD 数据、serial、Appium 端口／systemPort、baseline 和输出目录；独立推理使用分别预留的模型端点和进程。ADB daemon、只读静态内容服务可以共享。[并行指南](INDEPENDENT_EXPERIMENTS.md)提供示例分配。

每组使用独立 tmux。重定向的控制器输出不会自动显示：在另一窗口 `tail -F` 自己指定的日志，或查看 `report.md`／`summary.json`。报告随阶段事件更新，单次模型推理期间可能没有新输出。不要移动运行中的结果目录。

修改前运行[离线测试](../../../tests/README.md)，在开发分支提交 PR。新模型按 mock→单任务→小批次→正式实验验证；新实例复用[模板和验收约定](TASK_ACCEPTANCE.md)。不要改变评分、预算或测试预期来掩盖失败。本源码快照的离线通过不代表已在你的新服务器完成 GPU／Android 验收。

## 验证状态

本开发快照存在既有 Benchmark 测试失败；排查新服务器前先阅读[已知问题](KNOWN_ISSUES.zh-CN.md)。不声称完整离线回归及新机 GPU／Android 验收已通过。
