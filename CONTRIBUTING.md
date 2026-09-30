# 贡献与维护

ResumeBench 当前处于开发版源码整理阶段，尚未发布正式 Release。提交修改前请阅读 [AGENTS.md](AGENTS.md)、[CAPABILITIES.md](CAPABILITIES.md) 和[许可状态](LICENSING.md)。来源与第三方材料见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)；在整体许可确认前，不应把本仓库描述为已经取得统一的公开使用或再分发授权。

## 开发环境与验证

从[干净安装指南](resumebench/docs/guides/CLEAN_INSTALL.md)建立 Python 环境。用户安装依赖统一使用根 [requirements.txt](requirements.txt)，不要另建互相漂移的安装清单。

在仓库根目录，用已安装依赖的 Python 运行：

```bash
python main.py --task-id-space legacy --mode no_takeover --validate-only
python main.py --task-id-space legacy --mode takeover --scenario clock_2001_label_alarm --validate-only
python -m unittest discover -s tests -t . -p 'test_resumebench_*.py'
python scripts/check_release_tree.py --root . --output-dir artifacts/release-audit
```

上述接管命令只校验 Clock 2001 场景；其他场景按修改范围另行验证。日常修改可先运行受影响的测试分组；提交时写明实际执行范围、失败和跳过原因。发布候选使用完整离线发现命令，并核对审计报告。离线测试使用假设备、假模型与固定证据，不应读取真实密钥、连接 Android 设备或调用模型。离线通过不代表设备验收、GPU 推理环境或真实模型成绩通过。

## 任务与接管修改

公共实例编号由 `resumebench/configs/instance_ids.json` 固定，现有编号不得重排；新增实例在末尾追加（当前下一号为202）。业务配置、fixture、场景名与历史证据继续使用稳定 `task_id`。同步维护 [CAPABILITIES.md](CAPABILITIES.md) 的双编号表，并验证公共入口和 `--task-id-space legacy` 兼容入口。[编号约定](resumebench/docs/guides/INSTANCE_NUMBERING.md)。

任务和场景以 `resumebench/configs/tasks.json`、`scenarios.yaml`、`flows.yaml`、`checks.yaml` 为事实来源。修改相关能力时，在同一次变更中同步 `CAPABILITIES.md` 的任务／场景 ID、模板和实例数量、证据与状态，以及受影响的 README 和 App 指南。注册、设备工程验收、真实模型成绩必须分别陈述。

当前维护范围固定为现有18个App，后续按[任务拓展计划](resumebench/docs/guides/EXISTING_APP_TASK_PLAN.md)增加任务，历史新App候选不属于当前实施范围。新增任务优先选择单 App、单一主要目标、短流程。参数实例复用既有模板时，仍需独立准备数据、固定接管入口、动作、成功判据和恢复配方；参数变化不自动继承旧实例的验收。参数声明、派生配置与 `suite_bindings.json` 一起更新，见[包索引](resumebench/README.md)。

复用成熟模板采用[轻量验收](resumebench/docs/guides/TASK_ACCEPTANCE.md#已有模板的轻量扩展)：尽量只补参数与绑定，复用现有准备器、流程、判据和参考路径；每个新实例默认普通／接管模式完整无模型参考各一次，不固定追加三次独立接管重放。新流程、页面变化或不稳定问题按影响补验。配置冻结后统一运行相关离线回归和设备验收，避免每个参数重复测试整套模板；真实 GUI Agent 全程测试不是新增实例的前置条件。完整离线测试和干净副本检查安排在发布候选阶段。

保留以下执行约束：

- 两种模式每任务最多20次 Agent 决策，接管前后共享总预算，终止动作也计步。
- 接管期间 Agent 无观察、无决策、无控制；交还后仅接收新的公开观察和自身历史。私有流程、检查器、业务取证和用户动作不得泄漏给模型。
- 当前接管仅限[五类](resumebench/docs/guides/TAKEOVER_TYPES.md)，不包含纯暂停；保留历史编号2–6及 `3_or_4_progress_assistance`。
- 公共基线、任务准备、独立接管重放、参考执行和模型评测分开验收。不要把 `entry`／`checkpoint` 用作普通完整任务的初态。
- 旧 manifest、失败日志与历史成绩保留原含义；基线准入扩展创建新版本，不原位改写既有快照身份或伪造旧实验覆盖。

## 测试数据、秘密与产物

只提交可公开的合成数据、经过检查的固定测试证据和必要维护素材，并记录来源及适用范围。不要上传 private fixtures、个人数据、账号状态、真实 API 密钥、令牌、`.env`、原始业务数据库或未经清理的设备截图／日志。代码中的“私有 evaluator”指对 Agent 隔离的评分边界，不表示任意真实用户数据可以提交到仓库。

SDK、AVD、快照、Appium 安装、模型权重、APK、运行结果和原始实验归档留在本地。`.gitignore` 不能移除已跟踪文件，也不能阻止显式强制添加；提交前检查实际候选文件。确有必要的运行素材应经过来源核对后放入维护中的 `scripts/` 或测试目录，不让运行代码依赖维护者的 `artifacts/`。

修改说明应包含具体行为变化、验证范围和已知限制。设备／模型成绩须提供任务、模式、模型配置、源码版本、环境版本、有效接管分母和结果类型；不要把无模型参考成功写成模型成功。发布前步骤见[发布指南](resumebench/docs/guides/PUBLISHING.md)。

任务退役时同步删除正式任务、场景、配方、参数绑定和仅其使用的检查／控件定义，并在`resumebench/configs/retired_instances.json`记录原身份。`instance_ids.json`保持固定映射，不填补空缺、不复用公共编号；下一个新增编号为202。历史实验、基线manifest、快照和必要的回归素材保持原范围。当前目录为177个有效实例，细节见[精简记录](resumebench/docs/guides/TASK_PRUNING_PLAN.md)。
