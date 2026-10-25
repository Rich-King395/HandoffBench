# MAI-Gym-9B

[English](MAI_GYM.md) | **简体中文**

已正式注册到 HandoffBench 和 HandoffRecovery。真实验证范围见文末；全任务评测另行开展。

## 配置

使用两个项目的配套版本，单独部署支持该 checkpoint 的模型服务；安装适配器不会自动启动服务。

```dotenv
MAI_GYM_MODEL=MAI-Gym-9B
MAI_GYM_BASE_URL=http://127.0.0.1:8014/v1
MAI_GYM_API_KEY=EMPTY
MAI_GYM_TIMEOUT_SECONDS=600
MAI_GYM_MAX_TOKENS=8192
MAI_GYM_TEMPERATURE=0
MAI_GYM_TOP_P=1
```

端口仅为示例，未部署或预留。输出 token 上限必须显式填写；8192及0/1采样是实验设置，不宣称为官方评测默认值。服务上下文需要容纳任务、累计文本和最多十张图，不能直接复用其他模型的三图限制或关闭thinking来压缩上下文。

权重为Qwen3.5架构，应使用其原生processor与聊天模板。在独立运行环境验证服务兼容性，保持现有实验依赖。服务应返回原生文本，不启用自动工具解析或替换聊天模板。模板默认启用thinking、不保留较早thinking；adapter按官方客户端重建服务分离返回的reasoning。

Benchmark在现有命令中选择 `--agent mai_gym`，支持 `no_takeover` 与 `takeover`。先做离线配置检查，再进行两模式单任务smoke，最后才运行全库，见[安装指南](../guides/CLEAN_INSTALL.zh-CN.md)。

Recovery使用配套Executor：

```bash
--local-agent mai_gym --executor-adapter mai_gym \
--configuration-source handoffbench_provider_validate_configuration \
--completion-policy native --condition-updates disabled \
--disable-completion-check --recovery-history-mode isolated \
--recovery-constraints disabled --recovery-uncertain disabled \
--max-decisions 30
```

provider模式读取Benchmark相同的模型、端点、输出上限及temperature/top_p。直接构造ExecutorSpec应主动设置max_tokens，不能把通用继承默认值当成MAI-Gym推荐值；显式模式CLI必须传 `--local-max-output-tokens`，采样为实验0/1。Python配置也支持显式temperature/top_p。

使用 Transformers 服务时，须同时遵循 tokenizer 的原生聊天 EOS 与文本 EOS。该 checkpoint 没有独立 generation_config.json；只按文本 EOS 停止可能继续生成虚构后续对话。请确认每个响应只有一次原生调用，不要截取第一个动作掩盖问题。

## 原生约定

| 项目 | 行为 |
| --- | --- |
| 参考代码 | [官方Agent源码](https://github.com/Tongyi-MAI/MAI-Gym/tree/dc279a3735f0d59f9b9b9806f1fc8cd99c28e6f9/src/mai_gym/agents)，固定commit `dc279a3735f0d59f9b9b9806f1fc8cd99c28e6f9` |
| 权重 | `Tongyi-MAI/MAI-Gym-9B`，revision `176656ae6a034a0ebf57e8fa67e73015b6e2d98a` |
| 输出 | 原生think标签和单个tool_call，其中为mobile_use JSON、action_type字段 |
| 输入 | 公共原始PNG、系统提示词、一次任务查询、user截图／assistant回复历史 |
| 历史 | 原生windows_wise，10步窗口、重叠2步；旧图折叠为image_collapsed占位符，文本保留 |
| 无效回复 | 消耗一次决策；保留该轮观察和窗口位置，不回放无效assistant回复 |
| 坐标 | int(float(c)/999*轴长)，恰好999的边界钳制到最后一个像素 |
| 终止 | 原生terminate/answer信号，Benchmark独立判断任务成功 |

提示词仅使用公开App身份，不读取或传入任务fixture、评分证据、XML或接管脚本。任务开始通过现有公共生命周期回调清空原生历史，不调用模型，也不向基线prompt插入归还通知。Recovery复用相同解析器／映射，每个scope固定首次任务查询；isolated历史隔离不重置任务预算，不插入Last Action Feedback。

## 执行差异与待验收项

- 关闭SDK和解析重试，不修补JSON、不执行多动作、不暴露MCP工具、不额外调用模型解析App名。未知／错误动作不会静默替换成等待。
- 保留固定官方解析器的特殊行为：menu映射Home；terminate只要带非null的answer，优先转换为answer，再考虑status。这些兼容选择明确记录。
- Appium append_text向焦点输入框发送原字符串，不清空、不隐式Enter；空文本为空操作。ADB-only对非空输入在变更前拒绝。此为本项目执行配置，官方公开Agent文件不足以证明底层输入等价。
- 原生drag复用连续Appium W3C手势：按住600毫秒、移动600毫秒；双击／长按沿用现有校验动作。时序与VLC可达性仍须实机验证，不新增独立swipe工具。
- wait尊重有限非负waiting_time，省略时采用明确的host默认1秒；仍受已有执行deadline约束。
- ask_user以requires_user_input停止，不伪造用户回答或增加Planner调用。分析实验时需要单列交互能力限制，不能全部归因于推理能力。
- 严格参数校验和999边界修正与宽松参考解析器有差异，两模式基线和Recovery使用同一适配。提示词模板原文归档，仅将其App列表渲染为Benchmark的18个公开App。

来源哈希与差异见[mai_gym_source.json](../../models/prompts/mai_gym_source.json)。离线消息／动作／窗口对照不代表复现官方成绩。真实服务上下文容量、Unicode／换行输入、滚动与按住拖拽及VLC任务仍待验收。

基线与 Recovery 均沿用现有 Runner 的页面稳定等待策略，适配器不强制将等待设为零。

## 验证范围

正式入口、原生请求／响应及动作映射已接通；维护中的[协议与Runner测试](../../../tests/agents/test_resumebench_mai_gym.py)覆盖离线路径，真实原生端点已做功能检查。每个研究者仍须在自己的端点和设备上运行smoke。实机记录与任务成绩保留本地，不据小样例宣称全任务能力或官方表现复现。
