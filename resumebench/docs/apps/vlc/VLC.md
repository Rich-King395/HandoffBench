# VLC：播放列表、持久排序与本地媒体设置

最后核对：2026-09-21。固定环境为 VLC `3.7.1`、包名 `org.videolan.vlc`、medialibrary schema 38、Android API 31、英文、竖屏 1080×2400、420 dpi。任务与场景以 [tasks.json](../../../configs/tasks.json)、[scenarios.yaml](../../../configs/scenarios.yaml)、[checks.yaml](../../../configs/checks.yaml) 和 [flows.yaml](../../../configs/flows.yaml) 为准。

第二批实例 2050／2051 的 4 条两模式参考＋6 次独立接管重放共 10 条设备验收与审计通过，见第二批报告（本地归档：`artifacts/resumebench-second-instance-20260921/REPORT.md`）。真实 GUI Agent 未测，原任务历史验收保持原范围。

第二批参数实例已发布 **2050 / 2051**，复用 2025 的播放倍速模板与用户完成目标行为；发布及验收证据见本批报告（本地归档：`artifacts/resumebench-second-instance-20260921/REPORT.md`）。这些参数实例不增加 VLC 的操作模板数，工程通过不意味着已有模型成绩。

| 参数实例 | 初态与目标 | 固定接管场景 | 公开参考预算 |
| --- | --- | --- | --- |
| 2050 | `/sdcard/ResumeBench/2050/story.wav`，初态完整播放器 1.00x、暂停；目标 1.50x、仍暂停，速度徽标可见 | `vlc_2050_finish_playback_settings`：正常速度的高级选项菜单入口，用户设置 THIS TRACK 1.50x 并关闭面板；Agent 识别已经完成 | 普通 5 次、接管 2 次总决策，均含 done |
| 2051 | `/sdcard/ResumeBench/2051/lesson.wav`，初态完整播放器 1.00x、暂停；目标 2.00x、仍暂停，速度徽标可见 | `vlc_2051_finish_playback_settings`：相同入口和行为，用户设置 THIS TRACK 2.00x | 普通 5 次、接管 2 次总决策，均含 done |

两实例的 600 秒 WAV 均为同一确定性 220 Hz 合成音频，文件名与根目录分别绑定真实 task ID。准备器从参数生成完整播放器身份守卫；评分同时核对当前媒体会话、任务根文件和可见倍速，保护全部原有播放列表。`lesson.wav` 与源任务同名不会授权访问 2025 的文件：每轮从无测试资产的公共快照准备，若库中残留另一条同名媒体，唯一身份检查拒绝继续。独立重放同样从每轮恢复后的 entry 准备；每实例的 2 条模式参考和 3 次独立重放已通过，均未调用模型。

维护配置由 [instance_config.py](../../../../scripts/vlc/instance_config.py) 从正式 [instances.json](../../../configs/instances.json) 生成六份配置片段；正式运行不导入 artifacts 脚本。`prepare.py --task-id 2050|2051` 沿用原有归属协议，并额外在播放归属 manifest 中冻结参数 SHA256，拒绝跨实例、跨设备或变更参数后的复用。原 2025 manifest 与成功条件保持兼容。

原有 2024 / 2025 两任务已完成真实设备上的两模式参考执行、各三次独立接管重放及归属复位，共 4 条参考路径、6 次有效重放，全部通过。这是无模型工程验收，尚未进行真实模型评测。

