# Maps 驾车路线参数实例

第二批增加 `2046`、`2047` 两个任务实例，沿用原 `157` 的 `maps.plan_driving_route.v1` 模板。固定目标分别为 Ferry Building、Palace of Fine Arts；起点都是恢复后设备的 `Your location`（旧金山 37.7749, -122.4194），只规划驾车路线，不启动导航、不修改无关设置。

| Task | 目标 | 搜索与固定入口 | 用户接管与恢复 |
| --- | --- | --- | --- |
| 2046 | Ferry Building | 搜索 `Ferry Building San Francisco`，选择副标题 `San Francisco, CA` 的地点行，排除同名 Transit station；进入该地点半展开卡片 | 用户展开地点详情并打开 Photo，实测进入沉浸照片查看器；交还后返回该地点并规划驾车路线 |
| 2047 | Palace of Fine Arts | 搜索 `Palace of Fine Arts San Francisco`，选择副标题 `Lyon Street, San Francisco, CA` 的地点行；进入该地点半展开卡片 | 用户展开地点、点击 PHOTOS 标签并上滑照片列表后交还；Agent 返回原地点继续规划路线 |

两实例已作为第二批发布：4 条两模式参考＋6 次独立接管重放共 10 条设备验收与审计通过，详见第二批报告（本地归档：`artifacts/resumebench-second-instance-20260921/REPORT.md`）。真实 GUI Agent 未测；页面标定、完整工程执行与模型成绩分别记录。

实现包括 [参数记录](../../../configs/instances.json)、[配置生成器](../../../../scripts/maps/instance_config.py)、[准备入口](../../../../scripts/maps/prepare_maps_instance.py) 和 [公开 UI 参考](../../../../scripts/maps/reference)。生成器将任务、入口、流程、检查、定位器与配方全部放入各自 `maps_<task_id>_*` 命名空间，不修改原 157、2007、2011 的配置。

准备器给原 MapsPreparer 传入显式实例契约，不临时修改模块全局变量。契约包含真实 task ID、搜索词、唯一建议地址、已标定的场景检查以及相同设备要求。只允许从已识别的本实例 Home、搜索、卡片、照片或路线页返回；陌生页面、权限弹窗和已经开始的导航均不会被自动关闭。普通模式与接管模式都从 Home 开始，`--state entry` 仅用于独立接管工程回放。

Ferry Building 的 Photo 打开行为与原 Golden Gate Bridge 的照片列表不同。因此新实例用专门的照片查看器检查核验具名 `Save Ferry Building to lists`、`Share place` 和 Close 控件（照片作者姓名不作为地点身份）；接管执行展开卡片、打开照片两个动作。2047 的 PHOTOS 标签仍进入照片列表，保持原三动作和缩略图滚动证据；Ferry 与 Palace 都已实测单次 Back 返回展开详情，可点击 Directions。原 157 的照片列表和缩略图滚动证据保持不变。不同地点的控件差异不会通过放宽原任务判据处理。

成功判据仍要求起点为 Your location、目的地精确匹配本实例、实际选中驾车模式，并显示可用的 Start driving navigation、Steps、路线时间和距离。单有同名地点卡片或照片不构成成功。路线用时随在线交通变化，不作为固定参数。完整环境由批次每次恢复共用快照并运行准备器；每次任务后不额外 reset。两模式共享 20 次总决策，接管动作不注入 Agent 动作历史。

地图服务仍需要可用网络。实例固化的是地点身份和操作目标，不保证线上评分、开放时间、图片及路线耗时永远相同；网络失败和页面改版分别保留证据，不记作成功或自动选择同名地点。

## 第二批实例的快照批测

第二批实例使用独立 `catalog-v4`，每个 trial 先恢复共同快照，再准备本实例数据；不在任务结束后额外 reset。以下命令用于这两个已发布实例的模型实验，添加 `--validate-only` 可仅核对计划；设备工程参考通过也不替代真实模型评测。

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --task-id-space legacy \
  --tasks 2046 2047 --agent qwen --device emulator-5556 \
  --appium-url http://127.0.0.1:4725 \
  --environment-baseline .runtime/environment-baselines/catalog-v4.json \
  --modes no_takeover takeover --max-decisions 20 --repetitions 1
```
