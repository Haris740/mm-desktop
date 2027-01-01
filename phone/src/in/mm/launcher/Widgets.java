package in.mm.launcher;

import android.app.Activity;
import android.app.AlertDialog;
import android.appwidget.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.os.Handler;
import android.view.*;
import android.widget.*;
import java.util.*;

/* Home screen widgets: choosing, placing, resizing and removing them. */
class Widgets {
    private static final int BIND = 71, CONFIGURE = 72, HOST = 1;

    private final Activity home;
    private final SharedPreferences prefs;
    private final AppWidgetManager manager;
    private final AppWidgetHost host;
    private LinearLayout column;
    private int pending = -1;

    Widgets(Activity home, SharedPreferences prefs) {
        this.home = home;
        this.prefs = prefs;
        manager = AppWidgetManager.getInstance(home);
        host = new AppWidgetHost(home.getApplicationContext(), HOST) {
            @Override protected AppWidgetHostView onCreateView(Context c, int id, AppWidgetProviderInfo info) {
                return new Held(c);
            }
        };
        pending = prefs.getInt("w_pending", -1);
    }

    void start() { try { host.startListening(); } catch (Exception e) { /* a widget's app sent something too big */ } }

    void stop() { try { host.stopListening(); } catch (Exception e) { /* nothing was listening */ } }

    private int dp(int v) { return Math.round(v * home.getResources().getDisplayMetrics().density); }

    private List<Integer> ids() {
        List<Integer> out = new ArrayList<Integer>();
        for (String s : prefs.getString("widgets", "").split(",")) if (s.length() > 0) out.add(Integer.parseInt(s));
        return out;
    }

    private void save(List<Integer> ids) {
        StringBuilder b = new StringBuilder();
        for (int id : ids) b.append(id).append(',');
        prefs.edit().putString("widgets", b.toString()).apply();
    }

    /* The widgets, one card each, for the screen beside home. */
    View view() {
        column = new LinearLayout(home);
        column.setOrientation(LinearLayout.VERTICAL);
        show();
        return column;
    }

