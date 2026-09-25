# 无模型参考路径验收

[run_resumebench_reference.py](../../../scripts/run_resumebench_reference.py) 执行人工设计的确定性 GUI 路径，复用正式任务加载、Appium 观察、动作执行、接管调度、成功判据与 20 次总决策预算。它不导入模型适配器，不读取 API key，不自动准备或清理业务数据。

这个工具用于证明已声明路径的工程可行性；不会自动录制、规划或寻找新路径，也不能预测模型的自然触发率或成功率。任务的准备器先建立正式 baseline，结束后再按原归属记录复位。固定接管入口直接重放仍使用 `main.py --replay-takeover`。

## 路径格式

```json
{
  "version": 1,
  "task_id": 2017,
  "mode": "no_takeover",
  "steps": [
    {
      "name": "complete_target",
      "selector": {
        "equals": {"resource-id": "example:id/checkbox"},
        "ancestor": {
          "equals": {"resource-id": "example:id/task_row"},
          "descendant": {"equals": {"text": "Target title"}}
        }
      },
      "action": {"action": "tap"}
    },
    {"name": "finish", "action": {"action": "done"}}
  ]
}
```

上述控件仅示例，不是 Tasks 的实测定位器。实际计划需使用设备校准结果。接管计划设置 `mode: takeover` 并增加对应 `scenario_id`；步骤队列包含普通前缀和交还后的参考恢复，用户接管动作仍由正式 [flows.yaml](../../configs/flows.yaml) 执行，不写入此队列。

- 每步唯一名称，最多 20 步，最后必须为 `done`；中间不能提前 `done/fail`。
- `selector` 针对本次公开 XML 精确匹配属性，可嵌套祖先/后代约束；目标必须唯一、可用且边界完整落在屏幕内。点按和长按转换为控件中心点，路径中不硬编码像素。
- 带 selector 的动作支持 `tap/text/long_press/swipe/drag`；其他非空间动作使用普通动作协议。没有 selector 的 `text` 可使用空 `coords` 保持当前焦点和选区。
- `swipe` 步骤必须额外声明 `direction: up|down`，selector 指向当前公开 XML 中 `scrollable=true` 的唯一可见容器，或 `dismissable=true`、资源名以 `:id/design_bottom_sheet` 结尾的 `android.widget.FrameLayout` 底部面板；后者用于展开 Wikipedia 的 Collections 面板。工具按其当前边界生成横向居中、纵向四分之一至四分之三之间的普通滑动，up/down表示手指运动方向；边界过小或越出屏幕就停止。每次滑动消耗一次决策，不额外获得设备能力或私有状态。
- `drag` 步骤必须同时有源 `selector` 和目标 `destination`，两者均为上述公开 XML selector。源点取当前中心，目标可用 step 顶层的 `destination_anchor: [fx, fy]` 指定控件内相对落点，省略时为中心。两个 selector 从同一份公开 XML 解析；同一节点、两个原中心相同、换算后起终点相同、缺失或歧义、越界时停止，不写固定像素，也不把两次长按／滑动拼作一次拖动。输出仍是公开 `drag` 四坐标，Appium 以一次持续触摸请求完成按住、移动、松开，计一次决策、一个 GUI 动作。
- 可选 `guards: [{"selector": {...}, "count": 1}]` 检查预期页面/控件数量；不满足或目标歧义就停止，不重新规划或重试动作。
- selector 可在共同的非空 `equals` 之外声明 `any_of: [selector, ...]`，明确列出1–8种已标定结构。候选节点必须满足共同条件及至少一个分支；同一节点只计一次，多个不同匹配仍会报歧义，不按分支顺序任取一个。递归深度仍最多4层。2059用它区分商品ListView布局与没有商品ListView的直接卡片布局，避免列表外重复节点被误计为第二个商品。
- 带非空 `guards` 的 `swipe` 或 `back` 步骤可声明 `wait_if_visible: {...}` 公共 XML selector。先检查页面 guard，再检查该唯一目标是否完整落在屏幕及所有祖先视口内：可见时返回一次显式 `wait`，否则执行该步原动作（滚动或返回）。两种分支都消费一次决策、只推进一个步骤；不存在隐式循环或跳步。目标多义、几何无效时停止。2059 参考明确列出4个这样的步骤，最多滚动4次；普通／接管分别10／11次决策，仍受20次总预算限制。未声明此字段的旧参考行为不变；商业模型的动作协议不变。
- 参考路径可使用公开 XML；这是已知路径的确定性验收，不能用其步骤或成绩替代截图模型的能力成绩。

拖动步骤示例（控件名称为说明语法的占位示例，实际运行须标定）：

```json
{
  "name": "move_last_before_first",
  "selector": {"equals": {"resource-id": "example.app:id/drag_handle"},
               "ancestor": {"equals": {"content-desc": "Last item"}}},
  "destination": {"equals": {"resource-id": "example.app:id/drag_handle"},
                  "ancestor": {"equals": {"content-desc": "First item"}}},
  "destination_anchor": [0.5, 0.25],
  "action": {"action": "drag", "hold_ms": 600, "duration_ms": 600}
}
```

