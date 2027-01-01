package in.mm.launcher;

import android.graphics.*;
import android.media.AudioManager;
import android.os.Handler;
import android.service.wallpaper.WallpaperService;
import android.view.Surface;
import android.view.SurfaceHolder;
import java.io.IOException;
import java.io.InputStream;
import java.util.Calendar;

/* The island as a live wallpaper, with bars that dance while music plays.
   It listens to nothing: it only asks Android whether something is playing. */
public class Music extends WallpaperService {
    private static final String[] SKY = {"night", "sunrise", "day", "sunset"};
    private static final int[] ACCENT = {0xffb7a6ff, 0xffffb38a, 0xff7fd6ff, 0xffff9ec4};
    private static final int BARS = 27;

    @Override public Engine onCreateEngine() { return new Island(); }

    private class Island extends Engine {
        private final Handler handler = new Handler();
        private final Paint picture = new Paint(Paint.FILTER_BITMAP_FLAG);
        private final Paint bar = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF at = new RectF();
        private Bitmap art;
        private int sky = -1;
        private boolean visible;
        private float level;

        private final Runnable frame = new Runnable() {
            @Override public void run() { draw(); }
        };

        @Override public void onVisibilityChanged(boolean v) {
            visible = v;
            handler.removeCallbacks(frame);
            if (v) draw();
        }

        @Override public void onSurfaceChanged(SurfaceHolder h, int format, int wide, int tall) {
            handler.removeCallbacks(frame);
            draw();
        }

        @Override public void onSurfaceDestroyed(SurfaceHolder h) {
            visible = false;
            handler.removeCallbacks(frame);
        }

        private void load() {
            Calendar c = Calendar.getInstance();
            int m = c.get(Calendar.HOUR_OF_DAY) * 60 + c.get(Calendar.MINUTE);
            int now = m < 345 || m >= 1140 ? 0 : m < 450 ? 1 : m < 1035 ? 2 : 3;
            if (now == sky && art != null) return;
            sky = now;
            BitmapFactory.Options o = new BitmapFactory.Options();
            o.inPreferredConfig = Bitmap.Config.RGB_565;
            try {
                InputStream in = getAssets().open(SKY[sky] + ".jpg");
                try { art = BitmapFactory.decodeStream(in, null, o); } finally { in.close(); }
            } catch (IOException e) { art = null; }
        }

        private void draw() {
            handler.removeCallbacks(frame);
            if (!visible) return;
            load();
            boolean playing = ((AudioManager) getSystemService(AUDIO_SERVICE)).isMusicActive();
            /* bars rise and sink gently when the music starts and stops */
            level = Math.max(0, Math.min(1, level + (playing ? 0.08f : -0.08f)));
            Surface surface = getSurfaceHolder().getSurface();
            if (surface.isValid()) {
                Canvas c = surface.lockHardwareCanvas();
                try { paint(c); } finally { surface.unlockCanvasAndPost(c); }
            }
            /* 24 frames a second while it moves, otherwise one look a second */
            handler.postDelayed(frame, playing || level > 0 ? 42 : 1000);
        }

        private void paint(Canvas c) {
            float w = c.getWidth(), h = c.getHeight();
            c.drawColor(0xff141826);
            if (art != null) {
                float scale = Math.max(w / art.getWidth(), h / art.getHeight());
                float aw = art.getWidth() * scale, ah = art.getHeight() * scale;
                at.set((w - aw) / 2, (h - ah) / 2, (w + aw) / 2, (h + ah) / 2);
                c.drawBitmap(art, null, at, picture);
            }
            if (level <= 0) return;
            double t = (System.currentTimeMillis() % 1000000L) / 1000.0;
            float step = w * 0.8f / BARS, x = w * 0.1f, base = h * 0.74f;
            for (int i = 0; i < BARS; i++, x += step) {
                double wave = 0.5 * Math.abs(Math.sin(t * 5.3 + i * 0.7)) + 0.3 * Math.abs(Math.sin(t * 8.9 + i * 1.9))
                        + 0.2 * Math.abs(Math.sin(t * 2.1 - i * 0.3));
                float shape = 0.35f + 0.65f * (float) Math.sin(Math.PI * (i + 0.5) / BARS);
                float high = (float) wave * shape * h * 0.085f * level;
                at.set(x + step * 0.22f, base - high - step * 0.3f, x + step * 0.78f, base + high + step * 0.3f);
                bar.setColor(ACCENT[sky]);
                bar.setAlpha((int) (210 * level));
                c.drawRoundRect(at, step * 0.3f, step * 0.3f, bar);
            }
        }
    }
}
