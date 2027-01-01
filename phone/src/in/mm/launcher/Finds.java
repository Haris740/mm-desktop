package in.mm.launcher;

import android.content.Context;
import android.database.Cursor;
import android.net.Uri;
import android.provider.ContactsContract;
import android.provider.Settings;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/* What the search box finds besides apps. Nothing typed leaves the phone. */
class Finds {
    static class Found {
        final String label;
        final String action;   /* a settings page */
        final Uri contact;
        Found(String label, String action, Uri contact) {
            this.label = label;
            this.action = action;
            this.contact = contact;
        }
    }

    private static final String[][] PAGES = {
        {"Wi-Fi", "wifi internet network", Settings.ACTION_WIFI_SETTINGS},
        {"Bluetooth", "bluetooth headphones pair", Settings.ACTION_BLUETOOTH_SETTINGS},
        {"Display", "display brightness screen dark font", Settings.ACTION_DISPLAY_SETTINGS},
        {"Sound", "sound volume ringtone vibrate", Settings.ACTION_SOUND_SETTINGS},
        {"Battery", "battery power saver", "android.intent.action.POWER_USAGE_SUMMARY"},
        {"Storage", "storage space memory", Settings.ACTION_INTERNAL_STORAGE_SETTINGS},
        {"Apps", "apps applications permissions", Settings.ACTION_APPLICATION_SETTINGS},
        {"Location", "location gps", Settings.ACTION_LOCATION_SOURCE_SETTINGS},
        {"Security", "security lock fingerprint password", Settings.ACTION_SECURITY_SETTINGS},
        {"Accessibility", "accessibility gestures", Settings.ACTION_ACCESSIBILITY_SETTINGS},
        {"Date and time", "date time clock zone", Settings.ACTION_DATE_SETTINGS},
        {"Language and keyboard", "language keyboard input", Settings.ACTION_INPUT_METHOD_SETTINGS},
        {"Mobile network", "mobile data sim network", Settings.ACTION_DATA_ROAMING_SETTINGS},
        {"Developer options", "developer usb debugging", Settings.ACTION_APPLICATION_DEVELOPMENT_SETTINGS},
        {"About phone", "about phone version update", Settings.ACTION_DEVICE_INFO_SETTINGS},
    };

    static List<Found> settings(String q) {
        List<Found> out = new ArrayList<Found>();
        if (q.length() < 2) return out;
        for (String[] page : PAGES) {
            for (String word : (page[0].toLowerCase(Locale.US) + " " + page[1]).split(" ")) {
                if (!word.startsWith(q)) continue;
                out.add(new Found("\u2699  " + page[0], page[2], null));
                break;
            }
            if (out.size() == 3) break;
        }
        return out;
    }

    static List<Found> contacts(Context c, String q) {
        List<Found> out = new ArrayList<Found>();
        if (q.length() < 2) return out;
        try {
            Cursor rows = c.getContentResolver().query(Uri.withAppendedPath(ContactsContract.Contacts.CONTENT_FILTER_URI, Uri.encode(q)),
                    new String[]{ContactsContract.Contacts._ID, ContactsContract.Contacts.LOOKUP_KEY, ContactsContract.Contacts.DISPLAY_NAME},
                    null, null, null);
            if (rows == null) return out;
            try {
                while (out.size() < 4 && rows.moveToNext()) {
                    if (rows.getString(2) == null) continue;
                    out.add(new Found("\u263A  " + rows.getString(2), null,
                            ContactsContract.Contacts.getLookupUri(rows.getLong(0), rows.getString(1))));
                }
            } finally { rows.close(); }
        } catch (SecurityException e) { /* not allowed */ }
        return out;
    }

    /* Sums such as 12*(3+4)/2 or 15% of 80. Returns null for anything that isn't one. */
    static String sum(String typed) {
        String s = typed.toLowerCase(Locale.US).replace(" of ", "*").replace('x', '*').replace('\u00d7', '*')
                .replace('\u00f7', '/').replace(",", "").replace(" ", "");
        if (!s.matches("[0-9.+\\-*/()%]+") || !s.matches(".*[0-9].*[+\\-*/%].*")) return null;
        try {
            int[] at = {0};
            double v = add(s, at);
            if (at[0] != s.length() || Double.isNaN(v) || Double.isInfinite(v)) return null;
            if (Math.abs(v - Math.rint(v)) < 1e-9 && Math.abs(v) < 1e15) return Long.toString(Math.round(v));
            return new java.math.BigDecimal(v).round(new java.math.MathContext(10)).stripTrailingZeros().toPlainString();
        } catch (RuntimeException e) { return null; }
    }

    private static double add(String s, int[] at) {
        double v = times(s, at);
        while (at[0] < s.length() && "+-".indexOf(s.charAt(at[0])) >= 0)
            v = s.charAt(at[0]++) == '+' ? v + times(s, at) : v - times(s, at);
        return v;
    }

    private static double times(String s, int[] at) {
        double v = one(s, at);
        while (at[0] < s.length() && "*/".indexOf(s.charAt(at[0])) >= 0)
            v = s.charAt(at[0]++) == '*' ? v * one(s, at) : v / one(s, at);
        return v;
    }

    private static double one(String s, int[] at) {
        if (s.charAt(at[0]) == '-') { at[0]++; return -one(s, at); }
        double v;
        if (s.charAt(at[0]) == '(') {
            at[0]++;
            v = add(s, at);
            if (s.charAt(at[0]++) != ')') throw new IllegalArgumentException();
        } else {
            int from = at[0];
            while (at[0] < s.length() && (Character.isDigit(s.charAt(at[0])) || s.charAt(at[0]) == '.')) at[0]++;
            v = Double.parseDouble(s.substring(from, at[0]));
        }
        while (at[0] < s.length() && s.charAt(at[0]) == '%') { at[0]++; v /= 100; }
        return v;
    }
}
