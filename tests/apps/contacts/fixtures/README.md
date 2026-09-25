# Contacts 参数实例测试输入

`operation-instance-records.json` 是 2026-09-24 第一批参数扩展中任务 2124、2125 的合成配置输入，供离线契约、渲染与准备流程测试使用。姓名、号码、邮箱、事件名称和时间均为测试参数；不是真实用户数据，也不是设备 Provider 导出。

来源：本仓库维护的实例定义及 `resumebench/docs/guides/EXISTING_APP_TASK_PLAN.md` 中的第一批扩展约定。测试仅加载这份维护副本，不依赖历史实验目录。修改参数时需同步核对正式实例记录并更新下列内容哈希。

| 文件 | SHA-256 |
| --- | --- |
| `operation-instance-records.json` | `6fe8ba3bfed0e7449e2449d07470e6566154003d24da188ea31c267f44cc1da5` |

`create-local-account-prompt.xml` 来源于 2026-09-24、Android API 31 / Contacts 1.7.33、专用 emulator-5556 的首次创建联系人提示。只包含公共账号说明和 CANCEL / ADD ACCOUNT 按钮，无账号标识或联系人数据；用来核对参考轨迹选择本地 Device、不会打开登录。

| 文件 | SHA-256 |
| --- | --- |
| `create-local-account-prompt.xml` | `a0064eb040ef2efa99b066f83a18c5b54a33240afe8aa04f5eb8b1733b2d89d1` |

`phone-selection-{active-window,all-windows}.xml` 来自 2026-09-24 同一专用模拟器的 Morgan 合成联系人编辑页面：屏幕浮动工具条的 Select all 不在 active-window XML 中，但在显式 all-windows 捕获中。两份公共 UI 录制用于检验观察范围对工具条定位的影响，不含真实账号或联系人。

| 文件 | SHA-256 |
| --- | --- |
| `phone-selection-active-window.xml` | `48b81fa42a7d1f2cc86466599584da3ce697fd1998fac898b3b8290487bb7ceb` |
| `phone-selection-all-windows.xml` | `d4e7427c80627d9a4f1b7fa39919f124adea6615dd168f5343b14dce82d3d330` |

`email-full-selection.xml` 是同日 Morgan 合成联系人邮箱编辑的公开 UI：长按后 Android 智能选择已覆盖完整邮箱，selection-start=0、selection-end=22，工具条不再列出 Select all。用来检查无坐标替换前的完整选区守卫。

| 文件 | SHA-256 |
| --- | --- |
| `email-full-selection.xml` | `787ed077fb6d521b6f2691258014caeaae188a5d89142286d05aab737091d3c9` |
