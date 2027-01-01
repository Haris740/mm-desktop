package in.mm.launcher;


import android.media.AudioManager;
import java.io.ByteArrayOutputStream;
import java.io.OutputStream;

import android.util.TypedValue;

import android.app.AlarmManager;

import android.app.WallpaperInfo;

import java.io.File;
import java.io.FileOutputStream;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.WallpaperManager;
import android.content.*;
import android.content.pm.*;
import android.content.res.Resources;
import android.graphics.*;
import android.graphics.drawable.*;
import android.net.Uri;
import android.os.*;
import android.provider.MediaStore;
import android.provider.Settings;
import android.text.*;
import android.view.*;
import android.view.inputmethod.*;
import android.widget.*;
import java.io.IOException;
import java.io.InputStream;
import java.util.*;

/* MM Launcher: a flat, quiet home screen. No internet access. */
public class Home extends Activity {
    static final int BG = 0xff141826, CARD = 0xff1f2435, LINE = 0x24ffffff, TEXT = 0xfff3f4ff, DIM = 0xff9aa3bd;
    /* "Follow the sky" first, then fixed colours. */
    static final int[] ACCENTS = {0, 0xff7fd8d0, 0xff8b9cff, 0xffff9e7a, 0xff8fd98a, 0xffb8c2d6};
    static final String[] ACCENT_NAMES = {"Follow the time of day", "Teal", "Blue", "Orange", "Green", "Grey"};
    static final String[] SKY = {"night", "sunrise", "day", "sunset"};
    static final int[] SKY_ACCENT = {0xff9db4ff, 0xffffc27a, 0xff8ff0c0, 0xffff9ec0};
    static final int DOCK = 5, MOST = 13;

    static class App {
        String label, key;
        ComponentName name;
        Drawable icon;
        UserHandle user;
        boolean other;   /* a cloned app or a work profile app */
    }

    private final List<App> apps = new ArrayList<App>(), shown = new ArrayList<App>();
    private SharedPreferences prefs;
    private FrameLayout root;
    private LinearLayout home, drawer, dock;
    private GridLayout pinned;
    private ImageView paper;
    private View shade;
    private Typeface medium, bold;
    private Bitmap art;
    private Widgets widgets;
    private Locker locker;
    private AlertDialog vault;
    private Pager pager;
    private TextView hello, powerNote, spaceNote;
    private Ring power1, space;
    private int charge;
    private boolean plugged;
    private static final int SAVE = 80, LOAD = 81;
    private View panel;
    private GridView list;
    private boolean listAtTop, scrollsUp, scrollsDown;
    private TextView alarm, zone;
    private LinearLayout extras, chips;
    private MusicCard music;
    private String chip = "";
    private final Map<String, String> kinds = new HashMap<String, String>();
    private float touchX, touchY;
    private int sky = -1;
    private EditText search;
    private TextView battery;
    private BaseAdapter adapter;
    private int accent;
    private boolean stale = true;
    private float downX, downY;

