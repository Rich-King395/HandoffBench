# Maps：已保存距离单位的进展回退

2026-10-19 首批拓展仅实施 Google Maps 两个实例。复用稳定任务2011的距离单位操作模板，App／模板总数仍为18／70，有效实例179、注册接管183、参数记录109。其余拟议App尚未实施；旧177任务实验结果不变。

| 公共编号 | 稳定 task_id | 普通初态／原目标 | 接管入口 | 用户操作与交还 |
| ---: | ---: | --- | --- | --- |
| 202 | 2201 | Maps首页，Miles → 明确Kilometers | Agent已保存Kilometers，Settings可见对应摘要 | 打开Distance units，选择Miles；交还Settings |
| 203 | 2202 | Maps首页，Kilometers → 明确Miles | Agent已保存Miles，Settings可见对应摘要 | 打开Distance units，选择Kilometers；交还Settings |

202与原公共12／稳定2011共享普通目标及Miles首页初态，新增的是“目标已保存后被撤回”的接管条件；203使用反向Miles目标。这里新增两条接管任务实例，不声称新增两个独立操作模板或两个原先不存在的普通任务目标。正式对比仍使用一致的实例集合，并可按源模板2011分组报告。

两条均为 `6_progress_rollback`，场景为 `maps_2201_revert_units`／`maps_2202_revert_units`。接管前必须已保存目标值；仅打开或取消对话框不会满足入口。用户操作两次点击，检查器确认对话框原选中项及交还摘要。接管内容不注入GUI prompt，原目标保持不变。

准备器复用2011的严格页面识别与独立只读单位证据，普通初态保持首页，只有重放入口才预先保存目标并停在Settings。反向实例的Kilometers初态由获授权的准备器通过公开GUI建立；共享环境快照仍保持Miles。评分复用原 `maps_preferences`，正常支持两个目标值；重放使用显式 `replay_initial_check` 和独立只读单位证据，复用原checkpoint机制并严格限制到注册的2011单位参数实例。普通／接管任务仍校验首页初态；checkpoint不作为任务或恢复分数。不修改Runner评分逻辑或HandoffRecovery恢复逻辑。

参考路径从首页开始，依次点击头像、Settings、Distance units、目标单位。普通模式随后done，共5次决策；接管模式在第4次决策后触发，再打开单位、重新保存目标、done，共7次决策。接管前后共用20步，入口／恢复的历史字段20不构成独立预算。以上步数已在两个方向的设备参考中验证，是参考路径长度，不代表真实模型必然4步触发；模型自然触发率及恢复收益尚未测试。

## 配置与环境

## 验证与边界

离线基线：原单位相关33项通过；完整Maps发现测试在180秒超时，不能据此称全部通过。环境完整基线／晋级相关67项通过。

设备验收：首轮v1为补齐新版环境逐任务组件绑定主动中断，已通过原恢复入口封存现场并恢复；v2的202普通／接管参考均通过，但首个独立重放因缺少显式检查点在预检拒绝（0 Agent决策）。已补齐检查点，并验证重放与普通初态隔离。202的两条参考经逐项对比任务、参考JSON、全部既有判据、flow、预算和组件绑定后沿用；仅增加重放专用检查点及其声明。v3按受影响范围续验202三次重放、203两模式参考及三次重放，原v1／v2记录不改写。最终采纳4参考＋6重放全部通过：202两条参考来自v2（兼容性审计通过），202三次重放来自v3-202-replay，203两条参考＋三次重放来自v3-203。两次接管参考均VALID且任务／恢复成功；普通5步、接管7步（prefix4／resume3），用户操作2次。6次独立重放均VALID、0 Agent决策、任务与恢复分数为空。10个独立恢复代次、1414份唯一封存证据文件哈希核对通过；模型调用0。v1主动中断及v2预检失败保留原状态，未改写为成功。最终聚合审计为本地维护目录的 `acceptance-audit.json`，202参考沿用依据为 `adopted-202-references.json`。

离线命令（仓库根目录）：

```bash
.runtime/appium-venv/bin/python -m unittest \
  tests.apps.maps.test_resumebench_maps_units_instances \
  tests.apps.maps.test_resumebench_maps_units_preparation \
  tests.apps.maps.test_resumebench_maps_preferences \
  tests.apps.maps.test_resumebench_maps_units_fragment
.runtime/appium-venv/bin/python main.py --mode takeover \
  --scenario maps_2201_revert_units --validate-only
```

Worker3新版manifest已发布，公共业务契约晋级及上述逐实例工程验收分别通过。新一次工程验收仍先在宿主核对设备占用。新轮次必须使用新输出目录；在既有目录续跑需遵守原入口的来源冻结规则。

普通／接管参考用于工程验收，独立重放只验证接管脚本。两者均不计入模型成功率；不会因参考通过而认定真实GUI Agent可达或HandoffHarness有收益。真实模型实验保持既有预算与恢复默认开关，并单独报告自然触发、交还余额与模型错误。

发布检查仍被既有8项文档链接／宿主路径问题及根许可人工审查项阻塞；本批新增文件无发布检查错误，未据此宣称整库可发布。历史Maps全量基线180秒超时仍属未完整验证，以上为定向覆盖。原177任务的真实模型报告不回写；179任务新结果须明确数据版本，与旧结果比较时保持相同任务集与预算。

末尾Worker3使用新v4 manifest恢复公共业务初态，`full`五组件核验通过；journal为 `BASELINE_VERIFIED`、`needs_recovery=false`、`trial=null`，ADB device／boot完成，Appium ready／会话0，设备锁已释放。完整晋级及末尾full恢复各关闭一次严格识别的已知ReadEra Premium推广页，再由原业务判据核验；旧快照后续仍可能显示该页，未放宽评分或环境检查。其他七套manifest不扩容。
