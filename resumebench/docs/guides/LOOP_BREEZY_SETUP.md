# Loop / Breezy Weather 候选应用准备

核对日期：2026-09-23。两款应用已安装在 **emulator-5558 / ResumeBench_Online_API31 / Android 12（API31）**，均无需登录账户。Loop 已验证创建习惯、当日打卡及冷启动后保留记录；Breezy Weather 已通过手动城市和 MET Norway 天气预报验证。新开发快照已保存并重载，习惯记录、城市及摄氏单位保持通过。

本轮是安装与功能准备，**两款候选应用各有 0 个正式任务**。正式目录仍为 **16 个 App / 54 个模板 / 102 个实例 / 106 个接管场景**；没有新增 task ID、正式接管流程或恢复基线 manifest，也没有调用 GUI 模型。

## 安装版本与来源

| App | 包名 | 版本 / versionCode | 官方 APK 与兼容性 |
| --- | --- | --- | --- |
| Loop Habit Tracker | `org.isoron.uhabits` | `2.3.1` / `20301` | [官方 release](https://github.com/iSoron/uhabits/releases/tag/v2.3.1)，release APK，minSDK 28，无原生 ABI 库 |
| Breezy Weather | `org.breezyweather` | `6.2.2` / `60202` | [官方 release](https://github.com/breezy-weather/breezy-weather/releases/tag/v6.2.2)，standard x86_64 APK，minSDK 23 |

两份安装包均与 GitHub 官方 asset SHA256 一致，并通过本机 `apksigner verify`。下载位置：

```text
.runtime/downloads/loop-breezy-20260923/loop-2.3.1-release.apk
.runtime/downloads/loop-breezy-20260923/breezy-weather-x86_64-v6.2.2_standard.apk
```

- Loop SHA256：`e3da224511dc61cda2e8d55f400ea4be51f58afceba832717a833a143832bc1a`。
- Breezy SHA256：`1d95a963ac4176f4b3563056a700b7fc5c5540aeb3ddcd83bfb8fcc5000bd167`。

来源、签名指纹、APK 元数据及官方功能依据保存在安装来源记录（本地归档：`artifacts/resumebench-loop-breezy-setup-20260923/package-sources.json`）。使用官方原版包；没有修改 APK、替换签名或配置个人天气 API Key。

## Loop 功能验证与自动化边界

[官方说明](https://github.com/iSoron/uhabits/blob/v2.3.1/README.md)明确支持离线使用且无需账户。设备实测创建了合成习惯 **ResumeBench Read Daily**，频率为每天、不设置提醒。长按当日打卡格完成一次记录，统计显示 **Total 1**；冷启动后习惯与 **Total 1** 仍保留。

Launcher 使用别名 `org.isoron.uhabits.MainActivity`，实际目标为 `org.isoron.uhabits.activities.habits.list.ListHabitsActivity`。本机通用 `MAIN + LAUNCHER + package` 启动曾无法解析，显式组件启动成功；后续 prepare 应使用已确认的显式入口。

**日期打卡格是无语义的自绘 View**，不能依据 XML 中日期标题文字推断对应格可被按控件定位点击，也不能将本次人工标定的打卡成功直接视为正式声明式接管已经实现。首批任务宜优先考虑创建、编辑、归档等具备明确控件和状态证据的操作；若加入按日期打卡任务，必须额外解决可靠定位和日期／记录验证，不能退化为盲目的固定像素操作。

本轮留下的是合成测试习惯，不是未来全部任务的空初态。正式扩展需要为任务定义独立 prepare 和验证条件，日期以目标模拟器为准。

## Breezy Weather 功能验证与联网范围

Breezy 支持手动城市，当前验证使用 **London**，无需登录或使用当前位置。城市搜索使用编辑器搜索动作：Appium `mobile: performEditorAction`，参数 `action: search`；仅输入文本并不等于已提交搜索。

默认天气源组合中的 Open-Meteo 搜索正常，但第一次获取天气时，Forecast、Precipitation nowcasting、Current weather 均提示 **API requests limit reached**。主页面当时只有更新时间，没有天气数值，不能将这次刷新计为成功。错误证据保留；没有通过更换代理、修改 Key 或循环重试规避配额限制。

随后通过应用正常的来源选择界面，将 **Forecast** 改为 **MET Norway**，**Current weather** 设为 **Forecast**（由预报派生），**Precipitation nowcasting** 设为 **None**。页面已显示 London、Clear sky、71°F、6 天每日预报及 Hourly forecast，核心天气浏览通过。71°F 是该次实时观察值，不能作为未来任务的固定判据。

[官方 MET Norway 说明](https://github.com/breezy-weather/breezy-weather/blob/v6.2.2/docs/SOURCES.md#met-norway)支持全球预报，无需用户账户或 API Key。该版本源码将 MET Norway 的独立 Current / Minutely 限制在挪威、瑞典、芬兰、丹麦；London 使用 **Forecast** 派生的当前天气，不能描述为通过了当地实时观测接口。

随后将温度单位改为摄氏度，页面显示 `°C`；强制停止后重新启动，以及开发快照重载后，London、每日预报和 `°C` 均保留。冷启动／快照后的天气画面证明缓存持久性，不算第二次联网获取成功。设备账户数为 0，精确／粗略／后台定位权限均未授予。当前联网状态是 Wi-Fi 开启、飞行模式关闭、移动数据关闭，沿用原代理 `10.0.2.2:7890`。

当前辅助源仍为 **Air quality / Pollen = Open-Meteo**、**Alerts / Temperature normals = AccuWeather**，没有全部禁用。这些来源的完整数据、持续刷新和长期配额稳定性未单独验收，当前结论限于已看到的核心预报。未来任务优先围绕城市列表、单位设置和预报页面导航设计；不把某个实时温度、天气类型或网络源永远成功作为固定成功条件。

新天气数据需要联网，免登录不等于离线可持续更新。缓存显示与真实刷新应分别判断。多项刷新失败时，可点击底部 **Refresh completed with errors → Show** 查看具体错误。

## 开发快照与后续接入

候选开发快照 **`resumebench_loop_breezy_setup_v1`** 已保存并重载，两个命令均返回 `OK`。加载后 ADB 曾短暂显示 offline，针对 `emulator-5558` 执行一次 reconnect 后恢复；新 Appium 会话复查 Loop 的 **Total 1** 与 Breezy 的 **London／°C／每日预报** 均通过。快照文件摘要及执行回执见快照记录（本地归档：`artifacts/resumebench-loop-breezy-setup-20260923/trial/development-snapshot.json`）。

这是开发现场快照，**不是正式 `--environment-baseline` manifest**，也未验收批量无人值守恢复；正式目录尚无这两款 App 的任务准入项。本轮在所有功能检查完成后发生会话中断，随后恢复本地 Appium 服务并补齐结果封存，已完成检查与原始失败记录均保留。末尾不执行环境 reset，下次正式试验仍按选定基线恢复。

旧快照保持原样，加载旧基线会恢复其原有应用和数据状态，不能假定本次安装会自动出现在所有旧快照里。后续注册任务时，需要另行创建接纳新应用的正式快照／manifest，并补齐以下内容：

1. 简单、规则明确的任务目标及任务专属用户接管。
2. prepare、固定接管入口、控件声明式操作和恢复状态验证。
3. 初态／目标／受保护数据判据，冷启动后的持久性证据。
4. 两模式共享最多 20 次决策的工程验收，再分别记录实际 GUI 模型结果。

已安装现场的启动命令（从仓库根目录执行，勿与同设备实验并行）：

```bash
.runtime/android-sdk/platform-tools/adb -s emulator-5558 shell am start -W \
  -n org.isoron.uhabits/.MainActivity

.runtime/android-sdk/platform-tools/adb -s emulator-5558 shell am start -W \
  -n org.breezyweather/.ui.main.MainActivity
```

安装、功能检查、失败记录和最终快照状态汇总见准备报告（本地归档：`artifacts/resumebench-loop-breezy-setup-20260923/REPORT.md`）。该目录是准备证据，不构成正式任务运行时的代码依赖。
