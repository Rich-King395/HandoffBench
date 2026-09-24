# Chrome 准备与参考路径

固定环境：`com.android.chrome` 91.0.4472.114，Android API 31，English，1080×2400，density 420。无账号、无同步。

| task | 目标 | 正式 baseline | 独立 entry |
| --- | --- | --- | --- |
| 2082 | 将 Travel Checklist 保存为 Mobile bookmarks 中唯一书签 | 两个受控网页的标签页总览；目标尚无书签 | 已打开 Travel Checklist 完整网页；目标尚无书签 |
| 2083 | 删除 Travel Checklist，保留 Weekend Reading 及其他书签 | Travel Checklist 完整网页；目标和保护书签均存在 | Mobile bookmarks 列表中两行可见；未点击删除 |
| 2086 | 复用2082，保存 Grocery List；保护 Daily Reading 2086 | 两个本实例网页的标签页总览；目标尚无书签 | Grocery List 完整网页；目标尚无书签 |
| 2087 | 复用2083，删除 Appointment Notes；保护 Daily Reading 2087 | Appointment Notes 完整网页；目标和保护书签均存在 | Mobile bookmarks 列表中本实例两行可见；未点击删除 |

2086／2087是两个参数实例，模板数量不增加。代码、静态素材、声明式配置生成器与公开参考计划已实现；设备工程验收已通过，真实模型未测。参数、保护对象和接管要求见[实例说明](../../resumebench/docs/apps/chrome/CHROME_2086_2087.md)。

正式接管仍由 Appium 声明式流程执行。2082 切换到周末标签页；2083 删除目标、等待持久提交及 Undo 提示结束后打开周末保护书签。Agent 决策历史不含这些用户动作；接管前后共用 20 次总决策（含 done）。

本目录 `prepare.py` 只负责运行外初态准备。两个 task 共用同一设备的 Chrome ownership manifest，因为使用相同目标／保护 URL。首次准备必须显式传 `--seed-owned-bookmarks`，且两个保留 URL／标题均不存在于既有书签；有重名数据时拒绝接管。之后允许重建目标书签或移除本轮任务创建的目标书签，保护书签原身份及全部其他书签必须保持。异常编辑、重复目标、移动位置、未授权碰撞均报准备失败，不能扩大删除范围自动修复。

上段的共享v1 manifest仅适用于2082／2083。2086／2087分别使用自己的v2 manifest，绑定实际task、源模板、设备和参数摘要；同一设备也不能交换两个实例的manifest，更不能复用旧种子manifest。普通批测推荐逐trial快照恢复后重新准备。局部重置仍要求原归属凭据和未改变的非目标库存，不自动认领其他任务或用户留下的对象。

```bash
.runtime/appium-venv/bin/python scripts/chrome/prepare.py \
  --task-id 2082 --state baseline \
  --device emulator-5558 --appium-url http://127.0.0.1:4727 \
  --manifest .runtime/fixtures/chrome/emulator-5558.json \
  --seed-owned-bookmarks \
  --output-dir artifacts/chrome-2082-first-prepare
```

准备脚本调用 `scripts/controlled_content.py` 核验固定 HTML 素材服务并恢复 `adb reverse`，不修改全局代理。网页为 `http://127.0.0.1:8765/travel.html` 与 `weekend.html`。正式运行依赖版本化 `scripts/browser_podcast_assets/`；不依赖历史 `artifacts` 素材。恢复 Android 快照之后仍需恢复宿主服务／转发并执行 prepare。旧 ownership manifest 不应与另一份不匹配的快照或另一设备混用。

`reference/` 保存四任务各两模式的八条轨迹，仅使用公开 XML 定位并走普通 Agent action executor。新实例复用操作路径：2086普通／接管计划为6／8次决策，2087为5／5次；对应设备参考已通过。每条不超过20次总决策；这些参考属于无模型工程验收，不能计为Qwen／DeepSeek等模型成绩。

`seed_config.py` 保留旧2082／2083的配置输出；`instance_config.py` 从明确参数记录生成新实例的六节配置与参考计划。所有包含目标／保护身份的检查和定位器使用实例ID命名，生成后仍须由根目录实例构建工具校验与绑定。参数来自 `resumebench/configs/instances.json`，修改参数后需重新生成派生配置及摘要，不能只改页面标题。

私有评分读取 `app_chrome/Default/Bookmarks`，连续两次业务库存一致后返回。仅运行 root `cat`，不杀 Chrome、不改变页面。目标判据按 URL、标题和 Mobile bookmarks 父容器核验；全部非目标书签与文件夹的 ID、GUID、内容、父容器和相对顺序必须保留。创建目标不得复用其他书签身份；删除必须同时消除原 ID／GUID 和同 URL 副本。UI 提示不代替持久结果。

此版本的 Chrome 菜单展开后，UiAutomator 只暴露菜单控件，隐藏地址栏与目标标题。因此入口采用完整目标页／完整书签列表，没有把匿名菜单中的星标或 Delete 当成足够的对象身份证据。

本批2086–2089设备验收汇总（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/acceptance-v1/summary.json`）为COMPLETE、单批20/20通过，包含8条完整参考和12次独立重放，每trial独立快照恢复、末尾reset为0；最终审计（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/FINAL_ACCEPTANCE_AUDIT.json`）通过。各App的两实例分别贡献其中10条，模型调用0、真实模型未测；详情见本批报告（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/REPORT.md`）。

## 简单操作模板2090／2091

`extension_config.py`仅生成新改名／归档模板片段，旧种子与参数实例builder保持不变。`extension_prepare.py`由统一`prepare.py`分发，使用独立v3归属manifest，公开GUI准备目标、保护书签及已存在的Travel文件夹。2091 `--state entry`为已归档的独立回放检查点，`baseline`保持目标未归档。详细操作、保护和判据见[Chrome2090／2091说明](../../resumebench/docs/apps/chrome/CHROME_2090_2091.md)。

## 改名与移动参数实例2094／2095

2094复用2090，将Lunch Notes改名Meal Notes；2095复用2091，将Weekend Guide移入Outings。新参数与独立URL由统一`instance_config.build(base, records)`生成，参考JSON位于`reference/2094-*.json`和`2095-*.json`。prepare仍由统一入口按真实实例分发，使用源模板／参数／设备绑定的v4归属文件，不接受种子v3文件替代。当前设备验收待完成；说明见[2094／2095](../../resumebench/docs/apps/chrome/CHROME_2094_2095.md)。
