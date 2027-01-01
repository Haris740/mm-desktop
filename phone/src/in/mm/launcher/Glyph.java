package in.mm.launcher;

import java.util.Arrays;

/* Lifts the symbol out of any icon (coloured or black and white) so it can be
   drawn in one theme colour. Plain arithmetic, so it can be tested on a PC. */
public final class Glyph {
    public static int[] make(int[] px, int size, int colour) {
        /* the icon's own backdrop: the usual colour on a ring inside its edge */
        int n = 72, found = 0;
        int[] r = new int[n], g = new int[n], b = new int[n];
        for (int i = 0; i < n; i++) {
            double a = 2 * Math.PI * i / n;
            int x = (int) (size / 2.0 + Math.cos(a) * size * 0.40), y = (int) (size / 2.0 + Math.sin(a) * size * 0.40);
            int c = px[y * size + x];
            if ((c >>> 24) > 200) {
                r[found] = (c >> 16) & 255;
                g[found] = (c >> 8) & 255;
                b[found] = c & 255;
                found++;
            }
        }
        boolean plate = found > n * 6 / 10;
        int br = 0, bg = 0, bb = 0;
        if (plate) {
            Arrays.sort(r, 0, found);
            Arrays.sort(g, 0, found);
            Arrays.sort(b, 0, found);
            br = r[found / 2];
            bg = g[found / 2];
            bb = b[found / 2];
        }
        int[] strength = new int[px.length];
        int visible = 0, solid = 0;
        for (int i = 0; i < px.length; i++) {
            int c = px[i], alpha = c >>> 24;
            int s = alpha;
            if (plate) {
                int d = Math.max(Math.abs(((c >> 16) & 255) - br),
                        Math.max(Math.abs(((c >> 8) & 255) - bg), Math.abs((c & 255) - bb)));
                s = alpha * Math.max(0, Math.min(255, (d - 28) * 4)) / 255;
            }
            strength[i] = s;
            if (alpha > 128) solid++;
            if (s > 128) visible++;
        }
        /* nothing stood out (a very subtle icon): keep its shading instead */
        if (visible < solid / 60) {
            for (int i = 0; i < px.length; i++) {
                int c = px[i];
                int lum = (((c >> 16) & 255) * 3 + ((c >> 8) & 255) * 6 + (c & 255)) / 10;
                strength[i] = (c >>> 24) * (60 + lum * 195 / 255) / 255;
            }
        }
        int[] out = new int[px.length];
        for (int i = 0; i < px.length; i++) out[i] = (strength[i] << 24) | (colour & 0xffffff);
        return out;
    }
}
