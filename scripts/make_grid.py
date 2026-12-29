#!/usr/bin/env python3
"""把多张图拼成网格预览图（只依赖 Pillow）。

用法: python make_grid.py a.png b.png c.png --cols 3 --cell 800 --gap 16 --out grid.jpg
"""
import argparse
import math
import os
import sys

try:
    from PIL import Image, ImageOps
except ImportError:
    sys.exit("缺少 Pillow：python -m pip install pillow")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("images", nargs="+")
    ap.add_argument("--cols", type=int, default=3)
    ap.add_argument("--cell", type=int, default=800)
    ap.add_argument("--gap", type=int, default=16)
    ap.add_argument("--bg", default="#FFFFFF")
    ap.add_argument("--out", default="grid.jpg")
    a = ap.parse_args()

    rows = math.ceil(len(a.images) / a.cols)
    W = a.cols * a.cell + (a.cols + 1) * a.gap
    H = rows * a.cell + (rows + 1) * a.gap
    canvas = Image.new("RGB", (W, H), a.bg)
    for i, p in enumerate(a.images):
        im = ImageOps.fit(Image.open(p).convert("RGB"), (a.cell, a.cell), Image.LANCZOS)
        r, c = divmod(i, a.cols)
        canvas.paste(im, (a.gap + c * (a.cell + a.gap), a.gap + r * (a.cell + a.gap)))
    if a.out.lower().endswith((".jpg", ".jpeg")):
        canvas.save(a.out, quality=92, subsampling=0)
    else:
        canvas.save(a.out)
    print(a.out, f"{W}x{H}")


if __name__ == "__main__":
    main()
