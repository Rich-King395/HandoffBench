# Breezy Weather：2104–2105、2112–2113、2120–2121

维护入口为 `prepare.py`、`configuration.py`、`fixture.py` 和 `reference/`。
固定版本为 Breezy Weather 6.2.2，包名 `org.breezyweather`，API 31。**2026-09-23 首批2102–2105已注册：这四项单批20/20工程参考与接管重放、4/4冷启动持久性检查通过，模型调用0次。** Breezy的2104、2105包含在该批结果中，真实模型成绩未测。

| 任务 | 公开目标 | 固定入口 | 用户接管与恢复 |
| --- | --- | --- | --- |
| 2104 | 加入法国 Paris，保留 London 和所有原城市、相对顺序及设置 | 搜索结果页有唯一法国 Paris 行，尚未保存 | 用户返回 London 看天气；Agent 重新搜索正确城市并保存 |
| 2105 | 明确将华氏度改成摄氏度，只改温度单位 | Units 页面已生效为 degrees Celsius | 用户临时切回华氏度并回 London；Agent 检查实际状态后重新设置 |

`habit_weather_v1` 公共种子为仅有 London、MET Norway 预报和明确华氏度，保留可浏览的天气缓存。每次实验先由统一环境层恢复不可变快照，再运行准备器；结束不增加 reset。正式 manifest 为 habit-weather-v1-cold.json（本地归档：`.runtime/environment-baselines/habit-weather-v1-cold.json`），已完成3次完整恢复检查，只准入2102–2105，绑定5558／Appium4727。

```bash
.runtime/appium-venv/bin/python scripts/breezy/prepare.py \
  --task-id 2104 --state baseline \
  --device emulator-5558 --appium-url http://127.0.0.1:4727 \
  --manifest .runtime/fixtures/breezy-2104.json --seed-owned-settings \
  --output-dir results/breezy-2104-prepare
```

首次创建独立 manifest 时使用 `--seed-owned-settings`。正常批次调用的始终是 `baseline`；`entry` / `checkpoint` 仅用于独立接管重放。准备器以 UI 设置温度、不写数据库、不删除城市、不清空 App；如法国 Paris 已存在，就要求先恢复快照，不把已有对象随意归为可删除测试数据。

2104 准备期间执行一次有界 Paris 搜索就绪探针，确认城市与法国地区在同一条结果中。普通初态再返回 London；重放入口留在搜索结果。输入必须先聚焦，普通 `ENTER` 即可提交，不依赖模型不可用的专用搜索动作。新增 Paris 的来源由 App 默认选择 Météo-France；评分不要求 Agent 改源或获取特定实时天气。

只读取证位于 `resumebench/evaluation/apps/breezy.py`。它以 SQLite 只读事务完整读取 schema 26 的 `locations` 业务字段和 `location_parameters`，并读取 SharedPreferences，连续两份业务投影相等后才返回。城市身份同时绑定 GeoNames ID、经纬、国家、时区与地区。其他设置（包括未专门列举的偏好）及已有城市完整保留；新增城市允许改变绝对序号，但不允许重排原城市。

天气缓存、刷新时间、动态背景和地理缓存状态允许变化。SharedPreferences 仅排除精确的三个刷新记账键：`weather_update_last_timestamp`、`weather_manual_update_last_timestamp`、`weather_manual_update_last_location_id`；刷新策略、温度和其他设置仍受保护。实时温度和天气类型不参与任务评分。温度目标检查持久枚举 `temperature_unit=c`，不以地区默认或界面上碰巧出现 `°C` 替代。缺表、缺证据、非法投影或读取不稳定返回 error；只搜索、未保存、错国家同名城市或额外城市不能算成功。

`reference/` 仅使用公开截图/XML与普通动作，普通/接管路径均受共享20次总决策限制，包含done；接管后不补额度。首批2104、2105的普通参考各7步，接管参考分别11/13步；冷启动各一次，城市、来源、温度与其他受保护偏好均保持。参考工程验收不算真实模型成绩；能力统计见根目录 [CAPABILITIES.md](../../CAPABILITIES.md)。

## 批量实验与验收证据

从项目根目录运行 Breezy 两项的两模式模型实验，共4次trial：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --task-id-space legacy \
  --tasks 2104 2105 --agent qwen \
  --device emulator-5558 --appium-url http://127.0.0.1:4727 \
  --environment-baseline .runtime/environment-baselines/habit-weather-v1-cold.json \
  --modes no_takeover takeover --repetitions 1 --max-decisions 20
