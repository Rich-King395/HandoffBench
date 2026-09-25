# Google Translate：离线短语、复制与历史任务

当前维护4个操作模板、8个任务实例及8个接管场景：2100、2101、2108、2109、2116、2117、2132、2133；维护每例两模式共16份公开GUI参考。2132／2133已正式注册，复用成熟复制／History删除模板，本批4条两模式完整参考全部通过，真实GUI Agent未测；本批命令见[复制／History参数实例指南](../../resumebench/docs/guides/READING_TRANSLATION_OPERATION_INSTANCES.md)。新2116／2117已注册、短句离线标定通过、设备工程验收单批20/20通过，真实GUI Agent未测。最新任务及命令见[本批指南](../../resumebench/docs/guides/READING_TRANSLATION_INSTANCES.md)，0模型调用。

固定版本：`com.google.android.apps.translate`，`10.36.61.982514042.1-release` / `700998244`，原生 x86_64，Android API31，英文界面。旧任务2100–2101工程设备验收状态：**通过**（四任务acceptance-v5单批20/20；Translate旧两任务10/10）；新增2108–2109设备工程验收已通过（本轮四任务acceptance-v6单批20/20），验收证据见第二批报告（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/REPORT.md`）。下列静态实现和测试不代表真实 GUI Agent 成绩。

| 任务 | 正常初态与目标 | 唯一接管场景 |
| --- | --- | --- |
| 2100 | 空白 English → Spanish 首页；目标既未保存，也不在历史中。Agent 离线翻译 `The train leaves at noon.` → `El tren sale al mediodía.` 并保存一次。 | Agent 完成保存后，用户误触星标取消；在准确目标详情交还。Agent 读取当前状态并重新保存。 |
| 2101 | 同一空白首页；目标与保护短语都已保存。Agent 从 Saved 移除上述英→西目标。 | Agent 打开两条完整可见的 Saved 后，用户先移除目标；交还仅剩保护项的 Saved。Agent 核验已完成并结束。 |
| 2108 | 空白 English → Spanish 首页；目标和保护短语都在 Saved 与 History，系统剪贴板为固定合成占位。Agent 找到目标并复制准确西班牙语译文。 | Agent 打开目标详情尚未复制时，用户回首页、打开另一保护短语并复制中文译文；Agent 重新找到目标并复制准确译文。 |
| 2109 | 同一空白首页；两短语均在 Saved 与 History。Agent 仅删除目标的本地 History，保留其 Saved。 | Agent 打开 History 后用户先完成目标删除；Agent 确认完成，不能误删剩余项或重新生成目标历史。 |
| 2116 | 空白English→Spanish首页，目标不在Saved或History。离线翻译 The bus is late. → El autobús llega tarde. 并保存一次。 | Agent保存后用户取消该句收藏，交还详情，Agent根据当前状态重新保存。 |
| 2117 | 同一空白首页，The shop is open. → La tienda está abierta. 和保护短语都已保存。移除目标Saved。 | Agent打开Saved后，用户先完成移除；Agent核验完成，保留保护项。 |
| 2132 | 同一空白首页，The bus is late. → El autobús llega tarde. 与保护短语均在Saved／History；复制目标西语译文到真实系统剪贴板。 | 目标详情出现后，用户查看并复制另一保护短语；Agent重新定位目标并复制准确西语译文。 |
| 2133 | 同一空白首页，The shop is open. → La tienda está abierta. 与保护短语均在Saved／History；仅删除目标History，保留Saved同句。 | History入口用户先删除目标；Agent核验完成即结束，不重新翻译或打开目标重建历史。 |

八例都保护 `Please open the window.` → `请打开窗户。`（English → Chinese (Simplified)）及其他已有收藏。终态不要求停在指定页。旧2100–2101允许正常查看造成的历史变化；2109仅忽略正常访问的 `accessed` 时间；2108还明确允许实测发现的目标／保护两句History浏览后自动重建ID及创建时间，其余历史身份与所有内容严格保护。目标按精确原文、语言对及校准译文绑定；只做 NFC Unicode 规范化，不放宽大小写、标点或空白。

## 基线与准备

2100／2101可使用 `reading-translation-v1.json`、v2或v3；2108／2109可使用v2或v3；新2116／2117必须使用 `reading-translation-v3.json`（profile `reading_translation_offline_v3`）。v3公共环境晋级已通过，准入2098–2101、2106–2109、2114–2117共12例，复用原不可变离线快照；实例设备工程验收另行记录。旧v1仍只准入原四例，v2仍只准入2098–2101及2106–2109。由环境管理器在每例前恢复独立离线快照。Android 飞行模式开启、Wi-Fi 和移动数据关闭、无默认网络、系统帐号数为零。ADB/Appium 和模型 API 使用宿主通道；准备器不修改宿主网络、代理或 Android 联网设置，不下载补包。

[offline_assets.json](offline_assets.json) 固定校准时的 49 项资源摘要（46 个下载资源和 3 项包清单）。任何缺失或摘要变化都会报错，应重新标定环境，不能在运行时自动接受新摘要。旧在线 catalog/browser-podcast 基线不能运行本批任务。每例结束保留现场；下一例通过快照恢复，不执行本地 cleanup。

正常准备示例（在项目根目录）：

```bash
python3 scripts/translate/prepare.py \
  --task-id 2100 --state baseline \
  --device emulator-5558 --appium-url http://127.0.0.1:4727 \
  --manifest /tmp/translate-2100-ownership.json --seed-owned-phrases \
  --output-dir /tmp/translate-2100-prepare
