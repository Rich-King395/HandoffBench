# Translate UI calibration fixtures

Raw UiAutomator2 XML copied into the maintained test tree; tests normalize these
with the same `normalize_source` used by runtime capture.

- `home.xml`, `editor.xml`, `unsaved-detail.xml`, `saved-detail.xml`,
  `saved-target-row.xml`: native x86_64 Translate 10.36.61 setup calibration,
  2026-09-23, emulator-5558/API31, English UI, signed out.
- `two-saved.xml`, `saved-detail-current.xml`: 2026-09-23 implementation
  calibration under the fully offline Android configuration, same app/device.
  Exact Saved Activity independently observed as `.inputs.PhrasebookActivity`.

Original evidence remains under the corresponding reading-translation setup and
implementation artifact batches, but no test or runtime code reads those paths.
The two-row synthetic reordering test intentionally places the protected phrase
first; both the observed two-row tree and this adversarial order must select only
the train phrase's own star.

- `saved-navigation-home-toast.xml` / `saved-navigation-home-ready.xml`: exact
  normalized captures 014 / 017 from acceptance-v3 task 2101 replay 2 prepare.
  The first includes the observed Google Play services error toast; the second
  is the unchanged home after that toast disappears. Actual activity stayed
  TranslateActivity for all 34 subsequent captures, never PhrasebookActivity.
  These reproduce the bounded home-only preparation navigation regression.


2026-09-23第二批新增真实设备夹具（emulator-5558，固定native x86_64 Translate版本）：

- `translate-history-two.xml`、`translate-history-reopened.xml`、`translate-history-fresh-settled.xml`：History覆盖层，后两者底层编辑器可能仍显示同句；测试通过TextView+语言描述绑定History条目。
- `translate-history-after-swipe.xml`：按准确train行左滑0.8后，History只剩window，底层详情可能仍显示train，不能以裸原文出现判目标未删除。
- `translate-saved-detail-back.xml`：Saved打开短语后Back实测回Home。
- `translate-fresh-protected-clipboard-ime-read.xml`：中文保护短语详情及准确Copy translated text控件；默认IME只读Clipboard取证未引入额外系统粘贴提示。
- `translate-before-history-delete.json`、`translate-after-history-delete.json`、`translate-after-saved-open.json`：完整数据库与49项资源取证。原始采集task_id为2101；单元测试仅复用测得的业务库存，显式重新绑定新测试合同，绝不宣称这些原记录是新任务正式验收。样本证明删除History不改变Saved，且从Saved重开短语会自动重建该句History的id/created/accessed。

来源均为 `artifacts/resumebench-readera-translate-round2-20260923/calibration/`。夹具仅含合成测试书面短句、设备App信息和资源摘要。正式代码、配置和评分不读取artifacts，也不读取测试夹具。

- `round2-target-detail.xml`、`round2-home-service-toast.xml`、`round2-home-after-lost-navigation.xml`、`round2-saved-inventory.xml`：第二批 acceptance-v2 的2108接管失败现场，分别为该run private/000005、000006、000007、000003。Home出现的Google Play services error Toast属于`com.android.settings`，不能仅按Translate包过滤判断提示已消失。复现测试等待完整公开XML中的Toast消失，且仅在仍处于准确Home时允许声明式第二次Saved导航；旧失败记录保留。

- `round2-resume-home-toast.xml`、`round2-resume-home-ready.xml`：acceptance-v3任务2108接管run `20260923T151536_565143Z_5feadeb1`的公开observations/000004、000005。前者为用户交还后参考Back回到English→Chinese首页、仍有系统Toast；后者为旧参考点击被吃之后未导航且Toast消失的同一Home，不声称是修复后新等待的实测结果。新参考回归在前者明确输出wait并在后者校验允许Saved点击，设备成功仍需后续独立验收。

- `round2-history-home-toast.xml`、`round2-history-editor-toast.xml`、`round2-history-editor-ready.xml`：acceptance-v4的2109首次replay prepare（0011）中ui/015、016、052。History旧点击发生在016仍有系统GMS Toast时；052截图显示空白编辑页与键盘，未打开History。回归要求准确Home／空编辑器无Toast稳定后导航，History最多两次点击；不把键盘出现误判为必须隐藏或重建会话。

- `round2-save-home-toast.xml`、`round2-save-home-before-click.xml`、`round2-save-home-lost-click.xml`：cold-persistence-v1任务2108 prepare的ui/002、007、043。002存在GMS Toast，但007点击前及043超时Home均已无Toast，因此该失败只能确认为单次Home点击未导航，不能直接归因为Toast。新2108/2109准备器在准确Home稳定后最多尝试两次，并验证正确语对空editor稳定后才输入；其余任务仍沿用旧逻辑。

- `round2-language-home-chinese-toast.xml`、`round2-language-picker-toast.xml`、`round2-language-picker-search-obscured.xml`：missing-history-probe-v2的2108 prepare ui/014、015、049。保护History已经从原Saved成功重建，返回en→zh后旧语言搜索导航失败。049截图中Translate的GMS更新heads-up通知遮住Search工具栏，活动App XML不含该系统窗口；Recent中的Spanish／Chinese文本行仍可见，与独立离线包卸载图标分开。新任务按精确语言文本与from/to角色标题选择，并验证回到Home角色正确；不搜索、滚动或触发资源下载。

- `round2-system-gms-heads-up.xml`、`round2-system-status-icon-only.xml`：独立多窗口标定translate-system-windows-v2的frames/02、03。02中Toast已消失、GMS头部横幅仍真实显示；03横幅row移出XML，状态栏Translate通知图标仍存在。新任务外部准备capture只读等待精确SystemUI expandableNotificationRow＋标题／正文消失，保存每帧、局部20秒且受总deadline约束；不把持久状态图标当阻塞，不产生GUI动作。旧任务和Agent/接管会话保持原观察配置。

- `round2-startup-system-only.xml`、`round2-startup-launcher.xml`：missing-history-probe-v3第二例2109正式prepare ui/000、008。000的前台Activity已报告Translate，公开树仅含SystemUI而App尚未绘制；旧home fallback Back随后使Activity回到Launcher。新任务先只读等待有效Translate页面，不对加载帧／Launcher盲Back；已知History覆盖层的返回绑定自带History标题的工具栏，避开底层同名返回按钮。