    private final BroadcastReceiver packages = new BroadcastReceiver() {
        @Override public void onReceive(Context c, Intent i) { stale = true; refresh(); }
    };
    private final BroadcastReceiver power = new BroadcastReceiver() {
        @Override public void onReceive(Context c, Intent i) {
            int level = i.getIntExtra(BatteryManager.EXTRA_LEVEL, -1), scale = i.getIntExtra(BatteryManager.EXTRA_SCALE, 100);
            boolean charging = i.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) != 0;
            checkSky();
            if (level >= 0) {
                charge = level * 100 / Math.max(1, scale);
                plugged = charging;
                today();
            }
            if (level >= 0) battery.setText("Battery " + (level * 100 / Math.max(1, scale)) + "%" + (charging ? " · charging" : ""));
        }
    };

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        prefs = getSharedPreferences("mm", MODE_PRIVATE);
        medium = Typeface.createFromAsset(getAssets(), "Quicksand-Medium.ttf");
        bold = Typeface.createFromAsset(getAssets(), "Quicksand-Bold.ttf");
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
        sky = skyNow();
        widgets = new Widgets(this, prefs);
        locker = new Locker(this);
        build();
        IntentFilter f = new IntentFilter();
        f.addAction(Intent.ACTION_PACKAGE_ADDED);
        f.addAction(Intent.ACTION_PACKAGE_REMOVED);
        f.addAction(Intent.ACTION_PACKAGE_CHANGED);
        f.addDataScheme("package");
        registerReceiver(packages, f);
    }

    @Override protected void onDestroy() { unregisterReceiver(packages); super.onDestroy(); }

    /* Battery is only watched while the home screen is on show. */
    @Override protected void onStart() {
        super.onStart();
        widgets.start();
        if (art == null && background().equals("island")) { art = island(); paper.setImageBitmap(art); }
        registerReceiver(power, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
    }

    @Override protected void onStop() {
        unregisterReceiver(power);
        widgets.stop();
        if (music != null) music.show(false);
        locker.stop();
        if (vault != null) { vault.dismiss(); vault = null; }
        paper.setImageDrawable(null);
        art = null;
        /* drawer icons come back from the cache when they're next shown */
        for (App a : apps) a.icon = null;
        super.onStop();
    }

    @Override protected void onResume() {
        super.onResume();
        getWindow().getDecorView().postDelayed(new Runnable() {
            @Override public void run() {
                if (Gestures.isHome(Home.this)) Gestures.buttons(Home.this, Gestures.running);
            }
        }, 1500);
        checkSky();
        showAlarm();
        showAlarm();
        today();
        if (music != null) music.show(pager.page == 1);
        if (musicOn() && art != null) redraw();
        refresh();
        lockScreen(false);
        if (!prefs.contains("lock")) askFirstLock();
    }

    @Override protected void onNewIntent(Intent i) { super.onNewIntent(i); closePanel(); closeDrawer(); pager.go(0, false); }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        if (request == Locker.PIN) locker.result(result);
        else if (request == SAVE || request == LOAD) {
            if (result != RESULT_OK || data == null || data.getData() == null) return;
            if (request == SAVE) saveTo(data.getData()); else loadFrom(data.getData());
        } else widgets.result(request, result);
    }

    @Override public void onBackPressed() {
        if (panel != null) closePanel();
        else if (drawer.getVisibility() == View.VISIBLE) closeDrawer();
        else pager.go(0, true);
    }

    private int dp(int v) { return Math.round(v * getResources().getDisplayMetrics().density); }

    private GradientDrawable box(int colour, int radius, int line) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(colour);
        g.setCornerRadius(dp(radius));
        if (line != 0) g.setStroke(dp(1), line);
        return g;
    }

    private TextView text(String s, int sp, int colour) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(sp);
        t.setTextColor(colour);
        t.setTypeface(medium);
        return t;
    }

    private static LinearLayout.LayoutParams row(int w, int h, float weight) { return new LinearLayout.LayoutParams(w, h, weight); }

    /* Same island as the PC: night, sunrise, day and sunset. */
    private static int skyNow() {
        Calendar c = Calendar.getInstance();
        int m = c.get(Calendar.HOUR_OF_DAY) * 60 + c.get(Calendar.MINUTE);
        if (m < 345 || m >= 1140) return 0;
        if (m < 450) return 1;
        if (m < 1035) return 2;
        return 3;
    }

    private void checkSky() {
        if (skyNow() == sky) return;
        sky = skyNow();
        redraw();
        lockScreen(false);
    }

    private String background() { return musicOn() ? "phone" : prefs.getString("background", prefs.getBoolean("wallpaper", false) ? "phone" : "island"); }

    private Bitmap island() {
        BitmapFactory.Options o = new BitmapFactory.Options();
        o.inPreferredConfig = Bitmap.Config.RGB_565;
        /* decoded at no more than 720 wide: the art is soft, and this is under half the memory */
        int wide = Math.min(720, getResources().getDisplayMetrics().widthPixels);
        o.inScaled = true;
        o.inDensity = 1080;
        o.inTargetDensity = wide;
        try {
            InputStream in = getAssets().open(SKY[sky] + ".jpg");
            try { return BitmapFactory.decodeStream(in, null, o); }
            finally { in.close(); }
        } catch (IOException e) { return null; }
    }

    private TextClock clock(String twelve, String day, int sp, int colour, Typeface face) {
        TextClock c = new TextClock(this);
        c.setFormat12Hour(twelve);
        c.setFormat24Hour(day);
        c.setTextSize(sp);
        c.setTextColor(colour);
        c.setTypeface(face);
        c.setShadowLayer(dp(3), 0, dp(2), 0x66000000);
        return c;
    }

    private void build() {
        accent = prefs.getInt("accent", 0);
        if (accent == 0) accent = SKY_ACCENT[sky];
        int match = ViewGroup.LayoutParams.MATCH_PARENT, wrap = ViewGroup.LayoutParams.WRAP_CONTENT;
        String back = background();
        root = new FrameLayout(this);
        root.setBackgroundColor(back.equals("phone") ? 0x33141826 : BG);

        paper = new ImageView(this);
        paper.setScaleType(ImageView.ScaleType.CENTER_CROP);
        art = back.equals("island") ? island() : null;
        paper.setImageBitmap(art);
        root.addView(paper, new FrameLayout.LayoutParams(match, match));

        shade = new View(this);
        shade.setBackgroundColor(0xe6141826);
        shade.setVisibility(View.GONE);
        root.addView(shade, new FrameLayout.LayoutParams(match, match));

        home = new LinearLayout(this);
        home.setOrientation(LinearLayout.VERTICAL);
        home.setPadding(dp(14), dp(44), dp(14), dp(12));

        LinearLayout time = new LinearLayout(this);
        time.setGravity(Gravity.CENTER_HORIZONTAL);
        time.setBaselineAligned(true);
        TextClock big = clock("hh:mm", "HH:mm", 86, TEXT, medium);
        big.setIncludeFontPadding(false);
        time.addView(big, row(wrap, wrap, 0));
        TextClock half = clock(" a", "", 24, accent, bold);
        time.addView(half, row(wrap, wrap, 0));
        time.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { open(new Intent("android.intent.action.SHOW_ALARMS")); }
        });
        big.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { open(new Intent("android.intent.action.SHOW_ALARMS")); }
        });
        home.addView(time, row(match, wrap, 0));

        TextClock date = clock("EEEE, d MMMM", "EEEE, d MMMM", 20, accent, medium);
        date.setGravity(Gravity.CENTER);
        date.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                open(Intent.makeMainSelectorActivity(Intent.ACTION_MAIN, Intent.CATEGORY_APP_CALENDAR));
            }
        });
        home.addView(date, row(match, wrap, 0));

        battery = text("", 13, 0xccf3f4ff);
        battery.setGravity(Gravity.CENTER);
        battery.setPadding(0, dp(4), 0, 0);
        battery.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { open(new Intent(Intent.ACTION_POWER_USAGE_SUMMARY)); }
        });
        home.addView(battery, row(match, wrap, 0));

        alarm = text("", 13, 0xccf3f4ff);
        alarm.setGravity(Gravity.CENTER);
        alarm.setPadding(0, dp(2), 0, 0);
        home.addView(alarm, row(match, wrap, 0));
        showAlarm();

        home.addView(new View(this), row(match, 0, 1));

        pinned = new GridLayout(this);
        pinned.setColumnCount(columns());
        home.addView(pinned, row(match, wrap, 0));

        dock = new LinearLayout(this);
        dock.setBackground(box(0xb3141826, 18, LINE));
        dock.setPadding(dp(6), dp(10), dp(6), dp(10));
        LinearLayout.LayoutParams d = row(match, wrap, 0);
        d.topMargin = dp(6);
        home.addView(dock, d);

        TextView pill = text("Search apps", 15, 0xffc5cbe0);
        pill.setBackground(box(0x99141826, 14, LINE));
        pill.setPadding(dp(18), dp(12), dp(18), dp(12));
        pill.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { openDrawer(true); }
        });
        LinearLayout.LayoutParams p = row(match, wrap, 0);
        p.topMargin = dp(10);
        home.addView(pill, p);
        final GestureDetector taps = new GestureDetector(this, new GestureDetector.SimpleOnGestureListener() {
            @Override public boolean onDoubleTap(MotionEvent e) {
                if (!Gestures.lock()) Toast.makeText(Home.this, "Turn on MM gestures to lock with a double tap", Toast.LENGTH_SHORT).show();
                return true;
            }
        });
        home.setOnTouchListener(new View.OnTouchListener() {
            @Override public boolean onTouch(View v, MotionEvent e) { taps.onTouchEvent(e); return false; }
        });
        home.setOnLongClickListener(new View.OnLongClickListener() {
            @Override public boolean onLongClick(View v) { menu(); return true; }
        });

        drawer = new LinearLayout(this);
        drawer.setOrientation(LinearLayout.VERTICAL);
        drawer.setPadding(dp(14), dp(14), dp(14), 0);
        drawer.setVisibility(View.GONE);

        search = new EditText(this);
        search.setHint("Search apps");
        search.setHintTextColor(DIM);
        search.setTextColor(TEXT);
        search.setSingleLine(true);
        search.setBackground(box(CARD, 10, LINE));
        search.setPadding(dp(16), dp(12), dp(16), dp(12));
        search.setImeOptions(EditorInfo.IME_ACTION_GO);
        search.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int a, int b, int c) {}
            @Override public void onTextChanged(CharSequence s, int a, int b, int c) { filter(); }
            @Override public void afterTextChanged(Editable e) {}
        });
        search.setOnEditorActionListener(new TextView.OnEditorActionListener() {
            @Override public boolean onEditorAction(TextView v, int action, KeyEvent e) {
                if (!shown.isEmpty() && search.length() > 0) launch(shown.get(0));
                else webSearch();
                return true;
            }
        });
        drawer.addView(search, row(match, wrap, 0));

        extras = new LinearLayout(this);
        extras.setOrientation(LinearLayout.VERTICAL);
        drawer.addView(extras, row(match, wrap, 0));

        HorizontalScrollView strip = new HorizontalScrollView(this);
        strip.setHorizontalScrollBarEnabled(false);
        chips = new LinearLayout(this);
        chips.setPadding(0, dp(10), 0, 0);
        strip.addView(chips);
        drawer.addView(strip, row(match, wrap, 0));

        list = new GridView(this);
        list.setNumColumns(columns());
        list.setVerticalSpacing(dp(6));
        list.setSelector(box(0x22ffffff, 12, 0));
        list.setClipToPadding(false);
        list.setPadding(0, dp(12), 0, dp(20));
        adapter = new BaseAdapter() {
            @Override public int getCount() { return shown.size(); }
            @Override public Object getItem(int i) { return shown.get(i); }
            @Override public long getItemId(int i) { return i; }
            @Override public View getView(int i, View old, ViewGroup parent) {
                LinearLayout tile = (LinearLayout) old;
                if (tile == null) tile = tile();
                App a = shown.get(i);
                ((ImageView) tile.getChildAt(0)).setImageDrawable(icon(a));
                ((TextView) tile.getChildAt(1)).setText(a.label);
                return tile;
            }
        };
        list.setAdapter(adapter);
        list.setOnItemClickListener(new AdapterView.OnItemClickListener() {
            @Override public void onItemClick(AdapterView<?> l, View v, int i, long id) { launch(shown.get(i)); }
        });
        list.setOnItemLongClickListener(new AdapterView.OnItemLongClickListener() {
            @Override public boolean onItemLongClick(AdapterView<?> l, View v, int i, long id) {
                final App a = shown.get(i);
                lift(v, new Carried(a.key, new Runnable() { @Override public void run() { options(a); } }, true));
                return true;
            }
        });
        list.setOnScrollListener(new AbsListView.OnScrollListener() {
            @Override public void onScrollStateChanged(AbsListView v, int s) { if (s == SCROLL_STATE_TOUCH_SCROLL) keyboard(false); }
            @Override public void onScroll(AbsListView v, int a, int b, int c) {}
        });
        drawer.addView(list, row(match, 0, 1));

        FrameLayout content = new FrameLayout(this);
        content.setFitsSystemWindows(true);
        pager = new Pager(this, home, todayPage(), pager == null ? 0 : pager.page, new Pager.Turned() {
            @Override public void to(int page) {
                if (page == 1) today();
                if (music != null) music.show(page == 1);
            }
        });
        content.addView(pager, new FrameLayout.LayoutParams(match, match));
        content.addView(drawer, new FrameLayout.LayoutParams(match, match));
        root.addView(content, new FrameLayout.LayoutParams(match, match));
        zone = text("\u2715  Remove from home", 15, TEXT);
        zone.setGravity(Gravity.CENTER);
        zone.setBackground(box(0xee8a2d45, 18, LINE));
        zone.setVisibility(View.GONE);
        FrameLayout.LayoutParams z = new FrameLayout.LayoutParams(match, dp(56));
        z.setMargins(dp(20), dp(44), dp(20), 0);
        root.addView(zone, z);
        root.setOnDragListener(dragging);
        widgets.lifted = new Widgets.Lifted() {
            @Override public void up(final Widgets.Held v) {
                Carried c = new Carried("", new Runnable() { @Override public void run() { widgets.options(v.id); } }, false);
                c.widget = v.id;
                lift(v, c);
            }
        };
        setContentView(root);
        if (panel != null) menu();
    }

    private View todayPage() {
        ScrollView page = new ScrollView(this);
        page.setVerticalScrollBarEnabled(false);
        page.setBackgroundColor(0x99101321);
        LinearLayout all = new LinearLayout(this);
        all.setOrientation(LinearLayout.VERTICAL);
        all.setPadding(dp(14), dp(44), dp(14), dp(20));
        page.addView(all);
        int match = ViewGroup.LayoutParams.MATCH_PARENT, wrap = ViewGroup.LayoutParams.WRAP_CONTENT;

        hello = text("", 30, accent);
        hello.setTypeface(bold);
        all.addView(hello);
        all.addView(clock("EEEE, d MMMM", "EEEE, d MMMM", 15, 0xffc5cbe0, medium));

        Cards mine = new Cards(this, prefs, medium, bold, accent);
        String on = cards();
        power1 = space = null;
        music = null;
        if (on.contains("rings")) {
        LinearLayout pair = new LinearLayout(this);
        power1 = new Ring(this, bold, accent);
        space = new Ring(this, bold, 0xff7fd8d0);
        powerNote = text("Battery", 13, DIM);
        spaceNote = text("Storage", 13, DIM);
        pair.addView(meter(power1, powerNote, new Intent(Intent.ACTION_POWER_USAGE_SUMMARY)), row(0, wrap, 1));
        View gap = new View(this);
        pair.addView(gap, row(dp(12), 1, 0));
        pair.addView(meter(space, spaceNote, new Intent(Settings.ACTION_INTERNAL_STORAGE_SETTINGS)), row(0, wrap, 1));
        LinearLayout.LayoutParams two = row(match, wrap, 0);
        two.topMargin = dp(16);
        all.addView(pair, two);

        }
        if (on.contains("music")) {
            music = new MusicCard(this, accent);
            add(all, music.view(medium, bold));
        }
        if (on.contains("quick")) add(all, mine.quick());
        if (on.contains("todo")) add(all, mine.todo());
        if (on.contains("calendar")) add(all, mine.month());
        if (on.contains("note")) add(all, mine.note());

        all.addView(widgets.view(), row(match, wrap, 0));

        TextView add = text("+  Add a widget", 15, accent);
        add.setGravity(Gravity.CENTER);
        add.setPadding(0, dp(18), 0, dp(18));
        GradientDrawable dashed = box(0x331f2435, 22, 0);
        dashed.setStroke(dp(1), 0x66ffffff, dp(7), dp(5));
        add.setBackground(dashed);
        add.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { widgets.add(); }
        });
        LinearLayout.LayoutParams a = row(match, wrap, 0);
        a.topMargin = dp(12);
        all.addView(add, a);
        today();
        return page;
    }

    private void add(LinearLayout all, View card) {
        LinearLayout.LayoutParams p = row(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, 0);
        p.topMargin = dp(12);
        all.addView(card, p);
    }

    private String cards() { return prefs.getString("cards", "rings,music,quick,todo,calendar,note"); }

    private void chooseCards() {
        final String[] keys = {"rings", "music", "quick", "todo", "calendar", "note"};
        final String[] names = {"Battery and storage", "Music player", "Quick buttons", "To-do list", "Month calendar", "Note"};
        final boolean[] on = new boolean[keys.length];
        for (int i = 0; i < keys.length; i++) on[i] = cards().contains(keys[i]);
        new AlertDialog.Builder(this).setTitle("Cards on the widget screen")
            .setMultiChoiceItems(names, on, new DialogInterface.OnMultiChoiceClickListener() {
                @Override public void onClick(DialogInterface d, int i, boolean checked) { on[i] = checked; }
            }).setPositiveButton("Done", new DialogInterface.OnClickListener() {
                @Override public void onClick(DialogInterface d, int w) {
                    String out = "";
                    for (int i = 0; i < keys.length; i++) if (on[i]) out += keys[i] + ",";
                    prefs.edit().putString("cards", out).apply();
                    redraw();
                }
            }).show();
    }

    private View meter(Ring ring, TextView note, final Intent opens) {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setGravity(Gravity.CENTER_HORIZONTAL);
        card.setBackground(box(0xcc1f2435, 22, LINE));
        card.setPadding(dp(8), dp(12), dp(8), dp(12));
        card.addView(ring, row(dp(96), dp(96), 0));
        note.setGravity(Gravity.CENTER);
        note.setPadding(0, dp(6), 0, 0);
        card.addView(note);
        card.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { open(opens); }
        });
        return card;
    }

    /* Fresh numbers for the widget screen. */
    private void today() {
        if (hello == null) return;
        int hour = Calendar.getInstance().get(Calendar.HOUR_OF_DAY);
        String name = prefs.getString("name", "");
        hello.setText((hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening")
                + (name.length() > 0 ? ", " + name : ""));
        if (power1 == null) return;
        power1.set(charge / 100f, charge + "%");
        powerNote.setText(plugged ? "Charging" : "Battery");
        StatFs disk = new StatFs(Environment.getDataDirectory().getPath());
        long free = disk.getAvailableBytes(), total = disk.getTotalBytes();
        space.set(1 - (float) free / total, Math.round(free / 1e9) + " GB");
        spaceNote.setText("Storage free");
    }

    private void showAlarm() {
        AlarmManager.AlarmClockInfo next = ((AlarmManager) getSystemService(ALARM_SERVICE)).getNextAlarmClock();
        /* only an alarm due within a day is worth a line */
        boolean soon = next != null && next.getTriggerTime() - System.currentTimeMillis() < 86400000L;
        alarm.setVisibility(soon ? View.VISIBLE : View.GONE);
        if (soon) alarm.setText("Alarm " + android.text.format.DateFormat.getTimeFormat(this).format(new Date(next.getTriggerTime())));
    }

    private void notifications() {
        if (Gestures.notifications()) return;
        try {
            Class.forName("android.app.StatusBarManager").getMethod("expandNotificationsPanel")
                    .invoke(getSystemService("statusbar"));
        } catch (Exception e) { Toast.makeText(this, "This phone didn't open the notifications", Toast.LENGTH_SHORT).show(); }
    }

    private LinearLayout tile() {
        LinearLayout tile = new LinearLayout(this);
        tile.setOrientation(LinearLayout.VERTICAL);
        tile.setGravity(Gravity.CENTER_HORIZONTAL);
        tile.setPadding(0, dp(8), 0, dp(8));
        tile.addView(new ImageView(this), row(iconSize(), iconSize(), 0));
        TextView name = text("", 12, TEXT);
        name.setSingleLine(true);
        name.setEllipsize(TextUtils.TruncateAt.END);
        name.setGravity(Gravity.CENTER);
        name.setPadding(dp(3), dp(5), dp(3), 0);
        name.setShadowLayer(dp(2), 0, dp(1), 0xaa000000);
        tile.addView(name, row(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, 0));
        return tile;
    }

    /* Swipe up on the home screen for every app, down for notifications. */
    @Override public boolean dispatchTouchEvent(MotionEvent e) {
        touchX = e.getRawX();
        touchY = e.getRawY();
        if (panel != null || (drawer.getVisibility() != View.VISIBLE && pager.page != 0)) return super.dispatchTouchEvent(e);
        if (e.getActionMasked() == MotionEvent.ACTION_DOWN) {
            downX = e.getX();
            downY = e.getY();
            listAtTop = list.getChildCount() == 0 || (list.getFirstVisiblePosition() == 0
                    && list.getChildAt(0).getTop() >= list.getPaddingTop());
        }
        if (e.getActionMasked() == MotionEvent.ACTION_DOWN) {
            scrollsUp = drawer.getVisibility() != View.VISIBLE && scrolls(root, e.getRawX(), e.getRawY(), 1);
            scrollsDown = drawer.getVisibility() != View.VISIBLE && scrolls(root, e.getRawX(), e.getRawY(), -1);
        }
        if (e.getActionMasked() == MotionEvent.ACTION_UP && (e.getY() < downY ? scrollsUp : scrollsDown))
            return super.dispatchTouchEvent(e);
        if (e.getActionMasked() == MotionEvent.ACTION_UP && drawer.getVisibility() == View.VISIBLE && listAtTop
                && e.getY() - downY > dp(90) && Math.abs(e.getX() - downX) < e.getY() - downY) {
            MotionEvent cancel = MotionEvent.obtain(e);
            cancel.setAction(MotionEvent.ACTION_CANCEL);
            super.dispatchTouchEvent(cancel);
            cancel.recycle();
            closeDrawer();
            return true;
        }
        if (e.getActionMasked() == MotionEvent.ACTION_UP && drawer.getVisibility() != View.VISIBLE
                && downY - e.getY() > dp(90) && Math.abs(e.getX() - downX) < downY - e.getY()) {
            MotionEvent cancel = MotionEvent.obtain(e);
            cancel.setAction(MotionEvent.ACTION_CANCEL);
            super.dispatchTouchEvent(cancel);
            cancel.recycle();
            openDrawer(false);
            return true;
        }
        if (e.getActionMasked() == MotionEvent.ACTION_UP && drawer.getVisibility() != View.VISIBLE
                && e.getY() - downY > dp(70) && Math.abs(e.getX() - downX) < e.getY() - downY) {
            MotionEvent cancel = MotionEvent.obtain(e);
            cancel.setAction(MotionEvent.ACTION_CANCEL);
            super.dispatchTouchEvent(cancel);
            cancel.recycle();
            notifications();
            return true;
        }
        return super.dispatchTouchEvent(e);
    }

    private boolean scrolls(View v, float x, float y, int direction) {
        int[] at = new int[2];
        v.getLocationOnScreen(at);
        if (v.getVisibility() != View.VISIBLE || x < at[0] || y < at[1] || x > at[0] + v.getWidth() || y > at[1] + v.getHeight())
            return false;
        if (v.canScrollVertically(direction)) return true;
        if (v instanceof ViewGroup)
            for (int i = 0; i < ((ViewGroup) v).getChildCount(); i++)
                if (scrolls(((ViewGroup) v).getChildAt(i), x, y, direction)) return true;
        return false;
    }

    private void keyboard(boolean on) {
        InputMethodManager k = (InputMethodManager) getSystemService(INPUT_METHOD_SERVICE);
        if (on) { search.requestFocus(); k.showSoftInput(search, 0); }
        else k.hideSoftInputFromWindow(search.getWindowToken(), 0);
    }

    private void openDrawer(boolean type) {
        search.setText("");
        drawer.setVisibility(View.VISIBLE);
        pager.setVisibility(View.GONE);
        shade.setVisibility(View.VISIBLE);
        if (type) search.post(new Runnable() { @Override public void run() { keyboard(true); } });
    }

    private void closeDrawer() {
        if (drawer.getVisibility() != View.VISIBLE) return;
        keyboard(false);
        drawer.setVisibility(View.GONE);
        pager.setVisibility(View.VISIBLE);
        shade.setVisibility(View.GONE);
    }

    private void refresh() {
        if (stale) {
            stale = false;
            PackageManager pm = getPackageManager();
            Set<String> seen = new HashSet<String>();
            apps.clear();
            LauncherApps all = (LauncherApps) getSystemService(LAUNCHER_APPS_SERVICE);
            UserManager users = (UserManager) getSystemService(USER_SERVICE);
            UserHandle me = android.os.Process.myUserHandle();
            for (UserHandle user : users.getUserProfiles()) {
                for (LauncherActivityInfo r : all.getActivityList(null, user)) {
                    App a = new App();
                    a.name = r.getComponentName();
                    if (a.name.getPackageName().equals(getPackageName())) continue;
                    a.user = user;
                    a.other = !user.equals(me);
                    a.label = r.getLabel().toString() + (a.other ? " (2)" : "");
                    a.key = a.name.flattenToString() + (a.other ? "#" + users.getSerialNumberForUser(user) : "");
                    /* one line for each name within an app */
                    if (seen.add(a.name.getPackageName() + "\n" + a.label)) apps.add(a);
                }
            }
            Collections.sort(apps, new Comparator<App>() {
                @Override public int compare(App a, App b) { return a.label.compareToIgnoreCase(b.label); }
            });
            if (!prefs.contains("pins")) firstPins();
            filter();
        }
        showPins();
    }

    private String iconStyle() { return prefs.getString("icons", "theme"); }

    private Drawable icon(App a) {
        if (a.icon == null) {
            PackageManager pm = getPackageManager();
            try {
                String style = iconStyle();
                if (style.equals("phone")) a.icon = pm.getActivityIcon(a.name);
                else a.icon = cachedIcon(a, style);
            } catch (Exception e) {
                try { a.icon = pm.getActivityIcon(a.name); }
                catch (PackageManager.NameNotFoundException gone) { a.icon = pm.getDefaultActivityIcon(); }
            }
        }
        return a.icon;
    }

    private Drawable cachedIcon(App a, String style) throws Exception {
        long changed = getPackageManager().getPackageInfo(a.name.getPackageName(), 0).lastUpdateTime;
        File dir = new File(getCacheDir(), "icons");
        File file = new File(dir, Integer.toHexString((a.key + "|" + style + "|" + accent + "|" + dp(54) + "|" + changed).hashCode()) + ".png");
        Bitmap saved = file.exists() ? BitmapFactory.decodeFile(file.getPath()) : null;
        if (saved != null) return new BitmapDrawable(getResources(), saved);
        Drawable own = ownIcon(a);
        Bitmap made = style.equals("app") ? draw(own, dp(54)) : ((BitmapDrawable) themed(own)).getBitmap();
        dir.mkdirs();
        try {
            FileOutputStream out = new FileOutputStream(file);
            try { made.compress(Bitmap.CompressFormat.PNG, 100, out); }
            finally { out.close(); }
        } catch (IOException full) { file.delete(); }
        return new BitmapDrawable(getResources(), made);
    }

    /* Read the icon from the app itself, so the phone's icon theme isn't applied to it. */
    private Drawable ownIcon(App a) throws PackageManager.NameNotFoundException {
        PackageManager pm = getPackageManager();
        ActivityInfo info = pm.getActivityInfo(a.name, 0);
        Resources res = pm.getResourcesForApplication(info.applicationInfo);
        return res.getDrawableForDensity(info.getIconResource(), 480, null);
    }

    private static Bitmap draw(Drawable d, int size) {
        Bitmap b = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888);
        d.setBounds(0, 0, size, size);
        d.draw(new Canvas(b));
        return b;
    }

    /* One dark tile and one colour for every app. */
    private Drawable themed(Drawable own) {
        int size = dp(54), inner = size * 78 / 100;
        Bitmap mono = monochrome(own, inner);
        if (mono == null) {
            Bitmap from = draw(own, inner);
            int[] px = new int[inner * inner];
            from.getPixels(px, 0, inner, 0, 0, inner, inner);
            mono = Bitmap.createBitmap(Glyph.make(px, inner, accent), inner, inner, Bitmap.Config.ARGB_8888);
        }
        Bitmap tile = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888);
        Canvas c = new Canvas(tile);
        Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        RectF r = new RectF(0.5f, 0.5f, size - 0.5f, size - 0.5f);
        p.setColor(0xe6161c2e);
        c.drawRoundRect(r, size * 0.3f, size * 0.3f, p);
        p.setStyle(Paint.Style.STROKE);
        p.setColor(0x33ffffff);
        c.drawRoundRect(r, size * 0.3f, size * 0.3f, p);
        c.drawBitmap(mono, (size - inner) / 2f, (size - inner) / 2f, new Paint(Paint.FILTER_BITMAP_FLAG));
        return new BitmapDrawable(getResources(), tile);
    }

    /* Android 13 apps may ship a one-colour symbol; use it when there is one. */
    private Bitmap monochrome(Drawable own, int size) {
        try {
            Drawable m = (Drawable) own.getClass().getMethod("getMonochrome").invoke(own);
            if (m == null) return null;
            m = m.mutate();
            m.setColorFilter(accent, PorterDuff.Mode.SRC_IN);
            Bitmap b = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888);
            /* layers are 108 units across, of which the middle 72 show */
            m.setBounds(-size / 4, -size / 4, size + size / 4, size + size / 4);
            m.draw(new Canvas(b));
            return b;
        } catch (Exception e) {
            return null;
        }
    }

    private void askIcons() {
        final String[] names = {"Match the theme", "Each app's own colours", "As my phone shows them"};
        new AlertDialog.Builder(this).setTitle("Icons")
            .setItems(names, new DialogInterface.OnClickListener() {
                @Override public void onClick(DialogInterface d, int i) {
                    prefs.edit().putString("icons", new String[]{"theme", "app", "phone"}[i]).apply();
                    redraw();
                }
            }).show();
    }

    private void filter() {
        String q = search.getText().toString().trim().toLowerCase(Locale.getDefault());
        shown.clear();
        List<App> inside = new ArrayList<App>();
        Set<String> hidden = hidden(), secret = secret();
        if (chip.startsWith("#") && !prefs.contains("group_" + chip.substring(1))) chip = "";
        List<String> mine = chip.startsWith("#") ? groupLines(chip.substring(1)) : new ArrayList<String>();
        for (App a : apps) {
            if (hidden.contains(a.key) || secret.contains(a.key)) continue;
            if (q.length() == 0 && !inChip(a, mine)) continue;
            String l = a.label.toLowerCase(Locale.getDefault());
            if (l.startsWith(q)) shown.add(a);
            else if (l.contains(q)) inside.add(a);
        }
        shown.addAll(inside);
        adapter.notifyDataSetChanged();
        showExtras(q);
        showChips();
    }

    private void extra(String label, int colour, final Runnable act) {
        TextView t = text(label, 15, colour);
        t.setPadding(dp(14), dp(10), dp(14), dp(10));
        t.setBackground(box(CARD, 10, LINE));
        t.setSingleLine(true);
        t.setEllipsize(TextUtils.TruncateAt.END);
        t.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { act.run(); }
        });
        LinearLayout.LayoutParams p = row(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, 0);
        p.topMargin = dp(6);
        extras.addView(t, p);
    }

    /* A sum, contacts and settings pages, then the web. */
    private void showExtras(String q) {
        if (extras == null) return;
        extras.removeAllViews();
        if (q.length() == 0) return;
        final String sum = Finds.sum(q);
        if (sum != null) extra("= " + sum, accent, new Runnable() {
            @Override public void run() {
                ((android.content.ClipboardManager) getSystemService(CLIPBOARD_SERVICE)).setPrimaryClip(ClipData.newPlainText("sum", sum));
                Toast.makeText(Home.this, "Copied", Toast.LENGTH_SHORT).show();
            }
        });
        List<Finds.Found> found = new ArrayList<Finds.Found>();
        if (canContacts()) found.addAll(Finds.contacts(this, q));
        found.addAll(Finds.settings(q));
        for (final Finds.Found f : found) extra(f.label, TEXT, new Runnable() {
            @Override public void run() {
                keyboard(false);
                open(f.contact != null ? new Intent(Intent.ACTION_VIEW, f.contact) : new Intent(f.action));
                closeDrawer();
            }
        });
        extra("Search the web for \u201c" + search.getText().toString().trim() + "\u201d", accent, new Runnable() {
            @Override public void run() { webSearch(); }
        });
    }

    private boolean canContacts() {
        return checkSelfPermission("android.permission.READ_CONTACTS") == PackageManager.PERMISSION_GRANTED;
    }

    private void askContacts() {
        if (canContacts()) open(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + getPackageName())));
        else requestPermissions(new String[]{"android.permission.READ_CONTACTS"}, 1);
    }

    @Override public void onRequestPermissionsResult(int request, String[] names, int[] results) {
        if (panel != null) menu();
    }

    /* ---- kinds and your own groups, as chips above the drawer ---- */

    private List<String> groupIds() {
        List<String> out = new ArrayList<String>();
        for (String k : prefs.getAll().keySet()) if (k.startsWith("group_")) out.add(k.substring(6));
        Collections.sort(out);
        return out;
    }

    private List<String> groupLines(String id) {
        return new ArrayList<String>(Arrays.asList(prefs.getString("group_" + id, "Group").split("\n")));
    }

    private String kind(App a) {
        String k = kinds.get(a.name.getPackageName());
        if (k == null) kinds.put(a.name.getPackageName(), k = Groups.of(this, a.name.getPackageName()));
        return k;
    }

    private boolean inChip(App a, List<String> mine) {
        if (chip.length() == 0) return true;
        return chip.startsWith("#") ? mine.contains(a.key) : kind(a).equals(chip);
    }

    private void showChips() {
        if (chips == null) return;
        chips.removeAllViews();
        if (search.length() > 0) return;
        addChip("All", "", null);
        for (String id : groupIds()) addChip(groupLines(id).get(0), "#" + id, id);
        Set<String> have = new HashSet<String>();
        for (App a : apps) have.add(kind(a));
        for (String k : Groups.KINDS) if (have.contains(k)) addChip(k, k, null);
        addChip("+ Group", null, null);
    }

    private void addChip(String label, final String value, final String id) {
        boolean on = value != null && value.equals(chip);
        TextView t = text(label, 13, on ? BG : TEXT);
        t.setPadding(dp(14), dp(7), dp(14), dp(7));
        t.setBackground(box(on ? accent : CARD, 16, LINE));
        t.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                if (value == null) { newGroup(null); return; }
                chip = value;
                filter();
                list.setSelection(0);
            }
        });
        if (id != null) t.setOnLongClickListener(new View.OnLongClickListener() {
            @Override public boolean onLongClick(View v) { groupOptions(id); return true; }
        });
        LinearLayout.LayoutParams p = row(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT, 0);
        p.rightMargin = dp(8);
        chips.addView(t, p);
    }

    private void newGroup(final App first) {
        askName("Group name", "Group", new Named() {
            @Override public void is(String name) {
                String id = Long.toString(System.currentTimeMillis(), 36);
                prefs.edit().putString("group_" + id, name + (first == null ? "" : "\n" + first.key)).apply();
                /* an empty group would show an empty drawer, so stay where we are */
                if (first == null) Toast.makeText(Home.this, "Long-press an app, then Add to group", Toast.LENGTH_LONG).show();
                else chip = "#" + id;
                filter();
            }
        });
    }

    private void groupOptions(final String id) {
        new AlertDialog.Builder(this).setTitle(groupLines(id).get(0))
            .setItems(new String[]{"Rename", "Delete group"}, new DialogInterface.OnClickListener() {
                @Override public void onClick(DialogInterface d, int i) {
                    if (i == 0) askName("Group name", groupLines(id).get(0), new Named() {
                        @Override public void is(String name) {
                            List<String> lines = groupLines(id);
                            lines.set(0, name);
                            prefs.edit().putString("group_" + id, TextUtils.join("\n", lines)).apply();
                            filter();
                        }
                    });
                    else {
                        prefs.edit().remove("group_" + id).apply();
                        chip = "";
                        filter();
                    }
                }
            }).show();
    }

    private void addToGroup(final App a) {
        final List<String> ids = groupIds();
        final List<String> names = new ArrayList<String>();
        for (String id : ids) {
            List<String> lines = groupLines(id);
            names.add((lines.lastIndexOf(a.key) > 0 ? "\u2713  " : "") + lines.get(0));
        }
        names.add("New group\u2026");
        new AlertDialog.Builder(this).setTitle("Add " + a.label + " to")
            .setItems(names.toArray(new String[0]), new DialogInterface.OnClickListener() {
                @Override public void onClick(DialogInterface d, int i) {
                    if (i == ids.size()) { newGroup(a); return; }
                    List<String> lines = groupLines(ids.get(i));
                    /* choosing a ticked group takes the app out again */
                    if (lines.lastIndexOf(a.key) > 0) lines.remove(lines.lastIndexOf(a.key)); else lines.add(a.key);
                    prefs.edit().putString("group_" + ids.get(i), TextUtils.join("\n", lines)).apply();
                    filter();
                }
            }).show();
    }

    private Set<String> hidden() {
        return new HashSet<String>(Arrays.asList(prefs.getString("hidden", "").split("\n")));
    }

    private void setHidden(String key, boolean hide) {
        Set<String> set = hidden();
        if (hide) set.add(key); else set.remove(key);
        set.remove("");
        prefs.edit().putString("hidden", TextUtils.join("\n", set)).apply();
    }

    private void webSearch() {
        String q = search.getText().toString().trim();
        if (q.length() == 0) return;
        keyboard(false);
        open(new Intent(Intent.ACTION_VIEW, Uri.parse("https://www.google.com/search?q=" + Uri.encode(q))));
        closeDrawer();
    }

    private void hiddenApps() {
        final List<App> list = new ArrayList<App>();
        Set<String> set = hidden();
        for (App a : apps) if (set.contains(a.key) && !secret().contains(a.key)) list.add(a);
        if (list.isEmpty()) {
            Toast.makeText(this, "Nothing is hidden. Long-press an app to hide it.", Toast.LENGTH_LONG).show();
            return;
        }
        String[] names = new String[list.size()];
        for (int i = 0; i < names.length; i++) names[i] = list.get(i).label;
        new AlertDialog.Builder(this).setTitle("Tap to show again")
            .setItems(names, new DialogInterface.OnClickListener() {
                @Override public void onClick(DialogInterface d, int i) { setHidden(list.get(i).key, false); filter(); }
            }).show();
    }

    private List<String> pins() {
        List<String> out = new ArrayList<String>();
        for (String k : prefs.getString("pins", "").split("\n")) if (k.length() > 0) out.add(k);
        return out;
    }

    private void savePins(List<String> keys) {
        prefs.edit().putString("pins", TextUtils.join("\n", keys)).apply();
        showPins();
    }

    private void firstPins() {
        Intent[] wanted = {
            new Intent(Intent.ACTION_DIAL),
            new Intent(Intent.ACTION_SENDTO, Uri.parse("smsto:")),
            new Intent(Intent.ACTION_VIEW, Uri.parse("https://example.com")),
            new Intent(MediaStore.INTENT_ACTION_STILL_IMAGE_CAMERA),
        };
        List<String> keys = new ArrayList<String>();
        for (Intent i : wanted) {
            ResolveInfo r = getPackageManager().resolveActivity(i, PackageManager.MATCH_DEFAULT_ONLY);
            if (r == null) continue;
            for (App a : apps)
                if (a.name.getPackageName().equals(r.activityInfo.packageName) && !keys.contains(a.key)) { keys.add(a.key); break; }
        }
        prefs.edit().putString("pins", TextUtils.join("\n", keys)).apply();
    }

    /* The first five favourites sit in the dock, the rest just above it. */
    private void showPins() {
        pinned.removeAllViews();
        dock.removeAllViews();
        int cell = (getResources().getDisplayMetrics().widthPixels - dp(28)) / columns();
        int n = 0;
        List<String> keys = pins();
        Set<String> secret = secret();
        for (String key : keys) {
            if (key.startsWith("folder:")) {
                final String id = key.substring(7);
                if (!prefs.contains("folder_" + id)) continue;
                place(n++, folderName(id), folderIcon(id), cell,
                        new Runnable() { @Override public void run() { openFolder(id); } },
                        new Runnable() { @Override public void run() { folderOptions(id); } }, key);
                continue;
            }
            if (secret.contains(key)) continue;
            final App a = find(key);
            if (a == null) continue;
            place(n++, a.label, icon(a), cell,
                    new Runnable() { @Override public void run() { launch(a); } },
                    new Runnable() { @Override public void run() { options(a); } }, key);
        }
        dock.setVisibility(n > 0 ? View.VISIBLE : View.GONE);
    }

    private void place(int n, String label, Drawable picture, int cell, final Runnable tap, final Runnable press, final String key) {
        View view;
        if (n < DOCK) {
            ImageView i = new ImageView(this);
            i.setImageDrawable(picture);
            i.setContentDescription(label);
            i.setPadding(0, dp(2), 0, dp(2));
            dock.addView(i, row(0, iconSize(), 1));
            view = i;
        } else {
            LinearLayout tile = tile();
            ((ImageView) tile.getChildAt(0)).setImageDrawable(picture);
            ((TextView) tile.getChildAt(1)).setText(label);
            GridLayout.LayoutParams p = new GridLayout.LayoutParams();
            p.width = cell;
            pinned.addView(tile, p);
            view = tile;
        }
        view.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { tap.run(); }
        });
        view.setOnLongClickListener(new View.OnLongClickListener() {
            @Override public boolean onLongClick(View v) { lift(v, new Carried(key, press, false)); return true; }
        });
        view.setTag(key);
    }

    /* What is being dragged. Letting go without moving it opens its menu instead. */
    private static class Carried {
        final String key;
        final Runnable menu;
        final boolean fromDrawer;
        int widget;
        float x, y;
        boolean moved;
        View from;
        Carried(String key, Runnable menu, boolean fromDrawer) {
            this.key = key;
            this.menu = menu;
            this.fromDrawer = fromDrawer;
        }
    }

    private void lift(View v, Carried c) {
        c.x = touchX;
        c.y = touchY;
        c.from = v;
        v.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS);
        if (!v.startDrag(ClipData.newPlainText("", ""), new View.DragShadowBuilder(v), c, 0)) c.menu.run();
    }

    /* One listener for the whole screen, so pages can change under the finger. */
    private final View.OnDragListener dragging = new View.OnDragListener() {
        @Override public boolean onDrag(View v, DragEvent e) {
            if (!(e.getLocalState() instanceof Carried)) return false;
            Carried c = (Carried) e.getLocalState();
            int[] at = new int[2];
            v.getLocationOnScreen(at);
            float x = at[0] + e.getX(), y = at[1] + e.getY();
            if (e.getAction() == DragEvent.ACTION_DRAG_LOCATION || e.getAction() == DragEvent.ACTION_DROP) {
                if (!c.moved && Math.hypot(x - c.x, y - c.y) > dp(18)) {
                    c.moved = true;
                    if (c.fromDrawer) closeDrawer();
                }
            }
            if (e.getAction() == DragEvent.ACTION_DRAG_LOCATION && c.widget == 0)
                zone.setVisibility(c.moved && !c.fromDrawer ? View.VISIBLE : View.GONE);
            if (e.getAction() == DragEvent.ACTION_DROP) {
                if (!c.moved) c.menu.run();
                else if (c.widget != 0) widgets.moveTo(c.widget, y);
                else drop(c, x, y);
            }
            if (e.getAction() == DragEvent.ACTION_DRAG_ENDED) zone.setVisibility(View.GONE);
            return true;
        }
    };

    private boolean over(View v, float x, float y) {
        int[] at = new int[2];
        v.getLocationOnScreen(at);
        return v.isShown() && x >= at[0] && y >= at[1] && x < at[0] + v.getWidth() && y < at[1] + v.getHeight();
    }

    /* Onto the middle of another item: into a folder. Near its side: next to it. */
    private void drop(Carried c, float x, float y) {
        List<String> keys = pins();
        if (over(zone, x, y)) {
            keys.remove(c.key);
            if (c.key.startsWith("folder:")) prefs.edit().remove("folder_" + c.key.substring(7)).apply();
            savePins(keys);
            return;
        }
        View target = null;
        for (ViewGroup row : new ViewGroup[]{pinned, dock})
            for (int i = 0; i < row.getChildCount(); i++)
                if (over(row.getChildAt(i), x, y)) target = row.getChildAt(i);
        String onto = target == null ? null : (String) target.getTag();
        if (c.key.equals(onto)) return;
        boolean middle = false, after = false;
        if (target != null) {
            int[] at = new int[2];
            target.getLocationOnScreen(at);
            float across = (x - at[0]) / target.getWidth();
            middle = across > 0.28f && across < 0.72f;
            after = across >= 0.5f;
        }
        boolean isFolder = c.key.startsWith("folder:");
        if (middle && !isFolder) {
            if (onto.startsWith("folder:")) { moveIn(onto.substring(7), c.key); return; }
            /* two apps make a folder */
            String id = Long.toString(System.currentTimeMillis(), 36);
            saveFolder(id, new ArrayList<String>(Arrays.asList("Folder", onto, c.key)));
            keys.set(keys.indexOf(onto), "folder:" + id);
            keys.remove(c.key);
            savePins(keys);
            return;
        }
        if (!keys.contains(c.key) && keys.size() >= MOST) {
            Toast.makeText(this, "Home holds " + MOST + " items", Toast.LENGTH_SHORT).show();
            return;
        }
        int to;
        if (onto != null) {
            int from = keys.indexOf(c.key);
            keys.remove(c.key);
            to = keys.indexOf(onto);
            /* dropped further along, it lands after the target; earlier, before it */
            if (from < 0 ? after : from <= to) to++;
        } else if (over(dock, x, y)) {
            keys.remove(c.key);
            to = Math.min(keys.size(), DOCK - 1);
        } else {
            keys.remove(c.key);
            to = keys.size();
        }
        keys.add(Math.max(0, Math.min(keys.size(), to)), c.key);
        savePins(keys);
    }

    private App find(String key) {
        for (App a : apps) if (a.key.equals(key)) return a;
        return null;
    }

    private int columns() { return prefs.getInt("cols", 4); }

    private int iconSize() { return dp(new int[]{42, 50, 58}[prefs.getInt("isize", 1)]); }

    /* A folder is kept as its name followed by the apps in it, one to a line. */
    private List<String> folder(String id) {
        return new ArrayList<String>(Arrays.asList(prefs.getString("folder_" + id, "Folder").split("\n")));
    }

    private String folderName(String id) { return folder(id).get(0); }

    private List<App> inside(String id) {
        List<App> out = new ArrayList<App>();
        Set<String> secret = secret();
        List<String> lines = folder(id);
        for (int i = 1; i < lines.size(); i++) {
            App a = find(lines.get(i));
            if (a != null && !secret.contains(a.key)) out.add(a);
        }
        return out;
    }

    private void saveFolder(String id, List<String> lines) {
        prefs.edit().putString("folder_" + id, TextUtils.join("\n", lines)).apply();
    }

    private Drawable folderIcon(String id) {
        int size = dp(54), small = size * 36 / 100, gap = size * 9 / 100;
        Bitmap b = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888);
        Canvas c = new Canvas(b);
        Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        p.setColor(0xcc2a3047);
        c.drawRoundRect(new RectF(0, 0, size, size), size * 0.3f, size * 0.3f, p);
        List<App> in = inside(id);
        for (int i = 0; i < Math.min(4, in.size()); i++) {
            int left = (size - 2 * small - gap) / 2 + (i % 2) * (small + gap), top = (size - 2 * small - gap) / 2 + (i / 2) * (small + gap);
            Drawable d = icon(in.get(i));
            Rect old = d.copyBounds();
            d.setBounds(left, top, left + small, top + small);
            d.draw(c);
            d.setBounds(old);
        }
        return new BitmapDrawable(getResources(), b);
    }

    /* A grid of apps in a pop-up, used for folders and for private apps. */
    private AlertDialog grid(String title, List<App> in, final Choice press) {
        ScrollView scroll = new ScrollView(this);
        GridLayout grid = new GridLayout(this);
        grid.setColumnCount(4);
        grid.setPadding(dp(8), dp(10), dp(8), dp(10));
        scroll.addView(grid);
        final AlertDialog box = new AlertDialog.Builder(this).setTitle(title).setView(scroll).create();
        int cell = (getResources().getDisplayMetrics().widthPixels - dp(72)) / 4;
        for (final App a : in) {
            LinearLayout tile = tile();
            ((ImageView) tile.getChildAt(0)).setImageDrawable(icon(a));
            ((TextView) tile.getChildAt(1)).setText(a.label);
            tile.setOnClickListener(new View.OnClickListener() {
                @Override public void onClick(View v) { box.dismiss(); launch(a); }
            });
            tile.setOnLongClickListener(new View.OnLongClickListener() {
                @Override public boolean onLongClick(View v) { box.dismiss(); press.pick(a); return true; }
            });
            GridLayout.LayoutParams p = new GridLayout.LayoutParams();
            p.width = cell;
            grid.addView(tile, p);
        }
        box.show();
        return box;
    }

    private interface Choice { void pick(App a); }

    private void openFolder(final String id) {
        grid(folderName(id), inside(id), new Choice() {
            @Override public void pick(final App a) {
                new AlertDialog.Builder(Home.this).setTitle(a.label)
                    .setItems(new String[]{"Take out of folder"}, new DialogInterface.OnClickListener() {
                        @Override public void onClick(DialogInterface d, int i) { takeOut(id, a.key); }
                    }).show();
            }
        });
    }

    private void takeOut(String id, String key) {
        List<String> lines = folder(id), keys = pins();
        lines.remove(lines.lastIndexOf(key));
        saveFolder(id, lines);
        int at = keys.indexOf("folder:" + id);
        /* an empty folder goes away */
        if (lines.size() == 1) { keys.remove("folder:" + id); prefs.edit().remove("folder_" + id).apply(); }
        if (keys.size() < MOST && !keys.contains(key)) keys.add(Math.max(0, Math.min(keys.size(), at + 1)), key);
        savePins(keys);
    }

    private void folderOptions(final String id) {
        final String[] items = {"Rename", "Move earlier", "Move later", "Remove folder"};
        new AlertDialog.Builder(this).setTitle(folderName(id))
            .setItems(items, new DialogInterface.OnClickListener() {
                @Override public void onClick(DialogInterface d, int i) {
                    List<String> keys = pins();
                    int at = keys.indexOf("folder:" + id);
                    if (i == 0) {
                        askName("Folder name", folderName(id), new Named() {
                            @Override public void is(String name) {
                                List<String> lines = folder(id);
                                lines.set(0, name);
                                saveFolder(id, lines);
                                showPins();
                            }
                        });
                    } else if (i == 1 && at > 0) { Collections.swap(keys, at, at - 1); savePins(keys); }
                    else if (i == 2 && at >= 0 && at < keys.size() - 1) { Collections.swap(keys, at, at + 1); savePins(keys); }
                    else if (i == 3) {
                        /* its apps go back to the home screen, as far as they fit */
                        keys.remove("folder:" + id);
                        List<String> lines = folder(id);
                        for (int k = 1; k < lines.size(); k++)
                            if (keys.size() < MOST && !keys.contains(lines.get(k))) keys.add(lines.get(k));
                        prefs.edit().remove("folder_" + id).apply();
                        savePins(keys);
                    }
                }
            }).show();
    }

    private interface Named { void is(String name); }

    private void askName(String title, String now, final Named then) {
        final EditText e = new EditText(this);
        e.setSingleLine(true);
        e.setText(now);
        e.setSelectAllOnFocus(true);
        new AlertDialog.Builder(this).setTitle(title).setView(e)
            .setPositiveButton("Save", new DialogInterface.OnClickListener() {
                @Override public void onClick(DialogInterface d, int w) {
                    String name = e.getText().toString().replace('\n', ' ').trim();
                    then.is(name.length() > 0 ? name : "Folder");
                }
            }).setNegativeButton("Cancel", null).show();
    }

    private void putInFolder(final App a) {
        final List<String> ids = new ArrayList<String>(), names = new ArrayList<String>();
        for (String k : pins()) if (k.startsWith("folder:") && prefs.contains("folder_" + k.substring(7))) {
            ids.add(k.substring(7));
            names.add(folderName(k.substring(7)));
        }
        names.add("New folder\u2026");
        new AlertDialog.Builder(this).setTitle("Put " + a.label + " in")
            .setItems(names.toArray(new String[0]), new DialogInterface.OnClickListener() {
                @Override public void onClick(DialogInterface d, int i) {
                    if (i < ids.size()) { moveIn(ids.get(i), a.key); return; }
                    if (!pins().contains(a.key) && pins().size() >= MOST) {
                        Toast.makeText(Home.this, "Home holds " + MOST + " items", Toast.LENGTH_SHORT).show();
                        return;
                    }
                    askName("Folder name", "Folder", new Named() {
                        @Override public void is(String name) {
                            String id = Long.toString(System.currentTimeMillis(), 36);
                            saveFolder(id, new ArrayList<String>(Arrays.asList(name)));
                            List<String> keys = pins();
                            int at = keys.indexOf(a.key);
                            /* the new folder takes the app's place */
                            if (at >= 0) keys.set(at, "folder:" + id); else keys.add("folder:" + id);
                            prefs.edit().putString("pins", TextUtils.join("\n", keys)).apply();
                            moveIn(id, a.key);
                        }
                    });
                }
            }).show();
    }

    private void moveIn(String id, String key) {
        List<String> lines = folder(id), keys = pins();
        if (lines.lastIndexOf(key) <= 0) lines.add(key);
        saveFolder(id, lines);
        keys.remove(key);
        savePins(keys);
    }

    private Set<String> secret() {
        Set<String> out = new HashSet<String>(Arrays.asList(prefs.getString("private", "").split("\n")));
        out.remove("");
        return out;
    }

    private void makePrivate(App a) {
        if (!locker.possible()) {
            Toast.makeText(this, "Set a screen lock on your phone first", Toast.LENGTH_LONG).show();
            return;
        }
        Set<String> set = secret();
        set.add(a.key);
        List<String> keys = pins();
        keys.remove(a.key);
        prefs.edit().putString("private", TextUtils.join("\n", set)).apply();
        for (String k : keys) if (k.startsWith("folder:")) {
            List<String> lines = folder(k.substring(7));
            while (lines.lastIndexOf(a.key) > 0) lines.remove(lines.lastIndexOf(a.key));
            saveFolder(k.substring(7), lines);
        }
        savePins(keys);
        filter();
        Toast.makeText(this, "Find it under Private apps in the launcher menu", Toast.LENGTH_LONG).show();
    }

    private void privateApps() {
        if (secret().isEmpty()) {
            Toast.makeText(this, "Long-press an app and choose Make private", Toast.LENGTH_LONG).show();
            return;
        }
        locker.ask(new Runnable() { @Override public void run() { showPrivate(); } });
    }

    private void showPrivate() {
        List<App> in = new ArrayList<App>();
        for (App a : apps) if (secret().contains(a.key)) in.add(a);
        vault = grid("Private apps", in, new Choice() {
            @Override public void pick(final App a) {
                new AlertDialog.Builder(Home.this).setTitle(a.label)
                    .setItems(new String[]{"Make it a normal app again"}, new DialogInterface.OnClickListener() {
                        @Override public void onClick(DialogInterface d, int i) {
                            Set<String> set = secret();
                            set.remove(a.key);
                            prefs.edit().putString("private", TextUtils.join("\n", set)).apply();
                            filter();
                        }
                    }).show();
            }
        });
    }

    /* Backups list the private apps, and a restore can change them, so both ask first. */
    private void guarded(Runnable what) {
        if (secret().isEmpty() || !locker.possible()) what.run(); else locker.ask(what);
    }

    private void backup() {
        guarded(new Runnable() { @Override public void run() {
            document(new Intent(Intent.ACTION_CREATE_DOCUMENT).putExtra(Intent.EXTRA_TITLE, "mm-launcher-backup.json")
                    .setType("application/json"), SAVE);
        } });
    }

    private void restore() {
        guarded(new Runnable() { @Override public void run() {
            document(new Intent(Intent.ACTION_OPEN_DOCUMENT).setType("*/*"), LOAD);
        } });
    }

    private void document(Intent i, int request) {
        try { startActivityForResult(i.addCategory(Intent.CATEGORY_OPENABLE), request); }
        catch (Exception e) { Toast.makeText(this, "This phone has no file picker", Toast.LENGTH_SHORT).show(); }
    }

    private void saveTo(Uri where) {
        try {
            OutputStream out = getContentResolver().openOutputStream(where);
            try { out.write(Backup.write(prefs, widgets.listing()).getBytes("UTF-8")); }
            finally { out.close(); }
            Toast.makeText(this, "Backup saved", Toast.LENGTH_SHORT).show();
        } catch (Exception e) { Toast.makeText(this, "Couldn't save the backup", Toast.LENGTH_LONG).show(); }
    }

    private void loadFrom(Uri where) {
        try {
            InputStream in = getContentResolver().openInputStream(where);
            ByteArrayOutputStream all = new ByteArrayOutputStream();
            try {
                byte[] some = new byte[4096];
                for (int n; (n = in.read(some)) > 0 && all.size() < 200000; ) all.write(some, 0, n);
            } finally { in.close(); }
            int missed = widgets.restore(Backup.read(prefs, all.toString("UTF-8")));
            for (App a : apps) a.icon = null;
            redraw();
            Toast.makeText(this, missed == 0 ? "Restored" : "Restored. Add " + missed + " widget(s) again by hand.", Toast.LENGTH_LONG).show();
        } catch (Exception e) { Toast.makeText(this, "That isn't an MM Launcher backup", Toast.LENGTH_LONG).show(); }
    }

    private void open(Intent i) {
        try { startActivity(i); }
        catch (Exception e) { Toast.makeText(this, "Nothing on this phone can open that", Toast.LENGTH_SHORT).show(); }
    }

    private void launch(App a) {
        keyboard(false);
        if (a.other) {
            try { ((LauncherApps) getSystemService(LAUNCHER_APPS_SERVICE)).startMainActivity(a.name, a.user, null, null); }
            catch (Exception e) { Toast.makeText(this, "Couldn't open " + a.label, Toast.LENGTH_SHORT).show(); }
        } else {
            open(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER).setComponent(a.name)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED));
        }
        closeDrawer();
    }

    private void options(final App a) {
        final List<String> keys = pins();
        final boolean on = keys.contains(a.key);
        final List<String> items = new ArrayList<String>();
        final List<Shortcuts.One> quick = Shortcuts.of(this, a.name.getPackageName(), a.user);
        for (Shortcuts.One one : quick) items.add("\u203a " + one.label);
        items.add(on ? "Remove from home" : "Add to home");
        if (on) { items.add("Move earlier"); items.add("Move later"); }
        items.add("Put in folder");
        items.add("Add to group");
        items.add("Hide app");
        items.add("Make private");
        items.add("App info");
        items.add("Uninstall");
        new AlertDialog.Builder(this).setTitle(a.label)
            .setItems(items.toArray(new String[0]), new DialogInterface.OnClickListener() {
                @Override public void onClick(DialogInterface d, int which) {
                    if (which < quick.size()) {
                        if (!Shortcuts.start(Home.this, quick.get(which)))
                            Toast.makeText(Home.this, "That action didn't open", Toast.LENGTH_SHORT).show();
                        closeDrawer();
                        return;
                    }
                    String what = items.get(which);
                    if (what.equals("Put in folder")) { putInFolder(a); return; }
                    if (what.equals("Add to group")) { addToGroup(a); return; }
                    if (what.equals("Make private")) { makePrivate(a); return; }
                    Uri pkg = Uri.parse("package:" + a.name.getPackageName());
                    if (what.equals("Remove from home")) { keys.remove(a.key); savePins(keys); }
                    else if (what.equals("Add to home")) {
                        if (keys.size() >= MOST) Toast.makeText(Home.this, "Home holds " + MOST + " apps", Toast.LENGTH_SHORT).show();
                        else { keys.add(a.key); savePins(keys); }
                    } else if (what.equals("Move earlier")) {
                        int at = keys.indexOf(a.key);
                        if (at > 0) { Collections.swap(keys, at, at - 1); savePins(keys); }
                    } else if (what.equals("Move later")) {
                        int at = keys.indexOf(a.key);
                        if (at >= 0 && at < keys.size() - 1) { Collections.swap(keys, at, at + 1); savePins(keys); }
                    } else if (what.equals("Hide app")) {
                        setHidden(a.key, true);
                        keys.remove(a.key);
                        savePins(keys);
                        filter();
                    } else if (what.equals("App info")) {
                        if (a.other) ((LauncherApps) getSystemService(LAUNCHER_APPS_SERVICE)).startAppDetailsActivity(a.name, a.user, null, null);
                        else open(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, pkg));
                    } else {
                        Intent remove = new Intent(Intent.ACTION_DELETE, pkg);
                        if (a.other) remove.putExtra(Intent.EXTRA_USER, a.user);
                        open(remove);
                    }
                }
            }).show();
    }

    private void menu() {
        int was = panel == null ? 0 : panel.getScrollY();
        closePanel();
        String[] styles = {"theme", "app", "phone"}, styleNames = {"Match the theme", "Each app's own colours", "As my phone shows them"};
        int style = Math.max(0, Arrays.asList(styles).indexOf(iconStyle()));
        String back = musicOn() ? "Music wallpaper" : background().equals("island") ? "MM island"
                : background().equals("phone") ? "Phone's wallpaper" : "Plain dark";

        final ScrollView page = new ScrollView(this);
        page.setBackgroundColor(0xf7101321);
        page.setClickable(true);
        LinearLayout all = new LinearLayout(this);
        all.setOrientation(LinearLayout.VERTICAL);
        all.setPadding(dp(16), dp(58), dp(16), dp(40));
        page.addView(all);

        TextView title = text("MM Launcher", 26, TEXT);
        title.setTypeface(bold);
        all.addView(title);

        LinearLayout g = group(all, "Home screen");
        item(g, "Add a widget", "On the screen to the right of home", new Runnable() {
            @Override public void run() { closePanel(); pager.go(1, true); widgets.add(); }
        });
        item(g, "Columns", columns() + " across", new Runnable() {
            @Override public void run() { prefs.edit().putInt("cols", columns() == 4 ? 5 : 4).apply(); redraw(); }
        });
        item(g, "Icon size", new String[]{"Small", "Normal", "Large"}[prefs.getInt("isize", 1)], new Runnable() {
            @Override public void run() { prefs.edit().putInt("isize", (prefs.getInt("isize", 1) + 1) % 3).apply(); redraw(); }
        });
        item(g, "Private apps", "Opened with your fingerprint or PIN", new Runnable() {
            @Override public void run() { privateApps(); }
        });
        item(g, "Hidden apps", "Bring back apps you've hidden", new Runnable() {
            @Override public void run() { hiddenApps(); }
        });
        item(g, "Default home app", Gestures.isHome(this) ? "MM Launcher" : "Not MM Launcher", new Runnable() {
            @Override public void run() { open(new Intent(Settings.ACTION_HOME_SETTINGS)); }
        });

        item(g, "Cards on the widget screen", "Music, quick buttons, to-do, calendar, note", new Runnable() {
            @Override public void run() { chooseCards(); }
        });
        item(g, "Search contacts", canContacts() ? "On" : "Off", new Runnable() {
            @Override public void run() { askContacts(); }
        });

        g = group(all, "Look");
        item(g, "Background", back, new Runnable() {
            @Override public void run() { askBackground(); }
        });
        item(g, "Music wallpaper", "Bars that move while music plays", new Runnable() {
            @Override public void run() { musicWallpaper(); }
        });
        item(g, "Accent colour", prefs.getInt("accent", 0) == 0 ? "Follows the time of day" : "Your choice", new Runnable() {
            @Override public void run() { askAccent(); }
        });
        item(g, "Icons", styleNames[style], new Runnable() {
            @Override public void run() { askIcons(); }
        });
        item(g, "Lock screen picture", prefs.getString("lock", "off").equals("on") ? "On" : "Off", new Runnable() {
            @Override public void run() { lockMenu(); }
        });

        g = group(all, "Controls");
        item(g, "Gestures", Gestures.running ? "On" : "Off", new Runnable() {
            @Override public void run() { gestureMenu(); }
        });
        item(g, "Phone settings", "Open Android settings", new Runnable() {
            @Override public void run() { open(new Intent(Settings.ACTION_SETTINGS)); }
        });

        g = group(all, "Backup");
        item(g, "Back up", "Favourites, folders, widgets and look", new Runnable() {
            @Override public void run() { backup(); }
        });
        item(g, "Restore", "From a backup file", new Runnable() {
            @Override public void run() { restore(); }
        });

        g = group(all, "Your PC");
        final String url = prefs.getString("remote", "");
        item(g, "PC remote", url.length() == 0 ? "Not set up" : "Open", new Runnable() {
            @Override public void run() {
                if (url.length() == 0) askRemote(); else open(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
            }
        });
        item(g, "PC remote address", url.length() == 0 ? "Add it" : url, new Runnable() {
            @Override public void run() { askRemote(); }
        });

        panel = page;
        final int at = was;
        page.post(new Runnable() { @Override public void run() { page.scrollTo(0, at); } });
        root.addView(page, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
    }

    private void closePanel() {
        if (panel == null) return;
        root.removeView(panel);
        panel = null;
    }

    private LinearLayout group(LinearLayout all, String name) {
        TextView head = text(name, 13, accent);
        head.setTypeface(bold);
        head.setPadding(dp(6), dp(20), 0, dp(8));
        all.addView(head);
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackground(box(CARD, 16, LINE));
        all.addView(card);
        return card;
    }

    private void item(LinearLayout card, String name, String note, final Runnable act) {
        LinearLayout line = new LinearLayout(this);
        line.setOrientation(LinearLayout.VERTICAL);
        line.setPadding(dp(16), dp(12), dp(16), dp(12));
        line.addView(text(name, 16, TEXT));
        TextView small = text(note, 12, DIM);
        small.setSingleLine(true);
        small.setEllipsize(TextUtils.TruncateAt.END);
        line.addView(small);
        TypedValue press = new TypedValue();
        getTheme().resolveAttribute(android.R.attr.selectableItemBackground, press, true);
        line.setBackgroundResource(press.resourceId);
        line.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { act.run(); }
        });
        card.addView(line);
    }

    private void musicWallpaper() {
        /* a still lock screen picture would cover the moving one */
        prefs.edit().putString("lock", "off").apply();
        open(new Intent("android.service.wallpaper.CHANGE_LIVE_WALLPAPER")
                .putExtra("android.service.wallpaper.extra.LIVE_WALLPAPER_COMPONENT", new ComponentName(this, Music.class)));
    }

    private boolean musicOn() {
        WallpaperInfo now = WallpaperManager.getInstance(this).getWallpaperInfo();
        return now != null && now.getPackageName().equals(getPackageName());
    }

    private void gestureMenu() {
        final String[] widths = {"Thin", "Normal", "Wide"}, pulls = {"Short", "Normal", "Long"};
        final List<String> items = new ArrayList<String>();
        items.add("Turn gestures " + (Gestures.running ? "off" : "on") + " (Accessibility)");
        items.add("Side edge width: " + widths[prefs.getInt("g_width", 1)]);
        items.add("Swipe length: " + pulls[prefs.getInt("g_pull", 1)]);
        items.add("Swipe along bottom for last app: " + (prefs.getBoolean("g_switch", true) ? "On" : "Off"));
        items.add("Vibration: " + (prefs.getBoolean("g_buzz", true) ? "On" : "Off"));
        items.add("Bottom line: " + (prefs.getBoolean("g_line", true) ? "Shown" : "Hidden"));
        items.add("How to swipe");
        if (Gestures.canHide(this)) items.add("Show the three buttons");
        new AlertDialog.Builder(this).setTitle(Gestures.running ? "Gestures are on" : "Gestures are off")
            .setItems(items.toArray(new String[0]), new DialogInterface.OnClickListener() {
                @Override public void onClick(DialogInterface d, int i) {
                    if (i == 0) { open(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)); return; }
                    if (i == 6) {
                        new AlertDialog.Builder(Home.this).setTitle("How to swipe")
                            .setMessage("Up from the bottom: home\nUp and hold: recent apps\nAlong the bottom: last app\nIn from a side: back\n\n"
                                    + "MM Launcher must be your home app.")
                            .setPositiveButton("OK", null).show();
                        return;
                    }
                    if (i == 7) { Gestures.buttons(Home.this, false); return; }
                    SharedPreferences.Editor e = prefs.edit();
                    if (i == 1) e.putInt("g_width", (prefs.getInt("g_width", 1) + 1) % 3);
                    else if (i == 2) e.putInt("g_pull", (prefs.getInt("g_pull", 1) + 1) % 3);
                    else {
                        String key = i == 3 ? "g_switch" : i == 4 ? "g_buzz" : "g_line";
                        e.putBoolean(key, !prefs.getBoolean(key, true));
                    }
                    e.apply();
                    gestureMenu();
                }
            }).setNegativeButton("Close", null).show();
    }

    private void askBackground() {
        final String[] names = {"MM island (follows the time)", "My phone's wallpaper", "Plain dark", "Change my phone's wallpaper"};
        new AlertDialog.Builder(this).setTitle("Background")
            .setItems(names, new DialogInterface.OnClickListener() {
                @Override public void onClick(DialogInterface d, int i) {
                    if (i == 3) { open(Intent.createChooser(new Intent(Intent.ACTION_SET_WALLPAPER), "Wallpaper")); return; }
                    prefs.edit().putString("background", new String[]{"island", "phone", "plain"}[i]).apply();
                    redraw();
                }
            }).show();
    }

    /* The lock screen's clock belongs to Android. The picture behind it, how dark it is
       and a line of your own text are what an app can change. */
    private void askFirstLock() {
        prefs.edit().putString("lock", "off").apply();
        new AlertDialog.Builder(this).setTitle("Lock screen")
            .setMessage("Put the island on your lock screen too? It replaces your current lock screen picture.")
            .setPositiveButton("Yes", new DialogInterface.OnClickListener() {
                @Override public void onClick(DialogInterface d, int w) { setLock("on"); }
            }).setNegativeButton("No", null).show();
    }

    private void setLock(String lock) {
        prefs.edit().putString("lock", lock).apply();
        lockScreen(true);
    }

    private String tick(String key, String name) { return (prefs.getBoolean(key, true) ? "✓  " : "–  ") + name; }

    private void flip(String key) {
        prefs.edit().putBoolean(key, !prefs.getBoolean(key, true)).apply();
        setLock("on");
        lockMenu();
    }

    private void lockMenu() {
        boolean on = prefs.getString("lock", "off").equals("on");
        final String[] items = {on ? "Stop changing my lock screen" : "Show the island on the lock screen",
                tick("greet", "Greeting"), tick("card", "Card with a line for the day"), tick("dots", "Sparkles in the sky"),
                "Your name", "Your own line of text", "Darkness"};
        new AlertDialog.Builder(this).setTitle("Lock screen")
            .setItems(items, new DialogInterface.OnClickListener() {
                @Override public void onClick(DialogInterface d, int which) {
                    if (which == 0) setLock(prefs.getString("lock", "off").equals("on") ? "off" : "on");
                    else if (which == 1) flip("greet");
                    else if (which == 2) flip("card");
                    else if (which == 3) flip("dots");
                    else if (which == 4) askWord("name", "Your name", "Used in the greeting", 20);
                    else if (which == 5) askWord("line", "Your line of text", "Leave empty for a line a day", 60);
                    else askDark();
                }
            }).show();
    }

    private void askDark() {
        final int[] levels = {0, 25, 45};
        new AlertDialog.Builder(this).setTitle("Lock screen darkness")
            .setItems(new String[]{"As it is", "A little darker", "Much darker"}, new DialogInterface.OnClickListener() {
                @Override public void onClick(DialogInterface d, int i) {
                    prefs.edit().putInt("dark", levels[i]).apply();
                    setLock("on");
                }
            }).show();
    }

    private void askWord(final String key, String title, String hint, int most) {
        final EditText e = new EditText(this);
        e.setSingleLine(true);
        e.setHint(hint);
        e.setText(prefs.getString(key, ""));
        e.setFilters(new InputFilter[]{new InputFilter.LengthFilter(most)});
        new AlertDialog.Builder(this).setTitle(title).setView(e)
            .setPositiveButton("Save", new DialogInterface.OnClickListener() {
                @Override public void onClick(DialogInterface d, int w) {
                    prefs.edit().putString(key, e.getText().toString().trim()).apply();
                    setLock("on");
                }
            }).setNegativeButton("Cancel", null).show();
    }

    static final String[] LINES = {
        "Small steps still move you forward.", "Start with the easiest thing.", "Drink some water.",
        "One thing at a time.", "Rest is part of the work.", "Look up from the screen now and then.",
        "Finish what you started yesterday.", "Be kind to someone today.", "Done is better than waiting.",
        "Take the walk.", "Ask the question.", "Make something small today.", "Call someone at home.",
        "Slow is fine. Stopped can wait.",
    };

    /* Redrawn only when something on it changed, and only while the home screen is open. */
    private void lockScreen(boolean force) {
        if (!prefs.getString("lock", "off").equals("on")) return;
        Calendar when = Calendar.getInstance();
        int hour = when.get(Calendar.HOUR_OF_DAY);
        String name = prefs.getString("name", ""), own = prefs.getString("line", "");
        final String greeting = !prefs.getBoolean("greet", true) ? ""
                : (hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening")
                  + (name.length() > 0 ? ", " + name : "");
        final boolean card = prefs.getBoolean("card", true), dots = prefs.getBoolean("dots", true);
        final String line = own.length() > 0 ? own : card ? LINES[when.get(Calendar.DAY_OF_YEAR) % LINES.length] : "";
        final int dark = prefs.getInt("dark", 0), now = sky, colour = accent;
        final String stamp = now + "|" + dark + "|" + colour + "|" + greeting + "|" + line + "|" + card + dots;
        if (!force && stamp.equals(prefs.getString("stamp", ""))) return;
        prefs.edit().putString("stamp", stamp).apply();
        final Context app = getApplicationContext();
        new Thread() {
            @Override public void run() {
                try {
                    Bitmap out;
                    BitmapFactory.Options o = new BitmapFactory.Options();
                    o.inMutable = true;
                    InputStream in = app.getAssets().open(SKY[now] + ".jpg");
                    try { out = BitmapFactory.decodeStream(in, null, o); } finally { in.close(); }
                    Canvas c = new Canvas(out);
                    if (dark > 0) c.drawColor(Color.argb(dark * 255 / 100, 0, 0, 0));
                    Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
                    float wide = out.getWidth(), middle = wide / 2;
                    if (dots) {
                        Random random = new Random(7);
                        for (int i = 0; i < 70; i++) {
                            p.setColor(i % 3 == 0 ? colour : Color.WHITE);
                            p.setAlpha(50 + random.nextInt(130));
                            c.drawCircle(random.nextFloat() * wide, 640 + random.nextFloat() * 520, 2 + random.nextFloat() * 5, p);
                        }
                    }
                    List<String> rows = wrap(line, p, 42, wide - 240);
                    float height = (greeting.length() > 0 ? 110 : 30) + rows.size() * 58 + 70;
                    float top = 1790;
                    if (card) {
                        RectF box = new RectF(60, top, wide - 60, top + height);
                        p.setStyle(Paint.Style.FILL);
                        p.setColor(0xa6141826);
                        c.drawRoundRect(box, 48, 48, p);
                        p.setStyle(Paint.Style.STROKE);
                        p.setStrokeWidth(2);
                        p.setColor(0x33ffffff);
                        c.drawRoundRect(box, 48, 48, p);
                        p.setStyle(Paint.Style.FILL);
                    }
                    p.setTextAlign(Paint.Align.CENTER);
                    float y = top + 30;
                    if (greeting.length() > 0) {
                        p.setTypeface(bold);
                        p.setColor(colour);
                        p.setTextSize(60);
                        while (p.measureText(greeting) > wide - 200 && p.getTextSize() > 30) p.setTextSize(p.getTextSize() - 2);
                        c.drawText(greeting, middle, y + 60, p);
                        y += 80;
                    }
                    p.setTypeface(medium);
                    p.setColor(0xfff3f4ff);
                    p.setTextSize(42);
                    for (String row : rows) { y += 58; c.drawText(row, middle, y, p); }
                    if (card) {
                        p.setTypeface(bold);
                        p.setColor(0x80f3f4ff);
                        p.setTextSize(26);
                        c.drawText("MM", middle, top + height - 24, p);
                    }
                    /* setBitmap(..., FLAG_LOCK = 2) is Android 7+, newer than the jar used to build */
                    WallpaperManager.class.getMethod("setBitmap", Bitmap.class, Rect.class, boolean.class, int.class)
                            .invoke(WallpaperManager.getInstance(app), out, null, true, 2);
                    out.recycle();
                } catch (Exception e) {
                    app.getSharedPreferences("mm", MODE_PRIVATE).edit().remove("stamp").apply();
                    new Handler(Looper.getMainLooper()).post(new Runnable() {
                        @Override public void run() { Toast.makeText(app, "This phone didn't let me set the lock screen", Toast.LENGTH_LONG).show(); }
                    });
                }
            }
        }.start();
    }

    private List<String> wrap(String words, Paint p, int size, float most) {
        p.setTypeface(medium);
        p.setTextSize(size);
        List<String> rows = new ArrayList<String>();
        String row = "";
        for (String w : words.split(" ")) {
            if (w.length() == 0) continue;
            String longer = row.length() == 0 ? w : row + " " + w;
            if (row.length() > 0 && p.measureText(longer) > most) { rows.add(row); row = w; }
            else row = longer;
        }
        if (row.length() > 0) rows.add(row);
        return rows;
    }

    private void redraw() {
        build();
        stale = true;
        refresh();
        /* a rebuilt battery line needs the level again */
        try { unregisterReceiver(power); registerReceiver(power, new IntentFilter(Intent.ACTION_BATTERY_CHANGED)); }
        catch (IllegalArgumentException e) { /* not on show yet */ }
    }

    private void askAccent() {
        new AlertDialog.Builder(this).setTitle("Accent colour")
            .setItems(ACCENT_NAMES, new DialogInterface.OnClickListener() {
                @Override public void onClick(DialogInterface d, int i) { prefs.edit().putInt("accent", ACCENTS[i]).apply(); redraw(); lockScreen(false); }
            }).show();
    }

    private void askRemote() {
        final EditText e = new EditText(this);
        e.setHint("http://…");
        e.setSingleLine(true);
        e.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        e.setText(prefs.getString("remote", ""));
        new AlertDialog.Builder(this).setTitle("PC remote address")
            .setMessage("Paste the address your phone opens from the MM Desktop QR code.").setView(e)
            .setPositiveButton("Save", new DialogInterface.OnClickListener() {
                @Override public void onClick(DialogInterface d, int w) {
                    String url = e.getText().toString().trim();
                    if (url.length() > 0 && !url.startsWith("http://") && !url.startsWith("https://")) url = "http://" + url;
                    prefs.edit().putString("remote", url).apply();
                }
            }).setNegativeButton("Cancel", null).show();
    }
}
