# 离线回归支持

本目录维护测试收据校验、manifest 链、停止策略和模拟命令所需的历史 harness 副本。正式运行使用项目根目录的 `main.py` 和 `scripts/` 中的维护命令；这里的副本由离线测试加载，subprocess、设备读取和模型动作均由 mock 替代，输出写入测试临时目录。

测试输入位于 [fixtures/](../fixtures/)，不依赖历史归档。Rollback 计划中的 ownership manifest 使用维护的 fixture，测试用临时文件替代 Python／ADB 路径以保留文件存在性验证；不需要 `.runtime/` 安装。

| 支持文件 | 历史来源（local-only，仅来源标识） |
| --- | --- |
| [calendar_manifest_harness.py](calendar_manifest_harness.py) | `artifacts/resumebench-p2-expansion-20260918T160642Z/run_trials.py` |
| [rollback_acceptance.py](rollback_acceptance.py) | `artifacts/resumebench-rollback-20260919/run_acceptance.py` |
| [markor_files_acceptance.py](markor_files_acceptance.py) | `artifacts/resumebench-markor-files-20260919/run_acceptance.py` |
| [gallery_acceptance.py](gallery_acceptance.py) | `artifacts/resumebench-tasks-gallery-20260919/gallery/run_acceptance.py` |

原始脚本和证据保留在维护者的本地归档中。维护副本静态调整了包导入、配置／fixture 路径和递归源码哈希枚举，测试不在加载时改写历史源码。P2 Calendar 副本保留旧命令的普通模式 40 步和 takeover 阶段各 20 步，仅用于断言旧记录的命令语义；当前预算由维护代码与正式配置决定。

从仓库根目录验证：

```sh
python -m unittest \
  tests.apps.calendar.test_resumebench_calendar_manifest_chain \
  tests.integration.test_resumebench_rollback_acceptance \
  tests.apps.gallery.test_resumebench_gallery_acceptance
```

完整入口与分组见 [测试说明](../README.md)。
