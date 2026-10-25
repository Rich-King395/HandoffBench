# YouTube 与 eBay 候选配置

2026-09-21 在 `emulator-5556`（Android 12 / API 31，ABI `x86_64,arm64-v8a`，420 dpi）完成 YouTube 原位更新和 eBay 安装，并通过游客在线操作验证。两款仍是候选 App；正式注册数量保持 **10 App／34 模板／54 实例／58 接管场景**，本轮模型调用为 **0**。

## 固定版本与已验收范围

| App / 包名 | 固定版本与安装组件 | 本轮设备验收 |
| --- | --- | --- |
| YouTube / `com.google.android.youtube` | `20.10.41` / `1553337840`；x86_64 单 APK，minSdk 26；由系统版 `16.25.39` 同签名原位更新 | 游客搜索 `Big Buck Bunny Blender`，打开官方 Blender 短片，视频画面与进度推进、暂停通过；Autoplay 已关闭 |
| eBay / `com.ebay.mobile` | `6.273.0.1` / `6273001`；base + arm64-v8a + xxhdpi + en，minSdk 31 | 游客搜索 `notebook`、选择 `Lowest Price + Shipping`、打开 Lenovo Chromebook 商品详情通过；恢复旧时钟后冷启动并搜索 `water bottle` 通过；首次网络注册异常仍需独立复现 |

## 操作证据与限制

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
