package in.mm.launcher;

import android.content.Context;
import android.content.pm.ApplicationInfo;

/* Sorts apps into a few kinds for the app drawer. */
class Groups {
    static final String[] KINDS = {"Social", "Media", "Photos", "Games", "Shopping", "Money", "Travel", "Work", "Tools"};

    static String of(Context c, String pack) {
        String p = pack.toLowerCase(java.util.Locale.US);
        if (has(p, "bank", "pay", "wallet", "upi", "paisa", "money", "fin", "trade", "invest")) return "Money";
        if (has(p, "shop", "amazon.mShop", "flipkart", "myntra", "meesho", "swiggy", "zomato", "blinkit", "zepto")) return "Shopping";
        if (has(p, "whatsapp", "telegram", "instagram", "facebook", "snapchat", "discord", "twitter", "reddit", "linkedin", "signal", "messag", "dialer", "contacts")) return "Social";
        if (has(p, "camera", "gallery", "photo")) return "Photos";
        if (has(p, "youtube", "music", "spotify", "video", "netflix", "hotstar", "primevideo", "player")) return "Media";
        if (has(p, "map", "uber", "ola", "rapido", "irctc", "travel", "trip")) return "Travel";
        try {
            ApplicationInfo info = c.getPackageManager().getApplicationInfo(pack, 0);
            /* the app's own answer, Android 8 and newer */
            switch (ApplicationInfo.class.getField("category").getInt(info)) {
                case 0: return "Games";
                case 1: case 2: return "Media";
                case 3: return "Photos";
                case 4: return "Social";
                case 6: return "Travel";
                case 7: return "Work";
                default: break;
            }
            if ((info.flags & ApplicationInfo.FLAG_IS_GAME) != 0) return "Games";
        } catch (Exception e) { /* unknown */ }
        if (has(p, "docs", "sheets", "slides", "office", "mail", ".gm", "calendar", "drive", "meet", "zoom", "teams", "slack", "classroom")) return "Work";
        return "Tools";
    }

    private static boolean has(String p, String... words) {
        for (String w : words) if (p.contains(w.toLowerCase(java.util.Locale.US))) return true;
        return false;
    }
}
