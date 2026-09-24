# 日常应用候选预装

后续状态：2026-09-21 已另在 `emulator-5556` 升级并复测 YouTube 20.10.41，同时安装验证 eBay，见 [YouTube / eBay 准备说明](YOUTUBE_EBAY_SETUP.md)。下文保留 2026-09-19 在 `5554` 的原始预装范围。

2026-09-19 在现有 `emulator-5554` 上预装 VLC、Wikipedia、Spotify，并将系统 YouTube 从 `16.25.39` 原位更新到 `20.10.41`。设备为 Android 12 / API 31，支持 `x86_64,arm64-v8a`，四个安装包实际均使用 `x86_64`。本次安装与验证证据见本轮报告（本地归档：`artifacts/resumebench-daily-apps-install-20260919/REPORT.md`）和安装包核验记录（本地归档：`artifacts/resumebench-daily-apps-install-20260919/packages/installed-packages.json`）。

本页记录的预装阶段，这些应用仅为任务设计候选，当时正式注册为 **8 个 App、24 个操作模板、24 个参数实例、28 个接管场景**；预装本身没有新增 task、定位器、接管流程或评分配置。2026-09-20 已另行接入 VLC 2024–2025 和 Wikipedia 2026–2027，当前支持范围见根目录 [CAPABILITIES.md](../../../CAPABILITIES.md)；YouTube、Spotify 仍是候选。加入正式任务库前，需按[任务分层验收](TASK_ACCEPTANCE.md)补齐目标、初态准备与复位、固定入口、业务后验及对应工程验收；预装和手动功能检查不计为 Agent 成绩。

## 固定版本与来源

| 应用 / 包名 | 本次版本 / versionCode | 来源与兼容性 |
| --- | --- | --- |
| VLC / `org.videolan.vlc` | `3.7.1` / `13070108` | [VideoLAN 官方 APK](https://download.videolan.org/pub/videolan/vlc-android/3.7.1/VLC-Android-3.7.1-x86_64.apk)，x86_64，minSdk 17；匹配官方 SHA-256 |
| Wikipedia / `org.wikipedia` | `50608-r-2026-09-15` / `50608` | [Wikimedia 官方 APK](https://releases.wikimedia.org/mobile/android/wikipedia/stable/wikipedia-50608-r-2026-09-15.apk)，含 x86_64，minSdk 24；签名匹配官方 App Links 配置 |
| Spotify / `com.spotify.music` | `9.1.82.2161` / `146029335` | [APKPure 公开原版 APK 端点](https://d.apkpure.net/b/APK/com.spotify.music?version=latest)，含 x86_64，minSdk 26；签名匹配 [Spotify 官方 App Links 配置](https://open.spotify.com/.well-known/assetlinks.json) |
| YouTube / `com.google.android.youtube` | `20.10.41` / `1553337840` | 从 Google 官方 APIs API 36 revision 7 的 x86_64 系统镜像只读提取，minSdk 26；镜像匹配官方摘要，APK 签名与设备原有 YouTube 一致，见来源记录（本地归档：`artifacts/resumebench-daily-apps-install-20260919/packages/youtube-source-research.md`） |

四个 APK 均通过面向 API 31 的 `apksigner` 验证，安装后的 `base.apk` 哈希与源文件一致。具体 SHA-256、签名、权限和版本位于上面的核验记录。Spotify 的 `version=latest` 会变化；复现本轮应使用保留的固定文件并核对哈希。已下载的 YouTube `21.37.42` 与当前系统包签名不兼容，未用它覆盖安装。

## 安装复现

从项目根目录运行，前提是 `.runtime/downloads/` 中保留了本轮已核验的 APK：

```bash
DAILY_ADB="$PWD/.runtime/android-sdk/platform-tools/adb"
"$DAILY_ADB" -s emulator-5554 install -r .runtime/downloads/VLC-Android-3.7.1-x86_64.apk
"$DAILY_ADB" -s emulator-5554 install -r .runtime/downloads/wikipedia-50608-r-2026-09-15.apk
"$DAILY_ADB" -s emulator-5554 install -r .runtime/downloads/spotify-9.1.82.2161-code146029335-apkpure.apk
"$DAILY_ADB" -s emulator-5554 install -r .runtime/downloads/youtube-20.10.41-x86_64-google-apis36-r07.apk
```

`-r` 用于同签名原位安装／更新。上述 YouTube 命令针对本次设备的原有签名；其他设备应先比较签名。VLC 首次使用通过系统提示授予读取媒体权限，本次未批量授予权限或清除应用数据。安装前后全包清单从 182 增至 185，仅新增三个目标包并更新 YouTube；其余 181 个包的版本不变，无包被删除，见环境对照（本地归档：`artifacts/resumebench-daily-apps-install-20260919/environment-after.json`）。

## 网络与已验证范围

本次设备的全局 HTTP 代理由原值 `null` 设置为 `10.0.2.2:7890`；依赖主机既有代理服务在端口 `7890` 运行，并可从模拟器访问。只修改了模拟器设置。复现或恢复命令如下：

```bash
"$DAILY_ADB" -s emulator-5554 shell settings put global http_proxy 10.0.2.2:7890
"$DAILY_ADB" -s emulator-5554 shell settings get global http_proxy
# 恢复本次安装前未配置全局代理的状态
"$DAILY_ADB" -s emulator-5554 shell settings delete global http_proxy
```

VLC 本地媒体检查可离线完成。Wikipedia、Spotify 和 YouTube 的在线内容需要网络可达；代理连通本身不代表账号、内容 API 或播放可用。

| 应用 | 已实际验证 | 当前边界 |
| --- | --- | --- |
| VLC | 本地音频播放进度推进、暂停；合成视频画面正常，进度从 1 秒推进到 17 秒 | 当前仅核验本地媒体，不代表所有格式或网络流均可用 |
| Wikipedia | 搜索 `Android operating system`、打开正文、保存并在 Saved 列表确认 | 不代表已完成正式任务及接管验收 |
| Spotify | 网络重试后进入 welcome 页面，登录入口正常 | 需要用户账号；`LoginActivity` 的安全窗口阻止 Appium 截图，未验证登录后页面或播放 |
| YouTube | `20.10.41` 启动、搜索、公开视频实际播放及暂停，截图与控件读取 | 未验证登录、收藏／播放列表和订阅；中间版本 `19.17.42` 的搜索 400 已在更新后解决 |

本次保留模拟器代理和固定安装版本。VLC、Wikipedia、YouTube 已具备所列功能的设备验证证据；Spotify 仍需测试账号。截图/XML 与未通过的历史尝试一并保存在本轮报告（本地归档：`artifacts/resumebench-daily-apps-install-20260919/REPORT.md`）中。
