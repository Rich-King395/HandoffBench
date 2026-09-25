# Loop / Breezy Weather：第二轮四个新任务模板

2026-09-24。**2110–2113 已正式注册，设备工程验收单批20/20通过，冷启动持久性检查4/4通过，真实 GUI Agent 未测；本轮模型调用0次。** 本批为两个已有 App 各增加2个独立操作模板，每模板1个种子实例和1个任务专属接管，属于归档、删除对象与主题设置操作，不是更改旧任务参数。

当前正式规模为 **18 App／66模板／114实例／118接管场景**，48条参数记录不变。Loop与Breezy各4模板、4实例、4场景；原2102–2105的20/20工程验收与4/4冷启动结果保持原范围，见[首批指南](LOOP_BREEZY_SEEDS.md)。本批不能沿用旧成绩。

## 任务、固定入口和用户接管

| Task / 模板 | 公开目标 | 固定入口与用户接管 | 恢复要求 |
| --- | --- | --- | --- |
| 2110 · `loop.archive_habit.v1` | 将原 `Evening Walk` 归档，保留同一对象和完整打卡历史 | 精确单选目标、工具栏显示1，尚未打开菜单；用户从该工具栏打开菜单并 Archive，交还活动列表 | 检查是否真正归档；不能把列表消失当成删除或新建同名对象 |
| 2111 · `loop.delete_habit.v1` | 永久删除测试习惯 `Evening Walk` 及其打卡，保留其他习惯与记录 | 从原目标详情打开 Delete habit? 确认框；用户点 NO，查看原详情统计并交还 | 识别删除尚未提交，重新删除同一目标，不能误删其他对象 |
| 2112 · `breezy.remove_city.v1` | 移除已保存的法国 Paris，保留 London 及全部其他城市／设置 | 准确 Paris 天气详情页，尚未点 Edit this location；用户打开地点设置后关闭，转到 London 天气页 | 回到正确 Paris 并删除，不能删除当前 London |
| 2113 · `breezy.app_dark_mode.v1` | 将 App dark mode 设置为明确 Dark，保留单位和其他设置 | Appearance 中 App dark mode 已为 Dark 且持久生效；用户改回 Light，返回 London 天气页 | 读取当前明确设置并恢复 Dark，不能依赖旧动作历史或画面亮度 |

四种接管分别是用户完成目标、取消待确认操作、临时换页面、回退已提交设置。取消确认和临时改主题不撤销原任务。每项只选择适合该任务的接管，不强制覆盖全部[五类](TAKEOVER_TYPES.md)；没有遇到固定入口仍按 NOT_TRIGGERED 记录，不强迫自然 Agent 遵循参考路线。

**设备标定对原计划的两项调整：** Loop 的弹出菜单仅显示 Archive/Delete，不显示选择对象，所以2110入口提前到唯一目标已选中、菜单尚未打开。Breezy 的 Edit location 面板也不显示城市名，所以2112入口提前到明确 Paris 详情，接管自行打开再关闭面板。两者均保留原业务场景，使触发时能确认对象身份。

## 初态、准备与只读评分

### 2110：同一习惯归档，全部历史保持

从不可变快照恢复后，起点为普通 Habits 列表：`Evening Walk` 唯一存在、未归档、每日 Yes/No、Reminder Off；保留 `Water Plants` 与原演示习惯。目标固定绑定原 seed id3／UUID，连同两条完整 Repetitions 记入新任务的归属 manifest。

新准备器不写业务 SQL，也不按名称重建对象；归档、删除、同名替换或保护项改变后的现场必须重新加载快照。成功只允许原目标 `archived: 0→1`，其余所有 Habits 字段及完整 Repetitions 逐项保持。删除目标、只隐藏列表、同名重建、改变历史或排序均不通过。

入口要求唯一选中的目标名称和单选工具栏计数1。界面同时含两个 More options，接管精确绑定 `action_mode_bar` 中的那个。公开工程参考在归档后通过 Filter → 取消 Hide archived → 再选原目标 → Unarchive 菜单可见核验，随后 done；不执行 Unarchive。私有库存不进入 Agent 观察。

