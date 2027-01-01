package in.mm.launcher;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.*;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraManager;
import android.provider.MediaStore;
import android.provider.Settings;
import android.view.*;
import android.widget.*;
import java.util.*;

/* Our own small widgets: quick buttons, a to-do list, a note and a month. */
class Cards {
    private final Activity home;
    private final SharedPreferences prefs;
    private final Typeface medium, bold;
    private final int accent;
    private boolean torch;

    Cards(Activity home, SharedPreferences prefs, Typeface medium, Typeface bold, int accent) {
        this.home = home;
        this.prefs = prefs;
        this.medium = medium;
        this.bold = bold;
        this.accent = accent;
    }

    private int dp(int v) { return Math.round(v * home.getResources().getDisplayMetrics().density); }

    private TextView text(String s, int sp, int colour, Typeface face) {
        TextView t = new TextView(home);
        t.setText(s);
        t.setTextSize(sp);
        t.setTextColor(colour);
        t.setTypeface(face);
        return t;
    }

    private GradientDrawable box(int colour, int radius) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(colour);
        g.setCornerRadius(dp(radius));
        return g;
    }

    private LinearLayout card() {
        LinearLayout c = new LinearLayout(home);
        c.setOrientation(LinearLayout.VERTICAL);
        GradientDrawable g = box(0xcc1f2435, 22);
        g.setStroke(dp(1), 0x24ffffff);
        c.setBackground(g);
        c.setPadding(dp(16), dp(14), dp(16), dp(14));
        return c;
    }

    private void open(Intent i) {
        try { home.startActivity(i); }
        catch (Exception e) { Toast.makeText(home, "Nothing on this phone can open that", Toast.LENGTH_SHORT).show(); }
    }

    View quick() {
        LinearLayout c = card();
        c.setOrientation(LinearLayout.HORIZONTAL);
        c.setPadding(dp(6), dp(12), dp(6), dp(12));
        button(c, "\u2600\uFE0E", "Torch", new Runnable() { @Override public void run() { torch(); } });
        button(c, "\u25C9", "Camera", new Runnable() { @Override public void run() { open(new Intent(MediaStore.INTENT_ACTION_STILL_IMAGE_CAMERA)); } });
        button(c, "\u23F1\uFE0E", "Timer", new Runnable() { @Override public void run() { open(new Intent("android.intent.action.SET_TIMER")); } });
        button(c, "\u2301", "Wi-Fi", new Runnable() { @Override public void run() { open(new Intent(Settings.ACTION_WIFI_SETTINGS)); } });
        button(c, "\u2731", "Bluetooth", new Runnable() { @Override public void run() { open(new Intent(Settings.ACTION_BLUETOOTH_SETTINGS)); } });
        return c;
    }

    private void button(LinearLayout row, String sign, String name, final Runnable act) {
        LinearLayout b = new LinearLayout(home);
        b.setOrientation(LinearLayout.VERTICAL);
        b.setGravity(Gravity.CENTER);
        TextView s = text(sign, 20, accent, medium);
        s.setGravity(Gravity.CENTER);
        s.setBackground(box(0x22ffffff, 24));
        b.addView(s, new LinearLayout.LayoutParams(dp(46), dp(46)));
        TextView n = text(name, 11, 0xffc5cbe0, medium);
        n.setGravity(Gravity.CENTER);
        n.setPadding(0, dp(4), 0, 0);
        b.addView(n);
        b.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { act.run(); }
        });
        row.addView(b, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1));
    }

    private void torch() {
        try {
            CameraManager m = (CameraManager) home.getSystemService(Activity.CAMERA_SERVICE);
            for (String id : m.getCameraIdList()) {
                Boolean flash = m.getCameraCharacteristics(id).get(CameraCharacteristics.FLASH_INFO_AVAILABLE);
                if (flash != null && flash) {
                    torch = !torch;
                    m.setTorchMode(id, torch);
                    return;
                }
            }
        } catch (Exception e) { Toast.makeText(home, "The torch is busy", Toast.LENGTH_SHORT).show(); }
    }

    /* One task to a line, starting "+" when done and "-" when not. */
    private List<String> tasks() {
        List<String> out = new ArrayList<String>();
        for (String s : prefs.getString("todo", "").split("\n")) if (s.length() > 1) out.add(s);
        return out;
    }

    private void save(List<String> tasks) {
        StringBuilder b = new StringBuilder();
        for (String s : tasks) b.append(s).append('\n');
        prefs.edit().putString("todo", b.toString()).apply();
    }

    View todo() {
        LinearLayout c = card();
        fill(c);
        return c;
    }

    private void fill(final LinearLayout c) {
        c.removeAllViews();
        c.addView(text("To do", 15, accent, bold));
        final List<String> tasks = tasks();
        for (int i = 0; i < tasks.size(); i++) {
            final int at = i;
            boolean done = tasks.get(i).startsWith("+");
            TextView line = text((done ? "\u2611  " : "\u2610  ") + tasks.get(i).substring(1), 15,
                    done ? 0xff9aa3bd : 0xfff3f4ff, medium);
            line.setPadding(0, dp(7), 0, dp(7));
            line.setOnClickListener(new View.OnClickListener() {
                @Override public void onClick(View v) {
                    List<String> now = tasks();
                    now.set(at, (now.get(at).startsWith("+") ? "-" : "+") + now.get(at).substring(1));
                    save(now);
                    fill(c);
                }
            });
            line.setOnLongClickListener(new View.OnLongClickListener() {
                @Override public boolean onLongClick(View v) {
                    List<String> now = tasks();
                    now.remove(at);
                    save(now);
                    fill(c);
                    return true;
                }
            });
            c.addView(line);
        }
        TextView add = text(tasks.isEmpty() ? "+  Add a task" : "+  Add   \u00b7   hold a task to delete it", 13, 0xff9aa3bd, medium);
        add.setPadding(0, dp(8), 0, 0);
        add.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                ask("New task", "", false, new Said() {
                    @Override public void it(String s) {
                        if (s.length() == 0) return;
                        List<String> now = tasks();
                        now.add("-" + s.replace('\n', ' '));
                        save(now);
                        fill(c);
                    }
                });
            }
        });
        c.addView(add);
    }

    View note() {
        LinearLayout c = card();
        c.addView(text("Note", 15, accent, bold));
        final TextView body = text("", 15, 0xfff3f4ff, medium);
        body.setPadding(0, dp(6), 0, 0);
        noteText(body);
        c.addView(body);
        c.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                ask("Note", prefs.getString("note", ""), true, new Said() {
                    @Override public void it(String s) {
                        prefs.edit().putString("note", s).apply();
                        noteText(body);
                    }
                });
            }
        });
        return c;
    }

    private void noteText(TextView body) {
        String s = prefs.getString("note", "");
        body.setText(s.length() == 0 ? "Tap to write something" : s);
        body.setAlpha(s.length() == 0 ? 0.6f : 1f);
    }

    private interface Said { void it(String s); }

    private void ask(String title, String now, boolean lines, final Said then) {
        final EditText e = new EditText(home);
        e.setText(now);
        e.setSingleLine(!lines);
        e.setSelection(e.length());
        new AlertDialog.Builder(home).setTitle(title).setView(e)
            .setPositiveButton("Save", new DialogInterface.OnClickListener() {
                @Override public void onClick(DialogInterface d, int w) { then.it(e.getText().toString().trim()); }
            }).setNegativeButton("Cancel", null).show();
    }

    View month() {
        LinearLayout c = card();
        Calendar now = Calendar.getInstance();
        int today = now.get(Calendar.DAY_OF_MONTH);
        c.addView(text(now.getDisplayName(Calendar.MONTH, Calendar.LONG, Locale.getDefault()) + " " + now.get(Calendar.YEAR), 15, accent, bold));
        GridLayout grid = new GridLayout(home);
        grid.setColumnCount(7);
        grid.setPadding(0, dp(8), 0, 0);
        int cell = (home.getResources().getDisplayMetrics().widthPixels - dp(60)) / 7;
        for (String d : new String[]{"M", "T", "W", "T", "F", "S", "S"}) day(grid, d, 0xff9aa3bd, false, cell);
        Calendar first = (Calendar) now.clone();
        first.set(Calendar.DAY_OF_MONTH, 1);
        for (int i = (first.get(Calendar.DAY_OF_WEEK) + 5) % 7; i > 0; i--) day(grid, "", 0, false, cell);
        for (int d = 1; d <= now.getActualMaximum(Calendar.DAY_OF_MONTH); d++)
            day(grid, Integer.toString(d), d == today ? 0xff141826 : 0xfff3f4ff, d == today, cell);
        c.addView(grid);
        c.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { open(Intent.makeMainSelectorActivity(Intent.ACTION_MAIN, Intent.CATEGORY_APP_CALENDAR)); }
        });
        return c;
    }

    private void day(GridLayout grid, String s, int colour, boolean mark, int cell) {
        TextView t = text(s, 13, colour, mark ? bold : medium);
        t.setGravity(Gravity.CENTER);
        if (mark) t.setBackground(box(accent, 13));
        GridLayout.LayoutParams p = new GridLayout.LayoutParams();
        p.width = cell;
        p.height = dp(27);
        grid.addView(t, p);
    }
}
