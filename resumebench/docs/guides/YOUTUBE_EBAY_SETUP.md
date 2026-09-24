# YouTube 与 eBay 候选配置

2026-09-21 在 `emulator-5556`（Android 12 / API 31，ABI `x86_64,arm64-v8a`，420 dpi）完成 YouTube 原位更新和 eBay 安装，并通过游客在线操作验证。两款仍是候选 App；正式注册数量保持 **10 App／34 模板／54 实例／58 接管场景**，本轮模型调用为 **0**。

## 固定版本与已验收范围

| App / 包名 | 固定版本与安装组件 | 本轮设备验收 |
| --- | --- | --- |
| YouTube / `com.google.android.youtube` | `20.10.41` / `1553337840`；x86_64 单 APK，minSdk 26；由系统版 `16.25.39` 同签名原位更新 | 游客搜索 `Big Buck Bunny Blender`，打开官方 Blender 短片，视频画面与进度推进、暂停通过；Autoplay 已关闭 |
| eBay / `com.ebay.mobile` | `6.273.0.1` / `6273001`；base + arm64-v8a + xxhdpi + en，minSdk 31 | 游客搜索 `notebook`、选择 `Lowest Price + Shipping`、打开 Lenovo Chromebook 商品详情通过；恢复旧时钟后冷启动并搜索 `water bottle` 通过；首次网络注册异常仍需独立复现 |

YouTube APK 从 Google 官方 Google APIs API 36 revision 7 镜像中只读提取，未更换模拟器系统镜像。其 API 31 签名证书与 `5556` 系统包一致；来源与提取核验（本地归档：`artifacts/resumebench-daily-apps-install-20260919/packages/youtube-source-research.md`）以文末取得 `20.10.41` 的记录为准，本轮证书与版本记录（本地归档：`artifacts/resumebench-youtube-ebay-setup-20260921/packages/youtube-verified.json`）保存了安装前后源包信息。

eBay 原始分包来自 APKPure 公开端点，全部 13 个下载分包均通过签名检查，证书与 eBay 官网 `assetlinks.json` 中精确包名 `com.ebay.mobile` 的声明匹配；本轮实际只安装表中的四个分包。见来源核验（本地归档：`artifacts/resumebench-youtube-ebay-setup-20260921/research/ebay-research.md`）与逐包核验（本地归档：`artifacts/resumebench-youtube-ebay-setup-20260921/research/ebay-apk-verification.json`）。没有修改或重新签名 APK。

安装审计（本地归档：`artifacts/resumebench-youtube-ebay-setup-20260921/installation.json`）确认设备上的五个安装文件与固定源包 SHA-256 全部一致；包清单仅新增 eBay、更新 YouTube，无其他包变化或删除。

## 操作证据与限制

- YouTube 打开 `Big Buck Bunny 60fps 4K - Official Blender Foundation Short Film` 后，播放进度由 `1:20` 推进到 `1:56`，暂停后控件显示 `Play video`，`media_session` 状态由 `3` 变为 `2`。见播放控件（本地归档：`artifacts/resumebench-youtube-ebay-setup-20260921/screens/youtube-player-controls.png`）、暂停画面（本地归档：`artifacts/resumebench-youtube-ebay-setup-20260921/screens/youtube-paused.png`）及暂停状态（本地归档：`artifacts/resumebench-youtube-ebay-setup-20260921/youtube-media-paused.txt`）。
- eBay 首次提示 `No network found`，日志记录 `deviceRegistration_failure`、`Invalid Request`、`errorId=485430`。设备测试时钟比真实时间约慢 29 小时；一次临时校时并重启 eBay 后首页加载，但临时脚本在界面尚未稳定时查找元素得到 HTTP 404，**该次没有提交搜索**，且 `finally` 已恢复原测试时钟。见校时记录（本地归档：`artifacts/resumebench-youtube-ebay-setup-20260921/clock-probe.json`）。
- 恢复旧测试时钟后，再次点击 `notebook` 最近搜索，结果、排序和详情均成功。见搜索结果（本地归档：`artifacts/resumebench-youtube-ebay-setup-20260921/screens/ebay-search-restored.png`）、排序结果（本地归档：`artifacts/resumebench-youtube-ebay-setup-20260921/screens/ebay-sorted.png`）与商品详情（本地归档：`artifacts/resumebench-youtube-ebay-setup-20260921/screens/ebay-product-detail.png`）。这不能证明时钟是初次错误的唯一原因；全新安装后的首次注册稳定性尚未独立复现。
- 同一已初始化状态下，再强制停止并冷启动 eBay，搜索新词 `water bottle`，返回 `200,000+ results` 和商品标题。见冷启动首页（本地归档：`artifacts/resumebench-youtube-ebay-setup-20260921/screens/ebay-cold-home.png`）及新词搜索（本地归档：`artifacts/resumebench-youtube-ebay-setup-20260921/screens/ebay-cold-search.png`）。这一复测在恢复的旧测试时钟下完成，不等同于干净初始状态的设备注册验收。
- 两款均未登录账号；eBay 未收藏、加购、出价或购买。本轮未修改 `5554`、宿主机、代理或已验收 `catalog-v4`。临时取证脚本 `probe.py` 不属于正式 runtime，也不是已注册任务或模型参考执行。

## 保留安装包与恢复方法

本轮没有新快照。此前保存开发快照遇到 Vulkan `UNSUPPORTED_VK_APP`，本轮未重试。**载入旧快照会移除 eBay 并恢复 YouTube 旧版**，需用保留的固定 APK 重装，再检查在线行为。

在项目根目录执行：

```bash
VIDEO_SHOP_ADB="$PWD/.runtime/android-sdk/platform-tools/adb"
"$VIDEO_SHOP_ADB" -s emulator-5556 install -r \
  .runtime/downloads/youtube-20.10.41-x86_64-google-apis36-r07.apk

"$VIDEO_SHOP_ADB" -s emulator-5556 install-multiple -r \
  .runtime/downloads/ebay-6.273.0.1-apkpure/com.ebay.mobile.apk \
  .runtime/downloads/ebay-6.273.0.1-apkpure/config.arm64_v8a.apk \
  .runtime/downloads/ebay-6.273.0.1-apkpure/config.xxhdpi.apk \
  .runtime/downloads/ebay-6.273.0.1-apkpure/config.en.apk

"$VIDEO_SHOP_ADB" -s emulator-5556 shell am start -W \
  -a android.intent.action.MAIN -c android.intent.category.LAUNCHER \
  -p com.google.android.youtube

"$VIDEO_SHOP_ADB" -s emulator-5556 shell am start -W \
  -n com.ebay.mobile/com.ebay.mobile.home.impl.main.MainActivity
```

YouTube 使用标准 MAIN/LAUNCHER 入口。早期硬编码 `Shell$HomeActivity` 的调用存在引用失误，`youtube-first-launch` 截图实际为桌面，不作为启动或播放通过证据。eBay 使用上面的显式主 Activity。

后续正式注册仍需补齐任务、固定接管入口、成功判据和恢复验收；登录及账号内状态另行准备。完整证据见本轮报告（本地归档：`artifacts/resumebench-youtube-ebay-setup-20260921/REPORT.md`）、安装审计（本地归档：`artifacts/resumebench-youtube-ebay-setup-20260921/installation.json`）与收尾记录（本地归档：`artifacts/resumebench-youtube-ebay-setup-20260921/completion.json`）。
