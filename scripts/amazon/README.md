# Amazon 准备与参考路径

本目录维护任务 2054、2055、2058、2059 及参数实例 2062—2065 的设备准备器、固定商品契约及无模型参考路径。任务、接管流程和成功判据仍以 `resumebench/configs/` 为准，详细说明见 [AMAZON_2054_2055.md](../../resumebench/docs/apps/amazon/AMAZON_2054_2055.md) 及 [AMAZON_2058_2059.md](../../resumebench/docs/apps/amazon/AMAZON_2058_2059.md)。旧2054／2055在5558上的四条完整两模式参考及每场景三次独立重放已通过；新2058／2059各已通过两模式参考与三次独立恢复重放，分别采用v2／v11证据并核验源码兼容。参考路径不是模型成绩。

| 文件 | 作用 |
| --- | --- |
| `prepare.py` | 在已恢复的专用基线上打开并验证 Amazon 游客首页；`--state entry` 仅为独立接管重放准备固定入口。 |
| `instance_config.py` | 按明确 sidecar 参数派生独立命名空间的六份配置；常量仅提供新记录初值，运行时以 `instances.json` 为准。 |
| `reference/2062-*.json`、`reference/2063-*.json` | water bottle 价格升序／notebook 价格降序，两者接管时均改为 Featured。 |
| `reference/2064-*.json`、`reference/2065-*.json` | notebook 的 Five Star 单品牌／同一 Taja 商品的 C-Black，接管时分别改为 Mead／B-Pink。 |
| `contract.py` | 标定商品标题和排序入口的声明式动作；不按商品列表序号定位。 |
| `reference/2054-*.json` | 普通／接管模式的目标商品详情参考路径。 |
| `reference/2055-*.json` | 普通／接管模式的价格升序参考路径。 |
| `reference/2058-*.json` | 普通／接管模式的单品牌筛选参考路径。 |
| `reference/2059-*.json` | 普通／接管模式的商品颜色选择参考路径。 |

批次通过 `online_v1` 配方调用准备器，每个 trial 开始前恢复已验收的在线环境基线。准备器不能替代快照恢复，也不清空 App 数据、修改地区、登录、添加购物车或购买商品。默认设备参数不是基线选择；使用时应显式传入当前实验设备和 Appium 地址。

新增2058／2059要求允许这些任务的 `online_v2` 基线 profile，lifecycle adapter 名称仍为 `online_v1`。2059准备器使用任务公开搜索词 `Taja notebook`，访问绿色Taja详情，仅关闭精确识别的Hong Kong配送提示，再验证仍为绿色并回首页；这不改变地址、不预选目标Pink，两模式相同且不会进入Agent历史。所有新任务准备及参考执行的最终状态见本轮总报告。

准备命令接口：

```text
python scripts/amazon/prepare.py --task-id 2054 --state baseline \
  --device <serial> --appium-url <url> --output-dir <new-directory>
```

输出 `result.json`、`final_state.json`、`receipt.json` 和过程截图／UI 树。`receipt.json` 记录任务、设备、准备阶段与可复核证据，**不是业务数据所有权清单**。批次会重新计算正式初态判据，而非只相信 `passed: true`。`--state entry` 的成绩必须与从首页开始的任务分开报告。

正式批次的 Amazon 独立 replay 当前采用会话内入口准备：外部命令准备 `baseline`，run 通过 `--replay-takeover --prepare-replay-entry` 调用本模块的 `prepare_in_session()`，在同一个 Appium 会话中准备 entry、预检并执行接管。该选项允许2054／2055／2058／2059及其明确注册参数实例的无模型工程重放，避免单独 `--state entry` 进程结束后重建会话造成 WebView 控件树丢失。helper 写入完整私有证据和实际 session ID 并保留设备；外层 run 结束仍必须关闭会话、报告 cleanup=ok。正常两种 Agent 模式及20步额度不变。旧2054／2055已各通过三次独立恢复重放；新增场景的验收记录由本轮总报告分别列出。

结果依赖 Amazon 当时的网络内容。商品消失、标题／规格变化、登录墙或页面结构变化应使检查明确失败，随后重新标定；不能用放宽目标或提前完成任务的方式让准备阶段通过。

参数实例使用允许相应真实任务 ID 的 `online_v3` 基线 profile，adapter 仍为 `online_v1`。2062—2065的准备、接管入口、读数凭证和参考路径均保留各自 ID；旧任务语义不变，新增参数不能继承原模板的设备验收。2065沿用完整商品标题与唯一选中颜色单选框判据、两种已测结果布局及最多四次滚动；正常准备仍只访问绿色商品检查配送提示并回首页。排序和品牌的终态私有读取器只读取实际已应用选项并恢复同一查询，不从商品列表推断选择结果。离线参数回归位于 `tests/apps/amazon/test_resumebench_amazon_instances.py`；当前各实例设备验收与模型结果分别以本轮总报告及根目录能力表为准。

2065的结果准备在首次及后续滚动前先确认商品卡片已加载；已知结果页仍在加载时只重新观察，单次等待最多25秒，并受同一准备阶段总截止时间限制。每次观察都核验准确查询、结果文档及容器，只有完整可见的准确绿色商品链接才允许打开。结果结构按 `search` 的直接子节点识别实际 ListView 或 UUID 商品卡片，ListView 内的卡片也限定为直接子节点；嵌套广告轮播中的 ListView 不计为第二个结果列表，但两个直接结果列表即使其中一个为空仍会失败。四次滚动上限不变；这项加载等待与直接子节点检查仅用于明确注册的2059颜色参数实例，旧2059路径保持原行为。

排序参数实例的入口准备和私有读取仍最多执行四次分类列表滚动。为应对实测 WebView 控件树晚于画面更新，每次滚动后最多观察三次，额外观察间隔350毫秒；只有同一查询的Filters页面、完整可见的Sort by控件才允许继续。不会增加滚动次数、点击不可见控件或放宽查询判据；旧2055路径保持原行为。
