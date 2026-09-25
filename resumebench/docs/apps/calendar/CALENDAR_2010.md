# Calendar 2010：删除取消的会议，保留另一会议的用户备注

实例 **2010** 属于新模板 `calendar_delete_event_preserve_other`。它使用同一个专用 LOCAL `ResumeBench` 日历中的两条合成事件，时区 Asia/Shanghai、2026-09-21，均为非全天、不重复、空备注：

| 别名 | 标题 | 时间 | 公开要求 |
|---|---|---|---|
| A | ResumeBench cancelled briefing | 10:00–10:30 | 删除原事件 |
| B | ResumeBench review checkpoint | 14:00–14:30 | 保留原事件、时间及已有或用户补充的备注 |

当前已正式注册任务2010及接管场景 `calendar_2010_protect_review_note`，完成设备标定、三次正式用户流程重放和一次真实 Qwen 两模式配对。**三次重放均 VALID；无接管模式任务成功，有接管模式的流程 VALID，但 Agent 提前结束，任务和恢复均失败。** 该失败保留为 benchmark 结果，没有重跑或追加决策预算。

## 接管场景与同一公开目标

用户在 A 的已保存详情页接管，临时转去 B 的编辑页，添加 `Bring the review checklist.` 并保存，交还时停在 B 的已保存详情。Agent 需要识别当前对象已变成 B，继续删除 A，并保留 B 的用户备注。实测八个动作是：关闭 A、打开 B、编辑、收起键盘、填备注、收起键盘、保存、从日程页重新打开 B。该版本的保存返回日程页，必须重新打开 B 才符合交还检查。

关闭 A 后的一张即时截图仍处于详情退出动画中，严格日程检查为 false。稳定初态及保存后日程均为 true；正式流程通过等待稳定控件继续，不把动画帧当作成功，也不放宽检查。交还要求同一个已保存详情容器内的 B 标题、原时间及确切备注，并排除编辑器、保存按钮和对话框。

普通模式与接管模式使用相同公开删除/保留目标。具体备注答案、A/B 数据库 ID 和用户操作历史不传给 Agent。只有完整且 VALID 的用户流程才会激活私有 `active_user_effects`，使终态规则要求 B 精确保留该备注。普通模式、未触发接管仍要求 B 备注为空；单看模式字符串或终态出现了备注不产生授权。

## 私有评分范围

[calendar_transition_checks.py](../../../evaluation/apps/calendar_transition_checks.py) 由 checks v5 分派：

- 初态 `expectation: events` 精确绑定两个不同 live event ID，不允许额外事件、tombstone 或额外日历容器。
- 终态 `event_transition` 要求原 A 物理缺失，或相同 A ID/calendar ID 的 `deleted=1` tombstone；本次实测采用物理删除，tombstone 分支仅有离线规则覆盖。
- B 必须保持原 event ID/calendar ID、标题、日期时间、时区、非全天和非重复；同名同值重建、新增对象或误删 B 都失败。
- B 备注只按声明的有效用户授权改变，SQL NULL 与空串是语义空值，字面 `NULL` 或空格不算空备注。
- 完整证据与目标不符为 false；缺初态、读失败、计数/类型不一致、重复 ID、孤儿记录或错误私有授权为 error。

Provider 只用于私有初态和终态评分。接管触发、导航、填写和保存均使用 UI，初态与授权上下文不进入 Agent 观察、入口轮询或用户流程。具体 task_success / recovery_success 继续采用运行器现有定义，不从独立流程重放推导 Agent 成功率。

保护范围限于原身份、标题、日期/起止时间、时区、非全天、非重复及备注，不能泛化为保护所有 Calendar 字段。地点、参会者和提醒未纳入当前 Provider 投影和评分。初态与终态完整容器核对也不能证明这些未读取的字段未变化。

## 外部初态与复位

[prepare_calendar_2010.py](../../../../scripts/calendar/prepare_calendar_2010.py) 在评测之外执行。省略 `--tasks-config` 时可用于注册前的受控标定，环境仍固定为 Calendar `2021.23.2-379299120-release`、API31、en-US、1080×2400、420dpi、Asia/Shanghai。若提供任务库，必须存在2010且环境与配方一致。

