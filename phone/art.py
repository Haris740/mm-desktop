from PIL import Image, ImageFilter
import sys
# The "island" pictures from https://github.com/TobiZog/cinnamon-dynamic-wallpaper (GPL-3.0).
# Give the folder that holds them: python3 art.py path/to/included_image_sets/island/
D = sys.argv[1].rstrip('/') + '/'
W, H, TOP = 1080, 2340, 1010
def mean(im, box): return im.crop(box).resize((1, 1), Image.BOX).getpixel((0, 0))
for name, n in (('night', 0), ('sunrise', 1), ('day', 4), ('sunset', 6)):
    art = Image.open(D + '%d.jpg' % n).convert('RGB').crop((900, 560, 3300, 2160))
    art = art.resize((W, round(1600 * W / 2400)), Image.LANCZOS)
    top, low = mean(art, (0, 0, W, 14)), mean(art, (0, art.height - 14, W, art.height))
    out = Image.new('RGB', (W, H), top)
    up = tuple(int(c * 0.78) for c in top)
    for y in range(TOP):
        t = y / TOP
        out.paste(tuple(int(a + (b - a) * t) for a, b in zip(up, top)), (0, y, W, y + 1))
    bottom = TOP + art.height
    down = tuple(int(c * 0.6) for c in low)
    for y in range(bottom, H):
        t = (y - bottom) / (H - bottom)
        out.paste(tuple(int(a + (b - a) * t) for a, b in zip(low, down)), (0, y, W, y + 1))
    mask = Image.new('L', art.size, 255)
    for y in range(170):
        v = int(255 * (y / 170) ** 1.3)
        mask.paste(v, (0, y, W, y + 1))
    for y in range(90):
        mask.paste(int(255 * y / 90), (0, art.height - 1 - y, W, art.height - y))
    out.paste(low, (0, TOP + art.height // 2, W, bottom))
    out.paste(art, (0, TOP), mask)
    out.save('assets/%s.jpg' % name, quality=84, optimize=True)
