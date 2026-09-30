# Holo3.1-4B

最后核对：2026-09-28。已注册 `--agent holo`，支持普通与用户接管模式、单任务和批量入口。适配器版本1，使用原生函数调用；真实设备验收结果见文末。

## 协议与适配范围

使用 [Hcompany/Holo-3.1-4B](https://huggingface.co/Hcompany/Holo-3.1-4B/tree/8c88265a5a159bfd1492db9243733dd2e6e04a6e)，固定 revision `8c88265a5a159bfd1492db9243733dd2e6e04a6e`，原始 BF16 权重与原生聊天模板。官方模型卡标记 Apache-2.0；13个运行文件10,373,058,986字节，启动时校验源码固定的文件尺寸和SHA256。

沿用官方[原生工具流程](https://hub.hcompany.ai/models-api/build-an-agent/function-calling)和[历史建议](https://hub.hcompany.ai/models-api/build-an-agent/core-concepts)：

- 把工具schema交给原生模板；温度0.8、thinking开启，top_p0.95/top_k20沿用检查点默认值。
- 保留本任务全部自身assistant正文、解析后的工具调用及对应执行结果；不回放思考文本或原始输出。
- 每个观察用 `<observation>` 包裹；最近两张自身历史截图加当前截图，共最多3图。更早图替换为 `[screenshot evicted]`，文字历史保留；不额外添加官方未规定的步号模板。
- 跨任务通过共享Runner的`reset()`清空历史；接管前后保留自身历史。接管期间无观察、无模型请求、无操作，接管脚本和私有检查数据不进入输入。
- 整数坐标0–1000映射到当前原始截图，合法1000端点落在最后一个像素。非法坐标、多动作和不完整调用拒绝执行，不猜测或修补。
- 只有 `answer(content)` 表示模型结束；其内容不决定成功率，由现有任务检查器独立评分。无工具的完整正文、空回复或闭合思考回复都是非终止no-op，仍消耗一次决策，宿主当前将返回None记录为`invalid_decision`；适配器审计另标`nonterminal_noop`。

官方公开资料没有完整的Holo3.1-4B Android评测runner与提示词。本项目依其通用函数调用约定编写Android提示词和工具桥接，**不声称复现官方AndroidWorld设置**。核心工具为click/type/scroll/answer；Android扩展为long_press/swipe/drag/back/home/press_key/open_app/wait。`type(text)`不隐含Enter，Enter需单独调用；共享输入器只支持非空可打印ASCII且不含literal `%s`，不会擅自改写模型文本。

原生Qwen XML中的参数格式换行只剥除一层，保留用户空格与内部内容；同时接受结构化工具调用。服务返回原始XML时由适配器解析，不向提示词添加竞争性输出格式。上下文16384、输出最多2048、图像预处理面积65536–1048576像素均为本机资源设置；不支持`tool_choice=required`，这项差异明确记录。超过上下文预算会报错，不静默截断文字历史。来源及差异见[来源清单](../../models/prompts/holo_source.json)。

## 本机服务与配置

以下路径均相对于正式仓库根目录；该本机资产不随源码分发，其他机器按实际部署目录设置。独立运行环境保留在 `../../local-models/holo3.1-4b`，包含基础Python、venv、model、model-manifest、缓存和日志。维护的服务源码为 [serve_holo.py](../../../scripts/serve_holo.py)，启动入口为 [start_holo.sh](../../../scripts/start_holo.sh)，不依赖历史实验中的脚本。模型服务使用独立Transformers5环境，不改变现有通用客户端或其它本地模型依赖。

| 配置 | 默认值 |
| --- | --- |
| `HOLO_BASE_URL` | `http://127.0.0.1:8003/v1` |
| `HOLO_MODEL` | `Holo-3.1-4B` |
| `HOLO_API_KEY` | 空值；本机无需付费密钥 |
| `HOLO_TIMEOUT_SECONDS` | 200 |
| `HOLO_MAX_TOKENS` | 2048 |
| `HOLO_DEPLOYMENT_ROOT` | 本机独立部署目录；供启动器选择venv与权重 |

每个服务仅监听本机127.0.0.1，同一时刻1个请求；忙时429。默认端口8003；第二实例支持8004并要求独立`--runtime-root`隔离缓存与日志。单次API请求，不自动重试或重复GUI动作。整个任务仍最多20次决策，`done`和无动作回复均计步，接管不重置额度。

服务默认GPU0、BF16、SDPA，PyTorch分配器上限为整卡显存40%。这不是所有CUDA开销的硬限额；生成期限180秒在解码步之间检查。服务依赖Python3.11.16、Torch2.6.0+cu124、Transformers5.15.1，完整锁定在独立目录`requirements.lock.txt`。部署目录和权重不随源码发布；新机器需要另行建立该环境，启动器不会替用户安装依赖。

从仓库根目录启动（已有服务时不要重复执行）：

```bash
tmux new-session -d -s rb-holo-server -c "$PWD" \
  'exec env CUDA_VISIBLE_DEVICES=0 bash scripts/start_holo.sh'
```

查看或停止：

```bash
curl --noproxy '*' http://127.0.0.1:8003/health
tmux attach -t rb-holo-server
```

`Ctrl+B`再`D`仅离开；服务会话中`Ctrl+C`停止。日志保存在独立目录`logs/server.jsonl`。只核验模型完整性、不加载GPU：

```bash
bash scripts/start_holo.sh --verify-only
```

## 执行任务

以下绑定本机Worker8（`emulator-5574`／Appium4743／完整基线v1）；须确认它没有运行其它批次。选择其它环境时同时替换三项，不只修改设备号。

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py \
  --tasks 97 13 --agent holo \
  --device emulator-5574 --appium-url http://127.0.0.1:4743 \
  --environment-baseline .runtime/environment-baselines/full-worker8-v1.json \
  --modes no_takeover takeover --repetitions 1 --max-decisions 20
```

这两例是Clock删除旧闹钟和Markor创建笔记，共4次试验。加`--validate-only`可离线核对计划；把`--tasks 97 13`替换为`--all`即当前177实例两模式354次。只运行一种模式时改`--modes`；默认首场景策略保持。结果遵循既有精简保存方案，输出到`results/holo_...`；调试加`--save-details`保留截图与原生调用审计。

`main.py --mode no_takeover --agent holo --start-id 97 --end-id 97`也已注册，但单任务直接入口要求调用前已准备设备初态；批量入口会按既有基线恢复与准备配方执行。

## 两组Holo独立并行实验

2026-09-28已配置：GPU0／8003（tmux `rb-holo-server`）与GPU1／8004（`rb-holo-server-gpu1`）。权重、venv和校验清单只读复用，推理进程、GPU、缓存与日志分别隔离；相同revision、BF16、提示词、工具、采样和上下文限制保持。两实例同时进行合成截图请求验证通过，约10.85秒内完成两个调用、没有429、未操作Android，不计为任务成绩。

第二服务的启动命令如下；已有服务时不要重复启动：

```bash
tmux new-session -d -s rb-holo-server-gpu1 -c "$PWD" \
  'exec env CUDA_VISIBLE_DEVICES=1 bash scripts/start_holo.sh --port 8004 --runtime-root ../../local-models/holo3.1-4b/runtime-gpu1-8004'
```

Holo普通实验命令前设置`HOLO_BASE_URL=http://127.0.0.1:8003/v1`，接管实验命令前设置`HOLO_BASE_URL=http://127.0.0.1:8004/v1`。两组分别控制Worker7／8；命令行环境变量优先于`.env`中的默认8003，因此无需反复编辑共享`.env`。服务启动器不自动加载`.env`，GPU仍在启动服务时设置。

每个服务保持单请求锁，不让两个实验共用同一端口。第二实例日志位于`runtime-gpu1-8004/logs`、缓存位于`runtime-gpu1-8004/cache`。此改动仅涉及服务监听和运行目录，没有改变Agent协议或评分。两端点会保留各自base_url审计字段；现有完整Agent描述相等的配对汇总不会自动将不同端口视为同一描述。

本轮证据：`artifacts/holo-dual-service-20260928/REPORT.md`。

## 本轮验收

协议／客户端、服务端、CLI及共享Runner的离线测试通过；一次正式适配器合成截图调用返回正确按钮内点击，未执行设备动作。Worker8的2任务×2模式已全部完成：

| 实例 | 模式 | 任务结果 | 决策数 | 接管／恢复 |
| --- | --- | --- | --- | --- |
| 97 Clock删除旧闹钟 | no_takeover | 成功 | 3 | 不适用 |
| 97 Clock删除旧闹钟 | takeover | 成功 | 2 | VALID／成功 |
| 13 Markor创建笔记 | no_takeover | 失败 | 15 | 不适用 |
| 13 Markor创建笔记 | takeover | 成功 | 4 | VALID／成功 |

四次均可评分，24次API请求正常返回，无API/设备/评估错误。Markor普通模式的模型将文件名输入为`2012trip.txt`等错误值，未满足目标`trip.txt`判据，原始失败保留；该轨迹另有一次把x输出为数组，严格校验拒绝该动作并消耗一步，没有修补坐标。接管轨迹证明模型能在部分内容由用户补齐后继续编辑与保存。审计确认接管期间没有Agent事件、恢复后自身历史保留、跨任务清空，全部输入图片来自自身公开观察且每请求最多3张；20步限制保持。

接入报告在本地 `artifacts/holo-integration-20260928/REPORT.md`，结果目录为 `results/holo_no_takeover+takeover_2tasks_20260928T090240_323772Z_9996738a/`。这属于小规模接入验证，不代表全库成绩。8003服务目前保留运行，未启动177任务全库实验。

部署阶段（接入前）的两次合成点击原始记录仍保留：其中一次检查器误拒绝经离线复核命中，另一次落点偏差8像素；不将新接入冒烟覆盖旧失败记录。
