package in.mm.launcher;

import android.accessibilityservice.AccessibilityService;
import android.app.KeyguardManager;
import android.content.*;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.content.res.Configuration;
import android.graphics.PixelFormat;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.os.Handler;
import android.provider.Settings;
import android.view.*;
import android.view.accessibility.AccessibilityEvent;
import java.util.ArrayList;
import java.util.List;

/* Navigation gestures for MIUI, which won't run its own with another launcher.
   Nothing here runs until a finger touches one of the strips. */
public class Gestures extends AccessibilityService {
    static boolean running;
    private static Gestures live;

    /* The launcher borrows the service for two things only it may do. */
    static boolean notifications() { return live != null && live.performGlobalAction(GLOBAL_ACTION_NOTIFICATIONS); }

    static boolean lock() {
        /* 8 is GLOBAL_ACTION_LOCK_SCREEN, newer than the jar used to build */
        return live != null && android.os.Build.VERSION.SDK_INT >= 28 && live.performGlobalAction(8);
    }

    private final List<View> strips = new ArrayList<View>();
    private final Handler handler = new Handler();
    private SharedPreferences prefs;
    private Hint hint;

    /* the choices made in the launcher apply straight away */
    private final SharedPreferences.OnSharedPreferenceChangeListener changed =
            new SharedPreferences.OnSharedPreferenceChangeListener() {
        @Override public void onSharedPreferenceChanged(SharedPreferences p, String key) {
            if (key != null && key.startsWith("g_")) show();
        }
    };

    private final BroadcastReceiver screen = new BroadcastReceiver() {
        @Override public void onReceive(Context c, Intent i) {
            /* leave the lock screen alone */
            if (Intent.ACTION_SCREEN_OFF.equals(i.getAction())) remove();
            else show();
        }
    };

    /* Hiding MIUI's buttons needs a permission that only a PC can grant, once. */
    static boolean canHide(Context c) {
        return c.checkCallingOrSelfPermission("android.permission.WRITE_SECURE_SETTINGS") == PackageManager.PERMISSION_GRANTED;
    }

    static void buttons(Context c, boolean hidden) {
        if (!canHide(c)) return;
        try { Settings.Global.putInt(c.getContentResolver(), "force_fsg_nav_bar", hidden ? 1 : 0); }
        catch (SecurityException e) { /* MIUI said no */ }
    }