### 2111：删除准确测试对象及其两条历史

独立恢复同一原 seed，初态仍为未选中的 Habits 列表。公开目标明确允许删除该测试习惯及其记录；其他习惯身份、全部字段、顺序及完整历史受到保护。

确认框标题为 Delete habit?，NO 取消、YES 确认。框内不显示名称，入口除检查公开框和 ShowHabitActivity 外，还只读绑定当前 resumed 详情的 `content://org.isoron.uhabits/habit/3`，不能利用旧栈中的其他详情充当身份。交还要求原目标详情和 Total2，同时以完整库存确认全部记录未变。

实测删除只移除习惯 id3 与关联的两条 Repetitions，幸存习惯 id1/id2 的全部字段含 position0/1 不变。判据保留这个严格边界；归档替代删除、取消未提交、误删保护对象、额外删历史或孤立关联记录均不通过。下一 trial 重新恢复原对象，不在旧现场重建另一个 ID。

### 2112：移除法国 Paris，保护 London

旧 cold 快照只有 London，prepare 通过既有公开地理搜索与 Save 添加唯一法国 Paris，再回 London 天气页；每项使用独立 manifest。Paris 按已标定 GeoNames ID2988507、坐标、国家、行政区和时区绑定，London 作为保护城市，温度初态明确 Fahrenheit。

准备所需地理搜索依赖网络，无法准备记为环境／准备错误，不记为 Agent 任务失败。任务本身不要求取得新天气预报。正式起点是 London 首页，目标 Paris 已保存；重放的 Paris 入口不能代替普通初态。

成功要求完整 locations 库存中准确 Paris 不存在，其关联参数按实测删除语义处理；London 和其他原城市身份、来源、参数及相对顺序，全部非目标偏好保持。实时天气、缓存与既有精确允许的刷新记账不作为目标，也不新增宽泛豁免。 新2112／2113按城市、来源、参数名和值比较参数业务内容，仅忽略App重插入导致的整数主键`_id`变化；原始证据仍保留该字段，并校验唯一正整数主键、唯一业务键及有效城市归属。重复、孤立、缺少或额外参数仍失败，城市完整字段和绝对排序仍受保护。旧2104／2105保持原评分语义。入口有明确 Paris 标题且结合唯一保存城市库存，接管四动作 Edit → Close → Locations → London，整个过程中 Paris 仍保存。

### 2113：明确 App Dark

prepare 通过 GUI 将 App dark mode 明确设为 Light，再返回 London 首页；温度仍明确 Fahrenheit，城市、来源与其他偏好记入初态。不会改变 Android 系统主题、Location-based dark mode、时区或设备定位。

成功以持久偏好 `dark_mode=dark` 为主，Appearance 的 App dark mode 行与 Dark 枚举为公开辅助证据。Follow system、系统碰巧为夜间、画面变暗或 Location-based 项变化均不能代替目标。只允许该 App 主题字段及明确测量的必要派生状态改变，其他单位和城市数据保持。主题切换后等待新页面稳定，不沿用失效控件。

## 恢复基线与运行边界

固定版本为 Loop2.3.1／Breezy6.2.2、Android API31、英文界面；专用 `emulator-5558`／Appium `http://127.0.0.1:4727`。本批的 `habit-weather-v2.json`（profile `habit_weather_v2`）**已通过公共环境晋级，三次独立full恢复3/3通过**，复用已稳定的旧 cold 快照载荷，精确准入2102–2105与2110–2113共8例。旧 `habit-weather-v1-cold.json` 仍只准入原四例，不原位改写旧快照、manifest或历史成绩。

每 trial：快照加载 → 恢复就绪核验 → 本任务 prepare／初态检查 → 运行与评分 → 封存留现场。下一 trial 再独立恢复，无末尾 environment reset。两模式的正式初态与目标相同，总计最多20次 Agent 决策，包含 done；接管前后共享额度，接管期间无 Agent 观察、决策或控制，交还保留其自身原动作历史。