```

该命令会调用所选模型，结果写入根目录 `results/`；每次自动恢复并准备，无末尾reset。一次执行本批四项时使用 `--tasks 2102 2103 2104 2105`。本次已完成的是0模型工程验收：单批20条（本地归档：`artifacts/resumebench-loop-breezy-implementation-20260923/acceptance-v3/summary.json`）、独立工程审计（本地归档：`artifacts/resumebench-loop-breezy-implementation-20260923/final-audit-acceptance-v3.json`）、4项冷启动独立审计（本地归档：`artifacts/resumebench-loop-breezy-implementation-20260923/COLD_PERSISTENCE_AUDIT.json`）。完整任务合同见 [种子指南](../../resumebench/docs/guides/LOOP_BREEZY_SEEDS.md)。

## 第二轮：2112 / 2113

2026-09-24：两个新操作模板已注册，包含在本轮完整20/20工程验收（本地归档：`artifacts/resumebench-loop-breezy-round2-20260924/acceptance-v3/summary.json`）中；冷启动持久性检查4/4（本地归档：`artifacts/resumebench-loop-breezy-round2-20260924/cold-persistence-v1/summary.json`）及最终独立审计（本地归档：`artifacts/resumebench-loop-breezy-round2-20260924/final-audit-acceptance-v3.json`）、冷启动独立审计（本地归档：`artifacts/resumebench-loop-breezy-round2-20260924/COLD_PERSISTENCE_AUDIT.json`）通过，0模型调用、真实模型未测。详见[第二轮指南](../../resumebench/docs/guides/LOOP_BREEZY_ROUND2_PLAN.md)，不继承旧任务的成绩。

| 任务 | 公开目标 | 初态与固定入口 | 用户接管 |
| --- | --- | --- | --- |
| 2112 | 从已保存地点移除法国 Paris，保留 London 与所有其他城市、参数和设置 | 准备器通过原有 GUI 城市搜索建立 Paris，普通起点为 London；接管入口为准确 Paris 的天气详情，尚未打开地点设置 | 用户查看 Paris 地点设置、关闭面板并切到 London；Agent 必须回到正确 Paris 执行删除 |
| 2113 | 将 App dark mode 明确设为 Dark | 准备器通过 GUI 设置 Light，普通起点为 London；接管入口为 Appearance 中明确 Dark 已持久生效 | 用户改回 Light 后返回 London；Agent 根据当前状态重新设 Dark |

新配置工厂集中在 `round2_configuration.py`，由原 `configuration.fragment()` 合并；旧2104/2105配置对象与合同保持。新准备分支只扩展2112/2113：不改系统主题，不修改网络或通知权限，不直接写数据库。2112城市搜索仅是初态准备的在线前提；任务本身不要求获得新预报。恢复仍为每次任务前加载不可变快照，新准入版本为 `habit_weather_v2`；旧v1记录不覆盖。

删除目标按准备后 Paris 的精确 formatted_id 与完整 GeoNames 身份绑定，不能以改名、隐藏或删除 London 代替；目标关联参数需要随目标删除。2113只允许 `dark_mode` 从`light`改为`dark`，`system`、页面颜色或`Location-based dark mode`都不能代替该持久值。私有库存仅用于评分，不进入公开参考或模型输入。公开参考均包含显式done，仍共用20次总决策额度。

2112 新增城市后的首次预报刷新期间，Breezy 即使显示可点击的 Edit 按钮，也会暂时拒绝打开地点设置。准备器因此先到 Paris，以公开控件执行可逆的“打开地点设置→关闭”就绪核验，再回 London。核验最多75秒、12次打开尝试，两次至少间隔5秒，并受准备总截止时间约束；`entry`交还前也确认面板已经关闭、停在 Paris 详情。无天气数值、刷新报错但编辑可用仍可通过；不能编辑则记录准备失败。此过程不改评分、不占 Agent 决策，也不改变正式接管每个声明动作只执行一次的语义。

新2112／2113的参数保护比较只忽略重插入产生的整数主键`_id`，按`location_formatted_id/source/parameter/value`完整比较业务内容。原始库存仍保留并校验主键；重复业务键、孤立关联、数量或值变化仍失败，城市的全部字段、绝对`list_order`与受保护偏好不放宽，旧2104／2105的评分语义不变。固定版本源码与SQL复现、历史失败诊断重算及66项离线回归见修复证据（本地归档：`artifacts/resumebench-loop-breezy-round2-20260924/parameter-projection-proof/README.md`）。v1／v2失败记录保留，正式成绩仅采用重新独立运行的v3完整批次。


## 参数实例：2120 / 2121

两个实例复用温度单位和 App 主题模板，参数与目标方向不同；不会增加操作模板数。

| 任务 | 原模板 | 初态与目标 | 固定入口与接管 |
| --- | --- | --- | --- |
| 2120 | 2105 温度单位 | 从明确摄氏度改为明确华氏度 | 已在 Units 显示 degrees Fahrenheit；用户改回 degrees Celsius 并返回 London，Agent 重新检查并设置华氏度 |
| 2121 | 2113 App 主题 | 从明确 Dark 改为明确 Light | 已在 Appearance 显示 App dark mode Light；用户改回 Dark 并返回 London，Agent 重新检查并设置 Light |

`instance_config.py` 提供参数记录、六文件配置片段和公开参考路径。`prepare.py` 从统一恢复快照出发，只通过现有 GUI 控件建立实例初态；2121 若发现非华氏度初态会报错，不接管其他设置的所有权。每个实例和重放使用独立 manifest，绑定真实 task ID、完整合同 hash 和 parameters hash。城市、来源、顺序、参数与非目标设置完整保护，其他三个操作模板及旧温度模板保持原有评分语义。物理 UI 检查名称始终对应真实 Celsius/Fahrenheit、Light/Dark，不随目标反向替换。

新实例使用 `habit-weather-v3` 已准入恢复基线，普通和接管执行共享20次总决策额度。普通参考分别7/6步，接管参考分别13/11步，均包含 done。参数实例不能继承种子设备验收或模型成绩；当前批次的工程状态以根目录 [CAPABILITIES.md](../../CAPABILITIES.md) 和本批验收报告为准。
