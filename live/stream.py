#!/usr/bin/env python3
"""GoalZone live studio encoder: PIL scene + approved voice -> YouTube RTMP.

Scene (score bug + status + headline + legal strip) is rendered with PIL
(ffmpeg drawtext renders Arabic as tofu on this box) and piped as rawvideo
to ffmpeg at 30fps. State text in state/*.txt is re-read whenever it
changes, so update_state.py changes appear live without restarting.

The stream key is NEVER passed in chat or stored in the workspace.
It is read from, in order:
  1. environment variable YT_STREAM_KEY
  2. ~/.config/goalzone/stream_key  (chmod 600, outside the workspace)
It is never printed; logs mask it.

Usage:
  stream.py --dry-run [--seconds 35] [--out test.flv]   # local encode test
  stream.py --live                                       # push RTMP to YouTube
"""
import argparse, os, subprocess, sys, time
from pathlib import Path
from PIL import Image, ImageDraw, ImageEnhance, ImageFont

HERE = Path(__file__).resolve().parent
COVER = HERE / "assets" / "cover.png"
VOICE = HERE / "assets" / "voice.mp3"
import glob
_cands = glob.glob("/usr/share/fonts/**/NotoSansArabic-Bold.ttf", recursive=True) + glob.glob("/usr/share/fonts/**/NotoNaskhArabic-Bold.ttf", recursive=True)
FONT = _cands[0] if _cands else "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
LEGAL = "استوديو تحليلي فقط : لا يعرض صورة المباراة : المشاهدة الرسمية على قنوات ثمانية"
W, H, FPS = 1280, 720, 10  # pipe 10fps static scene; ffmpeg duplicates to 30

def font(size): return ImageFont.truetype(FONT, size)

def centered(d, y, text, size, fill, box):
    f = font(size)
    bbox = d.textbbox((0, 0), text, font=f, direction="rtl", language="ar")
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    x = (W - tw) // 2
    d.rounded_rectangle([x - 24, y - 10, x + tw + 24, y + th + 22], 16, fill=box)
    d.text((W // 2, y + th // 2 + 4), text, font=f, fill=fill,
           anchor="mm", direction="rtl", language="ar")

def render(state):
    img = Image.open(COVER).convert("RGB").resize((W, H))
    img = ImageEnhance.Brightness(img).enhance(0.82)
    d = ImageDraw.Draw(img, "RGBA")
    centered(d, 28, state["score"], 62, "white", (0, 0, 0, 200))
    centered(d, 138, state["status"], 38, "yellow", (0, 0, 0, 170))
    centered(d, 532, state["headline"], 42, "white", (10, 61, 46, 220))
    d.rectangle([0, 652, W, H], fill=(0, 0, 0, 225))
    d.text((W // 2, 686), LEGAL, font=font(29), fill="white",
           anchor="mm", direction="rtl", language="ar")
    return img.tobytes()

def read_state():
    return {n: (HERE / "state" / f"{n}.txt").read_text(encoding="utf-8").strip()
            for n in ("score", "status", "headline")}

def ffmpeg_cmd(out_url):
    return ["ffmpeg", "-y", "-hide_banner", "-loglevel", "warning", "-stats",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
            "-r", str(FPS), "-i", "pipe:0",
            "-re", "-stream_loop", "-1", "-i", str(VOICE),
            "-filter_complex",
            "[0:v]fps=30[v];[1:a]aresample=48000[a]",
            "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-preset", "ultrafast", "-tune", "zerolatency",
            "-profile:v", "high",
            "-pix_fmt", "yuv420p",
            "-b:v", "2500k", "-maxrate", "2500k", "-bufsize", "5000k",
            "-g", "60", "-keyint_min", "60", "-sc_threshold", "0",
            "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2",
            "-max_muxing_queue_size", "1024", "-shortest",
            "-f", "flv", out_url]

def load_key():
    key = os.environ.get("YT_STREAM_KEY", "").strip()
    if key: return key
    p = Path.home() / ".config/goalzone/stream_key"
    return p.read_text().strip() if p.exists() else ""

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--seconds", type=int, default=None)
    ap.add_argument("--out", default=str(HERE / "dry-run.flv"))
    ap.add_argument("--ingest", default="rtmp://a.rtmp.youtube.com/live2")
    a = ap.parse_args()
    for f in (COVER, VOICE):
        if not f.exists(): sys.exit(f"missing asset: {f}")

    if a.live:
        key = load_key()
        if not key:
            sys.exit("No stream key. Put it in ~/.config/goalzone/stream_key "
                     "(chmod 600) or YT_STREAM_KEY env. Never paste it in chat.")
        url = f"{a.ingest.rstrip('/')}/{key}"
        print(f"Pushing RTMP to {a.ingest}/<key hidden> ... Ctrl-C to stop.")
    else:
        url = a.out
        print(f"Dry run -> {url} (no network, no key needed)")

    # Push-triggered runs pass --seconds 180 (3-min test). An optional
    # state/test_minutes.txt (1-15) lengthens ONLY that short test so the
    # Studio preview can be checked while the encoder is still connected;
    # a real dispatch (minutes > 3) always ignores it.
    if a.seconds and a.seconds <= 180:
        tm = HERE / "state" / "test_minutes.txt"
        if tm.exists():
            try:
                mins = int(tm.read_text().strip())
            except ValueError:
                mins = 0
            if 1 <= mins <= 15:
                a.seconds = mins * 60
                print(f"test window extended to {mins} minutes", flush=True)
    proc = subprocess.Popen(ffmpeg_cmd(url), stdin=subprocess.PIPE)
    state, frame = read_state(), None
    frame = render(state)
    start, sent = time.monotonic(), 0
    try:
        while True:
            if a.seconds and time.monotonic() - start >= a.seconds:
                break
            if proc.poll() is not None:
                print(f"ffmpeg exited early rc={proc.returncode} after "
                      f"{sent} frames / {time.monotonic()-start:.0f}s",
                      flush=True)
                break
            if sent % FPS == 0:  # check state once a second
                new = read_state()
                if new != state:
                    state, frame = new, render(new)
                    print("scene updated:", state, flush=True)
                if sent % (FPS * 30) == 0:
                    print(f"streaming: {sent} frames, "
                          f"{time.monotonic()-start:.0f}s elapsed",
                          flush=True)
            proc.stdin.write(frame)
            sent += 1
            target = start + sent / FPS
            delay = target - time.monotonic()
            if delay > 0: time.sleep(delay)
    except (KeyboardInterrupt, BrokenPipeError):
        pass
    finally:
        try: proc.stdin.close()
        except BrokenPipeError: pass
        proc.wait(timeout=30)
    print(f"done: {sent} frames, ffmpeg exit {proc.returncode}")
    return proc.returncode

if __name__ == "__main__":
    sys.exit(main())
