# 维护的离线测试输入

本目录与 `tests/apps/<app>/fixtures/` 一起保存可随干净 clone 使用的最小回归输入。录制的 XML、UI 状态和私有证据用于检验准备、判分、回放与隔离契约；它们不构成新设备验收或模型成绩。

[recorded_inputs/](recorded_inputs/) 接替了测试对本地历史归档的读取。迁移保留实际读取的 JSON／XML、必要的 ownership manifest 和旧配置片段；原始归档不删除。Calendar／Contacts 已注册的回滚测试直接使用正式配置，不再回退到实验配置。

| 输入组 | 文件数 | 用途 |
| --- | ---: | --- |
| `recorded_inputs/maps_157/` | 76 | 37个录制页面的 JSON／XML、预期结果表与观察图片占位文件 |
| `recorded_inputs/contacts_2002/` | 10 | 联系人准备流程的录制 UI 状态 |
| `recorded_inputs/markor_files/` | 29 | 文件 UI、初始 ownership manifest、参考终态与原始配置片段 |
| `recorded_inputs/rollback/` | 1 | 文件管理器回放检查点的配置片段 |
| `recorded_inputs/gallery/` | 10 | Gallery 准备与删除确认的录制状态 |
| `recorded_inputs/vlc/` | 28 | VLC 的14个录制页面及对应 XML，干净 clone 中必跑 |

Maps 的 `observation.png` 是一个68字节的1×1合成 PNG。回放测试只检查每次观察使用独立文件、交接前后内容一致，页面语义来自录制 XML；测试不会解释图片内容或调用视觉模型。该占位文件不能作为设备截图或图像质量证据。

[release_sources.json](release_sources.json) 记录本次迁移及既有 fixture 元数据清理涉及的167份文件：仓库内目标路径、来源、来源 SHA-256、维护副本 SHA-256 和规范化步骤。来源中的 `artifacts/` 路径均为 local-only 溯源标识，测试不会打开它们。原件及旧说明仍保存在维护者本地归档。

规范化仅删除不参与判分的本机 `screenshot`／`directory` 定位字段、把历史源码来源路径改为仓库相对路径，以及保留实际使用的 Maps 预期结果表。Android 包名、activity、XML、文件／数据库内容、对象身份、校验哈希和判分字段保留。既有各组 manifest 继续记录它们原有的来源与 XML 哈希。

维护输入时应更新相应 manifest 的内容哈希，并运行消费该输入的测试。不要复制 `.env`、凭据、完整运行目录或未参与断言的大截图；历史源码若成为测试输入，也必须使用维护目录中的明确副本。测试读取外部归档来填补缺失输入不属于可发布的离线回归。
