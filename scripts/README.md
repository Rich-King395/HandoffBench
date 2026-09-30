# scripts 目录

当前正式目录已于2026-09-26移除24个参数实例，保留177个有效任务和181个接管场景。脚本、源模板和必要的共享素材继续维护；`reference/`中的旧JSON仅为历史工程参考，不表示实例仍可运行。运行选择以[能力清单](../CAPABILITIES.md)及[退役清单](../resumebench/configs/retired_instances.json)为准，禁止将退役记录重新生成到正式目录。

源码发布检查入口为 [check_release_tree.py](check_release_tree.py)。日常实验和基线维护会在本地生成结果，源码仓库仅保留维护代码和必需素材；安装说明见[干净环境安装](../resumebench/docs/guides/CLEAN_INSTALL.md)，提交边界见[发布说明](../resumebench/docs/guides/PUBLISHING.md)。

并行实验由独立命令分别指定Agent、设备、Appium服务和基线。新`full_suite_v1`使每台设备用自己的一份完整快照覆盖18App／177有效实例；`--all --scenario-policy first`默认两模式共354次trial（177普通＋177接管），每trial按任务校准时钟／网络，Translate保持离线，20次决策由接管前后共享。Full_Worker1（5556／4725／8210，`full-worker1-v1.json`）与Full_Worker2（5560／4729／8212，`full-worker2-v1.json`）的manifest均已发布，五组件严格创建、全库计划及双向恢复隔离通过；代表任务参考最终采纳20/20通过，10次接管均VALID且恢复成功；两台最终full恢复与汇总审计均**通过**，0模型调用。状态、证据与完整命令见[独立实验](../resumebench/docs/guides/INDEPENDENT_EXPERIMENTS.md)。旧AVD、五组子集基线和历史报告保留；旧子集仍不能接受全库`--all`。`start_appium.sh`通过`APPIUM_SYSTEM_PORT`固定各服务的UiAutomator2端口，`APPIUM_DEVICE_UDID`仅为默认值，每条实验命令仍显式指定`--device`。

八套完整环境已发布、验收通过（2026-09-28）：原Full_Worker1–6验收保持；新增Worker7（5572／Appium4741／systemPort8218，`full-worker7-v1.json`）与Worker8（5574／4743／8219，`full-worker8-v1.json`）。新环境沿用现有`start_resumebench_emulator.sh`与`start_appium.sh`，不固定绑定Agent；服务配对与命令见[独立实验](../resumebench/docs/guides/INDEPENDENT_EXPERIMENTS.md)，证据见[本轮报告](../artifacts/resumebench-workers78-20260928/REPORT.md)及[最终审计](../artifacts/resumebench-workers78-20260928/acceptance-audit.json)。各自五组件full创建、177／177／354离线计划、每套公共121／97／40／43／53／198各两模式的12条代表参考、双向隔离与最终full恢复通过；共24/24参考成功，12次接管VALID且恢复成功，0模型调用，不声称177实例全量实测。

此前ReadEra 2098–2099与Google Translate 2100–2101各两个种子，已注册、设备工程验收单批20/20通过、真实模型未测；使用5558独立离线基线 `reading-translation-v1`，旧基线范围保持。见[本批任务与命令](../resumebench/docs/guides/READING_TRANSLATION_SEEDS.md)。


这里保存任务准备器、App 专用 fixture、状态修复工具、无模型参考执行和批测入口，以及 Appium / UI-Voyager 环境脚本。任务、接管流程与判据配置位于 [resumebench/configs/](../resumebench/configs/)，业务取证结构白名单位于 [resumebench/schemas/](../resumebench/schemas/)，执行契约见 [CONTRACT.md](../resumebench/docs/guides/CONTRACT.md)。

任务准备器按 App 存放，App 专用 fixture 和修复工具也放在同一目录；批测、环境安装和模型下载等通用工具保留在 `scripts/` 根目录。正式评测统一使用根 `main.py --mode no_takeover|takeover`，模式显式必填；五个 Agent `qwen`、`deepseek`、`ui_voyager`、`phonebuddy`、`gui_owl` 共用最多 20 次总决策，接管前后共享预算。模型客户端与提示词维护于 [resumebench/models/](../resumebench/models/)。