    static boolean isHome(Context c) {
        ResolveInfo r = c.getPackageManager().resolveActivity(
                new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME), PackageManager.MATCH_DEFAULT_ONLY);
        return r != null && c.getPackageName().equals(r.activityInfo.packageName);
    }

    @Override protected void onServiceConnected() {
        running = true;
        live = this;
        prefs = getSharedPreferences("mm", MODE_PRIVATE);
        prefs.registerOnSharedPreferenceChangeListener(changed);
        IntentFilter f = new IntentFilter(Intent.ACTION_SCREEN_OFF);
        f.addAction(Intent.ACTION_SCREEN_ON);
        f.addAction(Intent.ACTION_USER_PRESENT);
        registerReceiver(screen, f);
        show();
    }

    @Override public boolean onUnbind(Intent i) { stop(); return super.onUnbind(i); }

    @Override public void onDestroy() { stop(); super.onDestroy(); }

    private void stop() {
        if (!running) return;
        running = false;
        live = null;
        unregisterReceiver(screen);
        prefs.unregisterOnSharedPreferenceChangeListener(changed);
        remove();
        buttons(this, false);
    }

    @Override public void onAccessibilityEvent(AccessibilityEvent e) {}

    @Override public void onInterrupt() {}

    @Override public void onConfigurationChanged(Configuration c) {
        super.onConfigurationChanged(c);
        if (running) show();
    }

    private void show() {
        remove();
        KeyguardManager lock = (KeyguardManager) getSystemService(KEYGUARD_SERVICE);
        /* with another launcher, MIUI's own gestures work and these would only be in the way */
        if (lock.isKeyguardLocked() || !isHome(this)) return;
        int tall = getResources().getDisplayMetrics().heightPixels;
        int edge = dp(new int[]{12, 18, 26}[prefs.getInt("g_width", 1)]);
        add(new Strip(0), WindowManager.LayoutParams.MATCH_PARENT, dp(18), Gravity.BOTTOM, 0);
        add(new Strip(1), edge, tall * 65 / 100, Gravity.BOTTOM | Gravity.LEFT, dp(40));
        add(new Strip(-1), edge, tall * 65 / 100, Gravity.BOTTOM | Gravity.RIGHT, dp(40));
        buttons(this, true);
    }

    private void add(View v, int w, int h, int gravity, int up) {
        WindowManager.LayoutParams p = new WindowManager.LayoutParams(w, h,
                WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL
                        | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
                PixelFormat.TRANSLUCENT);
        p.gravity = gravity;
        p.y = up;
        ((WindowManager) getSystemService(WINDOW_SERVICE)).addView(v, p);
        strips.add(v);
    }

    private void remove() {
        clearHint();
        for (View v : strips) ((WindowManager) getSystemService(WINDOW_SERVICE)).removeView(v);
        strips.clear();
        handler.removeCallbacksAndMessages(null);
    }

    private int dp(int v) { return Math.round(v * getResources().getDisplayMetrics().density); }

    private int tint() {
        int c = prefs.getInt("accent", 0);
        return c == 0 ? 0xffb7a6ff : c;
    }

    private void showHint(int side, float rawX, float rawY, float pull) {
        WindowManager wm = (WindowManager) getSystemService(WINDOW_SERVICE);
        int w = side == 0 ? dp(150) : dp(64), h = side == 0 ? dp(64) : dp(110);
        int wide = getResources().getDisplayMetrics().widthPixels;
        int[] at = new int[2];
        strips.get(0).getLocationOnScreen(at);
        int bottom = at[1] + strips.get(0).getHeight();
        boolean fresh = hint == null;
        if (fresh) hint = new Hint(side);
        hint.pull = Math.max(0, Math.min(1, pull));
        WindowManager.LayoutParams p = new WindowManager.LayoutParams(w, h,
                WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE
                        | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN | WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
                PixelFormat.TRANSLUCENT);
        p.gravity = Gravity.TOP | Gravity.LEFT;
        p.x = side == 0 ? Math.round(rawX) - w / 2 : side == 1 ? 0 : wide - w;
        p.y = side == 0 ? bottom - h : Math.round(rawY) - h / 2;
        if (fresh) wm.addView(hint, p); else wm.updateViewLayout(hint, p);
        hint.invalidate();
    }

    private void clearHint() {
        if (hint == null) return;
        ((WindowManager) getSystemService(WINDOW_SERVICE)).removeView(hint);
        hint = null;
    }

    private class Hint extends View {
        private final int side;
        float pull;
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);

        Hint(int side) {
            super(Gestures.this);
            this.side = side;
        }

        @Override protected void onDraw(Canvas c) {
            float w = getWidth(), h = getHeight();
            boolean ready = pull >= 1;
            paint.setStyle(Paint.Style.FILL);
            paint.setColor(ready ? tint() : 0xcc14162a);
            if (side == 0) {
                float half = dp(36) + dp(30) * pull, y = h - dp(8) - dp(44) * pull;
                paint.setColor(ready ? tint() : 0xccf3f4ff);
                c.drawRoundRect(new RectF(w / 2 - half, y - dp(3), w / 2 + half, y + dp(3)), dp(3), dp(3), paint);
                return;
            }
            /* a round tab growing out of the edge, with an arrow in it */
            float r = dp(22), x = side == 1 ? -r + (r + dp(30)) * pull : w + r - (r + dp(30)) * pull;
            c.drawCircle(x, h / 2, r, paint);
            paint.setStyle(Paint.Style.STROKE);
            paint.setStrokeWidth(dp(3));
            paint.setStrokeCap(Paint.Cap.ROUND);
            paint.setStrokeJoin(Paint.Join.ROUND);
            paint.setColor(ready ? 0xff14162a : tint());
            Path arrow = new Path();
            arrow.moveTo(x + dp(3), h / 2 - dp(7));
            arrow.lineTo(x - dp(4), h / 2);
            arrow.lineTo(x + dp(3), h / 2 + dp(7));
            c.drawPath(arrow, paint);
        }
    }

    /* side: 0 is the bottom strip, 1 the left edge, -1 the right edge */
    private class Strip extends View {
        private final int side;
        private float x, y, restX, restY;
        private boolean done, ready;
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Runnable hold = new Runnable() {
            @Override public void run() { act(GLOBAL_ACTION_RECENTS); }
        };

        Strip(int side) {
            super(Gestures.this);
            this.side = side;
        }

        private void act(int action) {
            if (done) return;
            done = true;
            buzz(HapticFeedbackConstants.LONG_PRESS);
            performGlobalAction(action);
        }

        @Override protected void onDraw(Canvas c) {
            if (side != 0 || !prefs.getBoolean("g_line", true)) return;
            paint.setColor(0x99f3f4ff);
            float mid = getWidth() / 2f;
            c.drawRoundRect(new RectF(mid - dp(60), getHeight() - dp(9), mid + dp(60), getHeight() - dp(5)),
                    dp(2), dp(2), paint);
        }

        private void buzz(int kind) {
            if (prefs.getBoolean("g_buzz", true)) performHapticFeedback(kind);
        }

        private float reach() { return dp(new int[]{22, 34, 52}[prefs.getInt("g_pull", 1)]); }

        /* recent apps twice in a row goes to the app used before this one */
        private void lastApp() {
            done = true;
            buzz(HapticFeedbackConstants.LONG_PRESS);
            performGlobalAction(GLOBAL_ACTION_RECENTS);
            handler.postDelayed(new Runnable() {
                @Override public void run() { performGlobalAction(GLOBAL_ACTION_RECENTS); }
            }, 220);
        }

        @Override public boolean onTouchEvent(MotionEvent e) {
            float rx = e.getRawX(), ry = e.getRawY();
            switch (e.getActionMasked()) {
                case MotionEvent.ACTION_DOWN:
                    x = restX = rx;
                    y = restY = ry;
                    done = ready = false;
                    break;
                case MotionEvent.ACTION_MOVE: {
                    if (done) { clearHint(); break; }
                    float pull = (side == 0 ? y - ry : (rx - x) * side) / reach();
                    if (pull > 0.15f) showHint(side, rx, y, pull);
                    else clearHint();
                    if (pull >= 1 && !ready) buzz(HapticFeedbackConstants.KEYBOARD_TAP);
                    ready = pull >= 1;
                    /* swiped up and then rested: recent apps */
                    if (side == 0 && (Math.abs(rx - restX) > dp(8) || Math.abs(ry - restY) > dp(8))) {
                        restX = rx;
                        restY = ry;
                        handler.removeCallbacks(hold);
                        if (y - ry > dp(48)) handler.postDelayed(hold, 240);
                    }
                    break;
                }
                case MotionEvent.ACTION_UP:
                    handler.removeCallbacks(hold);
                    clearHint();
                    if (done) break;
                    if (side == 0) {
                        if (prefs.getBoolean("g_switch", true) && Math.abs(rx - x) > dp(70)
                                && Math.abs(rx - x) > 2 * Math.abs(ry - y)) lastApp();
                        else if (y - ry >= reach()) act(GLOBAL_ACTION_HOME);
                    } else if ((rx - x) * side >= reach() && Math.abs(ry - y) < dp(160)) {
                        act(GLOBAL_ACTION_BACK);
                    }
                    break;
                default:
                    handler.removeCallbacks(hold);
                    clearHint();
            }
            return true;
        }
    }
}