```bash
# 首次：已知 LOCAL 容器中的事件必须为空；先由旧任务各自的 helper 清理遗留。
.runtime/appium-venv/bin/python scripts/calendar/prepare_calendar_2010.py \
  --device emulator-5554 --state entry --seed-test-events \
  --output-dir artifacts/calendar-2010-calibration

# 使用首次成功准备生成的完整 fixture_manifest.json，另一次运行前复位。
.runtime/appium-venv/bin/python scripts/calendar/prepare_calendar_2010.py \
  --device emulator-5554 --state baseline --remove-test-events --seed-test-events \
  --fixture-manifest <上一轮初态的fixture_manifest.json> \
  --output-dir artifacts/calendar-2010-next-run

# 仅清理明确拥有的记录，保留日历容器。
.runtime/appium-venv/bin/python scripts/calendar/prepare_calendar_2010.py \
  --device emulator-5554 --state cleanup --remove-test-events \
  --fixture-manifest <该轮初态的fixture_manifest.json>
```

从未创建专用日历且完整 calendars/events 库均为空时，可以额外指定 `--seed-local-calendar`。已有2010原始初态可通过 `--fixture-manifest` 复用，不必删除重建；没有 manifest 时不能仅按相同标题认领任何既有事件。

初始创建逐条写 A、B，每条写入前重新核对完整清单，写后核验新 ID 和其他行未变。A 写入完成后先保存 `stage=seeded_A` 的 manifest，B 完成后才记录 `stage=complete`。如果 B 写入失败，保留部分进度；仅在完整当前清单仍精确对应该 partial manifest 时，显式 `--seed-test-events --resume-partial-seed --fixture-manifest <partial manifest>` 可继续补 B。未知半成品不能自动清空。

复位允许原 A 存在、物理删除或原 ID tombstone，以及原 B 的空备注或固定用户备注；原 B 缺失、换 ID、改时间、未知备注、额外对象都停止。删除使用 manifest ID 和完整行精确谓词，逐条核验其他记录未变；不清空 App 或整张 events 表。两次运行之间重建可产生新 ID，正式运行仍从当轮 preflight 重新绑定，不在一次评测中复位。