正式任务库现位于 `resumebench/configs/`，原有省略配置参数的命令保持不变；需要显式指定正式任务库时使用 `--tasks-config resumebench/configs/tasks.json`。脚本复用的运行循环位于 `resumebench/core/`、批次计划/生命周期/指标位于 `resumebench/batch/`、设备接口位于 `resumebench/devices/`、业务取证位于 `resumebench/evaluation/apps/`。历史实验快照里的旧模块名和输出文件名保留原样，当前维护归属见[包索引](../resumebench/README.md#扩展内容放在哪里)。

准备器及 fixture 的离线测试按 App 维护于 `tests/apps/<app>/`；共享文件能力放在 `tests/apps/files_shared/`，CLI/批测放在 `tests/cli/`，跨 App 回归放在 `tests/integration/`。全部、分组和单模块命令见[测试索引](../tests/README.md)，测试资源路径统一由 `tests/paths.py` 定位。

当前注册 **18 App／70模板／177任务实例／181接管场景**，含107条参数记录。

历史批2187–2200十四个成熟参数实例已注册，设备工程参考验收28/28通过，真实模型未测。两组共28条普通／接管完整无模型参考全部通过，14个接管均VALID且任务、恢复成功；实际4–9次决策（含done），遵守共享20次预算。28个独立恢复代次、28份封存及3252份唯一证据文件已核验；接管期间Agent事件0、模型API调用0、独立重放0、末尾reset 0。Markor增加2例、Wikipedia增加4例、Tasks.org增加4例、Loop增加4例，复用4个源操作模板。部分完成增加6例、附加修改增加8例，两类均达到40个带标签场景。catalog-v13与habit-weather-v7公共环境晋级均已通过，分别准入131个本地实例和22个习惯／天气实例；35份旧manifest保持，80项基线定向离线测试通过。公共基线晋级与任务参考验收分别记录，见[第五批指南](../resumebench/docs/guides/TAKEOVER_BALANCE_BATCH5.md)。

历史第四批2175–2186新增Contacts5例、Calendar3例、Clock1例、Wikipedia3例，部分完成和附加修改各6例；配置已注册，catalog-v12公共环境晋级已通过，准入121个本地实例，34份旧manifest保持。reference-v2的24条两模式完整无模型参考全部通过，12个有效接管均恢复成功，模型调用和独立重放均为0，真实模型未测；reference-v1在首次快照恢复时随会话中断，未启动任务，不计为任务失败。65项定向离线测试通过。见[第四批指南](../resumebench/docs/guides/TAKEOVER_BALANCE_BATCH4.md)。

历史第三批2163–2174新增12个成熟参数实例，该批结束时175实例／179场景、105条参数记录，复用File Manager目录创建、Tasks.org待办创建／完成、Loop习惯创建及Wikipedia文章收藏；设备工程验收已通过，最终采纳每例普通／接管完整无模型参考各一次，共24条；实际执行25次，含1次保留的2165接管参考失败，详见[第三批指南](../resumebench/docs/guides/TAKEOVER_BALANCE_BATCH3.md)。上一批2158–2162五例复用目录创建、待办创建／完成、习惯创建及文章收藏模板，最新工程状态见[第二批指南](../resumebench/docs/guides/TAKEOVER_BALANCE_BATCH2.md)。2146–2157十二例工程参考24/24通过，见[第一批指南](../resumebench/docs/guides/TAKEOVER_BALANCE_BATCH1.md)。此前2142–2145为Markor改名、File Manager创建空目录／复制单文件、Gallery移入回收站四个新模板种子，设备工程验收已通过、真实模型未测，见[本批指南](../resumebench/docs/guides/SIMPLE_OPERATION_TEMPLATES.md)。此前2134–2141的16/16完整参考、2130–2133的8/8完整参考及2122–2129聚合40条工程验证均已通过。第三批采用catalog-v11本地109例与habit-weather-v6习惯／天气18例，新版本公共晋级及该批任务验收均已通过；第四批结束时本地分区由catalog-v12准入121例，其余仍为online-v3在线16例、browser-podcast-v5浏览器／播客16例、reading-translation-v4阅读／翻译16例和habit-weather-v6习惯／天气18例。旧catalog-v11及更早版本均保留原范围。后四组同用5558必须串行，不能向任一子集基线传全库--all；公共晋级与新任务验收分别记录。

第三批汇总（本地归档：`artifacts/resumebench-takeover-balance-batch3-20260925/acceptance-summary.json`）通过：24个唯一任务／模式参考、12次有效接管、2770份封存证据文件；模型API调用0次、独立接管重放0次。2165原接管参考的Back动作在短标题较早触发入口时退出了草稿；补充公开控件可见性条件后仅续验受影响及未执行部分，原失败保留。此前有效参考保留原source版本和seal，跨版本复用经过审查，不宣称25次尝试全部成功。

上一轮2090–2093新增四个操作种子时，注册规模为14 App／50模板／94实例／98场景，44条参数记录保持不变。该轮最终单批acceptance-v3的20条工程验收全部通过，0模型调用、真实模型未测；使用的profile为 `browser_podcast_v3`、manifest为 `browser-podcast-v4.json`。以下该轮结果保留原范围，不代替新增参数实例的验收。

上一轮2090–2093最终acceptance-v3汇总（本地归档：`artifacts/resumebench-browser-podcast-templates-20260923/acceptance-v3/summary.json`）为 **COMPLETE、20/20通过**：8条两模式完整参考执行＋12次独立接管重放，0模型调用；最终证据审计（本地归档：`artifacts/resumebench-browser-podcast-templates-20260923/FINAL_ACCEPTANCE_AUDIT.json`）通过。此前acceptance-v1（本地归档：`artifacts/resumebench-browser-podcast-templates-20260923/acceptance-v1/summary.json`）为FAILED（0/1通过），acceptance-v2（本地归档：`artifacts/resumebench-browser-podcast-templates-20260923/acceptance-v2/summary.json`）为FAILED（5/6通过），失败记录保留；最终20条全部来自新执行的v3，未拼接旧批次。真实GUI模型成绩仍未测试。

2082–2085四种子的正式工程验收汇总（本地归档：`artifacts/resumebench-chrome-antennapod-implementation-20260923/acceptance-v3/summary.json`）为 `COMPLETE`、20/20通过：8条完整参考＋12次独立重放，采用 `browser-podcast-v2`，0模型调用，真实 GUI Agent 未测。

此前2082–2085四种子改用 `browser-podcast-v2`；原 `browser-podcast-v1` 的快照加载故障记录保留，不用于新实验。新基线连续3次完整恢复通过，正式 `acceptance-v3` 单批20/20通过，真实模型未测、0模型调用。

```text
scripts/
├── amazon/     # 2054/2055游客准备、精确商品及排序参考路径
├── youtube/    # 2056/2057游客准备、公共播放器设置核验及参考路径
├── chrome/     # 2082/2083、2086/2087、2090/2091、2094/2095共8例书签准备与参考
├── antennapod/ # 2084/2085、2088/2089、2092/2093、2096/2097共8例离线节目与参考
├── readera/    # 2098/2099/2106/2107/2114/2115/2130 原创PDF/EPUB、收藏/待读/取消收藏/已读准备与参考
├── translate/  # 2100/2101/2108/2109/2116/2117/2132/2133 离线短语收藏/移除/复制/历史删除准备与参考
├── loop/       # 创建/改名/归档/删除习惯及参数实例，保护完整打卡历史
├── breezy/     # 城市与单位/主题设置及参数实例，保护其他设置和城市
├── controlled_content.py    # 受控素材服务健康检查及adb reverse恢复
├── browser_podcast_assets/  # 版本化网页、RSS与合成音频素材，不依赖artifacts
├── start_resumebench_emulator.sh # 显式AVD名称／端口，启动独立模拟器，不自动恢复
├── start_online_emulator.sh  # 启动已有5558专用AVD，禁用Vulkan，不自动恢复
├── maps/       # Maps 157、2007、2011、2046 准备器与实例参考路径
├── clock/      # Clock 2001、2005、2008、2034–2035 的准备器与参数参考路径
├── contacts/   # Contacts 2002、2004、2009、2036–2037 准备器及字段类型修复
├── calendar/   # Calendar 2003、2006、2010、2048–2049 的准备器、fixture 与设备日期契约
├── markor/     # Markor 2012、2013、2038 文件准备、配方及 Undo 中途状态
├── filemanager/ # 文件管理 2014、2015、2040–2041 文件准备、配方及归档中途状态
├── tasks/      # Tasks.org 2016、2017、2020、2021、2042–2043 与列表 fixture
├── gallery/    # Gallery 2018、2019、2022、2023、2044 与合成 PNG fixture
├── vlc/        # VLC 2024、2025、2028–2030、2050–2051 准备器、固定素材及参考路径
├── wikipedia/  # Wikipedia 2026、2027、2031–2033、2052 准备器、阅读清单与偏好参考路径
├── run_resumebench_reference.py
├── build_instance_suite.py           # 离线生成参数实例配置与绑定摘要
├── run_resumebench_acceptance.py      # 无模型参考／独立接管重放验收
├── file_fixture.py
├── manage_resumebench_environment.py  # 公共基线创建、主机状态与手动恢复
├── qualify_resumebench_environment.py # 无模型验证任务初态、接管与整机恢复
├── run_resumebench_batch.py
├── run_resumebench_apps_fixture.py
├── download_gui_owl.py
├── setup_gui_owl.sh
├── start_gui_owl.sh
├── download_phonebuddy.py
├── setup_phonebuddy.sh
├── start_phonebuddy.sh
├── serve_phonebuddy.py
├── download_ui_voyager.py
├── setup_appium.sh
├── start_appium.sh
├── setup_ui_voyager.sh
└── start_ui_voyager.sh
```

## 专用 GUI Agent 本地推理环境

- [setup_gui_owl.sh](setup_gui_owl.sh)、[download_gui_owl.py](download_gui_owl.py)、[start_gui_owl.sh](start_gui_owl.sh)：独立或只读复用兼容 vLLM 环境，下载固定官方 GUI-Owl-1.5-4B-Instruct，校验全部文件，提供仅监听本机8002的推理服务。见 [GUI-Owl 指南](../resumebench/docs/agents/GUI_OWL.md)。
- [setup_ui_voyager.sh](setup_ui_voyager.sh)：创建独立模型推理环境，并安装根 [requirements.txt](../requirements.txt) 中的完整固定依赖。
- [download_ui_voyager.py](download_ui_voyager.py)：下载固定版本官方权重，校验文件并记录 manifest。
- [start_ui_voyager.sh](start_ui_voyager.sh)：在本机 GPU 启动 vLLM 服务。
- [setup_phonebuddy.sh](setup_phonebuddy.sh)、[download_phonebuddy.py](download_phonebuddy.py)：创建独立 Qwen3.5 推理环境，获取并校验固定 PhoneBuddy 权重与官方提示词；不升级现有 UI-Voyager 环境。
- [start_phonebuddy.sh](start_phonebuddy.sh)、[serve_phonebuddy.py](serve_phonebuddy.py)：启动仅监听本机8001的 PhoneBuddy OpenAI 兼容服务，单张截图输入、无设备控制能力；用法见 [PhoneBuddy 指南](../resumebench/docs/agents/PHONEBUDDY.md)。

运行命令及两模式示例见 [UI_VOYAGER.md](../resumebench/docs/agents/UI_VOYAGER.md)。模型服务与 Appium 各自保持运行；调用 benchmark 的 Python 仍为 `.runtime/appium-venv/bin/python`。

此前新增的六项 VLC／Wikipedia 任务通过 12 条两模式参考及 18 次独立接管重放，原四项媒体任务的准备与独立初态审计也通过，见该轮报告（本地归档：`artifacts/resumebench-vlc-wikipedia-round2-20260920/REPORT.md`）；未调用真实模型。该轮使用 `catalog-v2-cold`，六项验收不代表全库恢复验收完成；旧 v1、v2-cold 保留原 28、34 个实例范围。本轮 2034–2045 已发布，在独立 `catalog-v3` 上通过 60/60 条设备工程验收，见本轮报告（本地归档：`artifacts/resumebench-first-instance-implementation-20260921/REPORT.md`）。字幕任务 2030 的历史绑定通过每 trial 快照恢复，不支持局部 cleanup，包含它的批测缺少 `--environment-baseline` 时提前拒绝。

新增2086–2089参数实例已注册，设备工程验收单批20/20通过，真实模型未测；目标与接管见[本批指南](../resumebench/docs/guides/BROWSER_PODCAST_INSTANCE_BATCH.md)。新profile `browser_podcast_v2` 已通过公共推广核验并准入2082–2089，manifest为 `browser-podcast-v3.json`，复用稳定v2快照，不覆盖旧manifest。

2086–2089上一参数批设备验收汇总（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/acceptance-v1/summary.json`）为 `COMPLETE`、**单批20/20通过**：8条两模式完整参考＋12次独立接管重放，0模型调用，真实模型未测。每trial前独立加载快照，末尾reset为0；148项定向离线回归（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/offline-tests-summary.json`）与最终独立审计（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/FINAL_ACCEPTANCE_AUDIT.json`）通过。实现、精确范围和保留证据见本批报告（本地归档：`artifacts/resumebench-browser-podcast-instances-20260923/REPORT.md`）。

## 任务准备器：177个有效实例／70个模板

下表的 Task ID 为准备器使用的**稳定内部 ID**。正式运行／批处理入口默认使用1–201公共实例编号，见[编号对照](../CAPABILITIES.md#任务清单)；运行历史编号示例时显式添加 `--task-id-space legacy`。准备器的 `--task-id` 不改变。

`prepare_*.py` 和 App 目录下的 `prepare.py` 在 Agent 评测前准备页面和测试对象，并保存准备结果及核验证据。它们不调用模型；任务本身仍由 `main.py` 启动 Agent 执行。下表按共享入口合并登记当前177个有效实例，参数实例复用准备器，不为每例复制一个入口。注册、设备工程验收与模型成绩分别记录；此前四种子2082–2085的正式工程验收单批20/20通过，新参数实例2086–2089设备工程验收通过，真实模型未测。

| App | Task ID | 目标任务 | 准备器 | 任务说明 |
| --- | --- | --- | --- | --- |
| Maps | 157 | 规划当前位置到 Golden Gate Bridge 的驾车路线 | [prepare_maps_157.py](maps/prepare_maps_157.py) | [运行契约及 Maps 157](../resumebench/docs/guides/CONTRACT.md) |
| Maps | 2007 | 在已有路线末尾增加 Golden Gate Bridge 站点 | [prepare_maps_2007.py](maps/prepare_maps_2007.py) | [MAPS_2007.md](../resumebench/docs/apps/maps/MAPS_2007.md) |
| Maps | 2011 | 将距离单位从 Miles 改为 Kilometers | [prepare_maps_2011.py](maps/prepare_maps_2011.py) | [MAPS_2011.md](../resumebench/docs/apps/maps/MAPS_2011.md) |
| Maps | 2046 | 当前保留的参数实例；具体目标和接管见[能力清单](../CAPABILITIES.md) | [prepare_maps_instance.py](maps/prepare_maps_instance.py)（`--task-id`） | [第二批实例](../resumebench/docs/guides/SECOND_INSTANCE_BATCH.md) |
| Clock | 2001 | 新建工作日 7:30 闹钟，保留原有闹钟 | [prepare_clock_2001.py](clock/prepare_clock_2001.py) | [CLOCK_2001.md](../resumebench/docs/apps/clock/CLOCK_2001.md) |
| Clock | 2005 | 修改已有通勤闹钟的时间和重复日期 | [prepare_clock_2005.py](clock/prepare_clock_2005.py) | [CLOCK_2005.md](../resumebench/docs/apps/clock/CLOCK_2005.md) |
| Clock | 2008 | 删除指定旧闹钟，保留原有闹钟 | [prepare_clock_2008.py](clock/prepare_clock_2008.py) | [CLOCK_2008.md](../resumebench/docs/apps/clock/CLOCK_2008.md) |
| Clock | 2034、2035 | 按实例时间与标签删除旧闹钟，保护原有闹钟 | [prepare_clock_instance.py](clock/prepare_clock_instance.py)（`--task-id`） | [CLOCK_INSTANCES.md](../resumebench/docs/apps/clock/CLOCK_INSTANCES.md) |
| Contacts | 2002 | 创建包含指定手机号码和邮箱的本地联系人 | [prepare_contacts_2002.py](contacts/prepare_contacts_2002.py) | [CONTACTS_2002.md](../resumebench/docs/apps/contacts/CONTACTS_2002.md) |
| Contacts | 2004 | 修改原联系人的手机号码和邮箱 | [prepare_contacts_2004.py](contacts/prepare_contacts_2004.py) | [CONTACTS_2004.md](../resumebench/docs/apps/contacts/CONTACTS_2004.md) |
| Contacts | 2009 | 收藏 Alex，同时保留 Taylor 为未收藏 | [prepare_contacts_2009.py](contacts/prepare_contacts_2009.py) | [CONTACTS_2009.md](../resumebench/docs/apps/contacts/CONTACTS_2009.md) |
| Calendar | 2003 | 在本地日历创建指定事件 | [prepare_calendar_2003.py](calendar/prepare_calendar_2003.py) | [CALENDAR_2003.md](../resumebench/docs/apps/calendar/CALENDAR_2003.md) |
| Calendar | 2006 | 修改原事件的开始和结束时间 | [prepare_calendar_2006.py](calendar/prepare_calendar_2006.py) | [CALENDAR_2006.md](../resumebench/docs/apps/calendar/CALENDAR_2006.md) |
| Calendar | 2010 | 删除取消的事件 A，保留独立事件 B | [prepare_calendar_2010.py](calendar/prepare_calendar_2010.py) | [CALENDAR_2010.md](../resumebench/docs/apps/calendar/CALENDAR_2010.md) |
| Calendar | 2048、2049 | 删除设备当天已取消的购物／预约事件，保护另一事件和用户备注 | [prepare_calendar_instance.py](calendar/prepare_calendar_instance.py)（`--task-id`） | [CALENDAR_INSTANCES.md](../resumebench/docs/apps/calendar/CALENDAR_INSTANCES.md) |
| Markor | 2012 | 新建旅行笔记 | [prepare_markor_2012.py](markor/prepare_markor_2012.py) | [FILE_APPS.md](../resumebench/docs/apps/files/FILE_APPS.md) |
| Markor | 2013 | 追加现有清单 | [prepare_markor_2013.py](markor/prepare_markor_2013.py) | [FILE_APPS.md](../resumebench/docs/apps/files/FILE_APPS.md) |
| Markor | 2038 | 当前保留的参数实例；具体目标和接管见[能力清单](../CAPABILITIES.md) | [prepare.py](markor/prepare.py)（`--task-id`） | [FILE_APPS.md](../resumebench/docs/apps/files/FILE_APPS.md) |
| File Manager | 2014 | 移动两份文件 | [prepare_filemanager_2014.py](filemanager/prepare_filemanager_2014.py) | [FILE_APPS.md](../resumebench/docs/apps/files/FILE_APPS.md) |
| File Manager | 2015 | 文件重命名 | [prepare_filemanager_2015.py](filemanager/prepare_filemanager_2015.py) | [FILE_APPS.md](../resumebench/docs/apps/files/FILE_APPS.md) |
| File Manager | 2040、2041 | 将 receipt／todo 草稿改名，保护文件内容及 keep.txt | [prepare.py](filemanager/prepare.py)（`--task-id`） | [FILE_APPS.md](../resumebench/docs/apps/files/FILE_APPS.md) |
| Tasks.org | 2016 | 创建指定日期和优先级的待办 | [prepare_tasks_2016.py](tasks/prepare_tasks_2016.py) | [TASKS_2016_2017.md](../resumebench/docs/apps/tasks/TASKS_2016_2017.md) |
| Tasks.org | 2017 | 完成两条已有待办，保留第三条 | [prepare_tasks_2017.py](tasks/prepare_tasks_2017.py) | [TASKS_2016_2017.md](../resumebench/docs/apps/tasks/TASKS_2016_2017.md) |
| Tasks.org | 2020 | 修改既有待办的说明和优先级 | [prepare_tasks_2020.py](tasks/prepare_tasks_2020.py) | [TASKS_2020_2021.md](../resumebench/docs/apps/tasks/TASKS_2020_2021.md) |
| Tasks.org | 2021 | 将同一待办移动到指定本地列表 | [prepare_tasks_2021.py](tasks/prepare_tasks_2021.py) | [TASKS_2020_2021.md](../resumebench/docs/apps/tasks/TASKS_2020_2021.md) |
| Tasks.org | 2042、2043 | 完成两条指定待办，保护第三条；仅重放准备已完成检查点 | [prepare_tasks.py](tasks/prepare_tasks.py)（`--task-id`） | [TASKS_2042_2043.md](../resumebench/docs/apps/tasks/TASKS_2042_2043.md) |
| Gallery | 2018 | 恢复一张回收站图片，保留其它图片状态 | [prepare_gallery_2018.py](gallery/prepare_gallery_2018.py) | [GALLERY_2018_2019.md](../resumebench/docs/apps/gallery/GALLERY_2018_2019.md) |
| Gallery | 2019 | 保存箭头朝右的旋转，保护另一张图片 | [prepare_gallery_2019.py](gallery/prepare_gallery_2019.py) | [GALLERY_2018_2019.md](../resumebench/docs/apps/gallery/GALLERY_2018_2019.md) |
| Gallery | 2022 | 收藏两张指定图片，保护第三张 | [prepare_gallery_2022.py](gallery/prepare_gallery_2022.py) | [GALLERY_2022_2023.md](../resumebench/docs/apps/gallery/GALLERY_2022_2023.md) |
| Gallery | 2023 | 重命名图片并保留完整内容 | [prepare_gallery_2023.py](gallery/prepare_gallery_2023.py) | [GALLERY_2022_2023.md](../resumebench/docs/apps/gallery/GALLERY_2022_2023.md) |
| Gallery | 2044 | 当前保留的参数实例；具体目标和接管见[能力清单](../CAPABILITIES.md) | [prepare.py](gallery/prepare.py)（`--task-id`） | [GALLERY_2044_2045.md](../resumebench/docs/apps/gallery/GALLERY_2044_2045.md) |
| VLC | 2024、2025、2028–2030 | 创建／删除／重排播放列表；倍速暂停；指定视频字幕 | [prepare.py](vlc/prepare.py)（`--task-id`） | [VLC.md](../resumebench/docs/apps/vlc/VLC.md) |
| VLC | 2050、2051 | story.wav 设为 1.50×；lesson.wav 设为 2.00×，保持暂停 | [prepare.py](vlc/prepare.py)（`--task-id`） | [VLC.md](../resumebench/docs/apps/vlc/VLC.md) |
| Wikipedia | 2026、2027、2031–2033 | 保存／迁移文章；修改／删除清单；阅读主题与字号 | [prepare.py](wikipedia/prepare.py)（`--task-id`） | [WIKIPEDIA.md](../resumebench/docs/apps/wikipedia/WIKIPEDIA.md) |
| Wikipedia | 2052 | 当前保留的参数实例；具体目标和接管见[能力清单](../CAPABILITIES.md) | [prepare.py](wikipedia/prepare.py)（`--task-id`） | [WIKIPEDIA.md](../resumebench/docs/apps/wikipedia/WIKIPEDIA.md) |
| Amazon Shopping | 2054、2055 | 商品详情、notebook价格升序 | [prepare.py](amazon/prepare.py) | [任务说明](../resumebench/docs/apps/amazon/AMAZON_2054_2055.md) |
| YouTube | 2056、2057 | 指定视频暂停、1.50x倍速 | [prepare.py](youtube/prepare.py) | [任务说明](../resumebench/docs/apps/youtube/YOUTUBE_2056_2057.md) |
| Amazon Shopping | 2058、2059、2062–2065 | 品牌筛选、商品颜色和简单搜索／排序参数实例 | [prepare.py](amazon/prepare.py)（`--task-id`） | [新增模板](../resumebench/docs/apps/amazon/AMAZON_2058_2059.md)、[参数实例](../resumebench/docs/guides/ONLINE_INSTANCE_BATCH.md) |
| YouTube | 2060、2061、2066–2069 | 搜索类型、自动播放、倍速与相反目标参数 | [prepare.py](youtube/prepare.py)（`--task-id`） | [新增模板](../resumebench/docs/apps/youtube/YOUTUBE_2060_2061.md)、[参数实例](../resumebench/docs/guides/ONLINE_INSTANCE_BATCH.md) |
| Clock | 2070、2071 | 删除不同时间／标签的旧闹钟 | [prepare_clock_instance.py](clock/prepare_clock_instance.py) | [本地参数实例](../resumebench/docs/guides/LOCAL_INSTANCE_BATCH.md) |
| File Manager | 2078、2079 | 重命名不同文件，保持内容和保护文件 | [prepare.py](filemanager/prepare.py) | [本地参数实例](../resumebench/docs/guides/LOCAL_INSTANCE_BATCH.md) |
| Tasks.org | 2080、2081 | 完成不同两项待办并保留第三项未完成 | [prepare_tasks.py](tasks/prepare_tasks.py) | [本地参数实例](../resumebench/docs/guides/LOCAL_INSTANCE_BATCH.md) |
| Chrome | 2082、2083 | 保存／删除Travel Checklist书签，保护Weekend Reading与其余库存 | [prepare.py](chrome/prepare.py)；同设备共用manifest | [Chrome 说明](../resumebench/docs/apps/chrome/CHROME_2082_2083.md) |
| AntennaPod | 2084、2085 | 收藏Travel Checklist／追加到Weekend Reading后的队列末尾 | [prepare.py](antennapod/prepare.py)、[fixture.py](antennapod/fixture.py) | [AntennaPod 说明](../resumebench/docs/apps/antennapod/ANTENNAPOD_2084_2085.md) |
| Chrome | 2086 | 当前保留的参数实例；具体目标和接管见[能力清单](../CAPABILITIES.md) | [prepare.py](chrome/prepare.py)、[instance_config.py](chrome/instance_config.py) | [本批参数实例](../resumebench/docs/guides/BROWSER_PODCAST_INSTANCE_BATCH.md)，已注册、设备工程验收通过 |
| AntennaPod | 2089 | 当前保留的参数实例；具体目标和接管见[能力清单](../CAPABILITIES.md) | [prepare.py](antennapod/prepare.py)、[instance_config.py](antennapod/instance_config.py) | [实例说明](../resumebench/docs/apps/antennapod/ANTENNAPOD_2088_2089.md)，已注册、设备工程验收通过 |
| Chrome | 2090、2091 | Quick Meals书签改名为Dinner Ideas／将City Guide移入已有Travel文件夹 | [prepare.py](chrome/prepare.py)、[extension_prepare.py](chrome/extension_prepare.py)、[extension_config.py](chrome/extension_config.py) | [本轮场景](../resumebench/docs/guides/BROWSER_PODCAST_NEXT_TASK_PLAN.md)，已注册、正式工程验收通过 |
| AntennaPod | 2092、2093 | 取消Daily Briefing收藏／将Evening Review移出队列，保留保护单集及其它业务状态 | [prepare.py](antennapod/prepare.py)、[fixture.py](antennapod/fixture.py)、[extension_config.py](antennapod/extension_config.py) | [本轮场景](../resumebench/docs/guides/BROWSER_PODCAST_NEXT_TASK_PLAN.md)，已注册、正式工程验收通过 |
| AntennaPod | 2096、2097 | 取消Lunch Break收藏／从队列移除Weekend Review，保护Evening Reading／Morning Walk | [prepare.py](antennapod/prepare.py)、[instance_config.py](antennapod/instance_config.py) | [参数与接管](../resumebench/docs/apps/antennapod/ANTENNAPOD_2096_2097.md)，已注册、设备工程验收通过、模型未测 |
| ReadEra | 2098、2099、2106、2107、2114、2115、2130 | 当前保留的参数实例；具体目标和接管见[能力清单](../CAPABILITIES.md) | [prepare.py](readera/prepare.py)（`--task-id`） | [准备器说明](readera/README.md)、[2130／2131实例](../resumebench/docs/guides/READING_TRANSLATION_OPERATION_INSTANCES.md) |
| Google Translate | 2100、2101、2108、2109、2116、2117、2133 | 当前保留的参数实例；具体目标和接管见[能力清单](../CAPABILITIES.md) | [prepare.py](translate/prepare.py)（`--task-id`） | [准备器说明](translate/README.md)、[2132／2133实例](../resumebench/docs/guides/READING_TRANSLATION_OPERATION_INSTANCES.md) |
| Loop Habit Tracker | 2102、2103、2110、2111、2118、2119、2134、2135 | 创建、改名、归档、删除受控习惯及参数实例 | [prepare.py](loop/prepare.py) | [准备器说明](loop/README.md) |
| Breezy Weather | 2104、2105、2112、2113、2120、2121 | 添加／移除城市、修改温度单位／主题及参数实例 | [prepare.py](breezy/prepare.py) | [准备器说明](breezy/README.md) |
| Markor | 2122、2123 | 创建不同名称与正文的笔记，保留保护文件 | [prepare.py](markor/prepare.py)（`--task-id`） | [本地创建／编辑实例](../resumebench/docs/guides/LOCAL_CREATE_EDIT_INSTANCES.md) |
| Contacts | 2124、2125 | 创建本地联系人／更新原联系人的号码和邮箱 | [prepare_contacts_instance.py](contacts/prepare_contacts_instance.py)（`--task-id`） | [本地创建／编辑实例](../resumebench/docs/guides/LOCAL_CREATE_EDIT_INSTANCES.md) |
| Clock | 2126、2127 | 创建工作日闹钟／修改已有闹钟的时间与重复规则 | [prepare_clock_instance.py](clock/prepare_clock_instance.py)（`--task-id`） | [本地创建／编辑实例](../resumebench/docs/guides/LOCAL_CREATE_EDIT_INSTANCES.md) |
| Calendar | 2128、2129 | 设备次日创建／改期事件，保留原对象与说明 | [prepare_calendar_instance.py](calendar/prepare_calendar_instance.py)（`--task-id`） | [本地创建／编辑实例](../resumebench/docs/guides/LOCAL_CREATE_EDIT_INSTANCES.md) |
| VLC | 2138 | 当前保留的参数实例；具体目标和接管见[能力清单](../CAPABILITIES.md) | [prepare.py](vlc/prepare.py)（`--task-id`） | [第二批其余实例](../resumebench/docs/guides/PARAMETER_BATCH2_REMAINING.md)，设备工程验收16/16通过 |
| Wikipedia | 2140 | 当前保留的参数实例；具体目标和接管见[能力清单](../CAPABILITIES.md) | [prepare.py](wikipedia/prepare.py)（`--task-id`） | [第二批其余实例](../resumebench/docs/guides/PARAMETER_BATCH2_REMAINING.md)，设备工程验收16/16通过 |
| Markor | 2142 | draft.txt改名meeting.txt，保留正文和keep.txt | [prepare.py](markor/prepare.py)（`--task-id`） | [简单操作模板](../resumebench/docs/guides/SIMPLE_OPERATION_TEMPLATES.md)，工程验收已通过 |
| File Manager | 2143、2144 | 创建Reports空目录／复制receipt.txt到Archive并保留源 | [prepare.py](filemanager/prepare.py)（`--task-id`） | [简单操作模板](../resumebench/docs/guides/SIMPLE_OPERATION_TEMPLATES.md)，工程验收已通过 |
| Gallery | 2145 | travel.png移入回收站，保留可恢复原图与keep.png | [prepare_gallery_2145.py](gallery/prepare_gallery_2145.py) | [简单操作模板](../resumebench/docs/guides/SIMPLE_OPERATION_TEMPLATES.md)，工程验收已通过 |
| Contacts | 2146、2147 | 创建联系人，用户先填号码 | [prepare_contacts_operation.py](contacts/prepare_contacts_operation.py) | [接管分布第一批](../resumebench/docs/guides/TAKEOVER_BALANCE_BATCH1.md) |
| Calendar | 2148、2149、2154、2155、2156 | 当前保留的参数实例；具体目标和接管见[能力清单](../CAPABILITIES.md) | [prepare_calendar_operation.py](calendar/prepare_calendar_operation.py) | [接管分布第一批](../resumebench/docs/guides/TAKEOVER_BALANCE_BATCH1.md) |
| Markor | 2150、2151 | 创建笔记，保留用户填写的正文进展 | [prepare.py](markor/prepare.py) | [接管分布第一批](../resumebench/docs/guides/TAKEOVER_BALANCE_BATCH1.md) |
| Clock | 2152、2153 | 创建闹钟，保留用户标签 | [prepare_clock_instance.py](clock/prepare_clock_instance.py) | [接管分布第一批](../resumebench/docs/guides/TAKEOVER_BALANCE_BATCH1.md) |
| File Manager | 2158 | 创建空目录Receipts，用户先填写名称 | [prepare.py](filemanager/prepare.py) | [接管分布第二批](../resumebench/docs/guides/TAKEOVER_BALANCE_BATCH2.md) |
| Tasks.org | 2159、2160 | 新建明日待办／完成原两条待办，分别复用用户日期或保留新增说明 | [prepare_tasks.py](tasks/prepare_tasks.py) | [准备器说明](tasks/README.md) |
| Loop Habit Tracker | 2161 | 创建Read After Lunch，保留用户Notes | [prepare.py](loop/prepare.py) | [接管分布第二批](../resumebench/docs/guides/TAKEOVER_BALANCE_BATCH2.md) |
| Wikipedia | 2162 | 原文章加入Bridge Walk Reading，保留用户清单简介 | [prepare.py](wikipedia/prepare.py) | [接管分布第二批](../resumebench/docs/guides/TAKEOVER_BALANCE_BATCH2.md) |
| File Manager | 2163、2164 | 在独立任务目录创建Bills／Recipes空文件夹；用户先填名称，Agent确认创建 | [prepare.py](filemanager/prepare.py) | [第三批：工程验收通过](../resumebench/docs/guides/TAKEOVER_BALANCE_BATCH3.md) |
| Tasks.org | 2165、2166 | 创建明日截止、High优先级的library card／library room申请待办；用户先填日期 | [prepare_tasks.py](tasks/prepare_tasks.py) | [第三批：工程验收通过](../resumebench/docs/guides/TAKEOVER_BALANCE_BATCH3.md) |
| Tasks.org | 2167–2169 | 完成各自列表中的两条待办，保留用户给第一条补充的Description | [prepare_tasks.py](tasks/prepare_tasks.py) | [准备器说明](tasks/README.md) |
| Loop Habit Tracker | 2170–2172 | 创建Practice Guitar／Stretch After Work／Plan Tomorrow，保留用户Notes | [prepare.py](loop/prepare.py) | [第三批：工程验收通过](../resumebench/docs/guides/TAKEOVER_BALANCE_BATCH3.md) |
| Wikipedia | 2173、2174 | Golden Gate Bridge加入Bridge Day Reading／Bay Visit Reading，保留用户清单简介 | [prepare.py](wikipedia/prepare.py) | [第三批：工程验收通过](../resumebench/docs/guides/TAKEOVER_BALANCE_BATCH3.md) |
| Contacts | 2175、2176 | 创建Rowan／Quinn，用户先填写Mobile，不保存 | [prepare_contacts_operation.py](contacts/prepare_contacts_operation.py) | [第四批：参考验收通过](../resumebench/docs/guides/TAKEOVER_BALANCE_BATCH4.md) |
| Contacts | 2177–2179 | 更新Remy／Drew／Reese原联系人，用户先填新Home邮箱 | [prepare_contacts_operation.py](contacts/prepare_contacts_operation.py) | [第四批：参考验收通过](../resumebench/docs/guides/TAKEOVER_BALANCE_BATCH4.md) |
| Calendar | 2180、2181 | 当前保留的参数实例；具体目标和接管见[能力清单](../CAPABILITIES.md) | [prepare_calendar_operation.py](calendar/prepare_calendar_operation.py) | [第四批：参考验收通过](../resumebench/docs/guides/TAKEOVER_BALANCE_BATCH4.md) |
| Clock | 2183 | 创建6:40 AM工作日闹钟，保留用户标签Read a page | [prepare_clock_instance.py](clock/prepare_clock_instance.py) | [第四批：参考验收通过](../resumebench/docs/guides/TAKEOVER_BALANCE_BATCH4.md) |
| Wikipedia | 2184–2186 | Golden Gate Bridge加入各自目标清单，保留用户简介和Keep原成员 | [prepare.py](wikipedia/prepare.py) | [第四批：参考验收通过](../resumebench/docs/guides/TAKEOVER_BALANCE_BATCH4.md) |
| Markor | 2187、2188 | 创建laundry.txt／desk.txt，复用用户已保存的首句并补齐目标正文，保留keep.txt | [prepare.py](markor/prepare.py) | [第五批：参考验收通过](../resumebench/docs/guides/TAKEOVER_BALANCE_BATCH5.md) |
| Wikipedia | 2189–2192 | 修改Bridge／City／Bay／Coast原清单名称与简介，复用用户填好的未保存简介 | [prepare.py](wikipedia/prepare.py) | [第五批：参考验收通过](../resumebench/docs/guides/TAKEOVER_BALANCE_BATCH5.md) |
| Tasks.org | 2193–2196 | 完成各自原两条待办；用户保存说明后重新打开原编辑器交还，Agent返回列表完成并保留说明 | [prepare_tasks.py](tasks/prepare_tasks.py) | [第五批：参考验收通过](../resumebench/docs/guides/TAKEOVER_BALANCE_BATCH5.md) |
| Loop Habit Tracker | 2197–2200 | 创建Drink Water／Tidy Desk／Practice Drawing／Write Journal，保留用户Notes、Reminder Off，不打卡 | [prepare.py](loop/prepare.py) | [第五批：参考验收通过](../resumebench/docs/guides/TAKEOVER_BALANCE_BATCH5.md) |

每次普通模式和接管模式 Agent 试验都先独立准备 `--state baseline`，以保证相同初态。`--state entry` 用于从固定接管入口开展独立流程回放或标定；这类结果不能作为从 baseline 开始的完整 Agent 成绩。各准备器支持的清理状态并不完全相同，以任务说明和 `--help` 为准。

2090–2093是四个新操作模板，并非旧模板参数副本。2091及其2095实例的独立重放仅允许“目标已归档”的 `archived_checkpoint`；2093及其2097实例的独立重放仅允许“目标已移出”的 `checkpoint`，都不能当作普通初态。公开参考计划和实际用户接管按控件定位；原对象ID/GUID、文件夹与保护项由私有评分验证，不传给Agent。

Chrome 2082 baseline 为两受控标签页总览、entry 为旅行完整网页；2083 baseline 为旅行网页、entry 为含目标和保护项的书签列表。首次种子必须显式 `--seed-owned-bookmarks`，不得接管已有同名／同URL数据；准备恢复宿主素材服务与设备端口转发，评分仅只读 Bookmarks JSON。AntennaPod 使用每task独立离线节目／GUID及归属manifest；两个正式初态均未完成目标，2085 replay entry 才通过GUI创建已加入队列的检查点。私有收藏／队列评分与用户接管动作均不会加入Agent历史。新4例支持归属保护的局部准备／恢复；普通批测推荐独立快照，本轮正式工程验收采用快照，但批次规划未强制新4例提供基线。

## 回退场景的中途状态准备

此前在原有 16 个任务上增加四个回退 scenario，形成当时的 20 个场景；Tasks/Gallery 扩展后的当前规模见项目 README。下列工具只在评测之外构造独立接管重放需要的中途状态，不调用模型，也不把已经完成的步骤赠送给正式 Agent 试验。

| 场景 | 外部准备入口 | GUI 构造的状态与核验 |
| --- | --- | --- |
| Calendar 2006 丢弃改期 | 原 [prepare_calendar_2006.py](calendar/prepare_calendar_2006.py) 的 `--state rollback_entry` | 从原事件打开编辑器，通过时间选择器设置 15:00 开始；保持未保存，核对完整原 Provider 清单未变 |
| Contacts 2004 丢弃更新 | 原 [prepare_contacts_2004.py](contacts/prepare_contacts_2004.py) 的 `--state rollback_entry` | 从原 Alex 编辑器输入新电话；保持旧邮箱且不保存，核对原联系人持久值和身份未变 |
| Markor 2013 撤销追加 | [prepare_markor_2013_rollback.py](markor/prepare_markor_2013_rollback.py) | 按原 manifest 恢复文件，打开 packing，将光标移到末尾并输入 ` Tickets.`；验证原落盘内容保持，不提前 Undo、不制造撤销栈 |
| File Manager 2014 取回文件 | [prepare_filemanager_2014_rollback.py](filemanager/prepare_filemanager_2014_rollback.py) | 按原 manifest 恢复文件，再执行已标定的 GUI 正向移动流程，将 flight 移到 Archive；验证 hotel 与保护文件保持 |

准备成功后使用对应 `--scenario ... --replay-takeover`，其结果只验证用户流程。File Manager 2014 显式使用仅限无模型重放的 `replay_initial_check` 核验已归档检查点；正常和真实接管模式仍要求原 baseline，不能放宽任务初态。外部准备中的 GUI 前缀按 preparation 记录，不能作为 Agent 的动作或接管恢复成绩。具体命令、原 manifest 路径及复位要求见 [ROLLBACK_SCENARIOS.md](../resumebench/docs/guides/ROLLBACK_SCENARIOS.md)。

## 日历 fixture 模块：3 个

Fixture 是为测试建立的受控日历、事件及其归属信息。这三个文件被上表中的日历准备器复用，属于当前准备链的一部分。

| 模块 | 作用与调用方 |
| --- | --- |
| [calendar_fixture.py](calendar/calendar_fixture.py) | 提供本地测试日历、单事件身份核验及受控创建/清理能力；供 2003 准备器和另外两个 fixture 模块复用，也保留补充准备 CLI。 |
| [calendar_reschedule_fixture.py](calendar/calendar_reschedule_fixture.py) | 为 2006 管理原事件及允许的改期状态，由 `prepare_calendar_2006.py` 使用。 |
| [calendar_delete_fixture.py](calendar/calendar_delete_fixture.py) | 为 2010 管理双事件、原始 ID 和 fixture manifest，支持按归属记录创建及清理，由 `prepare_calendar_2010.py` 使用。 |

日常运行优先使用对应的 `prepare_calendar_*.py` 入口。2010 的复位和清理需要按任务文档传递原准备记录的 `--fixture-manifest`，不能仅凭事件标题猜测测试对象归属。

## 保留的状态修复工具：1 个

[repair_contacts_2004_types.py](contacts/repair_contacts_2004_types.py) 用于修复任务 2004 已实测且可识别的电话/邮箱类型偏差，保留原联系人和字段值。它属于评测外的状态修复，需要同时指定 `--reset-test-contact` 与 `--restore-known-field-types`；修复后再运行 2004 准备器恢复初始字段值。适用状态和操作见 [CONTACTS_2004.md](../resumebench/docs/apps/contacts/CONTACTS_2004.md)，它不会在 Agent 失败后自动介入。

## 无模型参考执行

[run_resumebench_reference.py](run_resumebench_reference.py) 用人工编写、按当前公开 XML 定位的参考路径调用正式运行器，验证准备之后的普通／接管完整链路，沿用共享 20 次决策上限。本轮六 App 的参考路径及既有 Tasks／Gallery／VLC／Wikipedia 路径位于各自 `reference/` 子目录；参考结果标记为 `reference_validation_not_model_evaluation`，不能当作模型成绩。单次参考入口不负责快照恢复，准备与复位须显式执行；自动工程编排使用下述 acceptance 工具。格式及命令见 [REFERENCE.md](../resumebench/docs/guides/REFERENCE.md)。

## 参数实例生成与工程验收

[build_instance_suite.py](build_instance_suite.py) 从受维护的 `resumebench/configs/instances.json` 和十四个 App 的 `instance_config.py` 生成六份普通格式配置、参数副本及 `suite_bindings.json`，然后调用配置加载器校验。输出目录必须新建或为空，不能原位覆盖正式配置或输入目录；生成不操作设备，不自动发布任务或扩大基线准入范围。

```bash
.runtime/appium-venv/bin/python scripts/build_instance_suite.py \
  --base-dir resumebench/configs \
  --output-dir artifacts/instance-suite-review-NEW
```

修改参数后须重新生成和校验；绑定文件记录每个新实例的声明、参数和六份派生配置语义摘要，避免准备、评分与运行配置漂移。正式发布须保持六份配置、参数副本与绑定文件一致；旧 34 实例的独立配置不强制带新实例绑定。基线准入、设备工程验收和模型成绩分别记录。

[run_resumebench_acceptance.py](run_resumebench_acceptance.py) 持有设备锁并冻结来源，每 trial 先加载快照，再准备和独立审计，执行公开参考或独立接管重放，核验并封存结果。默认每实例两条参考＋三次独立重放；首条失败停止，不重试、不在末尾 reset。第一批 12 实例的 **60/60 条工程 trial 全部通过，真实模型未测**；源任务 2017／2023 的 4 条两模式参考抽样、12/12 初态反例及全部封存摘要核验通过，六配置及参数／绑定文件已一起发布，见本轮报告（本地归档：`artifacts/resumebench-first-instance-implementation-20260921/REPORT.md`）。这不代表旧任务全库重新通过，Maps 2007 的原遗留问题未因本轮修复。

第二批 2046–2053 使用独立 `catalog-v4`，40 条设备参考／重放与审计通过，真实模型未测；见[第二批指南](../resumebench/docs/guides/SECOND_INSTANCE_BATCH.md)与报告（本地归档：`artifacts/resumebench-second-instance-20260921/REPORT.md`）。旧 v1／v2／v3 保持 28／34／46 个实例范围。

后续复用成熟模板的参数实例按[轻量验收](../resumebench/docs/guides/TASK_ACCEPTANCE.md#已有模板的轻量扩展)显式传 `--kinds reference`，每例一个既定接管场景时共两条完整参考，不再默认追加三次独立重放。新流程或不稳定问题另选受影响任务执行 `--kinds replay --replay-repetitions 3`；工具自身的兼容默认值未改变，不能传 `--replay-repetitions 0`。

以下使用已发布配置预览单实例轻量工程验收；开发后续实例时，可把 `--tasks-config` 与 `--recipes` 同时指向候选生成目录。移除 `--validate-only` 才操作设备，实际执行时设备须独占。

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_acceptance.py --task-id-space legacy \
  --tasks 2042 \
  --tasks-config resumebench/configs/tasks.json \
  --recipes resumebench/configs/recipes.yaml \
  --baseline .runtime/environment-baselines/catalog-v4.json \
  --device emulator-5556 --appium-url http://127.0.0.1:4725 \
  --output artifacts/acceptance-2042-NEW \
  --kinds reference --validate-only
```

工具按准备器路由读取 `scripts/<app>/reference/<task-id>-<mode>.json`；未知 helper、缺少参考文件或 task／mode／scenario 不匹配在设备操作前拒绝。旧任务若有多个场景、但只维护一份默认参考，不能把该参考用于另一个场景。这些工程结果不进入模型成功率。

## VLC / Wikipedia 准备入口

| App | 入口与支持文件 | 用途 |
| --- | --- | --- |
| VLC | [vlc/prepare.py](vlc/prepare.py)、[vlc/fixture.py](vlc/fixture.py)、[参考计划](vlc/reference/) | `--task-id 2024|2025|2028|2029|2030|2050|2051|2138`；受控 WAV／MP4／SRT、列表／播放器准备；2030 只支持快照后的 fresh prepare |
| Wikipedia | [wikipedia/prepare.py](wikipedia/prepare.py)、[wikipedia/fixture.py](wikipedia/fixture.py)、[参考计划](wikipedia/reference/) | `--task-id 2026|2027|2031|2032|2033|2052|2140|2162|2173|2174|2184|2185|2186|2189|2190|2191|2192`；专属清单、GUI 外观准备、baseline/entry、manifest 绑定复位 |

具体首次创建、复位参数和两模式运行命令见 [VLC](../resumebench/docs/apps/vlc/VLC.md)、[Wikipedia](../resumebench/docs/apps/wikipedia/WIKIPEDIA.md)。同一设备串行运行；切换任务前先恢复当前任务业务初态。VLC 的 `--state clean` 删除所拥有的夹具，正常比较两模式用 baseline 复位即可。Wikipedia 准备器会停止 App 后再处理自有清单，并核验原始清单不变。

## 批测入口与生命周期包装器

[run_resumebench_batch.py](run_resumebench_batch.py) 串行组织独立试验：公共快照模式为“开始前加载 → 准备和初态检查 → 运行 → 封存后留现场”，不带快照时保留原准备／清理流程。当前 [recipes.yaml](../resumebench/configs/recipes.yaml) 覆盖 **18 App、177任务实例和181接管场景**。默认 `--scenario-policy first` 按每个 recipe 的首场景执行，两模式每轮354次试验（177普通＋177接管），两轮708次；四个单模式全库批次各177次、总708次。181个场景仍注册，4个额外场景默认不执行；显式 `--scenario-policy all` 为358次，也可用 `--scenarios` 指定场景。新完整环境用各自`full_suite_v1`基线及一条`--all`执行全部177个有效实例，本机八套完整基线均已发布、验收通过，环境配对与独立命令见[独立实验](../resumebench/docs/guides/INDEPENDENT_EXPERIMENTS.md)；原 `catalog-v13` 本地131例、`online-v3` 在线16例、`browser-podcast-v5` 浏览器／播客16例、`reading-translation-v4` 阅读／翻译16例和 `habit-weather-v7` 习惯／天气22例仍保留各自子集范围。第五批2187–2200已注册，catalog-v13／habit-weather-v7公共环境晋级均通过；28条设备工程参考验收全部通过，真实模型未测，见[第五批指南](../resumebench/docs/guides/TAKEOVER_BALANCE_BATCH5.md)。历史2175–2186已注册，公共基线晋级及24条任务参考验收已通过，见[第四批指南](../resumebench/docs/guides/TAKEOVER_BALANCE_BATCH4.md)。历史2163–2174的24条有效无模型完整参考已通过（25次实际尝试，保留1次参考失败），见[第三批指南](../resumebench/docs/guides/TAKEOVER_BALANCE_BATCH3.md)。此前2142–2145设备工程验收已通过，真实模型未测；此前2134–2141完整参考16/16通过。历史2118–2121设备工程验收单批20/20通过、真实模型未测，状态见[本批指南](../resumebench/docs/guides/HABIT_WEATHER_INSTANCES.md)。使用上述旧子集时，不能向任一子集基线传 `--all`；旧后四组绑定5558并串行切换。完整环境直接使用自己的全库manifest；用 `--tasks` 选子集、`--scenarios` 选场景、`--repetitions` 指定重复次数。每次模型运行最多20次总决策，接管前后共享。

历史四实例中剩余2096／2097的模型批测命令如下；这是运行示例，不表示本轮已经取得模型成绩：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --scenario-policy first --task-id-space legacy \
  --tasks 2096 2097 --agent qwen \
  --device emulator-5558 --appium-url http://127.0.0.1:4727 \
  --environment-baseline .runtime/environment-baselines/browser-podcast-v5.json \
  --modes no_takeover takeover --repetitions 1 --max-decisions 20
```

| 入口 / 模块 | 作用 |
| --- | --- |
| [run_resumebench_batch.py](run_resumebench_batch.py) | 用户批测命令，冻结配置与源码；快照模式每 trial 开始前加载一次，默认 light，结束后留现场 |
| [build_instance_suite.py](build_instance_suite.py) | 将受维护的参数实例展开为原有六份配置，并生成 `suite_bindings.json`；输出到新的暂存目录，验证后再发布，不操作设备 |
| [run_resumebench_acceptance.py](run_resumebench_acceptance.py) | 无模型工程验收：成熟参数实例显式使用 `--kinds reference` 做两模式参考；未指定 kinds 的工具默认仍含三次独立重放。按准备器路由查找参考文件，冻结来源、持有设备锁，每 trial 仅开始前恢复，核验并封存结果；首条失败停止 |
| [manage_resumebench_environment.py](manage_resumebench_environment.py) | `create/status/recover`：创建不可覆写公共快照、读取宿主 journal、封存中断现场后恢复；create 和 recover 默认完整 full 核验；新`--profile full_suite_v1`准入18App／201实例，创建须五组件公共检查全部通过；`pilot_v1` 首批已验收任务为 2001/2002/2013，`catalog_v1` 全任务快照已创建、逐任务验收尚未全部通过，见[恢复层命令](../resumebench/docs/guides/ENVIRONMENT_RESET.md) |
| [qualify_resumebench_environment.py](qualify_resumebench_environment.py) | 独立无模型工程验收：`baseline` 仅准备并核验正式初态，`replay` 准备固定入口并执行接管；保持 full 核验与每例前后恢复，不产生模型成绩 |
| [run_resumebench_apps_fixture.py](run_resumebench_apps_fixture.py) | `apps_v1` 内部准备/清理包装入口，复用 Markor、File Manager、Tasks、Gallery、VLC、Wikipedia 原准备器；不调用模型 |
| [lifecycle_legacy.py](../resumebench/batch/lifecycle_legacy.py) | `legacy_v1` 用 `python -m resumebench.batch.lifecycle_legacy` 调用，复用 Maps、Clock、Contacts、Calendar 准备器及归属核验 |
| [planning.py](../resumebench/batch/planning.py)、[reporting.py](../resumebench/batch/reporting.py) | 离线计划及 JSON/CSV/Markdown 统计；不直接操作设备或调用模型 |

未启用快照时，已有 fixture 使用 `--fixture-manifests <映射文件.json>` 显式提供 `task ID → 原始 manifest 路径`；批次保存后续已核验映射。正常模型失败、耗尽步数或未触发在封存后进入下一 trial 的开始前恢复；原路径在清理核验通过后继续。快照模式默认在安全封存后跳过单次准备／运行错误；未启用快照时仍停止基础设施错误。源码完整性、控制进程、封存和快照恢复错误始终停止，不自动重试。

带 `--environment-baseline` 时，`--environment-verification light|full` 默认 light。开始前每次都实际加载公共快照，任务结束或异常时不自动 reset；当前任务 prepare 和初态核验保留。正常结束 journal 为 `RESULT_SAVED`、`needs_recovery=true`，表示下次开始前待恢复。需要收尾恢复时显式运行 `manage_resumebench_environment.py recover --baseline <同一基线> --device <设备> --appium-url <服务>`，默认 full；不与旧 `--fixture-manifests` 混用。

默认 `results/<模型>_<模式>_<不同任务数>tasks_<batch_id>/` 保存 `plan.json`、`events.jsonl`、`summary.json`、`fixture-manifests.json`、`metrics.json`、`trials.csv`、`report.md` 和各阶段证据。任务数不乘场景、模式或重复次数；显式 `--output-dir` 优先，时间戳及随机尾码避免覆盖，完整布局见 [results 说明](../results/README.md)。历史结果保留原路径。任务成功率、有效接管条件下的恢复率与触发覆盖分别统计，未运行、错误、INVALID、NOT_TRIGGERED 单列，reference/replay 不混入模型成绩。设备抽样以各轮验收报告为准；参数、归属格式和分母定义见 [BATCH.md](../resumebench/docs/guides/BATCH.md)。

`metrics.json.template_equal_weight` 另按模式逐层平均可评分重复、实例的场景、模板的实例及各模板的任务成功率，避免参数变体数量改变模板权重；计划／可评分模板、实例及实例场景的覆盖同时报告。缺测不填成失败，覆盖不足不宣称全库成绩；历史计划没有模板元数据时各 task 保持独立，reference／replay 始终排除。

## 无模型环境验收

[qualify_resumebench_environment.py](qualify_resumebench_environment.py) 用于检查一个新快照能否支持任务准备与接管链路。工具复用设备互斥锁、准备器和检查器，并冻结独立严格验收计划；与默认正式批测不同，它坚持 full 核验及每例前后恢复。每个 case 都从同一公共快照恢复，生成新一代归属 manifest，完成验证后先封存证据，再恢复快照。它不调用 GUI Agent。

- `--modes baseline` 是默认值，只运行普通任务初态准备和正式初态检查，计划中没有 Agent 运行命令。
- `--modes replay` 运行固定入口准备和独立接管流程，核验零 Agent 决策以及空的任务／恢复成绩。
- `--modes baseline replay` 同时验收两条路径；当前配置对应 54 个初态和 58 个接管场景，共 112 个工程 case，不能当成 112 次模型试验，也不同于上面第一批实例已通过的 60 条参考／重放验收；这 112 个 case 未因本轮子集通过而全库验收通过。
- `--tasks` 或 `--all` 选择范围，必须在基线 manifest 允许清单内；`--repetitions` 重复验收；`--validate-only` 和 `--dry-run` 只读本地配置，不连接设备。

下面使用已验收的 `pilot-v6` 检查工具计划；移除 `--validate-only` 才会操作独立模拟器：

```bash
.runtime/appium-venv/bin/python scripts/qualify_resumebench_environment.py --task-id-space legacy \
  --tasks 2001 2002 2013 \
  --baseline .runtime/environment-baselines/pilot-v6.json \
  --device emulator-5556 --appium-url http://127.0.0.1:4725 \
  --modes baseline replay --validate-only
```

输出为独立的 `plan.json`、`summary.json`、`metrics.json`、`report.md` 及各阶段证据；scope 为 `environment_qualification`、model_calls 为 0，任务成功和 Agent 恢复成绩均为空。准备／接管失败时保存原错误、尝试一次收尾恢复并停止；恢复失败不重试；证据写入、封存、源码完整性或控制进程未结束的问题保留现场。

工具已通过 15 项离线专项（本地归档：`artifacts/resumebench-environment-catalog-20260920/qualification-offline-results.json`）。`catalog_v1` 的 10 App / 28 task 全量快照已经创建，逐任务工程验收尚未完成，Maps 2007 菜单准备差异仍待修正；创建、固定时间与代理约束见[恢复层指南](../resumebench/docs/guides/ENVIRONMENT_RESET.md#catalog_v1-全任务基线已创建全量验收尚未完成)；这不提升现有模型成绩或全任务恢复验收状态。

## 文件型任务基础工具

[file_fixture.py](file_fixture.py) 为 Markor 和文件管理任务提供共享的合成文件准备、显式复位及清理接口。它只管理显式注册的 `/sdcard/ResumeBench/<task-id>` 任务目录：2012–2015、2038–2041；不因此认领其它编号的目录。首次创建前保存归属 manifest，复位和清理须传入该 manifest 及明确参数，遇到未知文件停止处理。调用时须确保 Agent 和 App 没有同时写入这些目录。

App 专用数据配方分别位于 [markor/fixtures.py](markor/fixtures.py) 与 [filemanager/fixtures.py](filemanager/fixtures.py)。两组 App 目录内还包含共享 GUI 准备器和各任务 `prepare_*.py` 入口，命令见 [FILE_APPS.md](../resumebench/docs/apps/files/FILE_APPS.md)。设备验收进展见本轮报告（本地归档：`artifacts/resumebench-markor-files-20260919/REPORT.md`）。

## Appium 环境脚本：2 个

| 脚本 | 作用 |
| --- | --- |
| [setup_appium.sh](setup_appium.sh) | 在项目 `.runtime/` 下安装和检查 Appium、UiAutomator2；新建普通 venv，并安装根 `requirements.txt` 中的完整依赖，含五个 Agent 客户端和 UI-Voyager GPU 推理依赖；PhoneBuddy 推理需单独运行 `setup_phonebuddy.sh`。已有环境保留并更新依赖。 |
| [start_appium.sh](start_appium.sh) | 前台启动本项目 Appium 服务，默认监听 `127.0.0.1:4723`。 |

两个安装脚本使用同一份 Python 依赖清单，但分别维护 `.runtime/appium-venv/` 与 `.runtime/ui-voyager-venv/`。完整安装包含 vLLM、PyTorch 等大体积依赖；更新仓库文件不会自动修改已有环境。安装条件、启动方法及路径约定见 [APPIUM_SETUP.md](../resumebench/docs/guides/APPIUM_SETUP.md)。

## 使用方式

以下命令均在包含 `main.py` 的项目根目录执行，显式使用项目 Python 环境：

```bash
# 查看某项任务准备器的状态、创建和清理参数。
.runtime/appium-venv/bin/python scripts/contacts/prepare_contacts_2009.py --help

# 查看批测参数。
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --task-id-space legacy --help

# 历史catalog-v4子集计划；须使用对应旧AVD，不操作设备或调用模型。
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py --scenario-policy first --task-id-space legacy \
  --tasks 157 2001 2002 2003 2004 2005 2006 2007 2008 2009 2010 2011 2012 2013 2014 2015 2016 2017 2018 2019 2020 2021 2022 2023 2024 2025 2026 2027 2028 2029 2030 2031 2032 2033 2034 2035 2038 2040 2041 2042 2043 2044 2046 2048 2049 2050 2051 2052 --agent qwen --device emulator-5556 \
  --appium-url http://127.0.0.1:4725 \
  --environment-baseline .runtime/environment-baselines/catalog-v4.json \
  --modes no_takeover takeover --max-decisions 20 --validate-only

# Appium 已启动且设备环境符合任务要求时，实际准备 Maps 157 初态。
.runtime/appium-venv/bin/python scripts/maps/prepare_maps_157.py \
  --device emulator-5554 --state baseline \
  --output-dir artifacts/maps-157-preparation
```

设备执行前按相应任务文档准备环境；每次试验重新核验初态。需要创建、复位或删除已识别测试对象时，使用该任务文档规定的 `--seed-*`、`--reset-*` 或 `--remove-*` 参数，并保留本次准备记录。准备失败后先查看结果与现场证据，再决定适用的恢复操作。

正式评测中的用户接管由 [flows.yaml](../resumebench/configs/flows.yaml)、[locators.yaml](../resumebench/configs/locators.yaml) 和 [checks.yaml](../resumebench/configs/checks.yaml) 声明，并由运行器在匹配固定入口后执行。准备器仅在评测之外建立 baseline 或中途状态；File Manager 回退准备器复用原移动流程形成检查点，不把这段外部准备算作正式接管或 Agent 成绩。完整任务命令见 [项目 README](../README.md)。

历史在线种子使用online-v1快照；新完整环境也可使用各自已发布的full_suite_v1基线；`online_v1`适配器绑定准备凭据，独立核验初态，不提供本地业务cleanup。8条完整两模式参考与12次独立重放通过，分版本验收见本轮报告（本地归档：`artifacts/resumebench-amazon-youtube-seeds-20260921/REPORT.md`）。

阅读与翻译准备器：[readera/](readera/README.md)、[translate/](translate/README.md)。两App各4模板／8实例／8场景，共16个任务：ReadEra 2098／2099／2106／2107／2114／2115／2130／2131，Translate 2100／2101／2108／2109／2116／2117／2132／2133。使用已完成公共环境晋级的 `reading-translation-v4.json`，复用原独立离线快照；v4准入全部16例，旧v1/v2/v3保持原4/8/12例范围。新2130–2133设备工程验收单批8/8通过、真实模型未测，见[本批指南](../resumebench/docs/guides/READING_TRANSLATION_OPERATION_INSTANCES.md)。维护素材随代码保存，运行不依赖artifacts标定脚本。

习惯与天气准备器：[loop/](loop/README.md)、[breezy/](breezy/README.md)。2102–2105、2110–2113和2118–2121共12例使用 `habit-weather-v3.json`；旧v1/v2保持原4/8例范围。上述旧基线绑定5558／4727；完整环境可在各自已发布的full_suite_v1基线上运行对应任务。每trial前恢复，接管前后共享20次Agent决策，末尾不reset。实例目标、准备和验收状态见[参数实例指南](../resumebench/docs/guides/HABIT_WEATHER_INSTANCES.md)。

ReadEra／Translate第二轮完成验收（2026-09-24）：2106–2109四个独立操作模板、四种子及四个任务专属接管正式完成设备工程验收。acceptance-v6：20/20（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/acceptance-v6/summary.json`）（8条两模式完整参考＋12次独立接管重放）、保护历史缺失补验2/2（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/missing-history-probe-v4/summary.json`）、冷启动补验4/4（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/cold-persistence-v2/summary.json`）及最终独立审计（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/FINAL_ACCEPTANCE_AUDIT.json`）均通过，缺失历史审计（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/MISSING_HISTORY_AUDIT.json`）与冷启动审计（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/COLD_PERSISTENCE_AUDIT.json`）通过，0模型调用、真实GUI Agent未测。318项主回归（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/offline-tests-release.json`）与77项旧检查器回归（本地归档：`artifacts/resumebench-readera-translate-round2-20260923/toast-readiness-regression.json`）通过。2108仅要求本次任务的真实剪贴板值正确；App重启后检查Saved／History及离线资源等保护状态，不要求剪贴板长期保留。两模式共享最多20次总决策；每trial开始前独立加载快照并prepare，结束封存留现场，无末尾reset。使用 `reading-translation-v2.json`，仍准入2098–2101及2106–2109；旧v1只准入原四例。当前18 App／62模板／110实例／114场景，48条参数记录不变。

## Holo 本地推理服务

[start_holo.sh](start_holo.sh) 使用独立Holo部署目录的venv与权重，调用维护的 [serve_holo.py](serve_holo.py)。启动前完整校验固定模型文件，不自动安装包、不修改现有模型环境；`--verify-only`只验证文件。服务支持每请求最多3张图，监听本机8003；配置、命令及验证边界见[Holo指南](../resumebench/docs/agents/HOLO_LOCAL.md)。
