# 离线测试

从仓库根目录运行测试。测试使用随仓库维护的 UI 录制、私有状态样例和模拟设备／模型，不需要 Android SDK、运行中的模拟器、Appium 服务、API 密钥或历史实验目录。离线回归通过只证明测试覆盖的代码契约，不代表设备工程验收或真实 Agent 成绩。

推荐 Python 3.11。创建虚拟环境后，按 [离线 CI](../.github/workflows/offline.yml) 安装 `requirements.txt` 中固定版本的轻量依赖子集；无需安装 GPU 推理服务的 PyTorch／vLLM 依赖。已安装项目依赖的环境可直接执行：

```sh
python -m unittest discover -s tests -t . -p 'test_resumebench_*.py'
```

单个 App 或模块可以独立运行：

```sh
python -m unittest discover -s tests/apps/maps -t . -p 'test_resumebench_*.py'
python -m unittest tests.core.test_resumebench_replay_checkpoint
```

| 目录 | 覆盖范围 |
| --- | --- |
| [apps/](apps/) | 各 App 的准备流程、UI 守卫、证据判定、任务实例和回放 |
| [core/](core/) | 配置、任务绑定、运行器、接管控制和预算契约 |
| [agents/](agents/) | Agent 适配、提示、模型响应和调用边界 |
| [devices/](devices/) | 设备动作与截图协议的模拟回归 |
| [cli/](cli/) | 命令行、批处理、计划与收据 |
| [environments/](environments/) | 环境快照、维护日志和恢复准入 |
| [integration/](integration/) | 跨模块组合、观察隔离和私有证据链 |
| [support/](support/) | 供测试加载的历史 harness 维护副本 |
| [fixtures/](fixtures/) | 共享录制输入、来源与内容哈希；App 专属输入也位于 `apps/<app>/fixtures/` |

测试资源通过 [paths.py](paths.py) 定位，不依赖本机绝对路径。含测试的新增子目录必须包含 `__init__.py` 包标记，确保标准 `unittest discover` 能递归发现；新增或调整目录后应核对 discovery 的用例 ID 与数量。新增离线用例应把所需最小输入放入维护的 fixtures，保留来源和 SHA-256；不要从 `artifacts/`、`LOGFINAL/` 或 `.runtime/` 读取测试数据。运行时生成的收据、截图占位文件和模拟可执行文件应写入测试临时目录。

历史验收记录保留在维护者的本地归档中，不作为干净 clone 的依赖；旧版测试说明存于本地归档 `artifacts/resumebench-release-prep-20260924/before/tests/README.md`。当前 App 与任务能力见 [CAPABILITIES.md](../CAPABILITIES.md)。

目录精简后，部分已退役任务的参数仍作为显式离线输入保留，用于验证布局差异、对象身份和保护项；这些fixtures不注册任务或授权设备运行。活跃目录与退役命令的边界由`tests/core/test_resumebench_pruned_catalog.py`及编号测试单独验证。

OpenAI / Claude 接口测试：`python -m unittest tests.agents.test_resumebench_cloud_transport tests.agents.test_resumebench_cloud_agents tests.cli.test_resumebench_cloud_cli`。全部使用模拟HTTP响应与公开合成图片，不需要密钥或外部网络；覆盖请求协议、连接重试总时限、坐标转换、观察隔离、两模式CLI分派及源码冻结。

通用模型框架对齐测试：`python -m unittest tests.agents.test_resumebench_generic_gui`。以安装的SDK与MockTransport核对Qwen、DeepSeek、OpenAI、Claude相同的英文任务行为主体和本任务全部自身动作文字历史；分别验证Qwen的0–999坐标与factor32图片、DeepSeek的像素坐标／先文后图／JSON对象约束，以及OpenAI／Claude的原图片和像素协议。共享格式解析兼容唯一完整JSON的围栏或解释包装，拒绝歧义、截断及错误参数；不调用云端模型。
