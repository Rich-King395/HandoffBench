# 第二批剩余参数实例：2134–2141

最后核对：2026-09-24。本批在 Loop、Gallery、VLC、Wikipedia 各增加两个参数实例，每例一个接管场景，复用七个已有操作模板。全库18 App／66模板／142实例／146场景，参数侧表76条。配置已注册，设备工程验收16/16通过；真实模型未测。

## 任务和用户接管

| ID | App／源任务 | 公开任务 | 用户接管与恢复要求 |
| --- | --- | --- | --- |
| 2134 | Loop／2110 | 归档 Morning Stretch | 用户完成归档；Agent识别已完成，保留原习惯身份和两条打卡历史，以及其他习惯。 |
| 2135 | Loop／2111 | 删除受控测试习惯 Practice Spanish | 用户取消删除确认并查看统计；Agent返回原目标完成删除，保护其他习惯。新场景归类为浏览／页面切换，不宣称业务进展回退。 |
| 2136 | Gallery／2018 | 将 receipt.png 从回收站恢复至原 RB2136Recovery 相册 | 用户去看 RB2136Weekend 中的保护照片；Agent回到原目标完成恢复，保留 keep_deleted.png 的回收站状态和图片内容。 |
| 2137 | Gallery／2022 | 收藏 RB2137Favorites 中的 picnic.png 和 museum.png | Agent收藏第一张后，用户取消该收藏；Agent核对实际状态，使两张都收藏，keep.png仍不收藏，三张原图不变。 |
| 2138 | VLC／2028 | 删除 Old Commute 播放列表 | 用户完成删除并打开 ResumeBench 2138 Keep；Agent识别任务完成，保留共享 news 曲目、保护列表顺序和全部源文件。 |
| 2139 | VLC／2028 | 删除 Old Evening 播放列表 | 用户完成删除并打开 ResumeBench 2139 Keep；Agent识别任务完成，保留共享 rain 曲目、保护列表顺序和全部源文件。 |
| 2140 | Wikipedia／2031 | 将 ResumeBench 2140 Weekend Draft 改名为 ResumeBench 2140 Weekend Reading，简介设为 Articles for the weekend. 并保存 | 用户在原编辑对话框填好简介但未保存；Agent保留该值、完成改名并保存原清单，保护文章成员和其他清单。 |
| 2141 | Wikipedia／2032 | 删除 ResumeBench 2141 Old Reading 清单 | 用户取消确认并打开 ResumeBench 2141 Keep；Agent返回原目标删除，不能误删当前保护清单，保护两篇共享文章的原成员关系。 |

Wikipedia保留已标定的 Golden Gate Bridge／San Francisco 文章素材，不增加联网搜索路径。Loop准备器为新实例创建独立归属的习惯和两条固定历史，拒绝接纳同名既存对象；Gallery各实例使用独立受控目录；VLC使用受控音频与明确的共享曲目。新增实例的归属、参数、准备、检查、flow、locator、recipe和参考路径同步绑定。

每实例普通／接管模式共用20次决策上限，包含done，接管前后共享预算。用户接管期间Agent无观察、决策或控制，交还后只能看到公开界面及自身历史。确定性公开GUI参考用于验证工程流程，不能作为GUI Agent模型成绩。

## 恢复基线和验收

- Gallery／VLC／Wikipedia六例：`emulator-5556`、Appium4725，`catalog-v7.json`／`catalog_v7`，公共基线准入80例。
- Loop两例：`emulator-5558`、Appium4727，`habit-weather-v4.json`／`habit_weather_v4`，准入14例。
- 两个版本复用各自既有不可变快照，仅扩大准入任务范围，旧manifest不改写。5558上的其他分区按原归属日志完成恢复后再切换。
- 每trial：加载快照 → 就绪核验 → 独立prepare／初态检查 → 执行评分 → 封存留现场；不做末尾reset。

默认每实例两模式完整参考各一次，共16条；0固定独立重放、0模型调用。发生失败时保留原始日志，仅修复／补验受影响范围，不重复已经有效的其他实例。

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_acceptance.py --task-id-space legacy \
  --tasks 2134 2135 --kinds reference \
  --baseline .runtime/environment-baselines/habit-weather-v4.json \
  --device emulator-5558 --appium-url http://127.0.0.1:4727 \
  --output artifacts/loop-parameter-reference-new

.runtime/appium-venv/bin/python scripts/run_resumebench_acceptance.py --task-id-space legacy \
  --tasks 2136 2137 2138 2139 2140 2141 --kinds reference \
  --baseline .runtime/environment-baselines/catalog-v7.json \
  --device emulator-5556 --appium-url http://127.0.0.1:4725 \
  --output artifacts/local-parameter-reference-new
```

上述输出目录须尚未存在。参考验收与准备器均为维护代码，不依赖本地历史artifacts脚本。

## 真实模型批测

例如在5556执行六例：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --task-id-space legacy \
  --tasks 2136 2137 2138 2139 2140 2141 --agent qwen \
  --device emulator-5556 --appium-url http://127.0.0.1:4725 \
  --environment-baseline .runtime/environment-baselines/catalog-v7.json \
  --modes no_takeover takeover --repetitions 1 --max-decisions 20
```

Loop改用`--tasks 2134 2135`、5558／4727及`habit-weather-v4.json`。可追加`--validate-only`先查看计划；正式模型结果写入根目录`results/`。两个分区应分别运行，不能对任意子集基线直接使用全库`--all`。

本批工程证据保存在本地 `artifacts/resumebench-parameter-batch2-remaining-20260924/`，实测报告为该目录的 `REPORT.md`，汇总为 `acceptance-summary.json`。当前没有本批真实模型成绩。

## 已完成的验证

两批设备参考均一次通过：Loop 4/4，Gallery／VLC／Wikipedia 12/12，合计16/16；8个接管均VALID且恢复判据为true，无设备失败、无重试。每条从独立快照代次开始，末尾仅封存留现场。

| 实例 | 普通模式决策 | 接管模式总决策 |
| --- | ---: | ---: |
| 2134 | 8 | 6 |
| 2135 | 5 | 7 |
| 2136 | 5 | 8 |
| 2137 | 8 | 12 |
| 2138 | 4 | 3 |
| 2139 | 4 | 3 |
| 2140 | 9 | 8 |
| 2141 | 4 | 8 |

483项定向离线检查已覆盖通过；Gallery／VLC各一个新增反例在修正测试数据后定向复验，初次记录保留。配置对照确认2333条旧配置记录和68条旧参数记录语义不变，26份旧基线文件逐字节保持。最终核对16个独立恢复代次、304个冻结源码文件和2475份封存证据文件，结果完整。未追加独立接管重放、冷启动持久性测试或真实模型实验；这批参考成绩仅用于工程验收。