`destination_anchor` 仅允许在 drag step 顶层出现，不能放入 `action`。两项为 `[0,1]` 内的有限 int/float，拒绝 bool、null、字符串和非法长度；按 `起点 + min(尺寸-1, floor(尺寸×比例))` 计算，0/1 对应目标矩形的首／最后内像素，缺省中心保持兼容。锚点不会出现在返回的公开动作中，也不会改变被测模型协议。

`hold_ms` 是移动前保持按下的时间（整数 0–60000ms，缺省 600），`duration_ms` 是移动段时间（整数 1–60000ms，缺省 600）；即时拖动柄可将 hold_ms 设为 0。执行还受整体截止时间及单命令超时约束，不能用较大的配置时长绕过限制。参考执行和公开 Agent 的 drag 使用同一 Appium 后端；纯 ADB 的 `AndroidDevice` 会拒绝该动作。Qwen、DeepSeek 及 UI-Voyager 的本地扩展均可表达公开拖动，但本轮尚无自然模型拖动成绩，参考路径通过不能替代模型验收。

## 命令与结果

本批2122–2129的两模式参考路径位于`scripts/markor/reference/`、`scripts/contacts/reference/`、`scripts/clock/reference/`和`scripts/calendar/reference/`；设备工程验收进行中，真实模型未测，场景与运行约定见[本批指南](LOCAL_CREATE_EDIT_INSTANCES.md)。2125明确使用下述公开多窗口XML选项，其余本批参考保持默认观察范围；不据此声称商业GUI Agent已通过。

早期参考路径示例包括 Tasks 2016/2017 与 Gallery 2018/2019，每任务各有 `no_takeover`、`takeover` 两个 JSON，分别位于 [scripts/tasks/reference](../../../scripts/tasks/reference) 和 [scripts/gallery/reference](../../../scripts/gallery/reference)。准备命令见 [Tasks 说明](../apps/tasks/TASKS_2016_2017.md)与 [Gallery 说明](../apps/gallery/GALLERY_2018_2019.md)。

VLC 2024/2025 与 Wikipedia 2026/2027 的两模式路径分别维护在 [scripts/vlc/reference](../../../scripts/vlc/reference) 和 [scripts/wikipedia/reference](../../../scripts/wikipedia/reference)，准备说明见相应 [VLC](../apps/vlc/VLC.md) 和 [Wikipedia](../apps/wikipedia/WIKIPEDIA.md) 文档。

Tasks2020/2021与Gallery2022/2023的参考路径也维护于相同App目录，第二批验收状态见扩展报告（本地归档：`artifacts/resumebench-tasks-gallery-round2-20260919/REPORT.md`）。

需要定位Android浮动文字选择菜单时，计划可显式设置`"include_system_windows": true`，启用UiAutomator2的`enableMultiWindows`公开多窗口XML采集。默认仍为false；不会改变真实Agent的main.py默认观察、截图或动作协议。该选项仅扩大参考执行可读取的公开窗口范围，不能访问业务数据库，也不提供专用清空文本动作。[Appium官方文档](https://github.com/appium/appium-uiautomator2-driver/blob/master/docs/android-multiwindow.md)。

文本替换参考继续发出`long_press → tap Select all → text(coords=[])`等普通动作，每个动作仍占一次决策；末尾用当前公开字段证明输入值。不同采集范围分别记录为`metadata.observation_profile: public_ui_active_window|public_ui_all_windows`，原始plan与SHA也保留。即使参考使用更多公开XML，也不能把它的结果当作仅截图模型的能力成绩。

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_reference.py \
  --plan scripts/tasks/reference/2016-takeover.json --validate-only

# 先使用 Gallery 2018 准备器恢复正式 baseline，然后运行：
.runtime/appium-venv/bin/python scripts/run_resumebench_reference.py \
  --plan scripts/gallery/reference/2018-no_takeover.json --device emulator-5554
```

输出默认放在 `artifacts/reference-validation/` 的独立运行目录。`config.json` 元数据和 `result.json` 顶层均标识 `scope: reference_validation_not_model_evaluation`、`model_calls: 0`。结果内沿用 runner 的任务/恢复布尔值与 actor 命名，但它们表达参考路径验收，不纳入模型成功率。真实模型结果汇总应只接受 `agent_evaluation` 范围。

退出 0 要求所有参考步骤消耗完、正式任务判据通过、会话关闭成功；接管计划还要求 `VALID` 与恢复判据通过。会话关闭不等于测试数据复位；复位仍由 App 准备器完成并单独保存业务证据。错误和失败保留原轨迹，修订参考计划另开运行目录。

2165／2166的Tasks创建接管参考使用带页面guard的`back + wait_if_visible`：仅依据当前公开XML中本实例列表名的完整可见性，选择返回收起键盘或显式等待一次。短标题可能让接管在输入标题后提前触发，此时交还已隐藏键盘，不能再盲目Back而放弃草稿。两分支均消耗一次决策，既不查询接管状态／私有证据，也不改变商业Agent动作接口；旧参考JSON及历史成绩不改写。
