package in.mm.launcher;

import android.content.SharedPreferences;
import java.util.Map;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/* The launcher's choices as a small text file. The PC remote address is left out:
   it opens your computer, so it doesn't belong in a file that gets copied around. */
class Backup {
    private static boolean mine(String k) {
        String[] plain = {"pins", "hidden", "private", "accent", "icons", "background", "cols", "isize",
                "lock", "line", "name", "greet", "card", "dots", "dark", "cards", "todo", "note"};
        for (String p : plain) if (p.equals(k)) return true;
        return k.startsWith("folder_") || k.startsWith("group_") || k.startsWith("g_");
    }

    static String write(SharedPreferences prefs, JSONArray widgets) throws JSONException {
        JSONObject out = new JSONObject(), set = new JSONObject();
        for (Map.Entry<String, ?> e : prefs.getAll().entrySet())
            if (mine(e.getKey())) set.put(e.getKey(), e.getValue());
        out.put("app", "mm-launcher");
        out.put("settings", set);
        out.put("widgets", widgets);
        return out.toString(1);
    }

    /* Returns the widgets listed in the file; throws if it isn't one of ours. */
    static JSONArray read(SharedPreferences prefs, String text) throws JSONException {
        JSONObject in = new JSONObject(text);
        if (!"mm-launcher".equals(in.getString("app"))) throw new JSONException("not ours");
        JSONObject set = in.getJSONObject("settings");
        SharedPreferences.Editor e = prefs.edit();
        for (String k : prefs.getAll().keySet()) if (mine(k)) e.remove(k);
        JSONArray names = set.names();
        for (int i = 0; names != null && i < names.length(); i++) {
            String k = names.getString(i);
            if (!mine(k)) continue;
            Object v = set.get(k);
            if (v instanceof Boolean) e.putBoolean(k, (Boolean) v);
            else if (v instanceof Integer) e.putInt(k, (Integer) v);
            else e.putString(k, v.toString());
        }
        e.remove("stamp");
        e.apply();
        return in.getJSONArray("widgets");
    }
}