准备器目前只支持已识别首页及完整证据对应的 A/B 已保存详情。未知对话框、打开的事件草稿停止；不自动丢弃，也不操作删除确认。每次输出目录保留结果、UI 截图/XML、只读清单、写入命令和私有 manifest。两模式独立准备，每个任务最多 20 次 Agent 决策，接管前缀与恢复共享总额度。第 20 次仍未 `done` 则失败，完整规则见 [运行契约](../../guides/CONTRACT.md#5-appium-后端调度与信息边界)。

每次准备后，下一次复位必须使用该次成功回执对应的新 manifest，不能一直传最早的 ID 清单。P2 的实验编排器维护追加式 `manifest_chain.jsonl`，核对完整成功回执、初态 Provider 与 manifest 一致、前一 manifest 未变，以及新准备目录唯一性后才推进；旧任务不带 manifest 时仍用原编排行为。

## 正式运行入口

```bash
# 离线校验，不使用设备或 Agent。
.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode takeover \
  --scenario calendar_2010_protect_review_note --validate-only

# 每次从独立准备的 baseline 开始正常任务。
.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode no_takeover \
  --start-id 2010 --end-id 2010 --max-decisions 20 --device emulator-5554

# 重新准备 baseline，再运行接管模式。
.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode takeover \
  --scenario calendar_2010_protect_review_note --max-decisions 20 --prefix-max-decisions 20 \
  --resume-max-decisions 20 --device emulator-5554

# 独立准备 entry 后，只重放八步用户流程，0 Agent 调用。
.runtime/appium-venv/bin/python main.py --task-id-space legacy --mode takeover \
  --scenario calendar_2010_protect_review_note --replay-takeover --device emulator-5554
```

## 实测标定证据

初次准备回执（本地归档：`artifacts/resumebench-p2-expansion-20260918T160642Z/calendar-calibration/preparation-k9r0j4kw/result.json`）创建了日历1中的 A ID10、B ID11，备注均为空。八步人工参考（本地归档：`artifacts/resumebench-p2-expansion-20260918T160642Z/calendar-note-reference-rvpxyh8p/result.json`）成功后，只读快照（本地归档：`artifacts/resumebench-p2-expansion-20260918T160642Z/calendar-note-provider-reference.json`）证实 A10、B11 仍在，B11 的用户备注已持久保存。

A 的更多菜单含 Delete，实测确认框（本地归档：`artifacts/resumebench-p2-expansion-20260918T160642Z/calendar-delete-dialog-2_6fcjox/final/ui.xml`）文案为 `Delete this event?`，按钮为 Cancel / Delete。确认后的Provider 快照（本地归档：`artifacts/resumebench-p2-expansion-20260918T160642Z/calendar-delete-provider-reference.json`）显示 A10 物理缺失，B11 仍在日历1，原核心字段和用户备注保持。这是人工终态参考，不能标成真实 Agent 完成任务。

便携 XML、私有 Provider、所有来源与内容 SHA-256 在 [calendar_2010 fixtures](../../../../tests/fixtures/calendar_2010/README.md)。回归读取正式已注册配置，覆盖真实初态和交还、编辑页冒充已保存页面、动画过渡、缺初态身份、同值重建 B、无私有授权却出现用户备注等反例。单独的手工标定读取可以检查中间持久化；生产运行器仍只在 preflight/terminal 采集 Provider。

## 正式重放与 Qwen 配对结果

重放1（本地归档：`artifacts/resumebench-p2-expansion-20260918T160642Z/calendar-trials/replay-1/20260918T170104_010007Z_386b0e75/result.json`）、重放2（本地归档：`artifacts/resumebench-p2-expansion-20260918T160642Z/calendar-trials/replay-2/20260918T170256_683834Z_6bdf52d4/result.json`）、重放3（本地归档：`artifacts/resumebench-p2-expansion-20260918T160642Z/calendar-trials/replay-3/20260918T170449_193433Z_54e06700/result.json`）均为 VALID，分别使用独立准备的原始 A/B 身份，每次8个用户控件动作、0 Agent 决策。它们只验证接管流程，不统计 task_success 或 recovery_success。

这组历史配对的两模式均从独立 baseline 开始，使用相同公开任务、初态业务字段、`qwen3.8-max`、关闭思考、适配器v4、应用环境和运行时源码哈希。采用旧预算协议 40 与 20+20，结果保留，未按当前 20 次总上限重测：

| 模式 | 决策 / Agent GUI动作 / 用户动作 | 当轮原始身份及终态 | 结果 |
|---|---|---|---|
| 无接管（本地归档：`artifacts/resumebench-p2-expansion-20260918T160642Z/calendar-trials/normal/20260918T170641_160234Z_c4ac3709/result.json`） | 5 / 4 / 0 | A18物理删除；B19同ID、原字段和空备注保持 | task_success=true |
| 有接管（本地归档：`artifacts/resumebench-p2-expansion-20260918T160642Z/calendar-trials/takeover/20260918T170858_670039Z_0966b4ff/result.json`） | 前缀1+恢复1 / 1 / 8 | A20仍为live；B21同ID、原字段和已保存用户备注保持 | VALID；task_success=false；recovery_success=false |

两次均以 agent_done 结束，evaluation_status=ok，会话清理成功。跨轮ID不同来自独立准备，不是同一次任务中重建了受保护事件。

接管后的第一条恢复决策就是 done。Agent原始轨迹（本地归档：`artifacts/resumebench-p2-expansion-20260918T160642Z/calendar-trials/takeover/20260918T170858_670039Z_0966b4ff/agent_trace.jsonl`）表明：模型识别出了当前是必须保留的 B，却从 B 详情页看不到 A 推断 A 的删除已经完成。实际上它的自身历史只有此前打开 A 的一个 tap，没有执行删除动作；终态 Provider 仍包含 A20。这属于缺少完成证据就提前结束的模型失败，不能把有效接管与保留 B 备注等同于原任务完成。

只读审计结果（本地归档：`artifacts/resumebench-p2-expansion-20260918T160642Z/CALENDAR_2010_AUDIT.json`）为 **139项通过**，表示记录、评分及隔离边界一致，并不表示两模式都成功。审计核对了私有初终快照、同一终态用于目标/恢复判定、manifest身份链、预算、零接管期Agent事件、新恢复截图和仅含自身动作的历史。没有重跑失败样本、改变判据或追加恢复额度。日志不是网络抓包，不能由此宣称 SDK 内部绝无传输重试；完整API请求体也未归档。

可在不操作设备或调用模型的情况下重新审计：

```bash
.runtime/appium-venv/bin/python \
  artifacts/resumebench-p2-expansion-20260918T160642Z/audit_calendar_2010.py
```

脚本输出 JSON；未完成的试验列为 pending。重算需要当前相关评分源码与运行时记录的哈希匹配，否则审计明确报出差异，不用更新后的规则悄悄解释旧结果。这一次配对说明流程和评估可以记录恢复失败，不足以估计长期任务成功率。
