# 本地创建／编辑参数实例 2122–2129

更新：2026-09-24。固定18个App后的第一批扩展，复用7个已有模板，新增8个任务实例及8个接管场景。当前正式注册为18 App／66模板／130实例／134接管；参数侧表64条。**设备工程验收合计40条通过（中断前20＋续验20）；真实模型未测。**

| Task | App／源模板 | 公开任务 | 用户接管与恢复 |
| --- | --- | --- | --- |
| 2122 | Markor／2012 | 新建shopping.txt，全文Buy milk. Buy bread. | 在独立2122目录中，用户新建并保存Buy milk.；Agent只补剩余文字，保护keep.txt |
| 2123 | Markor／2012 | 新建meeting.txt，全文Bring notes. Bring laptop. | 在独立2123目录中，用户保存第一句；Agent补齐并保存，不能重复创建或追加 |
| 2124 | Contacts／2002 | 创建ResumeBench Casey，Mobile2025550116、Home邮箱casey.create@example.com | 空表单中用户先填号码但未保存；Agent填写其余字段，准确保存唯一联系人 |
| 2125 | Contacts／2004 | 原ResumeBench Morgan号码2025550128→2025550192，邮箱morgan.old@example.com→morgan.new@example.com | 编辑页中用户先改邮箱、未保存；Agent补改号码并保存原身份；仅复用部分完成场景 |
| 2126 | Clock／2001 | 创建启用的6:30 AM工作日闹钟 | 新闹钟已保存且展开，用户加Morning reading标签；Agent保留标签并完成重复规则 |
| 2127 | Clock／2005 | ResumeBench school run每日6:15 AM→工作日6:45 AM | 展开且仍每日重复时，用户取消周末，保留当前时间；Agent重读状态决定补做或结束 |
| 2128 | Calendar／2003 | 设备日期D+1创建ResumeBench equipment check，11:00–11:30 | 未保存新表单中用户加Bring the inventory sheet.；Agent保留说明，设置日期时间并保存唯一事件 |
| 2129 | Calendar／2006 | D+1的ResumeBench study meeting从09:00–09:30改为14:00–15:00 | 原事件编辑页中用户只改开始时间；Agent检查自动联动后的结束时间、修正并保存原事件 |

每例独立绑定真实task ID、对象、初态、目标与保护条件。Markor只访问各自`/sdcard/ResumeBench/<task_id>/`；Clock保护两个原始关闭闹钟；Contacts禁止额外或重复记录，编辑任务保护原contact/raw身份；Calendar只准备独立LOCAL受控容器与原事件，使用Asia/Shanghai，在准备阶段冻结设备日期。批次通过已核验的准备收据及SHA-256绑定运行日期；若prepare与run之间跨午夜，初态阶段拒绝执行，需重新准备，不能静默改日。独立调用main且未提供准备收据时，仍在运行初态核验时冻结日期。2128／2129公开目标在初态核验后附加实际目标日期，两个模式口径相同；运行过程中不重新计算。

2127保持原`3_or_4_progress_assistance`标签：如果Agent已经改好时间，接管可能直接完成任务。接管脚本不向Agent暴露操作；附加标签／说明的取值仍隐藏，只通过交还后的公开页面观察。所有Agent运行共用20次决策，接管前后不重置额度。

## 运行

本机新基线`.runtime/environment-baselines/catalog-v6.json`已通过完整公共环境推广核验，准入74个本地实例：157、2001–2053、2070–2081、2122–2129。它复用`resumebench_catalog_v4`不可变快照，旧catalog-v5仍只准入66例。公共基线核验不等于新增任务验收通过；其他App分区维持原范围。

从仓库根目录运行；Appium4725须可用：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --task-id-space legacy \
  --tasks 2122 2123 2124 2125 2126 2127 2128 2129 \
  --agent qwen --device emulator-5556 \
  --appium-url http://127.0.0.1:4725 \
  --environment-baseline .runtime/environment-baselines/catalog-v6.json \
  --modes no_takeover takeover --repetitions 1 \
  --max-decisions 20 --on-task-error continue
```

可先追加`--validate-only`离线核对。每trial开始前加载一次快照，prepare生成该实例独立初态；结束封存留现场，无末尾reset。不能将全库`--all`交给这一子集基线。模型结果仍写入根目录`results/`。

## 维护与验收

参数声明位于`resumebench/configs/instances.json`，正式任务／检查／流程／定位／场景／配方和绑定文件一起生成。准备与参考路径分别在`scripts/markor/`、`contacts/`、`clock/`、`calendar/`；以App归类，不新增八份重复实现。维护用参考轨迹不是GUI Agent策略，也不算模型成绩。

Calendar参考JSON用于固定测试时钟D=2026-09-20；在其他设备日期做无模型参考时应使用`instance_config.reference_plan(..., device_date=...)`重新生成。正式模型任务的日期由设备证据解析。

每实例已完成两条完整公开GUI参考和三次独立接管重放，合计16参考＋24重放通过。中断前`acceptance-v1`封存2122–2125的20条；续验`acceptance-remaining-v1`完成2126–2129的20条，共有维护来源哈希一致。原批摘要保持中断时状态；未封存的原Clock试次不计入通过数，其现场由下一次前置恢复保存。这里是同源码跨中断合计40条验收，不是单批40条无中断运行。

| Task | 普通模式参考决策 | 接管模式参考决策 | 独立接管重放 |
| --- | ---: | ---: | ---: |
| 2122 | 9 | 4 | 3/3 |
| 2123 | 9 | 4 | 3/3 |
| 2124 | 12 | 10 | 3/3 |
| 2125 | 13 | 9 | 3/3 |
| 2126 | 11 | 11 | 3/3 |
| 2127 | 11 | 9 | 3/3 |
| 2128 | 18 | 17 | 3/3 |
| 2129 | 14 | 9 | 3/3 |

表中均为确定性参考执行，不能作为Qwen、DeepSeek或UI-Voyager成绩。2125参考读取公开系统浮动文本菜单所在窗口（`public_ui_all_windows`）；该设置只用于工程参考，没有扩大真实模型的观察接口。独立重放只验证接管流程VALID，不生成任务成功率或恢复率。

标定失败、会话中断与旧日志均保留。完整证据及最终审计留本地`artifacts/resumebench-parameter-batch1-20260924/`，不随源码发布，正式运行不依赖该归档。

最终独立审计通过：40个独立恢复代次、4580份封存文件及32个接管区间已核验；8个初态均为initial=true、goal=false，16个参考终态与原评分一致，8个接管恢复判据为true。Calendar四条参考均绑定准备日期2026-09-20与目标日期2026-09-21，2129保留原事件身份和说明；Contacts2125保留原联系人及raw身份。当前状态封存为RESULT_SAVED、needs_recovery=true，下次试验前恢复；没有末尾reset。本批未单独进行App冷启动持久性补验。