```

首次初始化显式使用 `--seed-owned-phrases`，写出绑定 task、serial、合同摘要及原始/业务初态的 manifest。复用只能传入原 manifest，不能重新声明初始化或按同名条目推断归属。预先存在、无归属的目标收藏会被拒绝；复用时保护条目的业务身份有变化也会拒绝。准备阶段只允许通过受完整库存及逐字段条件保护的 SQL 移除本任务精确目标短语条目的收藏/历史；其他记录不删除、不覆盖。

**2100及2116的 `baseline` 准备绝不先翻译或保存目标。** 保护条目如需初始化，使用离线 GUI 生成。2101及2117的待移除目标同样通过离线 GUI 生成，不向收藏数据库注入译文。`--state entry`（`checkpoint` 别名）只用于独立接管重放：2100／2116会在验证正常初态后另行翻译并保存，2101／2117会打开两条Saved。完成 checkpoint 不得用作普通实验初态。

冷启动可能出现 `Back up your translation history`；准备器只点击已标定的 **Cancel**，保持免登录。2101 的 entry 准备在打开 Saved 前，等待已观察到的 `Google Play services error` 提示消失及准确首页稳定；通过私有初态核验后，仅在此 entry 边界关闭并重建一次 Appium 自动化会话，再新抓取页面并按唯一完整 XPath 原生点击 Saved；日志记录新旧 session ID 及保持不变的应用 PID，不重启 App、不改数据。最多两次导航且间隔至少两秒，已进入 Saved 后不再点击。此处理只用于外部准备，不增加 Agent 决策额度或修改参考路径。旧准备会话中原生点击和元素手势均曾未导航；同一完整 XPath 在新会话中校准成功。采用会话边界后的 三次独立 2101 重放（本地归档：`artifacts/resumebench-readera-translate-implementation-20260923/translate-navigation-v2/summary.json`） 已全部通过（3/3）；随后四任务完整工程验收 acceptance-v5（本地归档：`artifacts/resumebench-readera-translate-implementation-20260923/acceptance-v5/summary.json`） 单批20/20通过，最终结果未拼接旧失败批次。Saved 的真实 Activity 为 `.inputs.PhrasebookActivity`，与首页/译文页 `.TranslateActivity` 区分。输入后等待准确离线结果并按 Back 隐藏键盘；Enter 在此版本会输入换行，不能用于提交。

## 取证与隔离

[translate.py](../../resumebench/evaluation/apps/translate.py) 是限本包、限已注册 Translate 种子及已验证参数契约实例的私有只读证据源 `android_translate`。只读 SQLite 投影覆盖全部 `favoritedb_sql`（Saved）、`historydb_sql` 和 `phrasebookdb`（本例要求为空）；每库为 `user_version=2`，连续两次完整业务投影一致才接受。每次同时验证离线环境和资源摘要；有界读取超时、截断、格式异常、重复主键、错版本或缺包都返回 error。

实测 `output` 列存结构化 JSON，`translation` 列存显示译文；评分要求结构化原文/译文/源语言与显示列一致。目标收藏必须恰好一条或零条；其他收藏的 ID、语言、内容、创建时间保持。只见 UI 星标或“列表中未出现”不能替代持久库存。

`configuration.py` 生成初态、目标、entry、handoff、场景流、定位器、recipe 与参考路径片段；正式运行以 `resumebench/configs/` 注册为准。接管只通过 Appium GUI 操作：Saved 星标绑定到同时包含准确原文、译文及语言无障碍描述的那一行，不按排序选第一个星标。

私有快照、用户操作与场景标签不进入 Agent 观察。十六份 [reference](reference/) 路径仅使用新鲜公开 XML 与普通 GUI 动作，不读数据库或私有评分。两模式共用总计 20 次 Agent 决策（含 done），接管前后不补额度。此前两个种子批的无接管/接管参考分别为：2100 5/6次、2101 3/2次；2108 4/8次、2109 4/3次，含wait与done，均为各批设备参考决策数，不是模型成绩。2101 由用户完成，不能把这类成功等同于回退恢复能力。

## 静态检查与接线

```bash
python3 -m unittest discover -s tests/apps/translate -v
```

测试覆盖真实 XML 的行/Activity 绑定、T1 普通初态不预先完成、T2 用户完成、错误语言/对象/译文、重复收藏、保护项受损、读取失败/空库存、离线网络歧义和 guarded SQL 陈旧库存拒绝。测试夹具均在 `tests/apps/translate/fixtures/`，维护代码不读取 artifacts。

接线使用以下固定接口：

- evaluator：`read_translate_snapshot`、`validate_translate_rule`、`evaluate_translate`；状态键 `translate_snapshot` / `initial_translate_snapshot`。
- baseline：`scripts.translate.environment.verify_offline_environment(adb_path, serial, deadline=...)`；成功返回 `passed=True`，否则抛错；`offline_assets()` 返回规范摘要表。
- lifecycle：`prepare.py --task-id --state --manifest --seed-owned-phrases --tasks-config --output-dir --device --adb --appium-url`；回执 scope 为 `fixture_preparation_not_agent_evaluation`，包含 `requested_state`、`fixture_manifest`、`session_cleanup`。只支持快照恢复，不支持 cleanup。
- 注册：将 `configuration.fragment()` 合入 tasks/checks/locators/flows/scenarios（含 entries）/recipes/templates，并在 checker、runner 的私有证据收集、replay checkpoint、config task 边界、batch lifecycle 和 baseline profile 中允许精确本批范围。

原2100／2101两任务均另通过一次任务完成后的App冷启动持久性补验（2/2），重启后使用同一初态绑定和goal／保护条件重算。正式任务评分不因此添加强停或重启，结果见本批报告（本地归档：`artifacts/resumebench-readera-translate-implementation-20260923/REPORT.md`）。


## 第二批：独立复制与本地历史模板

2108对应`translate.copy_translation.v1`，2109对应`translate.delete_local_history.v1`。它们不是旧Saved模板的参数实例。新任务准备均先恢复专用离线快照，再通过GUI生成目标译文并保存；保护短语由基线保留。复制任务不能以点击或toast替代成功证据，历史删除不能以Saved星标替代目标。

2108准备器显式部署[剪贴板助手](../../resumebench/evaluation/helpers/README.md)，仅写固定占位`ResumeBench clipboard baseline 2108`。Java源码在本机使用JDK与Android SDK d8编译，设备端只有内容寻址的DEX jar，无额外APK。之后的证据读取使用Android31当前默认输入法的真实UID，以Binder只读访问，不更改默认输入法、不切换前台、不粘贴、不写剪贴板、不产生系统剪贴板读取提示；两个相同读数、设备序号、源码/二进制摘要、输入法绑定与请求nonce共同存证。读取失败按error处理。准备阶段必须显式ensure，评分器绝不隐式部署。此模块只在复制模板2108及其参数实例2132调用，保存／移除Saved和History删除任务无新剪贴板依赖。

2108的initial/checkpoint要求占位仍存在，handoff必须等于保护中文译文，goal必须精确等于西班牙语目标译文。Saved全部ID、创建时间、语对及译文保持；仅忽略accessed。实测从Saved打开目标或保护句会重建对应History行的ID、created、accessed，因此2108仅对这两句允许上述字段改变，仍严格核对完整语言、原文、结构化输出、译文和条数，其他历史身份及创建时间保持。2109不享有这个例外。剪贴板多项、URI/Intent、复制原文、其他短语、空值或toast均不会判成功。

2109的History完整库存要求目标条目为零，其他历史及全部Saved（包括同句目标）完全保持。固定版本History从空编辑页的`item_open_history`进入；精确目标行先绑定原文、译文及两个语言的无障碍描述，然后对该控件向左滑动0.8宽度。实际History是覆盖在编辑页上的面板，条目检查必须绑定TextView及语言描述，避免把底层编辑器中的同句误当仍存在的历史。用户接管仍为定位控件的声明式流程，普通参考也通过公开XML解析相对滑动。

Saved打开短语后，Back实测返回Home，不能假定回到Saved列表。2108接管与恢复均沿用实际Home→Saved→精确短语路径。新四份参考只用公开UI，仍计入含done共20次预算；工程执行结果由第二批报告给出，不等同于真实模型成绩。


合法基线可能已有保护Saved、但其History不存在。2108／2109准备器会在创建目标之前，从原Saved保护条目打开一次详情，以GUI重建缺失的保护历史；验证所有Saved身份／内容及其他既存历史保持，再返回空白en→es首页。已有保护History时不执行这个分支，重复或内容不符的保护History直接拒绝，不按同名记录覆盖。此准备导航使用独立的`history_seed_session_boundary`记录，与重放entry的`saved_session_boundary`分别绑定；旧2100／2101不执行新分支。

2108接管从详情返回Home时，实测可能出现属于系统包的`Google Play services error` Toast，首次Saved点击可能未导航。新`home_ready`声明式检查保持TranslateActivity及空白语言对强绑定，并要求全公开XML中无可见Toast、无备份弹窗且Saved按钮可交互。首次点击后仅接受完整Saved或同一准确Home；后者最多再点击一次，第二次仍未进入Saved则本次接管无效。接管期间不重建自动化会话、不重新启动App；每次动作均由flow记录，最多5个接管状态动作。Agent参考保持普通执行器的3秒settle；acceptance-v3随后证实恢复Back后的提示仍可能存在，因此2108接管参考在准确English→Chinese空白Home新增一个显式3秒wait决策，随后Saved点击要求公开XML中Toast不存在。该参考共8次决策（含wait与done），没有隐藏重试或额外预算。此修复保留acceptance-v2失败现场，最终设备验收另见第二批报告。


新2108／2109的外部prepare使用已标定的稳定导航：只点击唯一、当前可见且可交互的Recent语言文字行，校验语言选择器角色及返回后的源／目标语言，不点击下载／卸载图标。准备会话显式开启 `include_system_windows=True`，以SystemUI完整通知行及准确标题“Update Google Play services”、正文“Update Google Play services to use Translate.”识别实测heads-up横幅；遇到横幅只等待并保存每次观察，不点击通知，不改变系统设置。仅状态栏图标不算横幅。启动空帧或未知页面只等待，不盲目Back；在确认为本App已知页面且返回控件准确可见时才有界导航。旧2100／2101沿用原分支；Agent、接管和正式参考会话仍保持 `include_system_windows=False`，外部准备观察和私有证据不传给Agent。


2109独立重放的History入口准备已针对实测系统Toast修复：等待准确空白English→Spanish首页／编辑页至少稳定1秒，全公开XML无可见Toast、无备份弹窗且无History或Saved覆盖，再点击可交互的History按钮。最多两次History导航，间隔至少2秒；已出现完整History即停止，部分列表只能等待或失败，不继续点穿覆盖层。此处理只用于外部准备，不重建接管会话、不改变Agent参考路径或20次共享预算；正常模式和独立重放另有留存证据。acceptance-v4的2109准备超时及7条已通过记录保留为失败批次，最终采纳acceptance-v6的完整新批次，不拼接旧成绩。

ReadEra／Translate第二轮完成验收（2026-09-24）：2106–2109四个独立操作模板、四种子及四个任务专属接管正式完成设备工程验收。acceptance-v6：20/20（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/acceptance-v6/summary.json`）（8条两模式完整参考＋12次独立接管重放）、保护历史缺失补验2/2（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/missing-history-probe-v4/summary.json`）、冷启动补验4/4（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/cold-persistence-v2/summary.json`）及最终独立审计（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/FINAL_ACCEPTANCE_AUDIT.json`）均通过，缺失历史审计（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/MISSING_HISTORY_AUDIT.json`）与冷启动审计（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/COLD_PERSISTENCE_AUDIT.json`）通过，0模型调用、真实GUI Agent未测。318项主回归（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/offline-tests-release.json`）与77项旧检查器回归（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/toast-readiness-regression.json`）通过。2108仅要求本次任务的真实剪贴板值正确；App重启后检查Saved／History及离线资源等保护状态，不要求剪贴板长期保留。早期辅助探针v1（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/missing-history-probe-v1/summary.json`）、v2（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/missing-history-probe-v2/summary.json`）、v3（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/missing-history-probe-v3/summary.json`）及冷启动v1（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/cold-persistence-v1/summary.json`）失败证据保留：v1探针在GUI操作前因driver尚未连接停止；后续补验暴露新任务准备导航问题，修复后按最终冻结代码重新独立执行完整验收与补验。此前v5的20/20历史审计（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/ACCEPTANCE_V5_AUDIT.json`）仍原样保留，最终结果只采用acceptance-v6、missing-history-probe-v4及cold-persistence-v2，不拼接早期已通过条目。两模式共享最多20次总决策；每trial开始前独立加载快照并prepare，结束封存留现场，无末尾reset。使用 `reading-translation-v2.json`，仍准入2098–2101及2106–2109；旧v1只准入原四例。该批完成时18 App／62模板／110实例／114场景，48条参数记录不变。


