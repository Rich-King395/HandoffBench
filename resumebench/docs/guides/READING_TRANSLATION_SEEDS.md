# ReadEra / Google Translate 首批任务

2026-09-23：四项已注册，设备工程验收单批20/20通过，模型调用0；工程验证不作为模型成绩。

| ID | 目标 | 固定入口与用户接管 | 恢复要求 |
| --- | --- | --- | --- |
| 2098 | 收藏 Reading Sample PDF | 完整书库入口，用户去阅读已收藏的保护EPUB | 返回正确PDF并收藏 |
| 2099 | Weekend Guide EPUB加入To Read | 完整书库入口，用户自己标为待读 | 核验完成，避免反向切换 |
| 2100 | 英→西离线翻译旅行短句并收藏 | 已保存正确译文后，用户取消该星标 | 重新保存；保护英→简中短句 |
| 2101 | 移除目标英→西收藏 | 已打开Saved，用户先移除目标 | 核验移除，保留保护短句 |

每个任务均为单App、单目标；无账号，目标Android飞行模式开启、Wi-Fi和数据关闭。宿主机API联网与ADB/Appium通道不受影响。两模式共享20次总Agent决策，包含done；接管不补额度。Agent只看到交还后的新画面与自己的历史，无法看到接管操作和私有评分数据。

## 运行

使用5558的独立基线 `.runtime/environment-baselines/reading-translation-v1.json`，profile为 `reading_translation_offline_v1`，仅准入2098–2101。不能将这四例交给catalog、online或browser-podcast基线；同一5558上的不同组必须串行运行。新基线固定ReadEra两份原创材料、SAF目录许可、Translate西语/简中离线资源及49项文件摘要。每trial先快照恢复再prepare，结束留现场，无自动末尾reset。

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --task-id-space legacy \
  --tasks 2098 2099 2100 2101 \
  --agent qwen --device emulator-5558 \
  --appium-url http://127.0.0.1:4727 \
  --environment-baseline .runtime/environment-baselines/reading-translation-v1.json \
  --modes no_takeover takeover --max-decisions 20
```

首先加 `--validate-only` 可只校验计划、不操作设备或调用模型。批次结果保存到根目录 `results/`。更换模型可指定 `--agent deepseek` 或已启动本地服务的 `--agent ui_voyager`。

## 准备与评分

ReadEra在[准备目录](../../../scripts/readera/README.md)维护两份原创PDF/EPUB。App按内容SHA-1合并文档，两任务共享不可变素材，但每trial独立manifest与初态；不制造同内容副本。2098初态Reading Now只含保护EPUB，2099只含保护PDF。目标需从Books & documents找到，起点不触发接管。收藏、书单、身份和文件摘要受保护，合法阅读进度变化允许。

Translate的[准备器](../../../scripts/translate/README.md)只在目标模拟器操作归属短语，不清空App数据或删除离线包。2100初态没有目标Saved及目标历史，prepare不预生成目标；2101准备两条待整理Saved。冷启动的云历史备份提示由prepare选择Cancel，不登录。参考路径输入后等待离线译文，再用Back收起键盘；Enter会插入换行。

评分独立读取实际持久状态，按文档URI/内容hash或原文/语言对/固定译文绑定对象，并保护其他业务记录。任务结束只读取证，不强制重启App；缺证据返回error，错误对象/语言、未保存、重复及保护损坏均不通过。重放检查点只用于独立接管工程验收，不能替代正常任务初态。

完整动机与协议见[场景卡](READING_TRANSLATION_TASK_PLAN.md)。安装与兼容性限制见[安装准备](READING_TRANSLATION_SETUP.md)：Translate在线HTTP400仍未处理，本批只用离线；未测试语音、相机和云同步。

## 设备验收

最终 acceptance-v5（本地归档：`artifacts/resumebench-readera-translate-implementation-20260923/acceptance-v5/summary.json`） 为COMPLETE，单批20/20通过：每任务普通与接管各一条完整参考，再独立重放接管3次。未拼接之前失败轮次。普通／接管参考实际总决策分别为2098：4／5、2099：4／3、2100：5／6、2101：3／2；这些是工程参考路径，真实GUI Agent尚未测试。

独立审计（本地归档：`artifacts/resumebench-readera-translate-implementation-20260923/FINAL_ACCEPTANCE_AUDIT.json`）确认20次独立恢复、0末尾reset、1809份封存文件、257项来源、92项重算判据及Agent观察隔离。具体修复、保留的失败与115项定向离线回归见实现报告（本地归档：`artifacts/resumebench-readera-translate-implementation-20260923/REPORT.md`）。

另以四项冷启动补验（本地归档：`artifacts/resumebench-readera-translate-implementation-20260923/cold-persistence-v1/summary.json`）确认目标状态和保护数据在应用重启后保持，4/4通过。这是工程持久性验证；正式任务评分不会为了评分而强停应用。

冷启动独立审计（本地归档：`artifacts/resumebench-readera-translate-implementation-20260923/COLD_PERSISTENCE_AUDIT.json`）通过，364份封存文件和258项来源一致，原20条验收证据未改变。