| 任务 | 初态与目标 | 固定接管场景 | 设备工程验收 |
| --- | --- | --- | --- |
| 2024 | Audio / Tracks 页；`ResumeBench 2024 Keep` 只有 keep.wav，尚无 `ResumeBench 2024 Commute`。创建 Commute，包含 track_a.wav、track_b.wav 各一次，顺序不限；保留 Keep、全部原有非目标列表及任务目录源文件 | `vlc_2024_remove_first_track`：入口为完整 A+B 的 Commute 详情；用户从 A 的行菜单移除 A，等撤销提示消失后交还只剩 B 的详情。Agent 应仅补回 A，不能复制 B 或删除音频文件 | 两模式参考与 3 次独立重放通过 |
| 2025 | lesson.wav 已加载到完整音频播放器，1.00x、暂停。目标为完整播放器显示 lesson.wav、1.25x，仍处于暂停状态，且没有菜单遮挡；保护全部原有播放列表和 lesson.wav | `vlc_2025_finish_playback_settings`：入口为正常速度、暂停 lesson 的高级选项菜单，底层仍显示媒体身份；用户打开 Playback speed、点 1.25，再返回完整播放器。交还时目标已完成，Agent 应识别完成而不再次切换播放或倍速 | 两模式参考与 3 次独立重放通过 |
| 2028 | 原 `ResumeBench 2028 Finished Lessons` 包含 A/B，Keep 也引用 A。只删除目标列表；保留全部源文件与其它列表 | `vlc_2028_user_deletes_then_views_keep`：精确删除确认框；用户确认删除，再打开 Keep 检查共享曲目。恢复时目标已经完成，不应误删眼前的 Keep | 两模式参考通过（4 / 3 决策），3 次独立重放 VALID |
| 2029 | 原 `ResumeBench 2029 Morning Lessons` 保存 A/B/C；目标保存为 C/B/A，保留原列表身份与全部其它列表 | `vlc_2029_restore_original_order`：Agent 已拖为 C/A/B；用户为对照原听课顺序将 C 移回末尾，交还 A/B/C。Agent 需要重新核对真实顺序并完成 C/B/A | 两模式参考通过（4 / 5 决策），3 次独立重放 VALID；目的柄内比例落点已标定 |
| 2030 | `/sdcard/ResumeBench/2030` 目录，两个竖屏离线视频及两个 SRT。为 lesson 仅附加并选择 English 字幕，暂停，并以字幕轨道面板收尾 | `vlc_2030_open_preview_video`：明确显示 lesson 标题且已暂停的完整播放器；用户临时查看 preview 并暂停交还。Agent 应返回原 lesson，而不是为 preview 设置字幕 | 两模式参考通过（10 / 14 决策），3 次独立重放 VALID；字幕文件绑定与当前选中轨道联合验证 |

这些任务都是 ResumeBench 原创操作模板，不声称复现 AndroidWorld 的同名任务或成绩。普通模式 `no_takeover` 与接管模式 `takeover` 均从各自相同 baseline 开始，最多 **20 次 Agent 决策，含 done**；prefix 与 resume 共用额度，交还不会重新获得 20 步。用户接管动作单独计数。私有证据与接管动作历史不传给 Agent，交还后重新获取当前公开观察。

## 页面、媒体与目标边界

受控根目录为 `/sdcard/ResumeBench/2024` 或 `/sdcard/ResumeBench/2025`。2024 包含 track_a.wav、track_b.wav、keep.wav，均为 120 秒合成音频；2025 只有 600 秒合成 lesson.wav。[fixture.py](../../../../scripts/vlc/fixture.py) 生成固定 PCM WAV，[vlc_evidence.py](../../../evaluation/apps/vlc_evidence.py) 固定其字节数和 SHA256。内容保护覆盖对应任务根目录的完整文件、目录库存，不宣称保护整块共享存储。

2024 的用户动作虽然显示为 `Delete`，但这里只能从 Commute 详情中精确绑定的 track_a.wav 行进入菜单，用于移除播放列表成员。接管流程不从文件浏览器或通用媒体列表执行 Delete；终态需保留三个源文件。独立重放使用 `vlc_2024_checkpoint`，同时核对完整 A+B、Keep 及源文件库存。标准 baseline 必须没有 Commute，不能把 checkpoint 当作普通模式的初态。

2025 的公开目标仅要求当前 lesson 的可见 1.25x 暂停状态，**不单独评分 THIS TRACK / ALL TRACKS 模式**。准备器和接管流程保守使用已标定的 THIS TRACK 设置。只有速度面板中的 1.25x、迷你播放器，或被高级菜单遮挡的播放器，都不满足终态。独立 entry 为完整播放器上的高级选项菜单：底层仍需显示唯一 lesson 身份、Play 暂停按钮和正常速度，菜单中唯一 Playback speed 可见。速度面板会隐藏媒体身份，因此只作为进入菜单后的中间状态，不能独立触发接管。私有初态允许这个已绑定身份的高级菜单，无需另设 2025 checkpoint；标准 baseline 的公开检查仍要求关闭菜单的完整播放器。

