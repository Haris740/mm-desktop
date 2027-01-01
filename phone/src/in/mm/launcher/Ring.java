package in.mm.launcher;

import android.content.Context;
import android.graphics.*;
import android.view.View;

/* A circle that fills up, with a number in the middle. */
class Ring extends View {
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Typeface face;
    private int colour;
    private float part;
    private String middle = "";

    Ring(Context c, Typeface face, int colour) {
        super(c);
        this.face = face;
        this.colour = colour;
    }

    void set(float part, String middle) {
        this.part = part;
        this.middle = middle;
        invalidate();
    }

    @Override protected void onDraw(Canvas c) {
        float d = getResources().getDisplayMetrics().density, thick = 7 * d;
        float side = Math.min(getWidth(), getHeight());
        RectF r = new RectF((getWidth() - side) / 2 + thick, (getHeight() - side) / 2 + thick,
                (getWidth() + side) / 2 - thick, (getHeight() + side) / 2 - thick);
        paint.setStyle(Paint.Style.STROKE);
        paint.setStrokeWidth(thick);
        paint.setStrokeCap(Paint.Cap.ROUND);
        paint.setColor(0x22ffffff);
        c.drawArc(r, 0, 360, false, paint);
        paint.setColor(colour);
        c.drawArc(r, -90, 360 * Math.max(0, Math.min(1, part)), false, paint);
        paint.setStyle(Paint.Style.FILL);
        paint.setColor(0xfff3f4ff);
        paint.setTypeface(face);
        paint.setTextAlign(Paint.Align.CENTER);
        paint.setTextSize(side * 0.2f);
        c.drawText(middle, getWidth() / 2f, getHeight() / 2f - (paint.ascent() + paint.descent()) / 2, paint);
    }
}