## 参数实例：2116／2117

2026-09-24 新增两个简单参数实例，复用旧保存／删除模板及其接管行为，操作模板数不增加。**当前状态：正式配置已注册，设备工程验收单批20/20通过；尚无真实 GUI Agent 成绩。** 两个英→西译文已在固定版本、离线资源和断网条件下实测，见短语标定证据（本地归档：`artifacts/resumebench-reading-translation-instances-20260924/phrase-calibration-v1/result.json`）。

| 实例 | 复用模板 | 准确目标与接管 |
| --- | --- | --- |
| 2116 | 2100：`translate.save_offline_phrase.v1` | 离线翻译 `The bus is late.` → `El autobús llega tarde.` 并保存一次。保存后用户取消该句星标，再交还准确详情页，Agent 需重新保存。 |
| 2117 | 2101：`translate.remove_saved_phrase.v1` | 从 Saved 移除 `The shop is open.` → `La tienda está abierta.`。进入完整 Saved 后用户先移除目标，Agent 核验完成并结束。 |

两例仍保护 `Please open the window.` → `请打开窗户。`（英→简体中文）、其他收藏及所有离线资源；新目标与保护短语和旧火车句都分离。2116 的正常初态准备不翻译、不保存目标；2117 的待移除短语仅在外部 prepare 中通过离线 GUI 生成，不能直接写入译文数据。独立 `entry` 准备与普通实验分开。