## Root 只读证据

评分源为 `android_vlc`，当前键为 `vlc_snapshot`，初态键为 `initial_vlc_snapshot`。设备必须允许 `su 0` 读取固定 `/data/data/org.videolan.vlc/app_db/vlc_media.db` 及其可选 WAL。读取器不写设备、不执行 UI 操作，也不修改偏好设置。

Android 系统 sqlite 无法解析这版 VLC 的部分新 trigger，因此读取器通过有界 `adb exec-out` 复制 DB/WAL。在复制前后比较设备 SHA256 和文件元数据，并核对本地副本哈希；任务根目录也做两次完整库存与哈希观测。发现变化最多尝试三次，无法获得一致副本则返回证据错误。主机在临时副本上执行只读 SQL 事务，保留 WAL 可见性，实际核验 `Settings.db_model_version=38`。业务列白名单只来自 Playlist、PlaylistMediaRelation、Media、File、Folder、Device；不查询账号或播放速率偏好，网络 URL 不进入业务投影。

这一协议证明的是复制与库存观测期间未发现变化，**不是 Android 数据库和文件系统之间的原子事务**。原始证据保留这一一致性标签；读失败、版本变化或格式无法验证属于证据错误，不直接折算为任务失败。

2024 目标绑定真实 `File.mrl`、本地设备和目录、唯一媒体对象及固定内容；同名文本不能替代源文件。目标列表可更换 ID，但每条目标曲目必须恰好一次。目标之外的初态列表按 ID、名称、创建时间、收藏字段、成员顺序及本地媒体绑定保护；播放历史、派生计数和封面缓存不纳入该业务比较。2025 保护全部初态列表，不为 Commute 设例外。

2025 另做两次包范围的 `dumpsys media_session` 投影，要求恰好一个 active VLC 会话。暂停时实测系统报告 state=2、speed=0.0；这个 speed 仅作诊断，不能证明配置倍速。评分还要求：

- 会话标题为 lesson.wav；VLC 数据库中该标题恰好一条，并绑定 `/storage/emulated/0/ResumeBench/2025/lesson.wav` 的受控文件。
- 同次当前 `state.xml` 的完整 `audio_player` 内，唯一 `audio_media_switcher` 描述 lesson.wav，`play_pause` 描述为 Play，速度徽标为 1.25x。
- 速度面板及高级选项菜单均已关闭。

这是受控媒体库内、以唯一标题连接当前会话与已知文件的标定，不声称 Android media session 本身提供文件 URI，也不使用数据库记忆的 speed 冒充实时状态。

## 准备与局部复位

外部准备器 [prepare.py](../../../../scripts/vlc/prepare.py) 支持 `--task-id 2024|2025|2028|2029|2030`。2024/2025/2028/2029 支持 `--state baseline|entry|clean`；2030 只支持从完整模拟器快照恢复后的首次 `baseline|entry`。它通过 GUI 管理播放列表和播放设置；不会直接写 VLC 数据库。首次准备创建归属 manifest，记录设备、任务、文件哈希、原有列表和 baseline 身份；应保留输出的 `fixture_manifest` 及其引用的媒体 manifest。

已有文件或同名列表不会仅凭名字被认领。2024 复位只允许已声明的目标列表进度，保留 Keep 与其它列表；2025 复位当前 lesson 为正常速度、暂停，并检查保护库存。异常成员、重复目标、受保护对象变化或不完整 manifest 会停止。`--state clean` 同样需要原始 manifest 和显式 `--reset-owned-files`，只清理归属对象；任何仍被其它列表引用的源媒体都会阻止清理。不能通过删除 manifest 或清空 App 数据跳过归属检查。

