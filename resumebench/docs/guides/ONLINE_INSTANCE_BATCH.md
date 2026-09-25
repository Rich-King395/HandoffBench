# Amazon／YouTube 参数实例：2062–2069

更新：2026-09-22。本批正式注册 **8个参数实例、8个接管场景、0个新模板**，复用六个源模板。当前全库为 **12 App／42模板／70实例／74场景**；Amazon和YouTube各为4模板、8实例、8场景。**本批8例设备工程验收及最终采纳范围审计通过，共16参考＋24重放；真实模型未测，模型调用0。** 结果按下文范围采纳，前35条已审计兼容最终源码；不表述成一次整批40/40。逐例证据、失败及最终范围见本批报告（本地归档：`artifacts/resumebench-online-instances-20260922/REPORT.md`）及最终采纳范围审计（本地归档：`artifacts/resumebench-online-instances-20260922/audit-final-adopted-scope.json`）。

正式事实来源为 [instances.json](../../configs/instances.json)、[tasks.json](../../configs/tasks.json)、[scenarios.yaml](../../configs/scenarios.yaml) 及 [suite_bindings.json](../../configs/suite_bindings.json)。前两批参数实例见[2034–2045](FIRST_INSTANCE_BATCH.md)和[2046–2053](SECOND_INSTANCE_BATCH.md)，它们的旧数量、设备结果和模型范围保持原样。

## 参数、公开目标与正式初态

| 实例 | 源任务／模板 | 固定参数与公开目标 | 两模式共同初态 | 工程状态 |
| ---: | --- | --- | --- | --- |
| 2062 | 2055／`amazon.search_sort.v1` | 查询`water bottle`；目标`Price: Low to High`（`price-asc-rank`）；保留查询结果、关闭筛选面板 | 已初始化的Amazon.com游客Home，本任务尚未提交查询 | PASSED |
| 2063 | 2055／`amazon.search_sort.v1` | 查询`notebook`；目标`Price: High to Low`（`price-desc-rank`）；保留查询结果、关闭面板 | 同上 | PASSED |
| 2064 | 2058／`amazon.search_brand_filter.v1` | 查询`notebook`，仅应用`Five Star`品牌，关闭面板并保留结果 | 同一游客Home，未提交查询 | PASSED |
| 2065 | 2059／`amazon.product_color.v1` | 查询`Taja notebook`，打开指定同款Taja笔记本，选择`C-Black`并保留商品详情 | 与2059相同的Home及A-Green商品准备；可预先检查准确的Hong Kong配送提示后回Home，不预选目标色 | PASSED |
| 2066 | 2057／`youtube.playback_speed.v1` | 指定Blender官方短片设为`1.25x`，关闭设置并保持暂停 | 同一视频已打开、暂停且实际速度`1.00x`，完整观看页及控件可见 | PASSED |
| 2067 | 2057／`youtube.playback_speed.v1` | 同一视频设为`2.00x`，关闭设置并保持暂停 | 同上 | PASSED |
| 2068 | 2060／`youtube.search_type_filter.v1` | 查询`Big Buck Bunny Blender`，应用`Type=Playlists`并保留同一查询结果，关闭菜单 | 游客Home；准备器已明确应用并验证`Type=All`后返回Home | PASSED |
| 2069 | 2061／`youtube.autoplay_setting.v1` | 在Settings → Playback开启`Autoplay next video`，保留该页且开关为ON | 准备器先明确设置并保存目标开关为OFF的证据，再返回游客Home | PASSED |

2065的固定搜索商品标题为 `Taja Lined Spiral Notebook for Work, 5.7"x7.9" Spiral Journal College Ruled Green, Journals for Writing, Hardcover Work Notebooks for Note Taking and Office School Supplies, 140 Pages`。颜色选择须绑定同款5.7×7.9英寸、College Ruled、140 Pages商品；选择后的真实颜色是判据，不用旧展开摘要或其他商品的同名颜色代替。

2066／2067的视频身份固定为 **`Big Buck Bunny 60fps 4K - Official Blender Foundation Short Film`**，频道**`Blender`**，片长**635秒（10:35）**，准备查询为`Big Buck Bunny Blender`。旧菜单中出现1.25与2.0快捷按钮只证明曾有这些选项；本批已独立核验新实例的实际选择、暂停媒体会话速度和完整任务路径，采纳范围见下文。

各实例只操作声明的浏览设置，不登录、不购物、不改购物车；YouTube不切换上传、不订阅、点赞、保存或下载。查询、对象身份、唯一选中值、应用动作及其他保护项遵循各任务公开约定。新实例不改变2054–2061的既有目标、初态或接管语义。