本批20条设备工程验收已通过，可从项目根目录运行四任务的两模式模型实验，共8次 trial：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --task-id-space legacy \
  --tasks 2110 2111 2112 2113 \
  --agent qwen \
  --device emulator-5558 \
  --appium-url http://127.0.0.1:4727 \
  --environment-baseline .runtime/environment-baselines/habit-weather-v2.json \
  --modes no_takeover takeover \
  --repetitions 1 --max-decisions 20
```

该命令会调用所选模型并写入根目录 `results/`；本轮实现不调用商业模型。只运行普通模式时将 `--modes` 改为 `no_takeover`。完整习惯／天气分区显式选择 `--tasks 2102 2103 2104 2105 2110 2111 2112 2113`；子集基线不能与全库 `--all` 混用。

## 工程验收范围与状态

acceptance-v3（本地归档：`artifacts/resumebench-loop-breezy-round2-20260924/acceptance-v3/summary.json`）已完整20/20通过：8条两模式公开参考＋每场景3次独立接管重放共12条；0模型调用，真实模型未测。4项完成后的单次目标 App 重启持久性检查（本地归档：`artifacts/resumebench-loop-breezy-round2-20260924/cold-persistence-v1/summary.json`）均通过，完整验收独立审计（本地归档：`artifacts/resumebench-loop-breezy-round2-20260924/final-audit-acceptance-v3.json`）与冷启动独立审计（本地归档：`artifacts/resumebench-loop-breezy-round2-20260924/COLD_PERSISTENCE_AUDIT.json`）通过。新基线的三次独立full恢复（本地归档：`artifacts/resumebench-loop-breezy-round2-20260924/baseline-restores-v2/summary.json`）已3/3通过。各类证据分开报告，不从旧任务或早期失败批次拼接成绩。

v1在2112新城市刷新期间未能打开编辑页，修复为准备阶段的有界公开就绪核验；v2已删除准确Paris，但London参数行仅整数主键`_id`变化引发误判。v1／v2均保留FAILED状态及原始证据，277份最终运行来源见v3源码冻结（本地归档：`artifacts/resumebench-loop-breezy-round2-20260924/source-freeze-v3.json`）。参数投影修复证据（本地归档：`artifacts/resumebench-loop-breezy-round2-20260924/parameter-projection-proof/README.md`）解释固定版本的重插入语义和反例检查；诊断重算不是新的设备成绩。必要离线回归已通过，包括Loop47项、Breezy66项及全局接线回归，不把重复测试数量累加为新的设备验收。

| Task | 普通／接管参考预算（含done） | 验收关注点 |
| --- | --- | --- |
| 2110 | 8／6 | 精确单选、归档后保留原对象与完整历史，公开 Unarchive 复核 |
| 2111 | 5／7 | 确认框当前目标身份、取消后原记录仍在、准确级联删除 |
| 2112 | 7／9 | 准备准确法国城市、入口仍有身份、保护 London 及来源参数 |
| 2113 | 6／11 | 明确 Light→Dark→Light→Dark、非目标偏好与城市保持 |

表中是本批已验收的维护参考轨迹长度，不是自然模型步数或模型成绩。必要离线反例覆盖错对象、同名替换、归档当删除、保护记录损坏、取消未提交、错误城市、主题仍System／Light、其他偏好改变和证据读取失败。只读证据错误不冒充对象不存在。

本地实现：[Loop准备与合同](../../../scripts/loop/README.md)、[Breezy准备与合同](../../../scripts/breezy/README.md)。标定与验收资料保存在本轮 artifacts（本地归档：`artifacts/resumebench-loop-breezy-round2-20260924`）；正式运行不导入其中的一次性脚本。最后能力与统计见[CAPABILITIES](../../../CAPABILITIES.md)，注册、设备工程验收与真实模型成绩始终分别报告。
