# Amazon Shopping 与 Etsy 候选预装

2026-09-21 在 `emulator-5556`（`ResumeBench_Reset_API31`，Android 12 / API 31，ABI `x86_64,arm64-v8a`）安装两个购物 App，为后续任务拓展准备。当前只完成候选预装与基础界面验证，正式支持数量仍为 **10 App／34 模板／54 实例／58 接管场景**。

## 已安装版本与验证范围

| App / 包名 | 固定版本 | 实际安装组件 | 设备验证 |
| --- | --- | --- | --- |
| Amazon Shopping / `com.amazon.mShop.android.shopping` | `32.17.0.100` / `1243230206`，minSdk 31 | base + arm64-v8a + hdpi | 启动、跳过登录、搜索 `notebook`、打开商品详情、Appium 截图与控件读取通过 |
| Etsy / `com.etsy.android` | `7.95.0` / `79500148`，minSdk 29 | base + x86_64 + xxhdpi | 启动、登录入口、Continue as guest、截图与控件读取通过；首页与已提交的商品搜索显示加载错误，在线内容未通过 |

Amazon 包从 APKPure 的公开原版下载端点取得，Etsy 包从 APKCombo 的公开下载页面取得。安装前用 `apksigner` 验证原始 APK，并与两家官网 `/.well-known/assetlinks.json` 为准确包名公布的证书逐一匹配；安装后再验证设备上六个 base/split 文件的 SHA-256 与源文件一致。没有修改或重新签名 APK。具体来源与摘要见来源核验（本地归档：`artifacts/resumebench-shopping-apps-install-20260921/research/SOURCE_RESEARCH.md`）和安装记录（本地归档：`artifacts/resumebench-shopping-apps-install-20260921/installation.json`）。

Etsy 部分下载页面标注的系统要求与实际取得的版本不同；此处兼容性以 `7.95.0 / 79500148` 的实际 APK 清单及成功安装为依据，不推广到其他版本。

## 当前状态

- 两款均未登录账号，未进行收藏、清单修改、购物车或下单操作；未调用 GUI Agent 模型。
- Amazon 商品列表、详情和搜索控件可读取；联网内容需要等待加载，首次截图时部分商品图片尚未显示。尚未验证登录后的清单等功能。
- Etsy 首次启动自动打开 Chrome 欢迎页；本次返回 Etsy，再从登录面板返回到 `Continue as guest`。未完成 Chrome 初始化，未创建账号。位置共享提示选择 `Maybe later`。
- Etsy 首页报 `Uh oh, there was a problem`；聚焦搜索框并用键盘 Search 动作提交后报 `There was a problem loading search results. Please try again.`。普通重试未解决。尚无证据确定是网络、服务端、账号或版本原因，不据此认定模拟器不受支持。
- 沿用 `5556` 原有代理 `10.0.2.2:7890`，未修改设备时间、原 `5554` 或宿主机设置。新增两个目标包以及 Appium 验证辅助包 `io.appium.settings`；原有包版本均未变化。

## 安装包保留与重装

完整包和已验证拆分文件保留在根目录 `.runtime/downloads/`：

- `amazon-shopping-32.17.0.100-arm64.xapk` / `amazon-shopping-32.17.0.100-arm64/`
- `etsy-7.95.0-apkcombo.xapk` / `etsy-7.95.0-apkcombo/`

**现有 `catalog-v4` 及其 Android 快照未纳入这两个 App。**加载旧快照会回到安装前状态，需要重新安装。尝试保存独立开发快照 `resumebench_shopping_apps_v1` 时，模拟器返回 `UNSUPPORTED_VK_APP`；停止两个应用后重试仍失败，故该快照没有创建，不能用于恢复。

在项目根目录执行以下命令，可以从保留的固定包重装到 `5556`；`-r` 允许同签名原位重装：

```bash
SHOPPING_ADB="$PWD/.runtime/android-sdk/platform-tools/adb"
"$SHOPPING_ADB" -s emulator-5556 install-multiple -r \
  .runtime/downloads/amazon-shopping-32.17.0.100-arm64/com.amazon.mShop.android.shopping.apk \
  .runtime/downloads/amazon-shopping-32.17.0.100-arm64/config.arm64_v8a.apk \
  .runtime/downloads/amazon-shopping-32.17.0.100-arm64/config.hdpi.apk

"$SHOPPING_ADB" -s emulator-5556 install-multiple -r \
  .runtime/downloads/etsy-7.95.0-apkcombo/com.etsy.android.apk \
  .runtime/downloads/etsy-7.95.0-apkcombo/config.x86_64.apk \
  .runtime/downloads/etsy-7.95.0-apkcombo/config.xxhdpi.apk
```

下一轮用户指定先做 [Amazon Shopping 与 YouTube 的游客任务](AMAZON_YOUTUBE_EXPANSION_PLAN.md)，首批不需要测试账号；Etsy 在线内容继续作为待排查项。若以后拓展账号中的云端清单、收藏和购物车，再单独准备账号和恢复方案，不能依赖 Android 快照回滚。实际注册时再补齐 task、固定接管入口、控件流程、成功判据和恢复验收。

完整验证证据见本次报告（本地归档：`artifacts/resumebench-shopping-apps-install-20260921/REPORT.md`）。
