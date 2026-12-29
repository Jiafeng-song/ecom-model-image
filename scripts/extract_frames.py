#!/usr/bin/env python3
"""视频抽帧 + 去重 + 联系表（依赖 opencv-python-headless 与 Pillow）。

用法:
  python extract_frames.py video.mp4 --out frames/ --every 1.0 --max-frames 48
  python extract_frames.py video.mp4 --out frames/ --every 0.5 --scene-threshold 0.30 --sheet frames/contact_sheet.jpg

输出:
  frames/frame_001_0.0s.jpg ...   按时间命名的关键帧（长边 <= --width）
  frames/contact_sheet.jpg        带时间戳的网格预览
  stdout JSON                     时长、分辨率、抽帧数、场景切换时间点

抽帧逻辑:
  1. 按 --every 秒取样；若时长/间隔超过 --max-frames，自动放大间隔
  2. 相邻帧 HSV 直方图相关性 >= 0.998 视为重复，跳过
  3. 相关性低于 1 - --scene-threshold 记为场景切换点（scene_cuts）
"""
import argparse
import json
import os
import shutil
import sys
import tempfile

try:
    import cv2
except ImportError:
    sys.exit("缺少 OpenCV：python -m pip install opencv-python-headless")

try:
    from PIL import Image, ImageDraw
except ImportError:
    sys.exit("缺少 Pillow：python -m pip install pillow")


def ascii_video_path(video):
    """OpenCV 的 VideoCapture 在 Windows 下不认中文路径，非 ASCII 路径先复制到临时目录。"""
    if video.isascii():
        return video, None
    ext = os.path.splitext(video)[1] or ".mp4"
    tmp = os.path.join(tempfile.gettempdir(), "wb_video_" + str(os.getpid()) + ext)
    shutil.copyfile(video, tmp)
    return tmp, tmp


def save_jpg(frame, path, quality=88):
    ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if ok:
        buf.tofile(path)


def hist_of(frame):
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    h = cv2.calcHist([hsv], [0, 1], None, [32, 32], [0, 180, 0, 256])
    cv2.normalize(h, h)
    return h


def build_sheet(items, out_path, cols=5, cell_w=360, gap=8):
    if not items:
        return None
    cell_h = int(cell_w * 9 / 16)
    rows = (len(items) + cols - 1) // cols
    W = cols * cell_w + (cols + 1) * gap
    H = rows * (cell_h + 22) + (rows + 1) * gap
    canvas = Image.new("RGB", (W, H), (245, 245, 245))
    draw = ImageDraw.Draw(canvas)
    try:
        from PIL import ImageFont
        font = ImageFont.load_default(size=15)
    except Exception:
        font = None
    for i, (path, label) in enumerate(items):
        im = Image.open(path).convert("RGB")
        im.thumbnail((cell_w, cell_h))
        r, c = divmod(i, cols)
        x = gap + c * (cell_w + gap)
        y = gap + r * (cell_h + 22 + gap)
        canvas.paste(im, (x + (cell_w - im.width) // 2, y + (cell_h - im.height) // 2))
        draw.text((x + 2, y + cell_h + 2), label, fill=(30, 30, 30), font=font)
    canvas.save(out_path, quality=88)
    return out_path


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--out", default="frames")
    ap.add_argument("--every", type=float, default=1.0, help="抽帧间隔秒")
    ap.add_argument("--max-frames", type=int, default=48)
    ap.add_argument("--scene-threshold", type=float, default=0.30, help="直方图差异超过该值记为场景切换")
    ap.add_argument("--width", type=int, default=1280, help="保存帧的长边上限")
    ap.add_argument("--cols", type=int, default=5)
    ap.add_argument("--sheet", default=None, help="联系表路径，默认 <out>/contact_sheet.jpg")
    ap.add_argument("--jpg-quality", type=int, default=88)
    a = ap.parse_args()

    if not os.path.isfile(a.video):
        sys.exit(f"找不到视频: {a.video}")
    os.makedirs(a.out, exist_ok=True)
    sheet_path = a.sheet or os.path.join(a.out, "contact_sheet.jpg")

    cap_path, tmp_copy = ascii_video_path(a.video)
    cap = cv2.VideoCapture(cap_path)
    if not cap.isOpened():
        sys.exit(f"无法打开视频（编码不支持？）: {a.video}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
    duration = total / fps if total > 0 and fps > 0 else 0.0

    interval = a.every
    if duration > 0:
        interval = max(interval, duration / max(1, a.max_frames))
    step = max(1, int(round(fps * interval)))

    prev_hist = None
    saved = []
    scene_cuts = []
    idx = 0
    frame_no = 0
    while True:
        ok = cap.grab()
        if not ok:
            break
        if frame_no % step == 0:
            ok, frame = cap.retrieve()
            if not ok:
                break
            hist = hist_of(frame)
            if prev_hist is not None:
                corr = float(cv2.compareHist(prev_hist, hist, cv2.HISTCMP_CORREL))
            else:
                corr = 0.0
            t = frame_no / fps
            if prev_hist is None or corr < 0.995:
                scale = min(1.0, a.width / max(frame.shape[0], frame.shape[1]))
                if scale < 1.0:
                    frame = cv2.resize(frame, (int(frame.shape[1] * scale), int(frame.shape[0] * scale)), interpolation=cv2.INTER_AREA)
                idx += 1
                name = f"frame_{idx:03d}_{t:.1f}s.jpg"
                path = os.path.join(a.out, name)
                save_jpg(frame, path, a.jpg_quality)
                saved.append((path, f"{idx:03d}  t={t:.1f}s"))
                if prev_hist is not None and corr < (1.0 - a.scene_threshold):
                    scene_cuts.append(round(t, 2))
            prev_hist = hist
        frame_no += 1
    cap.release()
    if tmp_copy and os.path.exists(tmp_copy):
        try:
            os.remove(tmp_copy)
        except OSError:
            pass

    sheet = build_sheet(saved, sheet_path, cols=a.cols)
    info = {
        "video": a.video,
        "width": w,
        "height": h,
        "fps": round(fps, 2),
        "duration_s": round(duration, 1),
        "interval_s": round(interval, 2),
        "saved_frames": len(saved),
        "scene_cuts_s": scene_cuts,
        "frames_dir": os.path.abspath(a.out),
        "contact_sheet": os.path.abspath(sheet) if sheet else None,
    }
    print(json.dumps(info, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
