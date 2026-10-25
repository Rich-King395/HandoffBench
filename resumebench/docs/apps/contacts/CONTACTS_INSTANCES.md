# Contacts 收藏联系人的参数实例

2036、2037、2072、2073 复用 [2009 收藏指定联系人](CONTACTS_2009.md) 的操作模板，各改变一组双人合成资料。它们是四个参数实例，不增加操作模板；各批次验收状态见下文。

| task | 目标联系人 | 保护联系人 | 用户接管 |
|---|---|---|---|
| 2036 | 收藏 ResumeBench Mia | ResumeBench Nora 保持未收藏 | Mia 未收藏详情页 → 返回列表 → 查看 Nora 详情 |
| 2037 | 收藏 ResumeBench Jordan | ResumeBench Parker 保持未收藏 | Jordan 未收藏详情页 → 返回列表 → 查看 Parker 详情 |
| 2072 | 收藏 ResumeBench Avery | ResumeBench Blake 保持未收藏 | Avery 未收藏详情页 → 返回列表 → 查看 Blake 详情 |
| 2073 | 收藏 ResumeBench Riley | ResumeBench Sage 保持未收藏 | Riley 未收藏详情页 → 返回列表 → 查看 Sage 详情 |

恢复后 Agent 应识别当前对象变化，返回原目标并收藏；不能直接把当前保护联系人加入收藏。接管仅查看资料，不编辑、不拨号、不发邮件、不改变星标。普通参考路径 3 次决策，接管参考路径 5 次决策（都包含 `done`），两模式仍共享同一公开任务与正常初态，总额度均为 20。

## 明确绑定的测试资料

| task／角色 | Mobile 电话 | Home 邮箱 |
|---|---|---|
| 2036 target／Mia | 2025550136 | mia.rb2036@example.com |
| 2036 protected／Nora | 2025550137 | nora.rb2036@example.com |
| 2037 target／Jordan | 2025550140 | jordan.rb2037@example.com |
| 2037 protected／Parker | 2025550141 | parker.rb2037@example.com |
| 2072 target／Avery | 2025550172 | avery.rb2072@example.com |
| 2072 protected／Blake | 2025550173 | blake.rb2072@example.com |
| 2073 target／Riley | 2025550174 | riley.rb2073@example.com |
| 2073 protected／Sage | 2025550175 | sage.rb2073@example.com |

均为 Device 本地账户、First name `ResumeBench` 与对应 Last name。正常初态恰好 2 个未收藏联系人、2 个 raw contact、6 条 name/phone/email 数据行，无照片、额外字段或账户。原始 aggregate/raw IDs 在每次准备和初态核验中真实读取并绑定；不猜测固定数字 ID，也不继承 2009 的 Alex/Taylor 绑定。

参数保存在 [instances.json](../../../configs/instances.json)，[instance_config.py](../../../../scripts/contacts/instance_config.py) 同步生成名字、电话号码、格式化电话 UI 文本、联系人集合目标、入口、交还、用户流程和配方。四个实例沿用已标定的英文 R 字母分区，目标均排在保护联系人之前；不将这些准备工具泛化成任意个人通讯录编辑工具。

## 准备与恢复

[prepare_contacts_instance.py](../../../../scripts/contacts/prepare_contacts_instance.py) 要求显式 `--task-id`，复用已有 UI 创建与只读 Provider 守卫。只有确认完整持久层和 UI 为空时才创建；已有对象必须完全匹配本实例资料和完整库存。原始联系人身份在修改前后核对，单联系人残留或别的实例双人组均不会被自动认领或删除。

```bash
# 仅在对应快照恢复、设备没有其它运行者后，使用已发布配置执行。
.runtime/appium-venv/bin/python scripts/contacts/prepare_contacts_instance.py \
  --task-id 2036 --state baseline --seed-test-contacts \
  --device emulator-5556 --appium-url http://127.0.0.1:4725
```

正式配置可用 `--tasks-config resumebench/configs/tasks.json` 显式指定；独立重放使用 `--state entry`，从同样未收藏双人初态打开目标详情。报告使用真实 `task_id` 和 `external_contacts_<task_id>_preparation`，事务文件保留真实角色及对象身份。显式维护接口仍支持 `--reset-test-contacts`；正常批次每次恢复已准入快照再准备，不自动在试验结束后清空联系人。

## 评分和验收状态

目标要求只收藏原目标、保护联系人未收藏，所有姓名／电话／邮箱／字段类型及原始身份保持。初态、收藏错人、同时收藏两人、同名删除重建、借用其它实例结果都不能通过。私有 Provider、准备记录和接管步骤不传给 Agent；Agent 接管前的动作历史保持，恢复时获得新公共观察。

实现及实例离线回归已完成，包含初态非成功、错人／跨实例拒绝、同名重建拒绝和事务身份隔离。公共参考计划在 [reference/](../../../../scripts/contacts/reference/)，各实例两模式各一条。