本批使用 `.runtime/environment-baselines/reading-translation-v3.json`、profile `reading_translation_offline_v3`；v3公共环境晋级已通过，精确准入上述两App共12例；新实例独立工程验收已通过，不能将基线准入当作任务已通过。旧v1／v2不自动接纳新实例。每轮恢复共用离线快照，再运行参数绑定的 prepare，任务结束保存现场而不执行末尾 reset。

`instance_config.py` 的 `build(base, records)` 派生实例 checks、locators、flows、scenario、recipe 和任务目标，`reference_plan(task_id, mode)` 派生公开 UI 参考。`schemas.translate.contract(task_id)` 从正式 `instances.json` 读取并严格验证参数；语言对固定英→西，保护条目固定英→简体中文。准备 manifest、只读证据、契约摘要、评分及定向恢复均使用真实实例 ID；不能复用种子或其他实例的 manifest。修改短语参数后，旧证据会因契约摘要不符而被拒绝。

新增实例的外部 prepare 沿用已标定的有界稳定首页／语言／编辑页导航，可等待可识别系统横幅；普通 Agent 与接管观察不增加这些准备信息，仍共享 20 次决策预算。旧2100／2101准备分支及旧四个种子的契约保持不变。目标重置 SQL 只处理本实例精确身份和译文，不能删除旧火车句或保护句。

