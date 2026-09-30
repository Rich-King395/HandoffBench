# ResumeBench 源码发布准备

当前状态：**开发版源码整理，尚未发布正式 Release**。项目整体许可仍待确认，见[许可状态](../../../LICENSING.md)与[第三方来源说明](../../../THIRD_PARTY_NOTICES.md)。本文是候选源码的整理和检查流程，不声明已经获得公开授权，也不表示已经向远端推送或发布。

现有 `artifacts/`、`results/`、`LOGFINAL/` 等原始实验产物属于**仅本地归档（local-only archives）**。文档中的历史实验路径用于维护者追溯，干净源码不包含这些证据，也不依赖它们启动。历史原始归档保持原样；本轮整理前的 README 保存在本地 `artifacts/resumebench-release-prep-20260924/before/`。

## 发布边界

| 内容 | 源码候选处理 |
| --- | --- |
| `main.py`、`resumebench/`、维护中的 `scripts/` | 包含运行源码、配置、说明及必要可分发素材 |
| `tests/` | 包含离线测试和经过检查的固定证据；排除 private fixtures、账号及个人数据 |
| `requirements.txt`、`.env.example`、CI 配置 | 包含统一依赖、无秘密配置模板和离线检查定义 |
| `.env`、密钥、令牌、个人配置 | 不进入候选源码 |
| `.runtime/`、SDK、AVD、快照、Appium 安装 | 不分发；目标机器重新建立 |
| 模型权重、APK、下载缓存 | 不分发；使用者按相应来源和许可另行获取 |
| `artifacts/`、原始 `results/`、`LOGFINAL/`、实验源码冻结 | 保留本地归档，不进入源码仓库；维护说明文件可按发布清单保留 |

D-GARA 来源归属和随源码保留的 UI-Voyager 提示词许可必须保留。不能因为某一第三方组件带有许可证，就为整个仓库填入相同许可证。权属不清的素材须先厘清或移出候选分发范围；不要改写历史归档来掩盖来源。

必要运行素材应放入维护中的 `scripts/` 或测试目录，记录来源和生成方式。运行路径不得依赖本机实验目录、其他工程的 `.runtime/`、已有绝对路径或已登录的个人账号。

## 候选源码检查

从项目根目录使用已安装根 `requirements.txt` 的 Python 执行：

```bash
python main.py --task-id-space legacy --help
python main.py --task-id-space legacy --mode no_takeover --validate-only
python main.py --task-id-space legacy --mode takeover --scenario clock_2001_label_alarm --validate-only
python -m unittest discover -s tests -t . -p 'test_resumebench_*.py'
python scripts/check_release_tree.py --root . \
  --output-dir artifacts/resumebench-release-prep-20260924/release-audit
```

上述接管 CLI 命令只选择 Clock 2001 场景，不单独代表全部181个注册场景覆盖。

[check_release_tree.py](../../../scripts/check_release_tree.py) 输出 `release-tree-report.json`。检查实际候选文件中的秘密、排除项、必需文件和本地文档链接，并阅读 `manual_review` 项；审计通过不等于整体许可已确认。输出仍保存在仅本地归档中，不随源码分发。

同时核对以下事实：

- 当前为18 App、70模板、177有效实例、181注册接管场景。默认 `--scenario-policy first` 时普通／接管模式各177次，两模式一轮354次；显式 `--scenario-policy all` 时为177次普通加181次接管，共358次，均是计划数量。公共编号保留历史1–201中的退役空缺，不重新排序。
- 本机已有8套相互隔离的完整环境，每套通过各自 `full_suite_v1` manifest 覆盖18 App和177有效实例；完整基线组合五个环境组件，代表任务工程验收不等于每个实例的真实模型成绩。manifest、SDK、Appium、AVD、App 初态和快照均是仅本地资产，新机器须重新建立并验收；配置与边界见[独立实验指南](INDEPENDENT_EXPERIMENTS.md)。
- 接管仅有五类，排除纯暂停；历史编号2–6及 `3_or_4_progress_assistance` 保持。
- 两种模式每任务最多20次 Agent 决策，接管前后共享；私有流程与评分证据对 Agent 隔离。
- 正式入口已接入Qwen、DeepSeek、OpenAI、Claude，以及UI-Voyager、PhoneBuddy、GUI-Owl和Holo，共8种Agent；模型版本和配置以[能力清单](../../../CAPABILITIES.md)、各适配器及相应计划为准。独立副本中的修复或新模型不视为已合入正式入口；注册、设备工程验收和真实模型成绩分别表达。

[离线 CI](../../../.github/workflows/offline.yml) 检查源码及测试路径。CI 把完整发现的用例分为四个互不重叠的分片；所有分片均成功才通过。它使用根依赖清单中离线检查所需的子集，不承担完整 PyTorch/vLLM 安装、GPU 服务或 Android 验收；用户安装仍统一使用 `requirements.txt`。

## 从干净树复核

工作目录中的检查可能意外依赖本机未跟踪文件。发布前还应对明确的候选文件集合建立临时干净目录，在其中重新执行两模式离线校验、完整离线回归和发布审计。候选目录不应包含本地 `.env`、`.runtime/`、原始产物或系统路径链接。

检查 Git 将实际包含什么：

```bash
git status --short
git diff --check
git ls-files --cached --others --exclude-standard
```

`.gitignore` 不会自动移除已经跟踪的秘密、二进制或历史产物；还须检查候选文件及拟发布的 Git 历史。若曾提交真实秘密，仅从当前树删除并不足够，应撤销相应凭据并处理历史。不要使用 `git add -f` 绕过排除规则。

干净安装步骤见 [CLEAN_INSTALL.md](CLEAN_INSTALL.md)。发布记录应列出候选源码版本、运行环境、测试命令、实际结果、未执行项和许可待办。本轮验证结论以整理完成后的实际报告为准，不把文档示例写成已执行结果。

## 正式发布前仍需完成

维护者须确认项目整体许可及第三方分发范围，复核候选源码与历史、补齐实际验证记录，再决定正式发布的版本和范围。当前尚未完成整体许可确认，因此保持开发版及未正式 Release 的表述；本指南没有执行推送、打标签或创建远端 Release。