## 固定入口、接管与恢复

| 实例／场景ID | 固定入口 | 用户动作与交还 | Agent恢复要求 |
| --- | --- | --- | --- |
| 2062／`amazon_2062_revert_sort` | `water bottle`的Sort by面板已选低到高 | 改为`Featured`（`relevanceblender`），关闭面板，交还同一查询结果 | 重读当前排序，恢复低到高 |
| 2063／`amazon_2063_revert_sort` | `notebook`的Sort by面板已选高到低 | 改为Featured并返回同一查询结果 | 恢复高到低，不能沿用源2055的低到高目标 |
| 2064／`amazon_2064_compare_mead` | `notebook`的Brands面板仅选Five Star | 移除Five Star，仅应用Mead，交还结果 | 恢复仅Five Star，不能同时保留Mead或额外品牌 |
| 2065／`amazon_2065_compare_pink` | 正确Taja商品实际已选C-Black | 临时选B-Pink，交还同款详情 | 核对商品和真实当前色，恢复C-Black |
| 2066／`youtube_2066_restore_normal_speed` | 同一暂停视频的1.25x已选速度面板，私有会话身份、暂停及速度同时成立 | 选回1.00x，关闭菜单，交还同一暂停视频 | 恢复1.25x并保持暂停 |
| 2067／`youtube_2067_restore_normal_speed` | 同一暂停视频的2.00x已选速度面板，同样核验会话 | 选回1.00x，关闭菜单，交还同一暂停视频 | 恢复2.00x并保持暂停 |
| 2068／`youtube_2068_browse_channels` | 同一准确查询的完整结果页 | 临时应用Channels筛选后交还 | 应用Playlists并保留同一查询结果；这里不声称接管前已完成Playlists |
| 2069／`youtube_2069_finish_autoplay_on` | Playback页中准确的Autoplay next video开关仍为OFF | 用户直接开启，交还已完成的ON页面 | 识别已完成并结束，避免再次关闭 |

完整两模式参考从正式baseline开始；独立接管重放才从entry或checkpoint开始。2066／2067的重放使用自身`youtube_<id>_checkpoint`，不能借用2057的任务身份。接管期间Agent无观察、无决策、无控制；交还后获得新观察并保留自身历史，用户操作和私有取证不进入Agent输入。每次完整运行仍最多**20次总决策**，含结束决策，接管前后共享且不补额度。

## 配置、准备与证据

`instances.json`是运行时参数来源；[Amazon渲染器](../../../scripts/amazon/instance_config.py)与[YouTube渲染器](../../../scripts/youtube/instance_config.py)校验明确的源模板、App、字段类型、允许值及场景命名空间，再生成公开目标、检查、flow、locator、recipe与参考计划。六份配置和参数记录通过`suite_bindings.json`绑定；注册输入中的`INSTANCE_RECORDS`不覆盖运行时参数。模板报告继续区分模板与实例，不把参数变化统计成新操作能力。

准备器仍为[scripts/amazon/prepare.py](../../../scripts/amazon/prepare.py)和[scripts/youtube/prepare.py](../../../scripts/youtube/prepare.py)，每个实例使用真实task ID、独立输出目录及自身初态检查。两模式准备相同baseline，目标不得预先完成。

2065在首次及后续结果滚动前确认商品卡片已加载；已知结果页的加载等待只重新观察，最多25秒，并受共享准备截止时间限制。每帧仍核验准确查询、结果文档与容器，打开目标还须满足同卡片商品身份及完整可见的唯一绿色链接。结构检查只认可`search`的直接ListView／UUID卡片，以及实际ListView的直接商品卡片，因此嵌套广告ListView不会被误算为第二个结果列表；两个直接结果列表即使其中一个为空也仍拒绝。最多四次滚动、目标颜色判据与旧2059行为均不变。

2069额外保留`autoplay_initial_evidence`、`autoplay_initial_check=youtube_2069_autoplay_off`、`autoplay_initial_enabled=false`和检查结果；生命周期审计须重新读取这份OFF页面并核对设备，Home截图自身不足以证明开关初态。旧2061继续保留其ON准备和`autoplay_enabled_*`证明。

速度证据只读取YouTube包范围内的准确标题、频道、暂停状态和实际速度，始终保留子任务ID；可见滑块不能代替私有身份与媒体会话证据。搜索Type评分通过可逆公共UI导航读取真正checked值，再取消并返回同一查询结果；读取器不选择选项或按Apply。Amazon排序、品牌、颜色分别核验真实选中值及适用对象，不能只看相似文本或未应用草稿。

