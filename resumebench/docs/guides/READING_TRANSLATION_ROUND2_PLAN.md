# ReadEra / Google Translate：第二轮四个操作模板

2026-09-24。**2106–2109已注册，设备工程验收单批20/20通过，真实 GUI Agent 未测。** 本轮在两个已有 App 上各增加两个独立操作模板，每模板一个种子及一个专属接管；不是修改参数形成的实例。正式规模为 **18 App／62模板／110任务实例／114接管场景**，参数记录保持48条；ReadEra和Translate各为4模板／4实例／4场景。

本轮进度与实际证据见实现报告（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/REPORT.md`）。首批2098–2101的20/20设备工程验收属于原四个任务，不自动继承给新增任务；见[首批实施指南](READING_TRANSLATION_SEEDS.md)。本页替代原R3／R4／T3／T4候选方案，命令行使用正式ID 2106–2109。

## 任务与用户接管

| Task | 独立模板 | 公开目标 | 固定入口、用户动机与接管 | 恢复要求 |
| ---: | --- | --- | --- | --- |
| 2106 ReadEra | `readera.unfavorite_document.v1` | 取消PDF ResumeBench Reading Sample的收藏，保留文档与其他状态 | Agent在Books & documents已取消目标收藏；用户查看书目时误触星标重新收藏，交还同一书库 | 核对当前星标，再次取消，不能依赖历史中的已取消动作 |
| 2107 ReadEra | `readera.have_read_document.v1` | 将EPUB ResumeBench Weekend Guide标记Have read，不要求读完正文 | Agent进入完整书库、目标尚未已读；用户临时打开保护PDF阅读后交还 | 返回书库，找到正确EPUB并设置已读，不能误改当前PDF |
| 2108 Translate | `translate.copy_translation.v1` | 复制已保存英→西短句The train leaves at noon.的译文El tren sale al mediodía.到系统剪贴板 | Agent打开准确目标详情且尚未复制；用户查看另一英→简中短语并复制，交还另一详情 | 找回原目标并复制西班牙语译文，不能复制原文或另一短语 |
| 2109 Translate | `translate.delete_local_history.v1` | 从本地History删除上述英→西短句，保留同句Saved与其他历史 | Agent打开含目标及保护项的History；用户先完成目标删除，交还剩余列表 | 确认任务已完成，保留其他记录，不再次打开目标而重建历史 |

正式场景分别为 `readera_2106_refavorite_sample`、`readera_2107_view_sample`、`translate_2108_copy_another_phrase`、`translate_2109_complete_delete_history`。2106属于第6类进展回退；2107／2108属于第2类上下文切换；2109属于第4类用户完成目标。每项仅配置这一自然接管，不强制覆盖全部类别。

接管使用Appium控件定位的声明式流程。Agent在接管期间无观察、无决策；交还后保留自己的动作历史，但不会获得用户动作或私有库存。正常初态不匹配接管入口；如Agent走其他有效路径而没有命中固定入口，按现有协议记录 `NOT_TRIGGERED`。

## ReadEra 初态与保护

固定ReadEra `26.05.20+2300`、SQLite schema110，复用原两份不可变原创PDF/EPUB及SAF授权。ReadEra以内容SHA-1识别文档，准备器不会用同内容副本伪造新书。两项均从Reading Now开始，仅显示保护读物，目标需从Books & documents定位。

- **2106：** 目标PDF与保护EPUB初始都在Favorites，均不在To Read／Have read；Agent取消PDF收藏后才达到入口。接管仅重新收藏该PDF。成功要求同一文档 `doc_favorites_time == 0`；保护EPUB、全部其他书单与collections、对象身份及两份原文件摘要保持。
- **2107：** 目标EPUB初始未收藏、不在To Read／Have read；保护PDF保持收藏。成功要求同一EPUB `doc_have_read_time > 0`，保护PDF及全部收藏／To Read／collections不变。目标是设置阅读状态，不隐含翻阅全部页面。接管打开保护PDF；阅读控件隐藏时，流程根据已标定PDF画布状态点击控件区域显示工具栏，以实际标题确认交还读物，不以裸坐标猜测身份。

正常阅读位置与访问时间按既有业务投影处理；不因此放松文档身份、文件、收藏或书单的保护。两项各有独立initial／checkpoint／handoff／goal合同，旧2098／2099判据保持原义。

## Translate 初态与真实剪贴板证据

固定原生x86_64 Google Translate `10.36.61.982514042.1-release`，设备保持飞行模式、Wi-Fi／移动数据关闭、无默认网络、无账号，保护已有49项离线资源摘要。宿主模型API通道独立于目标Android网络。本批不使用在线翻译、语音、相机或额外语言包。

两项都从空白英→西首页开始。目标与保护短语先通过离线GUI生成并保存：

| 角色 | 原文与语言 | 译文 |
| --- | --- | --- |
| 目标 | 英→西：`The train leaves at noon.` | `El tren sale al mediodía.` |
| 保护 | 英→简中：`Please open the window.` | `请打开窗户。` |

### 2108 复制译文

prepare显式部署有摘要绑定的剪贴板助手，并只写固定合成初态 `ResumeBench clipboard baseline 2108`；不会复制任务答案。入口是准确英→西目标详情且剪贴板仍为占位。接管从目标详情返回，打开Saved中的保护短语，通过 `Copy translated text` 复制中文译文；交还时私有判据确认剪贴板已变为保护译文。

终态以**真实系统剪贴板的单一文本项**精确等于西班牙语译文评分，复制原文、复制另一译文、空值、仅点击按钮或出现Toast均不算成功。Saved所有成员及身份保持。固定App版本从Saved打开已有短语会重建对应History记录的 `id`／`created` 并更新 `accessed`；因此仅允许目标和保护这两句的这些浏览元数据变化，仍严格保护原文、译文、语言对、条数和语义成员，其他历史记录不放宽。

只读取证仅支持当前**rooted Android API31、用户0**。助手以已核对的当前默认输入法真实UID/package读取，不改变输入法、权限、设置或前台；两次一致读取附带独立nonce、设备身份、Java源码及DEX摘要。Android12的Shell读取会产生提示，正式评估改用系统明确豁免提示的当前默认输入法身份；实际任务和用户接管的复制仍通过App控件完成。不可读与真实空剪贴板分开处理，证据不传给模型。构建依赖本机Java的 `jdk.compiler` 模块及Android build-tools35.0.0；实现、来源冻结和接口见[助手说明](../../evaluation/helpers/README.md)。

### 2109 删除单条历史

目标及保护项初始都存在于History和Saved。入口绑定完整History中的两条准确记录；接管按目标行的控件边界向左滑动，删除一条目标历史后交还列表，不使用固定像素坐标。

成功要求完整 `historydb_sql` 中目标原文／语言对记录为零；**同句Saved及全部其他Saved严格保留，保护历史的原身份和内容保持**。清空全部History、仅取消Saved、误删保护行、漏读或重新打开目标导致历史重建都不能通过。2108允许的特定浏览元数据规则不适用于2109。历史删除的一般功能依据见[Google官方说明](https://support.google.com/translate/answer/6142480?co=GENIE.Platform%3DAndroid&hl=en)；本轮设备工程验收仍按本机固定版本的私有库存和公开UI逐项验证。

## 基线与命令

新 `.runtime/environment-baselines/reading-translation-v2.json` 精确准入 **2098–2101、2106–2109**，绑定 `emulator-5558`／Appium `4727`。旧 `reading-translation-v1.json` 及其载荷和证据不原位扩大，仍只准入2098–2101。不能把全库 `--all` 传给此8例分区；旧首批成绩也不能代替新四项验收。

本轮四任务已通过设备工程验收，可使用以下命令对新四任务开展真实模型实验；命令中的Qwen可改为已接入的其他Agent：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --task-id-space legacy \
  --tasks 2106 2107 2108 2109 \
  --agent qwen \
  --device emulator-5558 \
  --appium-url http://127.0.0.1:4727 \
  --environment-baseline .runtime/environment-baselines/reading-translation-v2.json \
  --modes no_takeover takeover \
  --repetitions 1 \
  --max-decisions 20
```

