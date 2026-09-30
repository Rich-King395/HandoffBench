# GUI-Owl 2B／4B／8B 同协议评测

最后核对：2026-09-29。

三种规模均选择 GUI-Owl-1.5 **Instruct**，通过同一个 `--agent gui_owl` 适配器运行。`answer` 完成兼容是共用修复，不是8B专用修复；2B不需要独立的提示词、格式容错或坐标换算。公平比较应固定同一适配器版本、输入规则、动作语义和实验预算。

## 当前状态

修复后的 adapter v3 位于本机独立副本 `../D-GARA-gui-owl-answer-20260929`。正式目录仍为v2，为避免影响正在运行且冻结源码的Claude批次，本轮没有覆盖正式执行代码。2B与8B已有v3真实设备小样本；4B当前8002服务未启动，本轮只核对了历史服务配置和离线协议，尚未做v3真实设备验收。4B历史成绩不能与新v3结果直接作为同协议规模对照。

本轮新增4项跨规模回归均通过：使用真实SDK的MockTransport，共54次模拟HTTP请求、0次实际模型请求。相同任务、截图和历史的请求除模型身份／端点外一致；点击、answer、terminate及无效输出采用相同解析规则。测试源码在独立副本 `tests/agents/test_resumebench_gui_owl_scale_parity.py`；待合并补丁和核对证据见本轮报告（仅本地：`artifacts/gui-owl-scale-consistency-20260929/REPORT.md`）。

## 三种规模固定的设置

| 项目 | 共同设置 |
| --- | --- |
| 适配器与提示词 | 同一v3代码；同一官方移动端英文提示词，SHA256 `28235cbaf0bd969239f5cdd3f1fa67a59edf8de4a39c49e96011feac2fbf62fe` |
| 任务输入 | 公开goal及其中已有的日期约定，不注入宿主日期或私有判据 |
| 自身历史 | 最近4步截图／原生回复＋当前截图；更早历史保留Action文字；每任务清空，接管后保留，不加入用户接管动作 |
| 截图 | 同一PNG与factor28缩放；客户端min/max pixels为3136／10035200；服务处理器min/max pixels为65536／1572864 |
| 坐标 | 原生0–1000，统一映射为 `min(int(c / 1000 * axis), axis - 1)` |
| 原生输出 | Action描述＋一个mobile_use调用；同一字段验证、动作执行与无效输出处理 |
| 结束动作 | `answer(text)`和`terminate(success)`都结束后进入独立评分；`terminate(failure)`保留失败语义；不凭文字宣告成功 |
| 生成 | max_tokens=2048、temperature=0.6、top_p=0.95、top_k=40 |
| 请求 | 超时180秒，SDK重试0次，不补采样或改写模型输出 |
| 推理服务 | vLLM0.11.0／Transformers4.57.3／PyTorch2.8；BF16、无量化、上下文16384、最多5图、并发1、eager |
| 实验 | 同一有效任务集／准备器／快照基线版本／接管入口与行为／评分；两模式分别运行，均最多20次总决策，固定重复次数 |

三种权重的generation_config、preprocessor_config、chat_template、tokenizer_config、tokenizer、vocab和merges七份文件逐字节一致。因此本机服务配置中的 `generation_config=auto` 没有引入不同的默认生成参数。本地图片和输出预算是ResumeBench的共同资源约束，不宣称复现官方AndroidWorld设置。

统一的是支持的协议和动作语义，不强制模型作出相同决策或用同一个结束动作。2B本轮真实轨迹用terminate，8B用answer，均为合法选择。`key`、`interact`及未定义的drag在三种规模下同样不支持，不为某个尺寸增加特殊动作。

## 模型身份与启动入口

| 规模 | GUI_OWL_MODEL | 本地端点 | 固定权重revision |
| --- | --- | --- | --- |
| 2B | `GUI-Owl-1.5-2B-Instruct` | `http://127.0.0.1:8005/v1` | `528ceaec795bbfbe6103bd79e03db849feadfb24` |
| 4B | `GUI-Owl-1.5-4B-Instruct` | `http://127.0.0.1:8002/v1` | `3f061c2c562cc860c42bf32542a70e07a7ff4840` |
| 8B | `GUI-Owl-1.5-8B-Instruct` | `http://127.0.0.1:8006/v1` | `06d5faecff74840bab2be2425e9c42667a5d04fc` |

使用同一源码目录中的 `scripts/run_resumebench_batch.py --agent gui_owl`，按上表选择模型和端点，并显式固定 `GUI_OWL_MAX_TOKENS=2048`、`GUI_OWL_TIMEOUT_SECONDS=180`。每个并行实验分别指定空闲模拟器、Appium和对应完整基线。默认 `--scenario-policy first`，当前177个有效实例每模式177次；`--max-decisions 20`、重复次数和任务列表应一致。

尚未合并时，工作目录、入口脚本及PYTHONPATH必须都指向上述v3副本；仅启动相同模型服务不会自动切换客户端版本。独立副本实验仍使用原项目共享设备锁和实际设备对应的基线，不能通过副本绕开设备占用。不要用固定4B／Worker5的旧 `.runtime/gui-owl/run-worker5.py` 代替跨规模共同入口。

用 `--output-dir` 显式区分 `gui_owl_2b`、`gui_owl_4b`、`gui_owl_8b`，并记录模式及唯一运行标识。归档实际模型revision、服务profile、适配器版本和提示词哈希；descriptor的 `default_checkpoint_revision` 表示默认4B来源，不是所有尺寸实际使用的权重revision。

## 失败归因和比较边界

v3八次小样本中，2B有一次Clock准备失败；另一次Clock普通模式的原始失败涉及父节点content-desc匹配过严：可见业务字段保持，但包装节点描述变化令保护判据误匹配，原始成绩未追改，未据此宣称数据库完整通过。Loop普通模式的坐标换算正确，模型却选错位置并进入Notes，20步耗尽；Loop接管模式任务成功但入口未触发，不能算接管恢复成功。详见真实重测报告（仅本地：`artifacts/gui-owl-answer-v3-device-retest-20260929T045438Z/REPORT.md`）。

Clock公共准备／评分问题仍待独立修复；正式比较时应统一修复并记录评估版本，或透明地报告该部分不可评分／覆盖情况，不能只为2B放宽保护判据。本轮没有改写历史失败，也不把8B四次成功作为全库性能排名。

2B／4B／8B的GPU显存利用预算分别为0.25／0.45／0.60，属于装载和缓存容量配置，不改变上述输入、精度和生成规则；设备负载与GPU型号仍会影响吞吐和耗时，纯时延比较需要另外控制这些条件。

相同协议能比较不同规模的**完整GUI能力**，包括视觉理解、定位、规划、终止判断和接管恢复，不宜表述为只剩思考能力差异。固定权重config显示2B／4B视觉塔depth24、hidden_size1024，8B为depth27、hidden_size1152；语言网络也不同。仅统一接入不能证明不同checkpoint的训练条件相同，不能把所有差异因果归结为参数量。
