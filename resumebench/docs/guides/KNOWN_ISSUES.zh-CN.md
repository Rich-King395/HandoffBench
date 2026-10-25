# 已知离线验证问题

[English](KNOWN_ISSUES.md) | **简体中文** · [协作者部署](COLLABORATION.zh-CN.md)

本次是协作开发快照，不是所有测试全绿的正式版本。打包时在未修改运行源码的基线副本中发现了既有失败；完整 3,649 项回归未完成。对观察到的 9 个失败方法串行复核后，8 个仍失败；共享请求截止时间用例串行通过，没有放宽超时或容差。

| 范围／测试模块 | 观察到的差异 |
| --- | --- |
| `tests.agents.test_resumebench_deepseek`，两个方法 | 请求测试期待 2048 输出 token，当前配置发送 4096。 |
| `tests.agents.test_resumebench_generic_gui` | 请求断言不允许当前出现的 response_format。 |
| `tests.agents.test_resumebench_gui_owl_compatibility` | 测试期待 adapter version 3，当前为 4。 |
| `tests.agents.test_resumebench_ui_voyager_device` | 旧的非法 keyevent 用例进入 subprocess mock，产生错误及意外调用断言失败。 |
| `tests.apps.gallery.test_resumebench_gallery_round2_contract` | 测试 Agent 描述被拒绝为不支持的公共协议版本。 |
| `tests.apps.readera.test_resumebench_reading_translation_integration` | 任务结果断言观察到 True，而非 False。 |
| `tests.cli.test_resumebench_batch` | 守卫用例期待 BatchError，但实际未抛出。 |

测试及其预期值原样保留。上表仅记录现象，不认定全部失败都无害，也不意味着直接修改预期就是正确修复。修改前应核对约定的协议／默认值及调用方；本次没有改变模型、预算、解析或评分行为来使检查通过。

打包检查覆盖公开边界、按内容哈希绑定的合成测试素材、文档链接、配置计划和干净 CPU 依赖安装。配套 Harness 的 248 项 unit/integration 全部通过；不含 Benchmark checkout 的独立副本中 179 项 unit 通过。这些检查与尚未完成的 Benchmark 全量回归、新服务器 GPU／Android 验收分别表述。

正式实验前先完成两模式单任务 smoke 和独立评分。环境准备、API、设备、评分错误与普通任务失败分开统计，保留失败记录。命令见[离线测试](../../../tests/README.md)。
