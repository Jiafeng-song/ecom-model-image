#!/usr/bin/env python3
"""电商成图质检脚本（只依赖 Pillow）。

用法:
  python qa_image.py img1.png [img2.jpg ...] [--ratio 3:4] [--min-long 1000] [--max-mb 3.0]
                     [--bg white|any] [--min-coverage 0.85] [--json]

检查项:
  format        JPG / PNG / WEBP
  size          长边 >= --min-long
  ratio         宽高比与 --ratio 误差 <= 1%（不传则跳过）
  file_size     <= --max-mb
  bg            边框带 2% 区域接近白色的比例（--bg white 时要求 >= 98%）
  coverage      主体包围盒最长边 / 画面最长边（--bg white 时要求 >= --min-coverage，默认 0.85）
  edge_clip     主体是否贴边或被裁切（贴边像素占比 > 0.2% 判 FAIL）

--fix-white OUT  把近白像素压成 #FFFFFF，按主体裁切后居中放进纯白方图（主体占 87%，长边 >= 1000）
"""
import argparse
import json
import os
import sys

try:
    from PIL import Image
except ImportError:
    sys.exit("缺少 Pillow：python -m pip install pillow")


def median(vals):
    vals = sorted(vals)
    return vals[len(vals) // 2]


def analyse(path, tolerance=6, subject_threshold=24):
    im = Image.open(path)
    w, h = im.size
    fmt = (im.format or "").upper()
    mb = os.path.getsize(path) / 1048576.0
    rgb = im.convert("RGB")

    scale = min(1.0, 640.0 / max(w, h))
    if scale < 1.0:
        sw, sh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
        small = rgb.resize((sw, sh), Image.BILINEAR)
    else:
        sw, sh = w, h
        small = rgb
    px = small.load()

    band = max(2, int(round(min(sw, sh) * 0.02)))

    def in_border(x, y):
        return x < band or y < band or x >= sw - band or y >= sh - band

    # 边框带中位色作为背景色估计
    rs, gs, bs = [], [], []
    step = max(1, band // 2)
    for y in range(0, sh, step):
        for x in range(0, sw, step):
            if in_border(x, y):
                r, g, b = px[x, y]
                rs.append(r)
                gs.append(g)
                bs.append(b)
    bg = (median(rs), median(gs), median(bs))

    border_total = 0
    border_white = 0
    subject_total = 0
    subject_edge = 0
    minx, miny, maxx, maxy = sw, sh, -1, -1
    for y in range(sh):
        for x in range(sw):
            r, g, b = px[x, y]
            d_bg = max(abs(r - bg[0]), abs(g - bg[1]), abs(b - bg[2]))
            is_subject = d_bg > subject_threshold
            if in_border(x, y):
                border_total += 1
                d_w = max(255 - r, 255 - g, 255 - b)
                if d_w <= tolerance:
                    border_white += 1
            if is_subject:
                subject_total += 1
                if x < minx:
                    minx = x
                if y < miny:
                    miny = y
                if x > maxx:
                    maxx = x
                if y > maxy:
                    maxy = y
                if x <= 1 or y <= 1 or x >= sw - 2 or y >= sh - 2:
                    subject_edge += 1

    white_border = border_white / border_total if border_total else 0.0
    bg_is_white = all(c >= 248 for c in bg)
    coverage = 0.0
    edge_ratio = 0.0
    if subject_total:
        bw = maxx - minx + 1
        bh = maxy - miny + 1
        coverage = max(bw / sw, bh / sh)
        edge_ratio = subject_edge / subject_total
    return dict(
        path=path, format=fmt, width=w, height=h, mb=round(mb, 3),
        bg_rgb=bg, bg_is_white=bg_is_white, white_border=round(white_border, 4),
        coverage=round(coverage, 4), edge_clip=round(edge_ratio, 4),
        subject_pixels=subject_total,
    )


def fix_white(src, dst, tolerance=14, target=0.87, bg_dist=28):
    """压白背景 -> 用边界泛洪找主体包围盒 -> 居中放进纯白方图。"""
    from collections import deque
    im = Image.open(src).convert("RGB")
    w, h = im.size
    px = im.load()
    for y in range(h):
        for x in range(w):
            r, g, b = px[x, y]
            if max(255 - r, 255 - g, 255 - b) <= tolerance:
                px[x, y] = (255, 255, 255)

    # 在缩小图上泛洪，从四边所有近白像素向内扩散，标出连通背景
    scale = min(1.0, 512.0 / max(w, h))
    sw, sh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
    small = im.resize((sw, sh), Image.BILINEAR)
    sp = small.load()

    def is_bg(x, y):
        r, g, b = sp[x, y]
        return max(255 - r, 255 - g, 255 - b) <= bg_dist

    seen = [[False] * sw for _ in range(sh)]
    dq = deque()
    for x in range(sw):
        for y in (0, sh - 1):
            if not seen[y][x] and is_bg(x, y):
                seen[y][x] = True
                dq.append((x, y))
    for y in range(sh):
        for x in (0, sw - 1):
            if not seen[y][x] and is_bg(x, y):
                seen[y][x] = True
                dq.append((x, y))
    while dq:
        x, y = dq.popleft()
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < sw and 0 <= ny < sh and not seen[ny][nx] and is_bg(nx, ny):
                seen[ny][nx] = True
                dq.append((nx, ny))

    minx, miny, maxx, maxy = sw, sh, -1, -1
    for y in range(sh):
        for x in range(sw):
            if not seen[y][x]:
                if x < minx:
                    minx = x
                if y < miny:
                    miny = y
                if x > maxx:
                    maxx = x
                if y > maxy:
                    maxy = y
    if maxx < 0:
        sys.exit("未检测到主体，无法修复")
    # 映射回原图坐标并留 4px 安全边
    k = 1.0 / scale
    x0 = max(0, int(minx * k) - 4)
    y0 = max(0, int(miny * k) - 4)
    x1 = min(w, int((maxx + 1) * k) + 4)
    y1 = min(h, int((maxy + 1) * k) + 4)
    im = im.crop((x0, y0, x1, y1))
    side = max(1000, int(round(max(im.size) / target)))
    canvas = Image.new("RGB", (side, side), (255, 255, 255))
    canvas.paste(im, ((side - im.width) // 2, (side - im.height) // 2))
    if dst.lower().endswith((".jpg", ".jpeg")):
        canvas.save(dst, quality=95, subsampling=0)
    else:
        canvas.save(dst)
    return dst


def parse_ratio(text):
    a, b = text.replace("：", ":").split(":")
    return float(a) / float(b)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("images", nargs="+")
    ap.add_argument("--ratio", help="期望宽高比，如 3:4 / 1:1 / 9:16")
    ap.add_argument("--min-long", type=int, default=800)
    ap.add_argument("--max-mb", type=float, default=3.0)
    ap.add_argument("--bg", choices=["any", "white"], default="any")
    ap.add_argument("--min-coverage", type=float, default=0.85)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--fix-white", metavar="OUT")
    a = ap.parse_args()

    results = []
    all_ok = True
    for path in a.images:
        r = analyse(path)
        checks = {}
        checks["format"] = (r["format"] in ("JPEG", "PNG", "WEBP"), f"{r['format'] or '未知'} {r['width']}x{r['height']}")
        checks["size"] = (max(r["width"], r["height"]) >= a.min_long,
                          f"长边 {max(r['width'], r['height'])}px（要求 >= {a.min_long}）")
        if a.ratio:
            want = parse_ratio(a.ratio)
            got = r["width"] / r["height"]
            checks["ratio"] = (abs(got - want) <= want * 0.01,
                               f"{r['width']}x{r['height']} 比例 {got:.3f}（要求 {a.ratio} = {want:.3f}）")
        checks["file_size"] = (r["mb"] <= a.max_mb, f"{r['mb']} MB（上限 {a.max_mb} MB）")
        if a.bg == "white":
            checks["bg"] = (r["white_border"] >= 0.98,
                            f"边框带近白占比 {r['white_border']:.1%}（要求 >= 98%），背景色 {r['bg_rgb']}")
            checks["coverage"] = (r["coverage"] >= a.min_coverage,
                                  f"主体占画面 {r['coverage']:.1%}（要求 >= {a.min_coverage:.0%}）")
        else:
            checks["bg"] = (True, f"背景色估计 {r['bg_rgb']}，近白 {r['bg_is_white']}（仅参考）")
        if a.bg == "white":
            checks["edge_clip"] = (r["edge_clip"] <= 0.002,
                                   f"贴边主体像素占比 {r['edge_clip']:.3%}（>0.2% 视为被裁切）")
        else:
            # 非白底场景背景有渐变/道具，主体检测不可靠，只作提示
            checks["edge_clip"] = (True,
                                   f"贴边估计 {r['edge_clip']:.2%}（非白底仅参考，请人工确认商品未被裁切）")
        ok = all(v[0] for v in checks.values())
        all_ok = all_ok and ok
        results.append(dict(path=path, pass_=ok, **{k: {"pass": v[0], "detail": v[1]} for k, v in checks.items()}))

    if a.json:
        print(json.dumps({"pass": all_ok, "images": results}, ensure_ascii=False, indent=2))
    else:
        for r in results:
            print(f"== {os.path.basename(r['path'])} -> {'PASS' if r['pass_'] else 'FAIL'}")
            for k, v in r.items():
                if isinstance(v, dict):
                    print(f"  [{'PASS' if v['pass'] else 'FAIL'}] {k:10s} {v['detail']}")
        print("RESULT:", "PASS" if all_ok else "FAIL")

    if a.fix_white:
        print("fixed ->", fix_white(a.images[0], a.fix_white))
    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    main()
