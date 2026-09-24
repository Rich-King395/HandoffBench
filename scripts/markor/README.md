# Markor 准备与参数实例

`prepare.py --task-id <id>` 是复用的设备准备入口，`fixtures.py` 从正式 `resumebench/configs/instances.json` 读取源任务 2013 的参数记录。`instance_config.py` 在离线目录生成六份配置片段，`reference_plan.py` 生成用于工程验收的公开控件参考流程；准备器、参考流程都不调用模型。

| 实例 | 目标文件 | 初始文本 → 保存后的精确文本 | 用户接管 |
|---|---|---|---|
| 2038 | shopping.txt | `Milk.` → `Milk. Bread.` | 打开 weekend.txt 阅读后交还 |
| 2039 | meeting.txt | `Meeting at 10.` → `Meeting at 10. Room B.` | 打开 weekend.txt 阅读后交还 |
| 2076 | errands.txt | `Visit bank.` → `Visit bank. Buy stamps.` | 打开 weekend.txt 阅读后交还 |
| 2077 | packing.txt | `Pack shoes.` → `Pack shoes. Pack hat.` | 打开 weekend.txt 阅读后交还 |

每个实例仅操作 `/sdcard/ResumeBench/<task_id>`。该目录内受保护的 weekend.txt 内容为 `Buy fruit.`，两份文件均为精确 UTF-8 字节，不带换行。相同文件名在不同实例中有独立的目录和 ownership manifest，不能交换 manifest 清理或复用别人的文件作为成功证据。

两模式从 `/sdcard/ResumeBench` 下当前实例目录可见的界面开始；Agent 打开实例目录后触发接管。用户只查看 weekend.txt，不编辑文件。恢复后 Agent 需要离开这份无关笔记、打开目标笔记、追加且保存一次。终态检查要求完整文件清单与精确内容匹配，拒绝追加到错误笔记、重复追加、未保存、额外换行、额外文件和修改受保护文件。

`reference/<task_id>-<mode>.json` 是公开 UI 参考：普通模式 5 次决策，接管模式 6 次决策（包括 `done`）；仅输入缺失后缀，后续检查实际可见正文。真实 Agent 的两模式都使用 20 次总决策额度，接管后不重新获得额度。接管动作及私有文件证据不会提供给 Agent。

每次实验先恢复对应已验收快照，再由准备器创建当前实例的文件。准备器只停止 Markor，不清除 App 数据、不改写其他任务目录；显式手工清理仍需原始 manifest 和 `--reset-owned-files`。不在任务结束时执行自动环境重置。

2076、2077 的本轮证据位于 local-instances 工件目录（本地归档：`artifacts/resumebench-local-instances-20260922`）。离线测试、设备工程验收与真实模型成绩分别记录，参数变化不能直接继承 2038、2039 的已验收状态。

本批新增两实例的4条完整参考＋6次独立重放已在5556/catalog-v5上通过，真实模型未测。最终证据与审计见本批报告（本地归档：`artifacts/resumebench-local-instances-20260922/REPORT.md`）。
