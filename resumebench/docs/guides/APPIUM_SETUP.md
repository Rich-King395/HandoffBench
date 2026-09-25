# ResumeBench 的 Appium 环境

ResumeBench 的正式 Android 执行后端使用 Appium UiAutomator2。接管动作通过控件定位声明；根入口 `main.py` 必须显式指定 `--mode no_takeover` 或 `--mode takeover`，两种模式共用该后端。`--validate-only` 完全离线；`--check-device` 不调用模型，多数任务通过 ADB 只读取证，Maps 偏好检查会使用 Appium 导航并恢复原页，具体边界见[运行契约](CONTRACT.md#7-运行边界与验收)。

持续拖动 `drag` 也依赖这个 Appium 会话，无需单独安装手势插件。公开 Agent 使用四个端点坐标；接管配置用 `target`、`destination` 两个定位器，源点取控件中心，目标可选 `destination_anchor: [fx, fy]` 指定当前控件矩形内的相对落点，省略仍取中心；参考路径用两个公开 XML selector 和相同锚点规则。后端通过一次 W3C touch 请求执行按下、保持、移动、松开，纯 ADB 的 `AndroidDevice` 会明确拒绝 drag。`hold_ms` 与 `duration_ms` 分别控制移动前按住和移动时长，缺省各 600ms；一个公开 drag 仍只计一次决策。完整校验和时限见[动作契约](CONTRACT.md#5-appium-后端调度与信息边界)与[参考路径](REFERENCE.md)。接口已覆盖 Qwen、DeepSeek 和 UI-Voyager 的本地扩展，模型仍用 `coords4`；尚不能据此宣称自然模型拖动能力已验收。

## 维护者环境的历史安装记录

2026-09-18 已安装并检查以下版本：

| 组件 | 版本 | 安装位置 |
| --- | --- | --- |
| Node.js / npm | 22.23.2 / 10.9.8 | `.runtime/node-v22.23.2-linux-x64/` |
| Appium | 3.7.0 | `.runtime/appium-server/` |
| UiAutomator2 driver | 8.7.0 | `.runtime/appium-home/` |
| Appium Python Client / Selenium | 6.0.6 / 4.49.0 | `.runtime/appium-venv/` |
| Android build-tools | 35.0.0 | `.runtime/android-sdk/build-tools/35.0.0/` |
| Java | 系统已有 OpenJDK 11 | `/usr/lib/jvm/java-11-openjdk-amd64/` |

采用项目目录内安装，运行时统一使用 `.runtime/appium-venv/bin/python`。当前安装脚本新建普通 venv，不继承基础解释器的第三方包，并安装根 [requirements.txt](../../../requirements.txt) 中的完整 Python 依赖，无需原 `dgara` conda 环境。本机最初安装的 venv 曾通过 `--system-site-packages` 复用旧环境；当前脚本复用已有 venv 时只更新依赖，不重建它，也不修改系统 Node/npm 或其他 Python 环境。

`.runtime/android-sdk/` 是 SDK overlay：`platform-tools`、`emulator`、`cmdline-tools`、`licenses`、`system-images` 等已有目录链接到安装时由 `RESUMEBENCH_ANDROID_SDK` 指定的既有 SDK，新增 build-tools 留在当前项目中。原 SDK 不被覆盖，也不复制模拟器镜像。现有 cmdline-tools 12 的 `sdkmanager` 需要 Java 17；这里直接下载并校验 Google 的 build-tools 归档，Appium 本身在当前 API 31 设备上使用 Java 11。

安装后的 `/status` 返回 `ready: true`，`aapt` 和 `apksigner` 能正常运行，`pip check` 通过。记录见 environment.json（本地归档：`artifacts/resumebench-appium-migration-20260918/environment.json`）。这份记录只证明服务器与依赖安装通过，不代表设备会话或任务成功。

## 安装或重复安装

当前 bootstrap 支持 **Linux x86_64**，依赖 Bash、`curl`、`tar`（支持 xz）、`sha256sum`、`sha1sum`、`readlink`、JDK、Python 3.10–3.12 和已有 Android SDK 的 `platform-tools/adb`。Python 版本范围与统一依赖中的 vLLM 要求一致。新机器应先准备这些条件，见[干净环境安装](CLEAN_INSTALL.md)；无需全局 `npm install` 或 `sudo`。

```bash
# 在已克隆的 ResumeBench 项目根目录执行
RESUMEBENCH_PYTHON="$(command -v python3)" \
RESUMEBENCH_ANDROID_SDK="${ANDROID_HOME:?请先设置已有Android SDK路径}" \
  scripts/setup_appium.sh

.runtime/appium-venv/bin/python -m pip check
```

版本固定在安装脚本及根 [requirements.txt](../../../requirements.txt)。所有 Python 依赖已合并到这一份清单，覆盖 Appium、Qwen、DeepSeek、UI-Voyager 客户端及 vLLM、PyTorch 等 GPU 推理依赖，完整安装下载量较大。`setup_appium.sh` 与 `setup_ui_voyager.sh` 分别在各自的 venv 中安装同一份清单，模型服务仍使用独立 `.runtime/ui-voyager-venv/`。此次清单整理不会自动安装或升级已有环境；上面的历史安装记录不代表已重新验收完整统一依赖。

脚本校验 Node 归档 SHA-256 和 Google 发布的 build-tools 归档 SHA-1，复用已有下载与安装目录；相同版本的 UiAutomator2 驱动不会重复安装。重复执行仍会检查 npm/Python 依赖，可能访问软件仓库。若自行安装了其他 UiAutomator2 版本，脚本不会静默替换它，应先明确调整版本。

本次解析的依赖记录位于 `.runtime/appium-server/package-lock.json` 和 `.runtime/appium-python.lock.txt`；驱动安装版本记录在 `.runtime/appium-home/` 中。它们是当前环境记录；从空目录重新安装时，顶层固定版本以外的兼容依赖仍可能更新。`.runtime/` 不纳入 Git；迁移机器时重新执行安装脚本。

## 启动服务器

在一个终端中运行并保持该终端打开：

```bash
# 在已克隆的 ResumeBench 项目根目录执行
scripts/start_appium.sh
```

脚本设置本项目的 Node `PATH`、`APPIUM_HOME`、`ANDROID_HOME`、`ANDROID_SDK_ROOT` 和自动检测的 `JAVA_HOME`，仅监听 `http://127.0.0.1:4723`。它是前台进程；`Ctrl-C` 停止，不会自动安装开机服务或保证终端关闭后继续运行。安装联调期间已经启动过一个服务，后续运行前先检查 `/status`，避免在同一端口重复启动。

另一个终端检查：

```bash
curl --fail http://127.0.0.1:4723/status
```

预期响应包含 `"ready": true`。服务日志写入 `.runtime/logs/appium.log`。需要改端口时，可使用 `APPIUM_PORT=4725 scripts/start_appium.sh`，运行 ResumeBench 时对应传入 `--appium-url http://127.0.0.1:4725`。服务器启动本身不创建设备会话；正式运行首次建会话时 UiAutomator2 会准备其设备端辅助组件。

## 设备检查与运行

在执行任务的终端设置 ADB，并使用隔离 Python：

```bash
# 在已克隆的 ResumeBench 项目根目录执行
export ADB_PATH="$PWD/.runtime/android-sdk/platform-tools/adb"
"$ADB_PATH" devices -l
.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode no_takeover --validate-only
.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode takeover \
  --scenario maps_157_inspect_place --validate-only
.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode no_takeover \
  --device emulator-5554 --start-id 157 --end-id 157 --check-device
```

完成当前任务配置要求的设备和初始页面准备后，可运行完整任务；以下两条都会调用已配置的 Qwen：

```bash
.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode no_takeover \
  --device emulator-5554 --start-id 157 --end-id 157 --max-decisions 20
.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode takeover \
  --device emulator-5554 --scenario maps_157_inspect_place \
 --max-decisions 20 --prefix-max-decisions 20 --resume-max-decisions 20
```

两种模式每个任务最多 20 次 Agent 决策。接管前缀与恢复共享此总额度，例如前缀 7 次后最多恢复 13 次；阶段参数不会增加总额度。第 20 次仍未 `done` 则失败，完整规则见 [运行契约](CONTRACT.md#5-appium-后端调度与信息边界)。

仅验证接管流程、不调用 Qwen 时，需要先把设备置于场景声明的固定入口：搜索 `Golden Gate Bridge`，选择副标题为 `Golden Gate Bridge, San Francisco, CA` 的地点建议，进入半展开地点卡。直接按 Enter 提交短查询可能得到不同搜索标签，不能替代入口核验。然后执行：

```bash
.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode takeover \
  --device emulator-5554 --scenario maps_157_inspect_place --replay-takeover
```

`--replay-takeover` 会真实操作 App，并将结果停留在配置的交还页面，不自动返回原页面。它验证接管流程有效性，不产生 Agent 恢复成功率。

## Appium driver doctor

```bash
# 在已克隆的 ResumeBench 项目根目录执行
PATH="$PWD/.runtime/node-v22.23.2-linux-x64/bin:$PATH" \
APPIUM_HOME="$PWD/.runtime/appium-home" \
ANDROID_HOME="$PWD/.runtime/android-sdk" \
JAVA_HOME=/usr/lib/jvm/java-11-openjdk-amd64 \
  .runtime/appium-server/node_modules/.bin/appium driver doctor uiautomator2
```

本机检查结果为 **0 required fixes needed**。`bundletool.jar` 和 `ffmpeg` 缺失属于可选项目，分别用于 Android App Bundle 处理和相关视频录制功能；目前原生 App 控件定位、截图和接管流程不依赖它们。

官方参考：[Appium 3 环境要求](https://appium.io/docs/en/3.0/guides/migrating-2-to-3/)、[UiAutomator2 driver](https://github.com/appium/appium-uiautomator2-driver)、[Appium Python Client](https://github.com/appium/python-client)。
