# Android 31 clipboard evidence

`ResumeBenchClipboard.java` is maintained source for the private evaluator used
by Google Translate task 2108. It is not a GUI Agent input provider and does not
implement a takeover action. Actual task and takeover copying still use the
visible app controls.

The Python API is `resumebench.evaluation.clipboard`:

- `build_clipboard_helper()` builds a content-addressed DEX jar under
  `.runtime/clipboard-helper/`, using the local Java `jdk.compiler` module and
  Android build-tools 35.0.0. It has no device access.
- `ensure_clipboard_helper(adb, serial)` explicitly deploys the jar to
  `/data/local/tmp/` and verifies its digest. It does not install an APK.
- `set_fixture_clipboard(adb, serial)` sets only the synthetic initial string
  `ResumeBench clipboard baseline 2108` and verifies it. This is preparation,
  never evaluation or reference completion.
- `read_clipboard_snapshot(adb, serial)` verifies the deployed jar and collects
  two matching read-only Binder inventories with distinct request nonces. It
  never deploys the helper, writes clipboard data, changes input method/settings,
  resolves content URIs, or starts an Activity.
- `validate_clipboard_snapshot` and `exact_text` reject inaccessible, malformed,
  unstable, unsupported, or mismatched evidence. An inaccessible clipboard is
  distinct from a proven empty clipboard.

This implementation supports the calibrated **rooted Android API 31 emulator,
user 0**. It requires an application UID for the existing default IME. The host
checks the default IME component, user, and package UID before and after reading;
`su` launches the bounded reader under that same UID and the helper verifies
package ownership, the clipboard AppOp, and unlocked state. The helper does not
change persistent permissions or impersonate a package under a different UID.

Why not shell-only reads: Android 12 lets shell read in the background, but
reading text copied by another app displays a “Shell pasted from your clipboard”
toast. The default IME is explicitly allowed to read without this toast. This
avoids introducing evaluator UI into the Agent observation. The sole fixture
write runs as shell; its immediate verification reads its own clip, and the
subsequent full verification uses the default IME.

The API-31 signatures and access behavior were checked against AOSP
`android-12.0.0_r1`:

- [IClipboard.aidl](https://android.googlesource.com/platform/frameworks/base/+/refs/tags/android-12.0.0_r1/core/java/android/content/IClipboard.aidl)
- [ClipboardService.java](https://android.googlesource.com/platform/frameworks/base/+/refs/tags/android-12.0.0_r1/services/core/java/com/android/server/clipboard/ClipboardService.java),
  `clipboardAccessAllowed` and `showAccessNotificationLocked`
- [Shell manifest](https://android.googlesource.com/platform/frameworks/base/+/refs/tags/android-12.0.0_r1/packages/Shell/AndroidManifest.xml)

No Binder transaction numbers are hard-coded. The complete Java source, Python
module, compiled jar hash, and source hash must be included in engineering run
source provenance. Device verification belongs in the batch evidence/report;
unit tests alone do not prove the no-toast device behavior.
