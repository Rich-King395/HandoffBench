# ReadEra / Google Translate 候选应用准备

> 历史安装阶段记录：以下规模和限制描述对应任务注册前。当前2098–2101已注册并通过20/20设备工程验收，最新配置、独立离线基线和命令见[实施指南](READING_TRANSLATION_SEEDS.md)。


核对日期：2026-09-23。两款 App 已安装在 **emulator-5558 / ResumeBench_Online_API31 / Android 12（API31）**，均未登录帐号。ReadEra 本地阅读与收藏通过；Google Translate 原生 x86_64 版的离线文字翻译和本地短语收藏通过，**在线翻译仍返回 HTTP 400，尚未解决**。

**后续方向已确定：** Translate只围绕离线功能扩展；ReadEra和Translate各两个种子候选及用户接管见[首批任务计划](READING_TRANSLATION_TASK_PLAN.md)。在线问题保留为安装阶段限制，不作为这批离线任务的前置修复目标。

这是安装与功能准备，不是正式任务验收。当前正式规模仍为 **14 App / 50 模板 / 98 实例 / 102 接管场景**，本轮模型调用为 0。没有修改任务配置、旧基线准入范围或其它模拟器。

## 安装版本与来源

| App | 包名 | 最终版本 / code | 已验证来源与架构 |
| --- | --- | --- | --- |
| ReadEra | `org.readera` | `26.05.20+2300` / `2300` | [官网 APK](https://readera.org/dl/readera-free-2300.apk)，多架构，设备实际使用 x86_64 |
| Google Translate | `com.google.android.apps.translate` | `10.36.61.982514042.1-release` / `700998244` | [APKCombo 原始安装包](https://apkcombo.com/google-translate/com.google.android.apps.translate/download/apk)，原生 x86_64；Google 原签名与[官方声明](https://translate.google.com/.well-known/assetlinks.json)匹配 |

两包均通过 API31 APK 签名验证，设备已安装 base.apk 的 SHA256 与本地包一致。保留路径：

```text
.runtime/downloads/readera-26.05.20-code2300-official.apk
.runtime/downloads/google-translate-10.36.61.982514042.1-x86_64-apkcombo.apk
```

ReadEra SHA256：`536b632be150a6c61fd42584c8f37e5f0a2e1c9b115e4d7dfb183840ec1ddf57`。

Translate SHA256：`5c76cc0d99ebeec9eb9ccc0f15d45fb51f3c3af255aaa38746d70cd68ef47700`。

Translate 最初下载到 ARM64 包，界面可启动、语言包能下载，但离线翻译发生原生 SIGSEGV，且日志显示 ARM64 进程无法加载 GMS 的 x86_64 Cronet 库。最终已用同版本的原生 x86_64 包替换，失败证据保留；后续重装使用上面的 x86_64 包。

## 已完成的配置与检查

**ReadEra** 使用系统文件选择器（SAF）授权专用目录 `/sdcard/Download/ResumeBenchReadEra/`，未授予“管理所有文件”。目录内只有本轮生成的两份原创材料：

- `ResumeBench Reading Sample.pdf`：3 页，已验证导入、正文渲染、跳页，以及冷启动后页码指示器仍为 `2 of 3`。PDF 为连续滚动，不能将该结果解释为精确恢复到第 2 页页首。
- `ResumeBench Weekend Guide.epub`：2 章（Weekend Reading、Trail Walk），已验证导入、目录、第二章跳转与正文渲染。

两份文件已核对设备 SHA256。书库在冷启动及开发快照恢复后仍保留两书；收藏添加、取消已验证，最后两书均未收藏。正式任务可优先考虑收藏指定书籍、加入待读列表等短流程。正文主要由阅读画布绘制，不完整暴露在 XML 中，后续页码任务需要独立标定评分证据。

**Google Translate** 保留英文界面、免登录状态，已下载西班牙语、简体中文离线包，验证英语到这两种语言的离线翻译；最后默认 `English → Chinese (Simplified)`。断网检查均确认 `Active default network: none`，输入未在线翻译过的新句子：

| 检查 | 观察结果 |
| --- | --- |
| 英译西班牙语 | `The train leaves at noon.` → `El tren sale al mediodía.` |
| 英译简体中文 | `Please open the window.` → `请打开窗户。` |
| 快照恢复后再用新句子 | `The bus arrives in five minutes.` → `巴士在五分钟内到达。` |

三次均显示 `Offline translation`。未登录状态下，保存译文到短语收藏、冷启动后读取、取消收藏通过；测试收藏最后已移除。历史中可能保留本轮合成测试句子，不能把预装现场直接当作所有未来任务的空初态。

冷启动时会再次出现 `Back up your translation history` 提示，点击 **Cancel** 可继续免登录使用。后续 prepare 需要识别此提示。相机、语音、云同步未测试，也未为这些功能授予权限。

在线翻译在原生版仍返回 HTTP400；已核对 Google 响应时间与宿主机／设备时间，没有明显偏差。日志提示 GMS 22.50.14 低于客户端要求，但尚未证明这是 HTTP400 的唯一原因。本轮没有更新共享 GMS 或修改代理。联网时 App 可能优先请求线上翻译，**不能假定下载了语言包就会在 HTTP400 后自动离线回退**；目前已验收的翻译路径需要明确的断网条件。

## 开发快照与使用

已新建候选快照 **`resumebench_readera_translate_setup_v1`**，保存在 `.runtime/avd/ResumeBench_Online_API31.avd/snapshots/`。保存后实际重载 1 次：ADB 最初保持 offline，经仅针对 `emulator-5558` 的 `adb reconnect` 恢复后，书库和离线翻译复查通过。此结果是带目标设备重连的开发复查，**尚不是无人值守恢复验收，也没有对应的正式 `--environment-baseline` manifest**。

快照保存及最终留现场时均为飞行模式关闭、Wi-Fi／移动数据开启、既有代理 `10.0.2.2:7890`。测试时的断网设置已恢复，帐号数为 0。旧公共快照不含这两款新 App；加载旧快照后它们会回到旧状态，后续任务注册应创建独立的恢复基线，不能原位扩大旧 manifest。

当前已安装现场可从终端打开应用（在项目根目录执行，勿与占用同一设备的实验并行操作）：

```bash
.runtime/android-sdk/platform-tools/adb -s emulator-5558 shell am start -W \
  -n org.readera/com.readera.MainActivity

.runtime/android-sdk/platform-tools/adb -s emulator-5558 shell am start -W \
  -n com.google.android.apps.translate/com.google.android.apps.translate.TranslateActivity
```

后续进入任务扩展时，沿用声明式控件流程、任务专属接管、共享 20 次决策预算；另行补齐 prepare、初态／成功判据、恢复配方及工程验收。这两款 App 暂无可传入 `--tasks` 的正式任务 ID。

原始安装包核验、截图/XML、原创文件生成器、动作日志、失败尝试及快照恢复记录见本轮报告（本地归档：`artifacts/resumebench-readera-translate-setup-20260923/REPORT.md`）。这些 artifact 是准备证据，不是正式任务运行依赖。
