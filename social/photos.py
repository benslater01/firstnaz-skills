#!/usr/bin/env python3
"""Photo prep for FirstNaz social posts. Real photos only: this script crops and
resizes. It never generates, retouches, adds, or removes anything in a photo.

  python3 photos.py sheet <out.jpg> <photo> [<photo> ...]
      Numbered contact sheet (4 across) so you can look at a whole Sunday in one image.

  python3 photos.py split <wide.jpg> <out-prefix> [slides]
      Cut one wide design (a seamless carousel made in Canva or Sunday Social: 5400x1350 for
      five 4:5 slides, or 4320x1080 for four square slides; height is detected)
      into equal slides: <out-prefix>-1.jpg ... (default 5 slides).

  python3 photos.py crop <photo> <out.jpg> <format> [focusX focusY]
      format: feed (1080x1350, 4:5), square (1080x1080), story (1080x1920, 9:16),
              wide (1200x630, link/Facebook)
      focusX/focusY: 0-1, the point to keep centered (default 0.5 0.4, a bit above
      middle, where faces usually are). Output is a JPEG with all metadata removed
      (no GPS or camera data).
"""
import sys
from PIL import Image, ImageDraw, ImageFont, ImageOps

FORMATS = {"feed": (1080, 1350), "square": (1080, 1080), "story": (1080, 1920), "wide": (1200, 630)}


def load(path):
    return ImageOps.exif_transpose(Image.open(path)).convert("RGB")


def sheet(out, paths, cols=4, cell=420):
    rows = (len(paths) + cols - 1) // cols
    canvas = Image.new("RGB", (cols * cell, rows * cell), "white")
    draw = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", 36)
    except OSError:
        font = ImageFont.load_default()
    for i, p in enumerate(paths):
        im = load(p)
        im.thumbnail((cell - 10, cell - 10))
        x, y = (i % cols) * cell, (i // cols) * cell
        canvas.paste(im, (x + (cell - im.width) // 2, y + (cell - im.height) // 2))
        draw.rectangle([x + 6, y + 6, x + 62, y + 50], fill="black")
        draw.text((x + 12, y + 8), str(i + 1), fill="white", font=font)
    canvas.save(out, quality=80)
    for i, p in enumerate(paths):
        print(i + 1, p)


def crop(src, out, fmt, fx=0.5, fy=0.4):
    tw, th = FORMATS[fmt]
    im = load(src)
    scale = max(tw / im.width, th / im.height)
    w, h = round(im.width * scale), round(im.height * scale)
    im = im.resize((w, h), Image.LANCZOS)
    left = min(max(round(fx * w - tw / 2), 0), w - tw)
    top = min(max(round(fy * h - th / 2), 0), h - th)
    im.crop((left, top, left + tw, top + th)).save(out, "JPEG", quality=90, optimize=True)
    print(out, (tw, th))


def split(src, prefix, n=5):
    im = load(src)
    # Slide height follows the design: 4:5 (1350) or square (1080), whichever is closer.
    ratio = im.height * n / im.width
    h = 1080 if abs(ratio - 1) < abs(ratio - 1.25) else 1350
    im = im.resize((1080 * n, h), Image.LANCZOS) if im.size != (1080 * n, h) else im
    for i in range(n):
        out = f"{prefix}-{i + 1}.jpg"
        im.crop((i * 1080, 0, (i + 1) * 1080, h)).save(out, "JPEG", quality=92, optimize=True)
        print(out)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "sheet" and len(sys.argv) > 3:
        sheet(sys.argv[2], sys.argv[3:])
    elif cmd == "split" and len(sys.argv) in (4, 5):
        split(sys.argv[2], sys.argv[3], int(sys.argv[4]) if len(sys.argv) == 5 else 5)
    elif cmd == "crop" and len(sys.argv) in (5, 7):
        crop(sys.argv[2], sys.argv[3], sys.argv[4], *map(float, sys.argv[5:7]))
    else:
        sys.exit(__doc__)
