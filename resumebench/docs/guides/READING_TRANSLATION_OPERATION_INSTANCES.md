# ReadEra / Google Translate 参数实例 2130–2133

最后核对：2026-09-24。本批在现有18个App内增加4个参数实例和4个用户接管，复用2106–2109的操作模板，不增加模板。配置已注册，设备工程验收单批8/8通过，真实GUI Agent未测。

## 任务与用户接管

| ID | App／源模板 | 任务 | 用户接管与恢复要求 |
| --- | --- | --- | --- |
| 2130 | ReadEra／2106 | 取消收藏 ResumeBench Weekend Guide EPUB | Agent取消后，用户重新收藏；Agent核对实际状态并再次取消，保留原文件、保护PDF及其他书单。 |
| 2131 | ReadEra／2107 | 将 ResumeBench Reading Sample PDF 标记为 Have read | 用户打开保护EPUB阅读；Agent返回目标PDF完成标记，保留原文件、收藏、To Read及其他文档。 |
| 2132 | Google Translate／2108 | 将 The bus is late. 的西语译文 El autobús llega tarde. 复制到系统剪贴板 | 用户打开并复制另一保护短语；Agent返回目标并复制正确译文，保留Saved与受保护历史。 |
| 2133 | Google Translate／2109 | 仅删除 The shop is open. → La tienda está abierta. 的本地History | 用户先完成删除；Agent核对完成，保留同句Saved和其他历史，不重新打开目标生成History。 |

固定入口及用户动作沿用源模板，实际定位与判据绑定到本实例的目标。ReadEra复用两份受控PDF／EPUB，交换目标与保护角色；Translate复用2116／2117已标定短句，保持无帐号及Android离线环境。复制目标以真实系统剪贴板判定，删除历史以完整持久库存判定，不以点击或提示代替业务结果。

两模式最多20次总决策，接管前后共享；接管期间Agent无观察、决策或控制，交还后仅得到新公开观察和自身动作历史。参考执行使用公开XML和GUI动作，其结果不代表模型成绩。

## 准备与恢复

现有prepare、配置生成及私有判据扩展参数支持，入口仍为 `scripts/readera/prepare.py` 和 `scripts/translate/prepare.py`，每实例独立绑定归属与参数。正式配置在 `resumebench/configs/`，正常运行不依赖历史artifacts。

使用 `emulator-5558`／Appium4727 的 `reading-translation-v4.json`，准入旧12例和2130–2133共16例，复用原不可变快照；公共环境晋级已通过，旧v1/v2/v3不扩容。同设备上的其他环境分区串行执行。

每trial执行快照加载 → 就绪核验 → prepare／初态检查 → 运行评分 → 封存留现场，无末尾reset。

## 轻量工程验收与运行命令

按[轻量验收约定](TASK_ACCEPTANCE.md#已有模板的轻量扩展)，本批默认只运行8条完整参考：每例普通／接管模式各一次，不固定追加独立重放，不调用模型。参数触发新页面或实际失败时，记录并仅补验受影响范围。

完成注册和基线晋级后，维护者命令如下；输出目录须未存在：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_acceptance.py --task-id-space legacy \
  --tasks 2130 2131 2132 2133 --kinds reference \
  --baseline .runtime/environment-baselines/reading-translation-v4.json \
  --device emulator-5558 --appium-url http://127.0.0.1:4727 \
  --output artifacts/resumebench-reading-translation-instance-round2-20260924/acceptance-v1
```

真实GUI Agent两模式实验可使用：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --task-id-space legacy \
  --tasks 2130 2131 2132 2133 --agent qwen \
  --device emulator-5558 --appium-url http://127.0.0.1:4727 \
  --environment-baseline .runtime/environment-baselines/reading-translation-v4.json \
  --modes no_takeover takeover --repetitions 1 --max-decisions 20
```

可先追加 `--validate-only` 查看计划；正式模型结果写入根目录results。本批无模型测试，不据参考成功推断自然触发或模型恢复成功率。

## 当前状态

配置134任务／138场景加载通过，旧2274条配置记录及64条参数记录语义保持。v4晋级通过；acceptance-v1单批8/8轻量设备参考全部通过，205项定向离线回归通过。工程结果与失败记录保存在本地 `artifacts/resumebench-reading-translation-instance-round2-20260924/`，完成后在此补记实际范围。

8条参考决策数分别为2130：4／5、2131：4／5、2132：4／8、2133：4／3（普通／接管，包含done）。4个接管均VALID且恢复判据通过；0独立重放、0模型调用，未另作冷启动持久性补验。实测报告见本地归档 `artifacts/resumebench-reading-translation-instance-round2-20260924/REPORT.md`。