    private void show() {
        column.removeAllViews();
        int wide = Math.round(home.getResources().getDisplayMetrics().widthPixels / home.getResources().getDisplayMetrics().density) - 48;
        for (final int id : ids()) {
            AppWidgetProviderInfo info = manager.getAppWidgetInfo(id);
            if (info == null) continue;   /* its app is gone or not ready yet */
            AppWidgetHostView v = host.createView(home.getApplicationContext(), id, info);
            v.setAppWidget(id, info);
            int high = height(id, info);
            int highDp = Math.round(high / home.getResources().getDisplayMetrics().density);
            v.updateAppWidgetSize(null, wide, highDp, wide, highDp);
            ((Held) v).id = id;
            FrameLayout card = new FrameLayout(home);
            android.graphics.drawable.GradientDrawable back = new android.graphics.drawable.GradientDrawable();
            back.setColor(0xcc1f2435);
            back.setCornerRadius(dp(22));
            back.setStroke(dp(1), 0x24ffffff);
            card.setBackground(back);
            card.setPadding(dp(2), dp(2), dp(2), dp(2));
            card.addView(v, new FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, high));
            LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT);
            p.topMargin = dp(12);
            column.addView(card, p);
        }
    }

    /* Widget numbers change on a reinstall, so a backup names each widget's maker instead. */
    org.json.JSONArray listing() throws org.json.JSONException {
        org.json.JSONArray out = new org.json.JSONArray();
        for (int id : ids()) {
            AppWidgetProviderInfo info = manager.getAppWidgetInfo(id);
            if (info == null) continue;
            out.put(new org.json.JSONObject().put("maker", info.provider.flattenToString()).put("high", height(id, info)));
        }
        return out;
    }

    /* Puts back what Android lets us; returns how many have to be added by hand. */
    int restore(org.json.JSONArray wanted) throws org.json.JSONException {
        for (int id : ids()) { host.deleteAppWidgetId(id); prefs.edit().remove("w_high" + id).apply(); }
        List<Integer> made = new ArrayList<Integer>();
        int missed = 0;
        for (int i = 0; i < wanted.length(); i++) {
            ComponentName maker = ComponentName.unflattenFromString(wanted.getJSONObject(i).getString("maker"));
            int id = host.allocateAppWidgetId();
            if (maker != null && manager.bindAppWidgetIdIfAllowed(id, maker)) {
                made.add(id);
                prefs.edit().putInt("w_high" + id, wanted.getJSONObject(i).getInt("high")).apply();
            } else {
                host.deleteAppWidgetId(id);
                missed++;
            }
        }
        save(made);
        if (column != null) show();
        return missed;
    }

    private int height(int id, AppWidgetProviderInfo info) {
        int usual = Math.max(dp(90), Math.min(info.minHeight + dp(20), dp(320)));
        return prefs.getInt("w_high" + id, usual);
    }

    void add() {
        final PackageManager pm = home.getPackageManager();
        final List<AppWidgetProviderInfo> all = new ArrayList<AppWidgetProviderInfo>(manager.getInstalledProviders());
        if (all.isEmpty()) { Toast.makeText(home, "No app on this phone offers a widget", Toast.LENGTH_SHORT).show(); return; }
        final Map<AppWidgetProviderInfo, String> names = new HashMap<AppWidgetProviderInfo, String>();
        for (AppWidgetProviderInfo i : all) {
            String app;
            try { app = pm.getApplicationLabel(pm.getApplicationInfo(i.provider.getPackageName(), 0)).toString(); }
            catch (PackageManager.NameNotFoundException e) { app = i.provider.getPackageName(); }
            names.put(i, app + " · " + i.loadLabel(pm));
        }
        Collections.sort(all, new Comparator<AppWidgetProviderInfo>() {
            @Override public int compare(AppWidgetProviderInfo a, AppWidgetProviderInfo b) {
                return names.get(a).compareToIgnoreCase(names.get(b));
            }
        });
        String[] list = new String[all.size()];
        for (int i = 0; i < list.length; i++) list[i] = names.get(all.get(i));
        new AlertDialog.Builder(home).setTitle("Add a widget")
            .setItems(list, new DialogInterface.OnClickListener() {
                @Override public void onClick(DialogInterface d, int i) { choose(all.get(i)); }
            }).show();
    }

    private void remember(int id) {
        pending = id;
        prefs.edit().putInt("w_pending", id).apply();
    }

    private void choose(AppWidgetProviderInfo info) {
        int id = host.allocateAppWidgetId();
        remember(id);
        if (manager.bindAppWidgetIdIfAllowed(id, info.provider)) { configure(); return; }
        /* Android asks the person to allow widgets the first time */
        try {
            home.startActivityForResult(new Intent(AppWidgetManager.ACTION_APPWIDGET_BIND)
                    .putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, id)
                    .putExtra(AppWidgetManager.EXTRA_APPWIDGET_PROVIDER, info.provider), BIND);
        } catch (Exception e) { drop("This phone wouldn't allow that widget"); }
    }

    private void configure() {
        AppWidgetProviderInfo info = manager.getAppWidgetInfo(pending);
        if (info == null) { drop("That widget couldn't be added"); return; }
        if (info.configure == null) { keep(); return; }
        try { host.startAppWidgetConfigureActivityForResult(home, pending, 0, CONFIGURE, null); }
        catch (Exception e) { keep(); }
    }

    private void keep() {
        if (pending < 0) return;
        List<Integer> ids = ids();
        ids.add(pending);
        save(ids);
        remember(-1);
        if (column != null) show();
    }

    private void drop(String why) {
        if (pending >= 0) host.deleteAppWidgetId(pending);
        remember(-1);
        if (why != null) Toast.makeText(home, why, Toast.LENGTH_SHORT).show();
    }

    void result(int request, int result) {
        if (request != BIND && request != CONFIGURE) return;
        if (result != Activity.RESULT_OK) drop(null);
        else if (request == BIND) configure();
        else keep();
    }

    interface Lifted { void up(Held v); }
    Lifted lifted;

    private void held(Held v) { if (lifted != null) lifted.up(v); else options(v.id); }

    /* Drop a widget at a height on the screen. */
    void moveTo(int id, float y) {
        List<Integer> ids = ids();
        int to = 0;
        for (int i = 0; i < column.getChildCount(); i++) {
            View card = column.getChildAt(i);
            int[] at = new int[2];
            card.getLocationOnScreen(at);
            if (y > at[1] + card.getHeight() / 2) to++;
        }
        int from = ids.indexOf(id);
        if (from < 0) return;
        ids.remove(from);
        ids.add(Math.max(0, Math.min(ids.size(), to > from ? to - 1 : to)), id);
        save(ids);
        show();
    }

    void options(final int id) {
        final String[] items = {"Taller", "Shorter", "Remove"};
        new AlertDialog.Builder(home).setTitle("Widget")
            .setItems(items, new DialogInterface.OnClickListener() {
                @Override public void onClick(DialogInterface d, int i) {
                    List<Integer> ids = ids();
                    int at = ids.indexOf(id);
                    AppWidgetProviderInfo info = manager.getAppWidgetInfo(id);
                    if (i < 2 && info != null) {
                        int high = height(id, info) + (i == 0 ? dp(40) : -dp(40));
                        prefs.edit().putInt("w_high" + id, Math.max(dp(60), Math.min(high, dp(460)))).apply();
                    } else if (i == 2 && at >= 0) {
                        ids.remove(at);
                        save(ids);
                        host.deleteAppWidgetId(id);
                        prefs.edit().remove("w_high" + id).apply();
                    }
                    show();
                }
            }).show();
    }

    /* A widget handles its own taps, so a long press has to be spotted before it gets them. */
    class Held extends AppWidgetHostView {
        int id;
        private float x, y;
        private boolean held;
        private final Handler handler = new Handler();
        private final Runnable press = new Runnable() {
            @Override public void run() {
                held = true;
                performHapticFeedback(HapticFeedbackConstants.LONG_PRESS);
                held(Held.this);
            }
        };

        Held(Context c) { super(c); }

        private void watch(MotionEvent e) {
            switch (e.getActionMasked()) {
                case MotionEvent.ACTION_DOWN:
                    held = false;
                    x = e.getX();
                    y = e.getY();
                    handler.postDelayed(press, ViewConfiguration.getLongPressTimeout());
                    break;
                case MotionEvent.ACTION_MOVE:
                    if (Math.abs(e.getX() - x) > dp(10) || Math.abs(e.getY() - y) > dp(10)) handler.removeCallbacks(press);
                    break;
                case MotionEvent.ACTION_UP:
                case MotionEvent.ACTION_CANCEL:
                    handler.removeCallbacks(press);
            }
        }

        @Override public boolean onInterceptTouchEvent(MotionEvent e) { watch(e); return held; }

        @Override public boolean onTouchEvent(MotionEvent e) { watch(e); return true; }

        @Override protected void onDetachedFromWindow() {
            handler.removeCallbacks(press);
            super.onDetachedFromWindow();
        }
    }
}