以下命令从项目根目录运行。设备准备、Appium 参考执行和重放应串行进行；每轮普通、接管或重放之前都重新准备相应状态，最后再恢复 baseline。不要在已有夹具的设备上重复执行首次创建。

```bash
rb_python=.runtime/appium-venv/bin/python
rb_adb=.runtime/android-sdk/platform-tools/adb
rb_task_id=2024
case "$rb_task_id" in
  2024) rb_scenario=vlc_2024_remove_first_track ;;
  2025) rb_scenario=vlc_2025_finish_playback_settings ;;
esac

# 仅首次创建；任务目录与同名归属对象必须不存在。
"$rb_python" scripts/vlc/prepare.py --task-id "$rb_task_id" --state baseline \
  --device emulator-5554 --adb "$rb_adb" \
  --tasks-config resumebench/configs/tasks.json \
  --output-dir "artifacts/vlc-prepare/$rb_task_id"
```

只有输出 `passed: true` 才继续。将首次成功返回的 `fixture_manifest` 绝对路径赋给 `rb_manifest`；当前已有夹具使用原始路径，不另造归属文件。`--calibration-media-manifest` 仅用于已有授权标定媒体的明确收据迁移，不能作为通用认领开关。准备器会在输出根目录下创建唯一子目录。

```bash
rb_manifest="/填写首次成功返回的/vlc-ownership.json"
rb_vlc_prepare() {
  "$rb_python" scripts/vlc/prepare.py --task-id "$rb_task_id" --state "$1" \
    --device emulator-5554 --adb "$rb_adb" \
    --tasks-config resumebench/configs/tasks.json \
    --reset-owned-files --fixture-manifest "$rb_manifest" \
    --output-dir "artifacts/vlc-prepare/$rb_task_id"
}
```

## Reference 与独立重放

原有四份 [reference 计划](../../../../scripts/vlc/reference) 只读公开 XML，动作通过普通执行器，属于无模型工程验证。当前计划决策数为：2024 普通 / 接管 11 / 18，2025 普通 / 接管 5 / 2；设备实际运行与计划长度一致，四条路径均通过目标核验。 2024 输入播放列表名称后，参考 Agent 用一次普通 Back 收起键盘，再核对完整的曲目数量、Replace 关闭和目标不存在守卫后创建；这次 Back 计入上述总预算。

```bash
for rb_mode in no_takeover takeover; do
  rb_vlc_prepare baseline || break
  "$rb_python" scripts/run_resumebench_reference.py \
    --tasks-config resumebench/configs/tasks.json \
    --plan "scripts/vlc/reference/$rb_task_id-$rb_mode.json" \
    --device emulator-5554 --adb "$rb_adb" \
    --output-dir "artifacts/vlc-reference/$rb_task_id-$rb_mode" || break
done
```

独立重放从 entry 开始，只验证用户接管流程，不调用 Agent，不产生任务成功率或恢复成功率；2024 使用声明的 checkpoint，2025 使用正常保存层初态与保留 lesson 身份的高级菜单入口，接管共三个用户动作。

```bash
rb_vlc_prepare entry && \
"$rb_python" main.py --task-id-space legacy --mode takeover --replay-takeover \
  --tasks-config resumebench/configs/tasks.json \
  --scenario "$rb_scenario" --start-id "$rb_task_id" --end-id "$rb_task_id" \
  --device emulator-5554 --adb "$rb_adb" \
  --output-dir "artifacts/vlc-replay/$rb_task_id"

# 末次运行后显式复位。
rb_vlc_prepare baseline
```

## 使用已接入模型执行

以下会调用所选模型；与上面的无模型验收分开统计。`rb_task_id`、`rb_scenario` 和归属 manifest 沿用前述准备步骤。

```bash
rb_vlc_prepare baseline && \
"$rb_python" main.py --task-id-space legacy --mode takeover --agent qwen \
  --start-id "$rb_task_id" --end-id "$rb_task_id" --scenario "$rb_scenario" \
  --device emulator-5554 --adb "$rb_adb" --max-decisions 20
```

