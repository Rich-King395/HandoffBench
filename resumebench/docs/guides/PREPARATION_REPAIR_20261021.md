# 任务准备失败修复（2026-10-21）

范围为 PhoneBuddy／Holo 的 200 实例恢复实验中 15 条准备失败，合计 10 个公共实例：6、8、34、42、65、79、81、136、184、220。原报告与失败记录保留，修复不回写既有实验结果。

## 修改边界

- Clock 公共 6／79／81／184：切回 Clock 后等待实际闹钟行，再运行原有完整库存检查，避免将空加载帧当成缺失数据；不创建或删除保护闹钟。
- Maps 公共 8、Wikipedia 公共 34：冻结于 2026-09-20 的时间会妨碍在线加载；在同一快照上仅同步设备当前时间后，两者原准备流程通过。新增显式 `full_suite_v6`，对 Maps／Wikipedia 的 catalog 实例使用 `host_before_trial`；Calendar／Tasks 等仍使用固定日期。旧 profile 与旧 manifest 不变，TLS 校验不关闭。
- Amazon 公共 42／136：严格识别已测量的访客欢迎页，仅一次点击 `Skip sign in`，随后仍要求原 Home 与 guest 检查。商品链接必须避开原生底部导航栏的遮挡区域；基准 2059 的准备器复用参数实例已有的卡片作用域和有界加载观察。在已确认原商品、无配送提示且颜色控件被导航栏遮住时，最多两次小幅滚动加载控件，随后必须通过原完整颜色检查；已知配送提示可在颜色加载前按严格商品身份提前关闭。商品身份、最多四次结果滚动、全程准备期限与评分规则不变。
- Breezy 公共 65／220：本轮原代码准备通过，未复现原先在线搜索超时；未加入点击重试、切换地理服务或放宽城市身份检查。

准备器中的观察等待属于模型调用前的环境准备，不注入 Agent 历史、不重置或消费 Agent 预算。没有修改 Recovery、Planner、原任务目标、接管脚本、模型协议或终态评分。

## 环境版本

`full_suite_v6` 与 v5 的任务范围、App 版本、快照业务数据及五组件完整业务检查相同。只增加明确的在线 catalog 时间策略；完整检查 catalog 组件时仍核对固定日期，返回所选任务前按其策略设置并独立核验时间。

## 验证方式

使用现有 `.runtime/appium-venv/bin/python` 与 `PYTHONPATH=.`；修改前五 App 测试共 580 项通过。Clock 新回归先复现原失败、再验证修复。

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. .runtime/appium-venv/bin/python -m unittest \
  tests.apps.clock.test_resumebench_clock_edit_preparation \
  tests.apps.clock.test_resumebench_clock_create_edit_instances
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. .runtime/appium-venv/bin/python -m unittest discover -s tests/apps/amazon -p 'test_*.py'
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. .runtime/appium-venv/bin/python -m unittest discover -s tests/environments -p 'test_*.py'
```

这些检查验证的是准备路径，不证明全任务模型表现或网络长期稳定性。新时间策略对其余 Maps／Wikipedia 实例尚无逐例实机验收；Breezy 的历史搜索超时仍须保留为未充分复现的问题。

本轮最终采纳15条准备记录，覆盖10个受影响实例、四个在线实例的两台设备核对及Calendar日期回归。两台Appium会话0、锁free，journal RESULT_SAVED／needs_recovery=true，下一trial照常恢复。Clock22项通过；Amazon133项在最后完整运行中通过，另1项新增夹具修正后单独通过；环境相关定向检查通过。额外全环境扫描在136项无失败后中断，不宣称全库回归通过。原失败与具体阶段日志保留在本轮记录中。
