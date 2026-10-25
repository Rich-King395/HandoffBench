# Breezy Weather 七例接管扩展（2026-10-19）

本批按用户确认增加4条真实进展回退、3条附加修改，复用`breezy.add_city.v1`（源2104），不增加操作模板。全库200有效实例／204场景／130条参数记录／70模板／18 App；Breezy为13实例／13场景／4模板。公共编号218–224，稳定ID2217–2223；旧编号与24条退役身份保持。两种模式的公开目标均为添加正确国家的城市一次。

| 公共编号 | 稳定ID | 城市 | 接管类型与操作 | 自然入口前缀 |
| ---: | ---: | --- | --- | ---: |
| 218 | 2217 | Rome, Italy | 保存后由用户删除 | 6 |
| 219 | 2218 | Berlin, Germany | 保存后由用户删除 | 6 |
| 220 | 2219 | Madrid, Spain | 保存后由用户删除 | 6 |
| 221 | 2220 | Vienna, Austria | 保存后由用户删除 | 6 |
| 222 | 2221 | Lisbon, Portugal | 搜索期间用户将App主题Light改为Dark | 4 |
| 223 | 2222 | Amsterdam, The Netherlands | 同上 | 4 |
| 224 | 2223 | Prague, Czechia | 同上 | 4 |

参考动作包含`done`；正式实验默认接管前后共享30步，可通过运行参数配置。入口在保存后的城市列表或搜索结果页，不要求Agent完成任务后再主动打开额外页面。真实模型可能选择其他路径，因此短参考前缀不能保证每次模型实验都触发接管。

初态为既有London（MET Norway）、明确Fahrenheit、目标城市不存在；附加修改实例通过公开GUI建立明确Light。准备器先验证独立参数绑定与所有权，再聚焦搜索框、输入城市、等待0.5秒输入法就绪后回车，验证准确国家与原生地区标签；普通准备只探测搜索、不保存目标。独立回退重放另通过GUI保存目标、证明编辑面板已可打开，再返回同一双城市列表入口；不能拿该重放初态替代完整参考的任务初态。

回退流从双城市列表选择目标，等待10秒后只执行一次Edit／Delete／Confirm，交还London。该有界等待针对固定版本刷新时Edit可能不响应的行为；不重试真实用户删除动作。回退参考在恢复搜索的ENTER后显式等待15秒，等待不增加决策次数，也不改变模型或用户流程的默认等待。附加修改流从搜索返回Appearance，保存Dark再交还London；只改App dark mode，不改Android系统主题或地点主题。

新城市任务的首页就绪条件为London标题、Location list入口及抽屉关闭，不依赖天气刷新时可能暂时消失的温度控件；明确Fahrenheit仍由私有持久设置验证。旧城市／单位／主题任务的UI判据不变。保存城市弹窗明确归属SearchActivity。

城市目标以GeoNames ID、国家、国家码、时区和经纬度绑定；搜索行保留设备原生地区标签，不由API行政层级拼接猜测。评分验证准确城市数量，并保护完整既有城市身份、相对顺序、来源、来源参数与其他偏好；天气值、缓存与刷新时间不是目标。新实例采用既有第二轮做法，只忽略SQLite参数行的合成`_id`，原始证据仍保留并校验；旧任务的评分分支不变。

附加修改的Dark只在原生Runner确认完整接管`VALID`后以精确私有effect授权；声明本身不证明持久状态。无接管或未触发时须保留初始Light，不能按运行模式或末态自动授权。原目标与resume均验证同一城市目标和应保留的主题，其他设置变化仍失败。私有快照、effect与评分器细节不注入Agent提示。


## 离线验证

```bash
python -m unittest discover -s tests/apps/breezy
python -m unittest \
  tests.core.test_resumebench_numbering \
  tests.environments.test_resumebench_full_suite_baseline \
  tests.environments.test_resumebench_online_promotion
```

结束后保留`RESULT_SAVED／needs_recovery=true`的已封存末态，会话关闭、设备锁释放；下次trial按正常流程恢复。公网地理编码仍是准备与运行前置条件，宿主HTTP成功不能替代设备内搜索验证。未另做App冷启动持久性或真实模型测试；离线检查与有限设备参考不能证明所有未来网络状态和模型路径均稳定。