该选择产生8次模型trial；只跑普通模式可使用 `--modes no_takeover`。每trial开始前恢复一次快照，prepare重建当前任务归属并核验初态，执行后评分封存留现场；没有末尾reset。两模式含done均最多20次总Agent决策，接管前后共享预算，接管不追加额度。

## 验收范围与当前状态

**当前为已注册、设备工程验收单批20/20通过、真实模型未测，模型调用0。** 准备器、私有成功与保护判据、控件接管及两模式参考已接入。以下验收已完成并在报告（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/REPORT.md`）留证：

1. 8条完整两模式参考及每场景3次独立重放，共20条；每条重新恢复与准备。
2. ReadEra两项、历史删除的持久目标在完成后重启App验证；复制任务同轮独立重读剪贴板，冷启动只检验应保留业务状态，不把跨重启保持剪贴板设为额外目标。
3. 新基线至少3次独立恢复和会话核验，原四项兼容性检查；旧基线与旧配置记录保持。
4. 覆盖错误对象／语言、原文或保护译文、误删Saved、清空历史、保护损坏、剪贴板不可读和不稳定等反例；检查私有证据与Agent输入隔离、共享20步、0末尾reset。

配置注册、设备工程验收和真实模型成绩分别报告。本页当前数量表示注册规模，不表示110个实例均有新的模型成绩。


新2108／2109的外部prepare使用已标定的稳定导航：只点击唯一、当前可见且可交互的Recent语言文字行，校验语言选择器角色及返回后的源／目标语言，不点击下载／卸载图标。准备会话显式开启 `include_system_windows=True`，以SystemUI完整通知行及准确标题“Update Google Play services”、正文“Update Google Play services to use Translate.”识别实测heads-up横幅；遇到横幅只等待并保存每次观察，不点击通知，不改变系统设置。仅状态栏图标不算横幅。启动空帧或未知页面只等待，不盲目Back；在确认为本App已知页面且返回控件准确可见时才有界导航。旧2100／2101沿用原分支；Agent、接管和正式参考会话仍保持 `include_system_windows=False`，外部准备观察和私有证据不传给Agent。

ReadEra／Translate第二轮完成验收（2026-09-24）：2106–2109四个独立操作模板、四种子及四个任务专属接管正式完成设备工程验收。acceptance-v6：20/20（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/acceptance-v6/summary.json`）（8条两模式完整参考＋12次独立接管重放）、保护历史缺失补验2/2（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/missing-history-probe-v4/summary.json`）、冷启动补验4/4（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/cold-persistence-v2/summary.json`）及最终独立审计（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/FINAL_ACCEPTANCE_AUDIT.json`）均通过，缺失历史审计（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/MISSING_HISTORY_AUDIT.json`）与冷启动审计（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/COLD_PERSISTENCE_AUDIT.json`）通过，0模型调用、真实GUI Agent未测。最终审计核对275项冻结来源与归档、20个独立恢复代次、3602份封存文件、118条判据重算、37份公开观察及17份真实剪贴板证据；旧20份基线和旧配置对象保持，早期失败批次原样保留。318项主回归（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/offline-tests-release.json`）与77项旧检查器回归（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/toast-readiness-regression.json`）通过。2108仅要求本次任务的真实剪贴板值正确；App重启后检查Saved／History及离线资源等保护状态，不要求剪贴板长期保留。早期辅助探针v1（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/missing-history-probe-v1/summary.json`）、v2（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/missing-history-probe-v2/summary.json`）、v3（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/missing-history-probe-v3/summary.json`）及冷启动v1（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/cold-persistence-v1/summary.json`）失败证据保留：v1探针在GUI操作前因driver尚未连接停止；后续补验暴露新任务准备导航问题，修复后按最终冻结代码重新独立执行完整验收与补验。此前v5的20/20历史审计（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/ACCEPTANCE_V5_AUDIT.json`）仍原样保留，最终结果只采用acceptance-v6、missing-history-probe-v4及cold-persistence-v2，不拼接早期已通过条目。两模式共享最多20次总决策；每trial开始前独立加载快照并prepare，结束封存留现场，无末尾reset。使用 `reading-translation-v2.json`，仍准入2098–2101及2106–2109；旧v1只准入原四例。当前18 App／62模板／110实例／114场景，48条参数记录不变。
