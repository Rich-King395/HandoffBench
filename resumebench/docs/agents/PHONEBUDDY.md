# PhoneBuddy

ResumeBench 通过 `--agent phonebuddy` 使用 **PhoneBuddyAI/PhoneBuddy-4B**。主机 GPU 运行模型，Android 模拟器执行动作；普通模式、接管模式以及批量实验均走同一个任务运行器，每个 trial 最多30次决策，接管前后共享预算，`finish` 也计一次。

## 固定版本与依赖

- 权重：[`PhoneBuddyAI/PhoneBuddy-4B`](https://huggingface.co/PhoneBuddyAI/PhoneBuddy-4B/tree/33da1a86caa29ccd56f660c03e85c89d9c751b3d)，revision `33da1a86caa29ccd56f660c03e85c89d9c751b3d`，约9.1GB下载。
- 协议与提示词：[官方评测代码](https://github.com/PhoneBuddyAI/phonebuddy/blob/d0c2d37dde812388d52d925e441773ebc28a2113/eval/run_android_world.py)，commit `d0c2d37dde812388d52d925e441773ebc28a2113`。
- 独立推理环境：Transformers5.15.1、PyTorch2.6.0/CUDA12.4、torchvision0.21.0。默认 BF16、SDPA，单 GPU；已有 UI-Voyager 的 Transformers4.57/vLLM0.11 环境不支持 Qwen3.5。
- ResumeBench 客户端复用 `requirements.txt` 中的 OpenAI、Pillow、python-dotenv，不需要增加商业 API 密钥。

官方提示词单独下载至 `.runtime/phonebuddy/phonebuddy_system_prompt.txt`，校验固定哈希；源码库不包含完整上游提示词或模型权重。固定上游没有明确的许可声明，参见[来源记录](../../../THIRD_PARTY_NOTICES.md)。

新机器在仓库根目录执行：

```bash
bash scripts/setup_phonebuddy.sh
.runtime/phonebuddy-venv/bin/python scripts/download_phonebuddy.py
PHONEBUDDY_GPU=0 bash scripts/start_phonebuddy.sh
```

最后一条以前台方式提供本地服务，默认 `127.0.0.1:8001`；另开终端运行实验。`GET /health` 提供实际模型 revision、处理器、生成参数及运行依赖；日志为 `.runtime/logs/phonebuddy.log`。不启用远程监听，不替模型执行动作。

已有同版本权重可通过 `PHONEBUDDY_MODEL_DIR` 指向原目录，启动时校验全部文件；`PHONEBUDDY_PYTHON` 可指定兼容环境。需要额外包路径时使用 `PHONEBUDDY_PYTHONPATH`。这几个变量属于启动服务的 shell 配置，不通过客户端 `.env` 自动设置。

本维护机已复用校验过的本地权重和兼容推理环境，无需再次运行安装、下载命令。服务停止后，在本机可用下列启动器恢复（该文件属于 `.runtime`，不随源码发布）：

2026-10-01起，本机权重实际位于 `../../local-models/phonebuddy-4b/model/`；原ResumeDroid版本目录保留兼容链接。同日旧项目归档后，Python环境也独立保存到 `../../local-models/phonebuddy-4b/runtime/`：`venv/` 为模型依赖环境，`python/` 为CPython解释器，`vlm-python/` 为兼容包路径。启动器直接使用这些新位置，不再依赖旧Project源码或其editable注入。中央入口 `bash ../../local-models/phonebuddy-4b/start.sh` 与下面的本机启动器使用同一配置；迁移不改变模型版本或生成参数。

```bash
bash .runtime/phonebuddy/start-local.sh
```

该启动器默认使用 GPU1、端口8001，读取现有权重；`PHONEBUDDY_GPU=0` 可覆盖。一个服务同时接受一次推理；多个 PhoneBuddy 实验并行时应各设端口与 GPU，并分别设置客户端 `PHONEBUDDY_BASE_URL`，避免忙时429。与商用API Agent并行时，其Android设备、Appium和基线仍须各自隔离。

## 客户端配置与运行

本地默认配置无需修改 `.env`。可按 `.env.example` 添加以下覆盖项，保留已有供应商密钥：

```dotenv
PHONEBUDDY_BASE_URL=http://127.0.0.1:8001/v1
PHONEBUDDY_MODEL=PhoneBuddy-4B
PHONEBUDDY_TIMEOUT_SECONDS=180
PHONEBUDDY_MAX_TOKENS=8192
```

`PHONEBUDDY_API_KEY` 默认空，客户端使用本地占位值。若改用其他兼容服务，该服务必须支持 Qwen3.5 图片、thinking、原生原文工具输出与请求中的生成设置；普通文本接口无法替代。

以下使用已验收完整环境，在每个 trial 前恢复快照并准备初态：

```bash
.runtime/appium-venv/bin/python scripts/run_resumebench_batch.py \
  --tasks 97 --agent phonebuddy \
  --device emulator-5556 --appium-url http://127.0.0.1:4725 \
  --environment-baseline .runtime/environment-baselines/full-worker1-v1.json \
  --modes no_takeover takeover --repetitions 1 --max-decisions 20
```

实例97是 Clock 删除指定闹钟（稳定ID2034）。将 `--tasks 97` 改为 `--all` 可运行全部实例；规划数量与真实成绩分别记录。已自行完成初态准备时也可用 `main.py --mode no_takeover --agent phonebuddy --start-id 97 --end-id 97 ...`，该入口不自动装载批测基线。

结果保存在 `results/phonebuddy_<模式>_<任务数>tasks_<唯一编号>/`。批次有 `report.md`、`metrics.json`，每步保存 `phonebuddy_coordinates.json`，包括原始回复、原生输入历史、坐标映射和解析状态；终端显示完整模型回复。

## 输入、动作与实验边界

- 按发布的评测代码构造空 system 消息，user 消息依次包含工具说明、当前截图（原尺寸JPEG quality90）、任务和自身全部原生 Thought/Action。服务中的官方处理器仍会进行视觉 token 预处理。
- 接管期间没有模型调用；交还后模型获取新截图，保留接管前自身历史，不提供接管步骤、控件XML、私有评分或准备器信息。每个新任务调用 `reset()`，防止跨任务记忆污染。
- 发布的评测代码没有论文中的独立 intermediate-state 字段，本适配器不额外创造该字段。PhoneBuddy 保留全部原生 Thought＋Action 历史；通用模型的 `generic_gui_v2` 则保留全部自身动作文字字段，不回传 Thought。两者历史格式与信息量不同，descriptor 明确记录，不能称为同一历史消融条件。
- 原生坐标范围为 `[0,1000]`，按 `floor(c * 屏幕尺寸 / 1000)` 映射，端点1000对应最后一个像素。超出范围、重复参数、多个调用、非法动作都拒绝，不猜测或自动修复。
- 原生 JSON 和 checkpoint 声明的 Qwen XML function-call 均支持。默认 greedy、thinking开启、8192输出token，API不自动重试。
- `click`、`double_click`、`long_press`、`type`、`scroll`、`drag`、`button_press`、`open_app`、`close_app`、`wait`、`finish` 映射到受校验的设备动作。双击一次W3C请求、拖动持续触摸；`button_press(menu)` 映射为最近应用键 `APP_SWITCH`；App操作使用明确包名或维护的公开名称映射，绝不执行模型提供的 shell。
- `finish` 只声明完成，成功仍由独立判据决定；仅回答信息的 `output` 不属于当前GUI操作任务的完成协议。文本沿用现有可打印ASCII输入限制。

相对上游的差异保存在每次运行的 adapter descriptor：20步而非50步；不重试、不修复JSON；按实际含义执行等待、最近应用键、关闭App及持续拖动，而非上游部分近似执行。接入结果不等于复现上游 AndroidWorld 成绩。

## 验证记录

2026-09-25 已完成接入验收：237项不重复的定向离线测试通过；真实 PhoneBuddy 在 `emulator-5556` / `full-worker1-v1` 完成 Clock 实例97（稳定ID2034）的普通与接管各一次。

| 模式 | 任务成功 | Agent决策 | 有效接管／恢复 | 任务运行时间 |
| --- | --- | --- | --- | --- |
| no_takeover | 是 | 3 | 不适用 | 33.18秒 |
| takeover | 是 | 2（接管前1＋交还后1） | VALID／成功 | 26.36秒 |

接管中用户删除目标闹钟，交还后模型根据新截图输出 `finish`。接管期间Agent事件0；交还后的原生历史仅含自身先前的长按，没有用户删除动作。五次模型请求均成功解析，无重试；每个trial前独立恢复快照，两条保护闹钟通过独立检查。时间为任务运行器区间，不含批次规划、快照和准备开销。

这只是一个代表任务的两模式接入验证，不是201实例的全库性能结论。本地原始结果：`results/phonebuddy_no_takeover+takeover_1tasks_20260925T142021_835521Z_5a88aa8a/`；详细接入报告：`artifacts/phonebuddy-integration-20260925/REPORT.md`。原始运行产物不随源码发布。
