# 接管分布第二批：五个代表实例

2026-09-25。配置已注册，设备工程验收已完成；真实 GUI Agent 未测。

这批新增2158–2162五个任务实例，各绑定一个新场景。复用五个原操作模板，原任务和原接管保留。全库为18 App、70模板、163实例、167场景、93条参数记录。

| ID | App／源模板 | 原目标 | 固定入口与用户接管 | 恢复要求 |
| --- | --- | --- | --- | --- |
| 2158 | File Manager／2143 | 在受控2158目录创建空文件夹Receipts | Agent打开任务目录后，用户打开创建对话框、填写Receipts，不确认 | 确认已有名称，保留keep.txt，不能重复创建或写入目录内容 |
| 2159 | Tasks／2016 | 在ResumeBench 2159创建submit library request，截止设备明天、High优先级，保持未完成 | 新建表单已填写标题，用户选择明天，不保存 | 完成优先级并保存唯一待办，保留列表中原条目 |
| 2160 | Tasks／2017 | 完成原return library books与pack reading glasses，keep library card仍未完成 | 第一条目标的编辑器，两条均未完成；用户补说明并保存，交还该条编辑器 | 完成原两条，保留用户说明、原对象身份和保护项 |
| 2161 | Loop／2102 | 创建Read After Lunch，Question为Did you read after lunch today? | 名称已填而Question、Notes空；用户只补Notes，不保存 | 补原Question并保存一次，保留Notes，不产生重复习惯 |
| 2162 | Wikipedia／2026 | 将Golden Gate Bridge加入原空清单Bridge Walk Reading | Agent已打开目标文章；用户转到目标清单，编辑并保存用途简介，交还仍空的清单 | 找回原文章完成添加，保留清单身份、用户简介和原保护清单成员 |

用户说明分别为 `Return the books at the side desk.`、`Keep a book beside the chair.`、`Read before our bridge walk.`。这些值属于接管配置与私有判据；不会额外注入Agent任务或历史，交还后公开界面中的文字正常可见。

## 实现与评估边界

- 2158新增目录参数适配，复用2143的控件流程，文件操作严格限制在 `/sdcard/ResumeBench/2158`。
- 2159新增创建待办参数适配。准备时间与试次目标日期取目标Android时钟，试次开始时固定明天的ISO日期；跨日则停止该试次，避免把变动的“明天”当作同一目标。旧2016固定日期契约保留。
- 2160、2161、2162新增附加修改接管。配置明确声明 `takeover_variant`；`source_scenario_id`标明渲染来源，实际 `scenario_id`／`flow_id`及恢复判据对应新行为，不执行旧接管。
- 只有接管通过全部后置检查、状态为VALID，私有评估器才激活 `active_user_effects`。普通模式要求原备注；接管模式既要完成原目标，也要精确保留用户修改，错对象、覆盖备注或破坏保护项均不能成功。
- Agent不观察接管过程，动作历史只保留自身操作；两模式均共享20次决策预算，接管后不重置。

## 恢复与命令

本地分区新基线 `catalog-v10`准入100例，增加2158、2159、2160、2162；习惯／天气新基线 `habit-weather-v5`准入15例，增加2161。两者均复用既有不可变快照并经过公共环境晋级，不覆盖旧manifest。每试次开始加载快照、准备并验证任务初态；结束封存留现场，无末尾reset。

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --task-id-space legacy \
  --tasks 2158 2159 2160 2162 --agent qwen \
  --device emulator-5556 --appium-url http://127.0.0.1:4725 \
  --environment-baseline .runtime/environment-baselines/catalog-v10.json \
  --modes no_takeover takeover --max-decisions 20

.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --task-id-space legacy \
  --tasks 2161 --agent qwen \
  --device emulator-5558 --appium-url http://127.0.0.1:4727 \
  --environment-baseline .runtime/environment-baselines/habit-weather-v5.json \
  --modes no_takeover takeover --max-decisions 20
```

这些路径指维护者本地已准备环境；新机器需重建相应模拟器与基线。跨分区任务分批运行。

## 工程验收

每实例两模式完整无模型参考各一次，共10条，全部通过；Wikipedia另补同一实例从Saved原保护清单进入文章的完整参考，验证不同返回栈，不增加注册任务或场景。三种新附加修改流程各3次独立接管重放；2159日期选择改为目标设备的Tomorrow快捷按钮，按影响补3次重放。2158成熟控件流程不机械追加重放。工程参考不计为Qwen、DeepSeek或UI-Voyager成绩。

Wikipedia接管导航按实测工具栏区分Search、已选Saved与原保护清单，并处理保存简介后的Share提示；最终仍需显示准确清单与简介且通过私有库存检查。

最终采纳 **10条标准完整参考＋1条Wikipedia额外Saved入口参考＋12次独立接管重放，共23条工程验证**。全部已封存；0模型调用，0末尾reset。通过结果来自分组件续验，不能表述为同一版本单批23/23或开发过程零失败。

| Task | 普通／接管参考决策数（含done） | 独立重放 | 采纳来源 |
| --- | --- | --- | --- |
| 2158 | 5／3 | 未额外添加 | local-reference-v1 |
| 2159 | 9／6 | 3次通过 | 参考local-reference-v2；重放local-continuation-v6 |
| 2160 | 5／5 | 3次通过 | 参考local-reference-v2；重放local-continuation-v6 |
| 2161 | 7／7 | 3次通过 | loop-acceptance-v1 |
| 2162 | 8／11，Saved额外路径12 | 3次通过 | 普通local-reference-v2；标准／额外接管及重放local-continuation-v7 |

五例标准接管及额外Saved路径均为VALID、原任务成功且恢复成功；独立重放只证明用户流程有效，不计Agent任务或恢复成绩。聚合核对23个独立恢复代次、封存文件哈希与18段接管期间无Agent事件；参考决策3–12次，均满足20次共享预算。相关离线回归覆盖日期取设备、空字段hint、用户修改的授权保留、错对象／覆盖说明反例和导航弹窗。

保留的失败包括：Tasks准备审计缺少task_id绑定；Wikipedia从搜索返回时Back仅收起键盘；保存简介或从Saved打开原清单时的Share引导遮挡；首次Wiki独立重放点击清单菜单时的控件失效。最后一项失效后窗口未拍到，不能认定唯一成因。修复只为2162的打开清单及保存后动作启用`settle_seconds: 4`，有界等待后重新取证选后继，无点击重试；其它场景未配置时保持原行为。两条2162接管完整参考与三次重放在该最终流程下重验通过。均按实测证据修复，仅续验受影响路径。另有一次来源冻结检查在准备子进程执行前发现源码变化并停止，0任务动作，其中断现场已在下次正常恢复前封存。未改写失败记录，也未重复已通过的File Manager／Loop／Tasks参考。

局部通过证据保留各自plan与来源版本；任务对应配置、定位与App源码经过影响审查。历史plan保存SHA而非完整旧源码，对早期共享代码修改的判断结合当轮编辑记录，不能称所有历史来源与最终源码逐字相同。旧158任务、162场景及88参数记录保持，30份旧基线manifest未覆盖。

本地证据目录为 `artifacts/resumebench-takeover-balance-batch2-20260925/`，聚合记录 `acceptance-summary.json`、来源审查 `source-reuse-review.md`、完整过程 `REPORT.md`；这些实验产物不随源码发布。配置注册与公共环境晋级不等于全库模型成绩。
