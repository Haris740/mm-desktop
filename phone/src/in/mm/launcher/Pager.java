package in.mm.launcher;

import android.content.Context;
import android.view.*;
import android.view.animation.DecelerateInterpolator;
import android.widget.FrameLayout;

/* Two screens side by side: home, and the widget screen to its right. */
class Pager extends FrameLayout {
    interface Turned { void to(int page); }

    int page;
    private final View first, second;
    private final Turned turned;
    private final int slop;
    private float x, y, from;
    private boolean dragging, blocked;
    private VelocityTracker speed;

    Pager(Context c, View first, View second, int page, Turned turned) {
        super(c);
        this.first = first;
        this.second = second;
        this.page = page;
        this.turned = turned;
        slop = ViewConfiguration.get(c).getScaledTouchSlop();
        addView(first, new LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.MATCH_PARENT));
        addView(second, new LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.MATCH_PARENT));
    }

    @Override protected void onLayout(boolean changed, int l, int t, int r, int b) {
        super.onLayout(changed, l, t, r, b);
        place(-page * getWidth());
    }

    private void place(float offset) {
        first.setTranslationX(offset);
        second.setTranslationX(offset + getWidth());
        second.setVisibility(offset < 0 ? VISIBLE : INVISIBLE);
        first.setVisibility(offset > -getWidth() ? VISIBLE : INVISIBLE);
    }

    void go(int to, boolean smooth) {
        page = to;
        float offset = -to * getWidth();
        if (!smooth) place(offset);
        else {
            first.setVisibility(VISIBLE);
            second.setVisibility(VISIBLE);
            first.animate().translationX(offset).setDuration(180).setInterpolator(new DecelerateInterpolator());
            second.animate().translationX(offset + getWidth()).setDuration(180).setInterpolator(new DecelerateInterpolator())
                    .withEndAction(new Runnable() { @Override public void run() { place(-page * getWidth()); } });
        }
        turned.to(to);
    }

    /* a widget that scrolls sideways keeps its own swipes */
    private boolean sideways(View v, float px, float py, int direction) {
        int[] at = new int[2];
        v.getLocationOnScreen(at);
        if (v.getVisibility() != VISIBLE || px < at[0] || py < at[1] || px > at[0] + v.getWidth() || py > at[1] + v.getHeight())
            return false;
        if (v != this && v.canScrollHorizontally(direction)) return true;
        if (v instanceof ViewGroup)
            for (int i = 0; i < ((ViewGroup) v).getChildCount(); i++)
                if (sideways(((ViewGroup) v).getChildAt(i), px, py, direction)) return true;
        return false;
    }

    private boolean sideSwipe(MotionEvent e) {
        float dx = e.getRawX() - x, dy = e.getRawY() - y;
        if (Math.abs(dx) < slop * 2 || Math.abs(dx) < 1.4f * Math.abs(dy)) return false;
        /* nothing lies past either end */
        if ((page == 0 && dx > 0) || (page == 1 && dx < 0)) return false;
        return !sideways(this, x, y, dx < 0 ? 1 : -1);
    }

    private void start(MotionEvent e) {
        x = e.getRawX();
        y = e.getRawY();
        dragging = false;
        from = -page * getWidth();
    }

    @Override public boolean onInterceptTouchEvent(MotionEvent e) {
        if (e.getActionMasked() == MotionEvent.ACTION_DOWN) start(e);
        else if (e.getActionMasked() == MotionEvent.ACTION_MOVE && !dragging && sideSwipe(e)) dragging = true;
        return dragging;
    }

    @Override public boolean onTouchEvent(MotionEvent e) {
        switch (e.getActionMasked()) {
            case MotionEvent.ACTION_DOWN:
                start(e);
                return true;
            case MotionEvent.ACTION_MOVE:
                if (!dragging && sideSwipe(e)) dragging = true;
                if (dragging) {
                    if (speed == null) speed = VelocityTracker.obtain();
                    speed.addMovement(e);
                    place(Math.max(-getWidth(), Math.min(0, from + e.getRawX() - x)));
                }
                return true;
            case MotionEvent.ACTION_UP:
            case MotionEvent.ACTION_CANCEL:
                if (dragging) {
                    float moved = e.getRawX() - x, fast = 0;
                    if (speed != null) {
                        speed.computeCurrentVelocity(1000);
                        fast = speed.getXVelocity();
                        speed.recycle();
                        speed = null;
                    }
                    int to = page;
                    if (moved < -getWidth() / 4 || (fast < -900 && moved < 0)) to = 1;
                    else if (moved > getWidth() / 4 || (fast > 900 && moved > 0)) to = 0;
                    go(to, true);
                }
                dragging = false;
                return true;
        }
        return true;
    }
}
