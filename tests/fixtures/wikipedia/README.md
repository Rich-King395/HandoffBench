这些 XML 是 Wikipedia 50608-r-2026-09-15 在 Android 12 上的只读 UI 采集副本，用于离线选择器回归；它们不代表模型任务成功。

此目录统一保存 Wikipedia 固定证据。测试通过 `tests.paths.TESTS_ROOT / "fixtures/wikipedia"` 定位，不依赖测试模块所在层级。准备器与 reference 测试位于 `tests/apps/wikipedia/`，正式注册集成测试位于 `tests/integration/test_resumebench_media_registration.py`。

来源均为 `artifacts/resumebench-vlc-wikipedia-20260920/calibration/`：

- `home.xml`：`052-wiki-home-ready/ui.xml`
- `bridge-search-results.xml`：`057-wiki-bridge-results/ui.xml`
- `bridge-article.xml`：`059-wiki-bridge-article-ready/ui.xml`
- `san-francisco-preview.xml`：`060-wiki-sf-link-preview/ui.xml`
- `search-tab.xml`：`053-wiki-search-entry/ui.xml`
- `search-editor.xml`：`055-wiki-search-editor-ready/ui.xml`
- `san-francisco-article.xml`：`062-wiki-sf-handoff-ready/ui.xml`
- `collections-before-copy.xml`：`066-wiki-save-dialog-ready/ui.xml`
- `bridge-after-copy.xml`：`067-wiki-add-trip2027/ui.xml`
- `collections-both-lists.xml`：`069-wiki-2027-handoff-both-lists/ui.xml`
- `bridge-after-move.xml`：`070-wiki-2027-source-removed/ui.xml`
- `collections-after-move.xml`：`071-wiki-2027-after-remove-collections/ui.xml`
- `collections-expanded.xml`：`073-wiki-collections-expanded-ready/ui.xml`
- `bridge-after-save.xml`：`074-wiki-2026-saved/ui.xml`
- `saved-collections.xml`：`080-wiki-saved-collections/ui.xml`
- `inbox-after-move.xml`：`081-wiki-inbox-detail/ui.xml`（目标文章已移出，不能充当初态）

历史采集文件保持不变。保存或迁移的业务结果由私有 SQLite 快照判断，不能从恒定的 `Save` 按钮文本推出。

`bridge-without-heading.xml` 来自独立重放失败证据 `artifacts/resumebench-vlc-wikipedia-20260920/replays/20260920T040019_039658Z_9309717f/private/000001/ui.xml`：标题肉眼可见，但可访问性树省略正文标题节点并导出内外两层 WebView。此例用于保证精确 WebView 标题与文章描述可确定正确文章，不依赖易失的标题节点；原始失败证据保持不变。

Native-search calibration adds `native-article-search-editor.xml` and `san-francisco-search-results.xml` from `artifacts/resumebench-vlc-wikipedia-20260920/diagnostics/native-search-1789878326147463090/`. `bridge-without-body-children.xml` comes from read-only diagnosis `diagnostics/1789878246997271300/0.xml` (normalized class tags): it retains the named article WebView and native controls after a new Appium session while virtual body children are absent. These are UI guard regressions, not canonical article-language or model-success evidence.
