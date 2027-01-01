package in.mm.launcher;

import android.content.Context;
import android.content.pm.LauncherApps;
import android.graphics.Rect;
import android.os.Bundle;
import android.os.UserHandle;
import java.util.ArrayList;
import java.util.List;

/* An app's quick actions. Android 7.1 added these, newer than the jar used to build,
   and only the default home app is allowed to ask for them. */
class Shortcuts {
    static class One {
        String label;
        Object info;
    }

    static List<One> of(Context c, String pack, UserHandle user) {
        List<One> out = new ArrayList<One>();
        try {
            LauncherApps apps = (LauncherApps) c.getSystemService(Context.LAUNCHER_APPS_SERVICE);
            if (!(Boolean) LauncherApps.class.getMethod("hasShortcutHostPermission").invoke(apps)) return out;
            Class<?> query = Class.forName("android.content.pm.LauncherApps$ShortcutQuery");
            Object q = query.getConstructor().newInstance();
            query.getMethod("setPackage", String.class).invoke(q, pack);
            /* the app's fixed ones and its current ones */
            query.getMethod("setQueryFlags", int.class).invoke(q, 1 | 8);
            List<?> found = (List<?>) LauncherApps.class.getMethod("getShortcuts", query, UserHandle.class).invoke(apps, q, user);
            Class<?> info = Class.forName("android.content.pm.ShortcutInfo");
            if (found != null) for (Object s : found) {
                if (!(Boolean) info.getMethod("isEnabled").invoke(s)) continue;
                CharSequence label = (CharSequence) info.getMethod("getShortLabel").invoke(s);
                if (label == null) continue;
                One one = new One();
                one.label = label.toString();
                one.info = s;
                out.add(one);
                if (out.size() == 5) break;
            }
        } catch (Exception e) { /* none to show */ }
        return out;
    }

    static boolean start(Context c, One one) {
        try {
            LauncherApps apps = (LauncherApps) c.getSystemService(Context.LAUNCHER_APPS_SERVICE);
            LauncherApps.class.getMethod("startShortcut", Class.forName("android.content.pm.ShortcutInfo"), Rect.class, Bundle.class)
                    .invoke(apps, one.info, null, null);
            return true;
        } catch (Exception e) { return false; }
    }
}