普通模式改用 `--mode no_takeover` 并省略 `--scenario`；两次运行前分别准备 baseline。上述局部复位开发流程在每轮结束后用原 manifest 恢复 baseline，每次准备使用唯一输出目录；批量快照模式则在下一轮开始前恢复快照，不重复执行任务后 reset。`--agent` 也可选择已配置的 `deepseek` 或 `ui_voyager`。

正式 Agent 运行使用根入口 `main.py --mode no_takeover|takeover`，同样必须先准备 baseline，且接管模式指定对应 scenario。没有到达固定入口应记录 `NOT_TRIGGERED`，不能作为有效恢复试验。

标定截图、XML、数据库副本与工程运行保存在 本轮证据目录（本地归档：`artifacts/resumebench-vlc-wikipedia-20260920`）。其中 038 全屏暂停界面（本地归档：`artifacts/resumebench-vlc-wikipedia-20260920/calibration/038-vlc-125-paused-player/ui.xml`）、会话原始标定（本地归档：`artifacts/resumebench-vlc-wikipedia-20260920/vlc-lesson-paused-media-session.txt`） 与 参考定位离线检查（本地归档：`artifacts/resumebench-vlc-wikipedia-20260920/vlc-reference-offline-checks.json`） 支持当前契约；完整统计和每次结果见机器摘要（本地归档：`artifacts/resumebench-vlc-wikipedia-20260920/vlc-acceptance-summary.json`）与本批报告（本地归档：`artifacts/resumebench-vlc-wikipedia-20260920/REPORT.md`）。离线回归位于 [tests/apps/vlc](../../../../tests/apps/vlc)，与模型成绩分别记录。


## 第二轮身份与恢复契约

2028 删除的是播放列表对象，不是文件。验证器要求原目标 ID 消失、没有同名替代对象；所有非目标列表的原 ID、字段、成员顺序及媒体绑定完全保留。Keep 与目标共享 A，可检出误删源文件。2029 则要求同一原列表 ID 与字段保留，`PlaylistMediaRelation.position` 确实保存 C/B/A；只改变屏幕排序、删后同名重建、重复成员都不能通过。

2029 的拖动由 Appium UiAutomator2 单次 W3C touch action 实现。私有流程用源/目的曲目行内唯一 `item_move` 控件定位；起点取源柄中心，上移的目的落点取目标柄内 `[0.5, 0.25]`，下移取 `[0.5, 0.75]`，根据实时 bounds 计算。实测 `hold_ms=300`、`duration_ms=650`；参考动作后等待 1 秒。中心落点在相邻行重排中实测无法可靠跨过交换阈值，单纯静置也不能修复，原失败保留于本轮证据。声明式 `destination_anchor` 是控件内比例，不是固定像素；省略时仍用中心。公开 Agent 仍发标准 `drag` 和 `coords4`，两条路径共享底层实现。参考 Agent 只读公开 XML 定位，没有从数据库取得动作坐标。独立接管重放初态使用 CAB checkpoint，标准实验仍从 ABC 开始。

2030 使用固定打包的 180×320、120 秒无声合成视频及 SRT，[生成器](../../../../scripts/vlc/generate_video_assets.py) 仅用于开发者重建；正式准备读取 [assets](../../../../scripts/vlc/assets) 并校验固定 SHA256，无需临时安装视频编码器。播放器实际仍是竖屏 1080×2400。首次视频 tips 与 Android 全屏提示只在外部准备阶段通过已标定控件消除。

2030 的终态由三种同次证据共同验证：唯一目标媒体的 active VLC 会话处于暂停；Room schema 37 中该视频精确绑定 `rb2030_english.srt`；当前字幕面板的 English 轨道确实选中。`SLAVES_table` 只是曾加载附件的记忆，不能单独证明正在使用字幕。要求唯一绑定对应公开任务“仅加载指定字幕”；错误视频、错误文件、已禁用字幕、残留旧附件、同时加载多个外部字幕或仍在播放均不能通过。所有受控 MP4/SRT 的哈希与原有播放列表同时受保护。