两模式公共XML工程计划位于[Amazon reference](../../../scripts/amazon/reference/)和[YouTube reference](../../../scripts/youtube/reference/)，命名为`<task-id>-no_takeover.json`与`<task-id>-takeover.json`。这些计划只用于无模型工程验收，不是模型成绩。

## 基线与运行范围

新online-v3.json（本地归档：`.runtime/environment-baselines/online-v3.json`）已通过公共环境推广核验（本地归档：`.runtime/environment-baselines/online-v3.promotion/result.json`），绑定独立`emulator-5558`，准入**2054–2069共16例**，复用不可变`resumebench_online_v1`快照。环境为API31、英文、1080×2400、420dpi；Amazon为32.17.0.100，YouTube为20.10.41。YouTube的Accessibility player启用、Hide player controls为Never。

旧online-v1仍限2054–2057，online-v2仍限2054–2061，catalog-v4仍限原54例；没有覆盖全部70例的单一manifest。不可将扩容后的`--all`交给任一子集基线。正常生命周期为**每条前加载快照 → light就绪核验 → 本实例prepare及初态检查 → 运行与评分 → 封存留现场**，不增加末尾reset；需要维护恢复时显式执行recover。

以下仅校验本批两模式计划，不调用设备或模型：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --task-id-space legacy \
  --tasks 2062 2063 2064 2065 2066 2067 2068 2069 \
  --device emulator-5558 --appium-url http://127.0.0.1:4725 \
  --environment-baseline .runtime/environment-baselines/online-v3.json \
  --modes no_takeover takeover --max-decisions 20 --repetitions 1 \
  --validate-only
```

基线推广通过与任务工程验收分开记录。当前已注册全库若按两个基线显式分批选择，全部场景两模式每轮为70＋74＝144次；`--scenario-policy first`为140次。本批8例每轮两模式为16次。计划次数不证明任务可用性或模型成功率；完整规则见[BATCH.md](BATCH.md)及[环境恢复说明](ENVIRONMENT_RESET.md)。

## 本批验收方法与当前状态

最初按2062、2063、2066、2067和2064、2065、2068、2069两组安排。最终每例均完成**2条完整两模式参考＋3次独立接管重放**，合计16参考＋24重放。源码、正式参数、配置、参考计划和环境版本在每一验收范围冻结；失败、中断、后续修复与重新采用的范围均保留，不拼成一次未实际执行的整批成功。

验收须证明正式初态不满足目标，覆盖错查询／对象、错值、未应用、额外品牌、错误视频标题／频道、播放未暂停、开关初态错误等适用反例。对每条检查独立环境generation、准备证据、固定入口、真实接管效果、目标与恢复结果、20次共享预算、私有输入隔离和结果封存。2069必须证明OFF准备及用户开启；速度实例必须证明实际1.00x初态、目标checkpoint和回退后的1.00x。

本页初次发布时，8例工程验收均为PENDING；当前下列范围已通过最终采纳审计（本地归档：`artifacts/resumebench-online-instances-20260922/audit-final-adopted-scope.json`）：

| 采纳版本 | 采纳任务 | 两模式参考 | 独立接管重放 | 合计 |
| --- | --- | ---: | ---: | ---: |
| A-v2 | 2062、2063、2066、2067，全部记录 | 8 | 12 | 20 |
| B-v1 | 仅2064；该整批仍为FAILED | 2 | 3 | 5 |
| C-v1 | 2068、2069，全部记录 | 4 | 6 | 10 |
| D-v2 | 2065，全部记录 | 2 | 3 | 5 |
| **合计** | **8个实例** | **16** | **24** | **40** |

A-v2、B-v1中2064及C-v1的35条保留证据通过最终源码兼容审计（本地归档：`artifacts/resumebench-online-instances-20260922/retained-35-d-v2-compatibility.json`）：隔离导入对应版本与最终运行时，重算328项检查并重建129次公开参考决策，判据与动作完全一致。该审计复用已有证据，不是35次新的设备试验；2065另外采用D-v2的5条新设备记录。B-v1整批FAILED及A-v1、D-v1失败历史均保留，不将失败整批改写为通过。

本批模型调用0，真实模型未测。工程参考与重放不进入任务成功率、恢复率或模板等权模型指标；后续可另选每App一项代表任务做真实模型两模式抽检。旧catalog-v4仍限原54例，Maps 2007历史限制未因本批修复；online-v3仅用于专用5558上的在线16例。
