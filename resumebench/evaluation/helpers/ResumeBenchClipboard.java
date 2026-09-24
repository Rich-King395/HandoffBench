/* ResumeBench private evaluator clipboard probe, Android API 31 only.
 * Reflection signatures follow android-12.0.0_r1 IClipboard/IAppOpsService/
 * IPackageManager/ITrustManager; no guessed Binder transaction numbers.
 * Reading runs under the verified current default IME UID (no access toast),
 * never starts an Activity, changes focus, or writes the clipboard.
 * The host verifies the default IME before and after the read. No setting is changed.
 * The sole write operation installs the public synthetic task-2108 fixture.
 */
import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

public final class ResumeBenchClipboard {
    private static String PKG = "com.android.shell";
    private static int EXPECTED_UID = 2000;
    private static boolean FIXTURE_SETUP = false;
    private static final String FIXTURE = "ResumeBench clipboard baseline 2108";
    private static Object service(String name, String iface) throws Exception {
        Object binder = Class.forName("android.os.ServiceManager")
            .getMethod("getService", String.class).invoke(null, name);
        if (binder == null) throw new IllegalStateException("missing_service_" + name);
        return Class.forName(iface + "$Stub")
            .getMethod("asInterface", Class.forName("android.os.IBinder")).invoke(null, binder);
    }
    private static Object call(Object object, String iface, String method,
                               Class<?>[] types, Object... arguments) throws Exception {
        return Class.forName(iface).getMethod(method, types).invoke(object, arguments);
    }
    private static void access() throws Exception {
        int sdk = Class.forName("android.os.Build$VERSION").getField("SDK_INT").getInt(null);
        int uid = (Integer) Class.forName("android.os.Process").getMethod("myUid").invoke(null);
        int user = (Integer) Class.forName("android.os.UserHandle")
            .getMethod("myUserId").invoke(null);
        if (sdk != 31 || uid != EXPECTED_UID || user != 0)
            throw new IllegalStateException("unsupported_sdk_uid_or_user");
        Object pm = service("package", "android.content.pm.IPackageManager");
        int owner = (Integer) call(pm, "android.content.pm.IPackageManager", "getPackageUid",
            new Class<?>[]{String.class, int.class, int.class}, PKG, 0, 0);
        if (owner != uid) throw new IllegalStateException("package_uid_mismatch");
        int permission = FIXTURE_SETUP ? (Integer) call(pm, "android.content.pm.IPackageManager", "checkPermission",
            new Class<?>[]{String.class, String.class, int.class},
            "android.permission.READ_CLIPBOARD_IN_BACKGROUND", PKG, 0) : 0;
        Object ops = service("appops", "com.android.internal.app.IAppOpsService");
        int readOp = Class.forName("android.app.AppOpsManager").getField("OP_READ_CLIPBOARD").getInt(null);
        int mode = (Integer) call(ops, "com.android.internal.app.IAppOpsService", "checkOperation",
            new Class<?>[]{int.class, int.class, String.class}, readOp, EXPECTED_UID, PKG);
        Object trust = service("trust", "android.app.trust.ITrustManager");
        boolean locked = (Boolean) call(trust, "android.app.trust.ITrustManager", "isDeviceLocked",
            new Class<?>[]{int.class}, 0);
        if (permission != 0 || mode != 0 || locked)
            throw new IllegalStateException("clipboard_access_unavailable");
    }
    private static Map<String,Object> read(Object clipboard, String nonce) throws Exception {
        access();
        Object clip = call(clipboard, "android.content.IClipboard", "getPrimaryClip",
            new Class<?>[]{String.class, int.class}, PKG, 0);
        boolean has = (Boolean) call(clipboard, "android.content.IClipboard", "hasPrimaryClip",
            new Class<?>[]{String.class, int.class}, PKG, 0);
        if (has != (clip != null)) throw new IllegalStateException("clipboard_changed_during_read");
        List<Object> items = new ArrayList<>();
        List<String> types = new ArrayList<>();
        if (clip != null) {
            Class<?> c = Class.forName("android.content.ClipData");
            int count = (Integer) c.getMethod("getItemCount").invoke(clip);
            if (count < 1 || count > 16) throw new IllegalStateException("unsupported_item_count");
            Object description = c.getMethod("getDescription").invoke(clip);
            Class<?> dc = Class.forName("android.content.ClipDescription");
            int mimeCount = (Integer) dc.getMethod("getMimeTypeCount").invoke(description);
            if (mimeCount < 1 || mimeCount > 16) throw new IllegalStateException("unsupported_mime_count");
            for (int i=0; i<mimeCount; i++)
                types.add((String) dc.getMethod("getMimeType", int.class).invoke(description, i));
            for (int i=0; i<count; i++) {
                Object item = c.getMethod("getItemAt", int.class).invoke(clip, i);
                Class<?> ic = Class.forName("android.content.ClipData$Item");
                CharSequence text = (CharSequence) ic.getMethod("getText").invoke(item);
                if (text != null && text.length() > 16384)
                    throw new IllegalStateException("clipboard_text_too_large");
                // No coerceToText: it may resolve a URI or invoke content providers.
                Map<String,Object> row = new LinkedHashMap<>();
                row.put("text", text == null ? null : text.toString());
                row.put("has_uri", ic.getMethod("getUri").invoke(item) != null);
                row.put("has_intent", ic.getMethod("getIntent").invoke(item) != null);
                row.put("has_html", ic.getMethod("getHtmlText").invoke(item) != null);
                items.add(row);
            }
        }
        access();
        Map<String,Object> output = new LinkedHashMap<>();
        output.put("status", "ok"); output.put("schema_version", 1);
        output.put("source", "android_clipboard"); output.put("sdk", 31);
        output.put("uid", EXPECTED_UID); output.put("user_id", 0);
        output.put("calling_package", PKG);
        output.put("access", FIXTURE_SETUP ? "shell_fixture_setup" : "default_ime_uid");
        output.put("request_nonce", nonce);
        output.put("has_primary_clip", has); output.put("items", items); output.put("mime_types", types);
        return output;
    }
    private static String json(Object value) {
        if (value == null) return "null";
        if (value instanceof Boolean || value instanceof Number) return value.toString();
        if (value instanceof Map) {
            StringBuilder b = new StringBuilder("{");
            for (Object entryObject : ((Map<?,?>) value).entrySet()) {
                Map.Entry<?,?> e = (Map.Entry<?,?>) entryObject;
                if (b.length()>1) b.append(',');
                b.append(json(e.getKey())).append(':').append(json(e.getValue()));
            }
            return b.append('}').toString();
        }
        if (value instanceof List) {
            StringBuilder b = new StringBuilder("[");
            for (Object item : (List<?>) value) {
                if (b.length()>1) b.append(',');
                b.append(json(item));
            }
            return b.append(']').toString();
        }
        StringBuilder b = new StringBuilder("\"");
        for (char c : value.toString().toCharArray()) {
            if (c == '"' || c == '\\') b.append('\\').append(c);
            else if (c < 0x20 || Character.isSurrogate(c)) b.append(String.format("\\u%04x", (int)c));
            else b.append(c);
        }
        return b.append('"').toString();
    }
    public static void main(String[] args) {
        try {
            if ((args.length != 2 && args.length != 4) || !args[1].matches("[0-9a-f]{32}"))
                throw new IllegalArgumentException("invalid_arguments");
            String action = args[0];
            if (!action.equals("read") && !action.equals("fixture-set-2108"))
                throw new IllegalArgumentException("unsupported_action");
            FIXTURE_SETUP = action.equals("fixture-set-2108");
            if (FIXTURE_SETUP && args.length != 2) throw new IllegalArgumentException("invalid_fixture_arguments");
            if (!FIXTURE_SETUP) {
                if (args.length != 4 || !args[2].matches("[A-Za-z][A-Za-z0-9_]*(\\.[A-Za-z][A-Za-z0-9_]*)+")
                        || !args[3].matches("[1-9][0-9]{4}"))
                    throw new IllegalArgumentException("invalid_ime_identity");
                PKG = args[2]; EXPECTED_UID = Integer.parseInt(args[3]);
            }
            access();
            Object clipboard = service("clipboard", "android.content.IClipboard");
            if (action.equals("fixture-set-2108")) {
                Class<?> c = Class.forName("android.content.ClipData");
                Object clip = c.getMethod("newPlainText", CharSequence.class, CharSequence.class)
                    .invoke(null, "ResumeBench fixture 2108", FIXTURE);
                call(clipboard, "android.content.IClipboard", "setPrimaryClip",
                    new Class<?>[]{c, String.class, int.class}, clip, PKG, 0);
            }
            System.out.println(json(read(clipboard, args[1])));
        } catch (Throwable failure) {
            // Do not print arbitrary exception messages that could contain private clipboard data.
            Throwable cause = failure;
            while (cause.getCause() != null) cause = cause.getCause();
            Map<String,Object> error = new LinkedHashMap<>();
            error.put("status", "unreadable"); error.put("error", cause.getClass().getSimpleName());
            System.out.println(json(error));
            System.exit(2);
        }
    }
}