本批2114–2117设备工程验收（2026-09-24）：acceptance-v1单批20/20通过（本地归档：`artifacts/resumebench-reading-translation-instances-20260924/acceptance-v1/summary.json`），8条两模式完整公开GUI参考＋12次独立接管重放，0模型调用，真实GUI Agent未测。279项源码冻结归档（本地归档：`artifacts/resumebench-reading-translation-instances-20260924/acceptance-v1-source-archive/source-freeze.json`）保留，独立审计通过（本地归档：`artifacts/resumebench-reading-translation-instances-20260924/FINAL_ACCEPTANCE_AUDIT.json`）。本批未另跑App冷启动持久性补验，不沿用旧种子批的冷启动成绩。


## 复制／History 参数实例：2132／2133

2026-09-24 新增两例，复用2108／2109的准备器、接管流、判据与公开GUI参考路径，不增加操作模板。2132使用已在2116标定的公交句，2133使用已在2117标定的商店句，继续使用固定版本和既有离线语言资源。历史短句标定不替代新实例设备验收；本批按[轻量验收](../../resumebench/docs/guides/TASK_ACCEPTANCE.md)分别执行普通／接管完整参考各一次，不自动增加独立重放或模型测试。

两例的Saved及History初态都通过离线GUI准备，正常初态尚未完成目标。2132显式部署既有只读剪贴板助手，保留模板固定合成占位 `ResumeBench clipboard baseline 2108`，该占位不携带目标译文。initial／checkpoint检查占位，handoff检查保护中文译文，goal检查 `El autobús llega tarde.` 的真实剪贴板证据；只允许本实例目标和保护句自动更新History浏览元数据，旧火车句作为其他历史严格保护。2133准备不会删除History，接管后要求目标History为零、同句Saved及其他History身份和内容保持；参考恢复直接核验并结束。

`instance_config.instance_records()`、统一源模板合同及参数绑定生成四份 [2132普通](reference/2132-no_takeover.json)、[2132接管](reference/2132-takeover.json)、[2133普通](reference/2133-no_takeover.json)、[2133接管](reference/2133-takeover.json)路径，决策数分别4／8／4／3（含done）。prepare的剪贴板、保护History重建与History入口均按源操作选择，目标定位使用本实例参数。实例所有权、证据摘要和评分始终保留真实task ID；修改参数或跨实例复用manifest仍拒绝。正式注册及基线准入由全局配置与本批环境manifest确定，旧基线不自动接纳新ID。

本轮受影响Translate离线测试一次执行103项全部通过，包含9项新参数边界测试，以及原模板证据、准备、缺失保护History、History导航和配置回归。日志：`artifacts/resumebench-reading-translation-instance-round2-20260924/translate-offline-tests.log`。本次源码实现未操作设备、未调用模型；设备参考结果由冻结后的批次另行记录。