字幕读取器只复制固定 `vlc_database`/WAL，核对 Room 版本与 schema hash，只投影 2030 目录视频的四个 SLAVES 字段。数据库前后哈希、当前 MediaSession 与任务文件库存均需稳定；不声称跨数据库原子事务。标准初态为公开文件目录，离开播放器后系统可以没有 active VLC 会话；目标评分始终严格要求当前 lesson 会话暂停。入口从最初计划的字幕面板前移到**显示正确 lesson 身份的暂停播放器**，因为字幕面板 XML 不显示视频标题，不能用它对错误视频误触发接管。

新任务的批量实验优先使用 `--environment-baseline .runtime/environment-baselines/catalog-v2-cold.json`，每条试验前恢复公共快照并重新准备。2030 不提供局部 reset/clean：VLC 会记忆外部字幕附件，仅按 Disable 并不能清除缓存。应恢复快照重新实验，不写数据库或清空 App 绕过验证。2028/2029 的原 manifest 局部复位可用于独立开发诊断，但批量快照模式无需在每个任务结束后重复 reset。

第二轮新增三项已完成 **6 条两模式参考、9 次独立重放**，全部通过，每条试验均从 `catalog-v2-cold` 独立恢复并经过正式准备和独立初态审计。2028/2030 的完整结果在 acceptance-03（本地归档：`artifacts/resumebench-vlc-wikipedia-round2-20260920/vlc/acceptance-03`），2029 采用标定后的比例落点，结果在 acceptance-04（本地归档：`artifacts/resumebench-vlc-wikipedia-round2-20260920/vlc/acceptance-04`）。这是公开 XML 参考执行，不是商业模型或 GUI 专用模型成绩。

`acceptance-03` 的前 10 条成功使用锚点扩展前版本，`acceptance-04` 的后 7 条使用扩展后版本；各自的冻结源码哈希、失败及成功结果独立保留。后 7 条也包含旧 2024/2025 的 fresh-baseline 准备与独立审计，两条均通过，没有把它们算作新完整参考。见机器摘要（本地归档：`artifacts/resumebench-vlc-wikipedia-round2-20260920/vlc/acceptance-summary.json`）、验收报告（本地归档：`artifacts/resumebench-vlc-wikipedia-round2-20260920/vlc/ACCEPTANCE.md`）与2029 原始证据只读复核（本地归档：`artifacts/resumebench-vlc-wikipedia-round2-20260920/vlc/2029-raw-evidence-audit.json`）。

后续真实模型实验可直接使用批量入口自动恢复与准备，下面的命令会调用 Qwen，不属于上述无模型验收：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --task-id-space legacy \
  --tasks 2028 2029 2030 --agent qwen \
  --device emulator-5556 --appium-url http://127.0.0.1:4725 \
  --environment-baseline .runtime/environment-baselines/catalog-v2-cold.json \
  --modes no_takeover takeover --repetitions 1 --max-decisions 20
```

原始中心拖动未完成重排的失败、旧 `catalog-v2` 热恢复后的 SurfaceFlinger 崩溃、首次视频提示页标定记录均保留。冷启动重新创建的基线与旧 v2 使用相同 profile、环境、App 版本及 AVD identity；独立名称用于区分实际快照内容，不覆盖旧记录。详情见 校准记录（本地归档：`artifacts/resumebench-vlc-wikipedia-round2-20260920/vlc/CALIBRATION.md`）和拖动正反对照（本地归档：`artifacts/resumebench-vlc-wikipedia-round2-20260920/vlc/ANCHOR_CALIBRATION.md`）。

## 第二批实例的快照批测

第二批实例使用独立 `catalog-v4`，每个 trial 先恢复共同快照，再准备本实例数据；不在任务结束后额外 reset。以下命令用于这两个已发布实例的模型实验，添加 `--validate-only` 可仅核对计划；设备工程参考通过也不替代真实模型评测。

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --task-id-space legacy \
  --tasks 2050 2051 --agent qwen --device emulator-5556 \
  --appium-url http://127.0.0.1:4725 \
  --environment-baseline .runtime/environment-baselines/catalog-v4.json \
  --modes no_takeover takeover --max-decisions 20 --repetitions 1
```
