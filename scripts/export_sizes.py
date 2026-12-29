#!/usr/bin/env python3
"""按平台预设导出成图（只依赖 Pillow）。只做等比缩放 + 留白补边，绝不裁切商品。

用法:
  python export_sizes.py img.png --presets taobao_main douyin_3x4 --out-dir out/ --prefix 衬衫_01
  python export_sizes.py img.png --presets all --out-dir out/ --pad 255,255,255

预设:
  taobao_main     800x800    淘宝/天猫/拼多多/抖店主图（1:1）
  taobao_main_hd  1200x1200  高清 1:1 主图
  douyin_3x4      750x1000   抖店 3:4 主图 / 信息流
  xhs_3x4         1080x1440  小红书 3:4
  douyin_9x16     1080x1920  抖音/视频号 9:16
  amazon_main     2000x2000  亚马逊主图
"""
import argparse
import os
import sys

try:
    from PIL import Image
except ImportError:
    sys.exit("缺少 Pillow：python -m pip install pillow")

PRESETS = {
    "taobao_main": (800, 800),
    "taobao_main_hd": (1200, 1200),
    "douyin_3x4": (750, 1000),
    "xhs_3x4": (1080, 1440),
    "douyin_9x16": (1080, 1920),
    "amazon_main": (2000, 2000),
}


def border_color(im):
    """取四边中位色作为补边色，避免白边突兀。"""
    w, h = im.size
    px = im.load()
    step = max(1, min(w, h) // 120)
    rs, gs, bs = [], [], []
    for x in range(0, w, step):
        for y in (0, 1, h - 2, h - 1):
            r, g, b = px[x, y]
            rs.append(r); gs.append(g); bs.append(b)
    for y in range(0, h, step):
        for x in (0, 1, w - 2, w - 1):
            r, g, b = px[x, y]
            rs.append(r); gs.append(g); bs.append(b)
    rs.sort(); gs.sort(); bs.sort()
    n = len(rs) // 2
    return (rs[n], gs[n], bs[n])


def export(src, size, dst, pad="auto", quality=92, fmt="JPEG"):
    im = Image.open(src).convert("RGB")
    if pad == "auto":
        pad = border_color(im)
    tw, th = size
    sw, sh = im.size
    if abs(sw / sh - tw / th) <= 0.005:
        out = im.resize((tw, th), Image.LANCZOS)
    else:
        scale = min(tw / sw, th / sh)
        nw, nh = max(1, int(round(sw * scale))), max(1, int(round(sh * scale)))
        resized = im.resize((nw, nh), Image.LANCZOS)
        out = Image.new("RGB", (tw, th), pad)
        out.paste(resized, ((tw - nw) // 2, (th - nh) // 2))
    if fmt == "PNG":
        out.save(dst, optimize=True)
    else:
        out.save(dst, fmt, quality=quality, subsampling=0, optimize=True)
    return dst


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image")
    ap.add_argument("--presets", nargs="+", required=True, help="预设名，或 all")
    ap.add_argument("--out-dir", default="export")
    ap.add_argument("--prefix", default="")
    ap.add_argument("--pad", default="auto", help="补边颜色：auto（取边缘中位色）或 R,G,B")
    ap.add_argument("--format", choices=["JPEG", "PNG"], default="JPEG")
    ap.add_argument("--quality", type=int, default=92)
    a = ap.parse_args()

    names = list(PRESETS) if "all" in a.presets else a.presets
    unknown = [n for n in names if n not in PRESETS]
    if unknown:
        sys.exit(f"未知预设: {unknown}，可选: {', '.join(PRESETS)}")
    if a.pad == "auto":
        pad = "auto"
    else:
        pad = tuple(int(v) for v in a.pad.split(","))
        if len(pad) != 3:
            sys.exit("--pad 需要 auto 或 R,G,B 三个整数")
    os.makedirs(a.out_dir, exist_ok=True)
    stem = a.prefix or os.path.splitext(os.path.basename(a.image))[0]
    ext = ".png" if a.format == "PNG" else ".jpg"
    for n in names:
        w, h = PRESETS[n]
        dst = os.path.join(a.out_dir, f"{stem}_{n}{ext}")
        export(a.image, (w, h), dst, pad=pad, quality=a.quality, fmt=a.format)
        print(f"{n:15s} {w}x{h} -> {dst}")


if __name__ == "__main__":
    main()
