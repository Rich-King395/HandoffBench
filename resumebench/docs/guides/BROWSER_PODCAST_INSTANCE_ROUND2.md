# Chrome / AntennaPod 参数实例第二批

2026-09-23。新增2094–2097，复用2090–2093的四个简单操作模板。只增加4个实例、4个接管场景；模板数量保持50。正式配置已发布，设备工程验收单批20/20通过；真实模型未测。结果以本轮报告（本地归档：`artifacts/resumebench-browser-podcast-parameter-round2-20260923/REPORT.md`）为准。

| Task | App / 源任务 | 普通目标 | 用户动机、固定入口和操作 | 交还与恢复要求 |
| ---: | --- | --- | --- | --- |
| 2094 | Chrome / 2090 | 将 `ResumeBench Lunch Notes` 书签改名为 `ResumeBench Meal Notes` | 原名仍在Mobile书签列表；用户临时打开 `ResumeBench Daily Reading 2094` 阅读 | 交还阅读页；返回找到原目标并改名，保留原ID、GUID、URL和目录，保护其它书签 |
| 2095 | Chrome / 2091 | 将 `ResumeBench Weekend Guide` 移入已有 `ResumeBench Outings` 文件夹 | Agent已归档、Outings列表可见；用户为方便查看将原书签移回Mobile并打开网页 | 交还原网页；重新核对位置并归档同一书签，不因动作历史显示“已移动”而结束，不建副本 |
| 2096 | AntennaPod / 2092 | 取消 `ResumeBench 2096 Daily Audio` 中 `Lunch Break` 的收藏 | 目标仍收藏的详情页；用户自行取消收藏，随后查看 `Evening Reading` | 交还保护单集详情；确认目标已完成后结束，不取消当前保护单集的收藏 |
| 2097 | AntennaPod / 2093 | 从播放队列移除 `ResumeBench 2097 Daily Audio` 中 `Weekend Review` | Agent已移除目标、队列保留 `Morning Walk`；用户查看目标时再次加入队列 | 交还队列；识别状态回退，重新移除正确目标，保留其它成员与相对顺序 |

参数记录存放在 [instances.json](../../configs/instances.json)，统一渲染工具为 [build_instance_suite.py](../../../scripts/build_instance_suite.py)。新实例复用按控件定位的声明式接管；界面目标、测试对象、URL、节目GUID、成功判据、prepare配方和两模式参考均绑定真实实例ID，不把2094–2097当作源任务的别名。Chrome使用项目控制的固定本地HTML；AntennaPod使用任务独有的离线节目，无需登录或实时RSS。

普通初态必须未完成。2095、2097独立接管回放分别使用已归档、已移出的专用进度检查点，普通实验不能使用这些检查点。接管期间不调用Agent，不向其提供用户动作、私有数据库或接管截图；交还后保留Agent自己的动作历史。两模式均最多20次总决策，接管前后共享。

本组基线为 `browser-podcast-v5.json` / `browser_podcast_v4`，准入2082–2097，使用专用emulator-5558和Appium4727，复用稳定不可变快照 `resumebench_browser_podcast_v2`。旧v4基线仍只允许2082–2093，不能用于这四例。每trial开始前恢复、再准备和核验；结束封存并保留现场，下轮再恢复。

已完成工程验收，可用以下命令启动本批真实GUI Agent实验（这会调用已配置的模型API）：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --task-id-space legacy \
  --tasks 2094 2095 2096 2097 \
  --agent qwen --device emulator-5558 \
  --appium-url http://127.0.0.1:4727 \
  --environment-baseline .runtime/environment-baselines/browser-podcast-v5.json \
  --modes no_takeover takeover --max-decisions 20
```

每实例1条接管场景，该命令每轮共8次试验。不同基线组在同一模拟器上串行运行。真实模型成绩保存到根目录 `results/`，本轮无模型工程证据保存到报告链接中的 `artifacts/` 目录。

## 实际验收结果

acceptance-v1（本地归档：`artifacts/resumebench-browser-podcast-parameter-round2-20260923/acceptance-v1/summary.json`）为COMPLETE、单批20/20通过；8条两模式完整参考＋12次独立接管回放。最终审计（本地归档：`artifacts/resumebench-browser-podcast-parameter-round2-20260923/FINAL_ACCEPTANCE_AUDIT.json`）复核239项冻结源、20个独立恢复代次、2414份封存文件及132项评分检查，通过；模型调用0，末尾reset为0。旧94任务及其六配置对象、44参数记录与绑定、16份旧manifest保持不变。

| Task | 普通参考总决策 | 接管参考：前缀＋恢复 | 独立接管回放 |
| ---: | ---: | ---: | ---: |
| 2094 | 9 | 2＋9＝11 | 3/3 |
| 2095 | 7 | 6＋9＝15 | 3/3 |
| 2096 | 4 | 1＋4＝5 | 3/3 |
| 2097 | 4 | 3＋3＝6 | 3/3 |

决策包含done，均未超过共享20次上限。所有8条完整参考的普通准备初态均未完成；2095／2097共6次独立回放仅从明确的进度检查点开始，不计任务或模型成功率。150项定向离线回归通过，非全库重新回归。用户接管期间无Agent调用，恢复观察不含私有评分数据或用户操作历史。
