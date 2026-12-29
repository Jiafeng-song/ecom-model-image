#!/usr/bin/env python3
"""从帧里裁出单个商品区域作参考图（只依赖 Pillow）。

用法:
  python crop_ref.py frame.jpg --box 0.10,0.05,0.55,0.95 --out ref_sku1.jpg
  python crop_ref.py frame.jpg --box 200,100,900,1100 --out ref.jpg   # 像素坐标（任一分量 >1 视为像素）

--box 为 x0,y0,x1,y1；--pad 为四周外扩比例（默认 0.03）；输出长边 <= --max-side，JPEG 质量 90。
"""
import argparse
import os
import sys

try:
    from PIL import Image
except ImportError:
    sys.exit("缺少 Pillow：python -m pip install pillow")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image")
    ap.add_argument("--box", required=True, help="x0,y0,x1,y1（0-1 归一化或像素）")
    ap.add_argument("--out", required=True)
    ap.add_argument("--pad", type=float, default=0.03)
    ap.add_argument("--max-side", type=int, default=1024)
    a = ap.parse_args()

    im = Image.open(a.image).convert("RGB")
    w, h = im.size
    vals = [float(v) for v in a.box.split(",")]
    if len(vals) != 4:
        sys.exit("--box 需要 4 个数字")
    if max(vals) <= 1.0:
        x0, y0, x1, y1 = vals[0] * w, vals[1] * h, vals[2] * w, vals[3] * h
    else:
        x0, y0, x1, y1 = vals
    bw, bh = x1 - x0, y1 - y0
    x0 -= bw * a.pad
    y0 -= bh * a.pad
    x1 += bw * a.pad
    y1 += bh * a.pad
    x0, y0 = max(0, int(x0)), max(0, int(y0))
    x1, y1 = min(w, int(x1)), min(h, int(y1))
    if x1 - x0 < 8 or y1 - y0 < 8:
        sys.exit("裁剪区域过小，检查 --box 坐标")
    im = im.crop((x0, y0, x1, y1))
    scale = min(1.0, a.max_side / max(im.size))
    if scale < 1.0:
        im = im.resize((int(im.width * scale), int(im.height * scale)), Image.LANCZOS)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    if a.out.lower().endswith(".png"):
        im.save(a.out)
    else:
        im.save(a.out, quality=90, subsampling=0)
    print(f"{a.out} {im.size[0]}x{im.size[1]} (crop from {w}x{h})")


if __name__ == "__main__":
    main()
