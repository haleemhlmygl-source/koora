#!/usr/bin/env python3
"""GoalZone live commentary encoder v2 - event-driven, not a loop.

Scene (score/status/headline) + spoken commentary update per event:
  * manual/test events polled from live/state/events.json on GitHub main
  * live score polled from ESPN Egypt Cup scoreboard (if it carries the match)
  * test simulation (state/mode.txt = "test", only well before kickoff):
    fake goal, yellow card, halftime, second half, fulltime
Commentary speech: edge-tts (Egyptian voice) generated per event in the
runner; if that fails, pre-generated fallback clips in assets/clips/*.mp3.b64.
Between events a short varied update is spoken every ~80s with the current
score/elapsed time. No match picture, no rebroadcast, no betting.

Stream key: env YT_STREAM_KEY or ~/.config/goalzone/stream_key. Never printed.
"""
import argparse, asyncio, base64, glob, json, os, queue, subprocess, sys
import threading, time, urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
RIYADH = timezone(timedelta(hours=3))
KICKOFF = datetime(2027, 1, 1, 18, 0, tzinfo=RIYADH)
HOME, AWAY = "الأهلي", "منتخب السويس"
LEGAL = "تعليق وتحليل فقط - لا يعرض صورة المباراة - المشاهدة الرسمية على أون سبورت"
W, H, FPS = 1280, 720, 10
SR = 48000
_cands = glob.glob("/usr/share/fonts/**/NotoSansArabic-Bold.ttf", recursive=True) \
    + glob.glob("/usr/share/fonts/**/NotoKufiArabic-Bold.ttf", recursive=True) \
    + glob.glob("/usr/share/fonts/**/NotoNaskhArabic-Bold.ttf", recursive=True)
FONT = _cands[0] if _cands else "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
EVENTS_URL = ("https://raw.githubusercontent.com/haleemhlmygl-source/koora/"
              "main/live/state/events.json")
ESPN_URLS = [
    "https://site.api.espn.com/apis/site/v2/sports/soccer/egy.cup/scoreboard?dates=20270101",
    "https://site.api.espn.com/apis/site/v2/sports/soccer/egy.1/scoreboard?dates=20270101",
]

def log(*a): print(*a, flush=True)
def font(size): return ImageFont.truetype(FONT, size)

# ---------------- state ----------------
class State:
    def __init__(self):
        self.lock = threading.Lock()
        self.home, self.away = 0, 0
        self.status = "قبل المباراة"
        self.headline = "كأس مصر، دور الستة عشر - التعليق يتحدث مع الأحداث"
        self.phase = "pre"          # pre/first/halftime/second/extra/pens/full
        self.minute = None          # from feed only
        self.feed = False
        self.seq = -1
        self.fulltime_at = None
        self.dirty = True
    def snap(self):
        with self.lock:
            return (self.home, self.away, self.status, self.headline)
    def update(self, **kw):
        with self.lock:
            changed = False
            for k, v in kw.items():
                if getattr(self, k) != v:
                    setattr(self, k, v); changed = True
            if changed: self.dirty = True
            return changed

ST = State()
SPEAK_Q = queue.Queue()      # (text, clip_name)
AUDIO_Q = queue.Queue()      # pcm bytes
LAST_SPOKE = [0.0]
_TTS_LOCK = threading.Lock()
STOP = threading.Event()

# ---------------- scene ----------------
def text_w(d, text, size):
    b = d.textbbox((0, 0), text, font=font(size), direction="rtl", language="ar")
    return b[2] - b[0]

def draw_center(d, cx, cy, text, size, fill):
    d.text((cx, cy), text, font=font(size), fill=fill, anchor="mm",
           direction="rtl", language="ar")

def render():
    home, away, status, headline = ST.snap()
    img = Image.new("RGB", (W, H), (4, 42, 28))
    d = ImageDraw.Draw(img, "RGBA")
    for y in range(H):  # subtle vertical gradient
        d.line([(0, y), (W, y)], fill=(4, 42 + y // 18, 28 + y // 30))
    d.rectangle([0, 0, W, 104], fill=(192, 0, 28))
    draw_center(d, W // 2, 54, "بث مباشر مباراة الأهلي", 56, "white")
    # status pill
    sw = text_w(d, status, 36) + 56
    d.rounded_rectangle([(W - sw) // 2, 128, (W + sw) // 2, 190], 30, fill=(0, 128, 64))
    draw_center(d, W // 2, 160, status, 36, "white")
    # teams + score (RTL: home right)
    draw_center(d, 990, 300, HOME, 74, "white")
    draw_center(d, 270, 300, AWAY, 58, "white")
    draw_center(d, W // 2, 298, f"{home} - {away}", 84, (255, 210, 0))
    draw_center(d, W // 2, 408, "كأس مصر - دور الستة عشر", 44, (255, 210, 0))
    # headline box (wrap by shrinking)
    size = 40
    while size > 24 and text_w(d, headline, size) > W - 120:
        size -= 2
    d.rounded_rectangle([60, 468, W - 60, 560], 18, fill=(0, 0, 0, 150))
    draw_center(d, W // 2, 514, headline, size, "white")
    draw_center(d, W // 2, 606, "تعليق حي يتحدث مع الأحداث لحظة بلحظة", 32, (180, 230, 200))
    d.rectangle([0, 652, W, H], fill=(0, 0, 0))
    draw_center(d, W // 2, 686, LEGAL, 27, "white")
    latin = ImageFont.truetype(
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 28)
    d.text((24, 686), "GoalZone", font=latin, fill=(255, 210, 0), anchor="lm")
    d.text((W - 24, 686), "ON Sport", font=latin, fill=(255, 210, 0), anchor="rm")
    return img.tobytes()

# ---------------- audio ----------------
def decode_mp3(path):
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path),
                        "-f", "s16le", "-ar", str(SR), "-ac", "2", "-"],
                       capture_output=True)
    return p.stdout

CLIPS = {}
def load_clips():
    cdir = HERE / "assets" / "clips"
    if cdir.exists():
        for f in sorted(cdir.glob("*.mp3.b64")):
            try:
                raw = base64.b64decode(f.read_text())
                tmp = Path("/tmp") / (f.stem + ".mp3")
                tmp.write_bytes(raw)
                pcm = decode_mp3(tmp)
                if pcm: CLIPS[f.stem.replace(".mp3", "")] = pcm
            except Exception as e:
                log("clip load failed", f.name, e)
    log("fallback clips loaded:", sorted(CLIPS))

_edge_ok = [None]
def tts_pcm(text):
    with _TTS_LOCK:
        return _tts_pcm_locked(text)

def _tts_pcm_locked(text):
    """Generate speech with edge-tts; return pcm or None."""
    if _edge_ok[0] is False:
        return None
    try:
        import edge_tts
    except ImportError:
        log("installing edge-tts ...")
        r = subprocess.run([sys.executable, "-m", "pip", "install", "-q",
                            "--user", "edge-tts"], capture_output=True, text=True)
        log("pip edge-tts rc", r.returncode)
        try:
            import edge_tts
        except ImportError:
            _edge_ok[0] = False
            return None
    try:
        out = "/tmp/tts-event.mp3"
        async def go():
            c = edge_tts.Communicate(text, "ar-EG-ShakirNeural", rate="+10%")
            await c.save(out)
        asyncio.run(asyncio.wait_for(go(), timeout=25))
        pcm = decode_mp3(out)
        if pcm:
            _edge_ok[0] = True
            return pcm
    except Exception as e:
        log("edge-tts failed:", type(e).__name__, str(e)[:160])
        _edge_ok[0] = False
    return None

def announcer():
    while not STOP.is_set():
        try:
            text, clip = SPEAK_Q.get(timeout=1)
        except queue.Empty:
            continue
        if text and _edge_ok[0] is None and clip in CLIPS:
            pcm = None  # use clip now; edge warms up in background
        else:
            pcm = tts_pcm(text) if text else None
        src = "edge-tts"
        if not pcm and clip in CLIPS:
            pcm, src = CLIPS[clip], f"clip:{clip}"
        if pcm:
            AUDIO_Q.put(pcm)
            LAST_SPOKE[0] = time.time()
            log(f"ANNOUNCE [{src}] {len(pcm)//(SR*4)}s:", (text or clip)[:120])
        else:
            log("ANNOUNCE FAILED (no audio):", (text or clip)[:120])

def speak(text, clip=None):
    SPEAK_Q.put((text, clip))

def audio_writer(wfd):
    # Very low pink-ish noise instead of digital silence, so YouTube does
    # not flag audio bitrate 0 between commentary phrases.
    import random, struct
    rnd = random.Random(7); last = 0.0; vals = []
    for _ in range(SR // 10):
        last = 0.98 * last + 0.02 * rnd.uniform(-1, 1)
        v = int(max(-1, min(1, last * 3)) * 220)  # ~ -43 dB
        vals.append(struct.pack("<hh", v, v))
    silence = b"".join(vals)
    buf = b""
    start = time.monotonic(); sent = 0
    with os.fdopen(wfd, "wb") as f:
        while not STOP.is_set():
            if not buf:
                try:
                    buf = AUDIO_Q.get_nowait()
                except queue.Empty:
                    buf = silence
            chunk, buf = buf[:len(silence)], buf[len(silence):]
            if len(chunk) < len(silence):
                chunk = chunk + b"\x00" * (len(silence) - len(chunk))
            try:
                f.write(chunk)
            except BrokenPipeError:
                break
            sent += 1
            delay = start + sent / 10 - time.monotonic()
            if delay > 0: time.sleep(delay)

# ---------------- events ----------------
def score_line():
    return f"{HOME} {ST.home}، {AWAY} {ST.away}"

def apply_event(ev, source):
    """ev keys: home, away, status, headline, phase, minute, say, clip"""
    old_home, old_away, old_phase = ST.home, ST.away, ST.phase
    kw = {}
    for k in ("home", "away", "status", "headline", "phase", "minute"):
        if k in ev and ev[k] is not None:
            kw[k] = ev[k]
    ST.update(**kw)
    log(f"EVENT [{source}]", json.dumps(ev, ensure_ascii=False)[:300])
    say, clip = ev.get("say"), ev.get("clip")
    if not say and not clip:
        if ST.home > old_home:
            say = f"جوووول! {HOME} يسجل! النتيجة دلوقتي {score_line()}."
            clip = "goal_ahly"
        elif ST.away > old_away:
            say = f"هدف ل{AWAY}! النتيجة دلوقتي {score_line()}."
            clip = "goal_suez"
        elif ST.phase != old_phase:
            say, clip = {
                "first": ("صافرة البداية! انطلقت المباراة.", "kickoff"),
                "halftime": (f"نهاية الشوط الأول. النتيجة {score_line()}.", "halftime"),
                "second": ("بداية الشوط التاني.", "second_half"),
                "extra": ("المباراة تروح لوقت إضافي.", "extra_time"),
                "pens": ("ركلات الترجيح تحسم التأهل.", "penalties"),
                "full": (f"صافرة النهاية! النتيجة النهائية {score_line()}. شكرًا لمتابعتكم مع جول زون.", "fulltime"),
            }.get(ST.phase, (None, None))
    if ST.phase == "full" and ST.fulltime_at is None:
        ST.fulltime_at = time.time()
    if say or clip:
        speak(say, clip)

def fetch_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "GoalZoneLive/2"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))

def poll_manual():
    try:
        data = fetch_json(EVENTS_URL + f"?t={int(time.time())}")
    except Exception as e:
        log("events.json poll failed:", type(e).__name__)
        return
    seq = data.get("seq", 0)
    if seq != ST.seq:
        ST.seq = seq
        if seq > 0:
            apply_event(data, "manual")

def poll_espn():
    for url in ESPN_URLS:
        try:
            data = fetch_json(url)
        except Exception as e:
            log("ESPN poll failed:", type(e).__name__)
            continue
        for ev in data.get("events", []):
            comp = (ev.get("competitions") or [{}])[0]
            teams = comp.get("competitors", [])
            names = " ".join(t.get("team", {}).get("displayName", "") for t in teams)
            if "Ahly" not in names or not any(s in names for s in ("Suez", "Petrojet")):
                continue
            ST.feed = True
            home_t = next((t for t in teams if "Ahly" in t["team"]["displayName"]), None)
            away_t = next((t for t in teams if t is not home_t), None)
            st = comp.get("status", {})
            state = st.get("type", {}).get("state")          # pre/in/post
            detail = st.get("type", {}).get("shortDetail", "")
            clock = st.get("displayClock", "")
            phase = {"pre": "pre", "post": "full"}.get(state)
            if state == "in":
                phase = "halftime" if "Half" in detail else \
                        ("second" if ST.phase in ("halftime", "second") else "first")
            minute = None
            if clock and clock[0].isdigit():
                minute = int(clock.split(":")[0].rstrip("'+"))
            status = {"pre": "قبل المباراة", "halftime": "استراحة الشوط الأول",
                      "full": "انتهت المباراة"}.get(phase)
            if status is None:
                status = f"المباراة جارية - الدقيقة {minute}" if minute else "المباراة جارية"
            apply_event({"home": int(home_t.get("score", 0)),
                         "away": int(away_t.get("score", 0)),
                         "phase": phase, "minute": minute, "status": status,
                         "headline": f"النتيجة الآن: {HOME} {home_t.get('score',0)} - {away_t.get('score',0)} {AWAY}"},
                        "espn")
            return
    log("ESPN: match not found in Egypt Cup scoreboard")

LIVESCORE_URL = ("https://prod-public-api.livescore.com/v1/api/app/date/"
                 "soccer/20270101/2?countryCode=EG&locale=en")
_ls_logged = [False]
def poll_livescore():
    try:
        req = urllib.request.Request(LIVESCORE_URL, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read().decode("utf-8"))
    except Exception as e:
        log("Livescore poll failed:", type(e).__name__)
        return
    for stg in data.get("Stages", []):
        for e in stg.get("Events", []):
            names = [t.get("Nm", "") for t in e.get("T1", []) + e.get("T2", [])]
            if not any("Ahly" in n for n in names):
                continue
            if not any(("Petrojet" in n or "Suez" in n) for n in names):
                continue
            if not _ls_logged[0]:
                _ls_logged[0] = True
                log("Livescore match found:", stg.get("Cnm"), stg.get("Snm"),
                    json.dumps(e, ensure_ascii=False)[:400])
            ST.feed = True
            eps = str(e.get("Eps", "NS"))
            home = int(e.get("Tr1") or 0); away = int(e.get("Tr2") or 0)
            minute = None
            if eps.rstrip("'").isdigit():
                minute = int(eps.rstrip("'"))
            phase = {"NS": "pre", "HT": "halftime", "FT": "full", "AET": "full",
                     "AP": "full", "ET": "extra", "Pen": "pens"}.get(eps)
            if phase is None:
                phase = "second" if (minute and minute > 45) or ST.phase in ("halftime", "second") else "first"
            status = {"pre": "قبل المباراة", "halftime": "استراحة الشوط الأول",
                      "full": "انتهت المباراة", "extra": "وقت إضافي",
                      "pens": "ركلات الترجيح"}.get(phase)
            if status is None:
                status = f"المباراة جارية - الدقيقة {minute}" if minute else "المباراة جارية"
            apply_event({"home": home, "away": away, "phase": phase,
                         "minute": minute, "status": status,
                         "headline": f"النتيجة الآن: {HOME} {home} - {away} {AWAY}"},
                        "livescore")
            return
    log("Livescore: match not found")

def poller(mode):
    n = 0
    while not STOP.is_set():
        poll_manual()
        if mode == "live" and n % 2 == 0:
            poll_livescore()
            if not ST.feed:
                poll_espn()
        n += 1
        STOP.wait(15)

def simulator():
    """Private-test fake events: goal, yellow, halftime, second half, fulltime."""
    steps = [
        (25, {"home": 1, "status": "الشوط الأول - الدقيقة 23 (اختبار)",
              "headline": "هدف تجريبي: الأهلي 1 - 0 منتخب السويس",
              "phase": "first", "minute": 23,
              "say": "جوووول! هدف تجريبي في الاختبار الخاص، الأهلي واحد، منتخب السويس صفر. التعليق بيتحدث مع الحدث فورًا.",
              "clip": "goal_ahly"}),
        (75, {"status": "الشوط الأول - الدقيقة 31 (اختبار)",
              "headline": "بطاقة صفراء تجريبية في الاختبار الخاص",
              "say": "بطاقة صفراء تجريبية في الاختبار الخاص. الشاشة والتعليق اتحدثوا مع الحدث.",
              "clip": "yellow"}),
        (125, {"status": "استراحة الشوط الأول (اختبار)", "phase": "halftime",
               "headline": "استراحة تجريبية - الأهلي 1 - 0 منتخب السويس",
               "say": "صافرة نهاية الشوط الأول في الاختبار الخاص. النتيجة التجريبية الأهلي واحد، منتخب السويس صفر.",
               "clip": "halftime"}),
        (175, {"status": "الشوط التاني - الدقيقة 52 (اختبار)", "phase": "second",
               "headline": "بداية الشوط التاني (اختبار خاص)",
               "say": "بداية الشوط التاني في الاختبار الخاص، ولسه التعليق حي وبيتحدث مع كل حدث.",
               "clip": "second_half"}),
        (235, {"status": "انتهت المباراة (اختبار)", "phase": "full",
               "headline": "نهاية الاختبار الخاص - النتيجة التجريبية 1 - 0",
               "say": "صافرة النهاية في الاختبار الخاص. النتيجة التجريبية الأهلي واحد، منتخب السويس صفر. كده الاختبار أثبت تحديث الشاشة والتعليق مع الأحداث.",
               "clip": "fulltime"}),
    ]
    t0 = time.time()
    for at, ev in steps:
        wait = t0 + at - time.time()
        if wait > 0 and STOP.wait(wait):
            return
        apply_event(ev, "test-sim")

FILLERS = [
    "لسه المباراة شغالة، والنتيجة {score}. تابعونا، أي حدث جديد هنقوله فورًا.",
    "إيقاع المباراة مستمر في كأس مصر، والنتيجة {score}. المشاهدة الرسمية على أون سبورت، والتعليق هنا بيتحدث مع الأحداث أول بأول.",
    "دقايق مهمة في اللقاء، وكل فريق بيدور على بطاقة التأهل لربع النهائي. النتيجة {score}، خليكم معانا لحظة بلحظة.",
    "النتيجة لسه {score}، ولسه الحسم ما جاش. أي هدف أو بطاقة أو تبديل هنعلنه فورًا هنا.",
]

def clock_status():
    now = datetime.now(RIYADH)
    elapsed = (now - KICKOFF).total_seconds() / 60
    if ST.feed or ST.phase in ("halftime", "full", "extra", "pens"):
        return
    if elapsed < 0:
        ST.update(status="قبل المباراة - الانطلاق 6 مساءً الرياض")
    elif elapsed < 130:
        ST.update(status=f"المباراة جارية - عدّى {int(elapsed)} دقيقة من الانطلاق",
                  phase="first" if elapsed < 55 else ST.phase)
    else:
        ST.update(status="المباراة في دقايقها الأخيرة أو انتهت - بنتحقق من النتيجة")

# ---------------- main ----------------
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

    mode_file = HERE / "state" / "mode.txt"
    mode = mode_file.read_text().strip() if mode_file.exists() else "live"
    now = datetime.now(RIYADH)
    # Test simulation only well before kickoff; near/after kickoff always live.
    if mode == "test" and now > KICKOFF - timedelta(minutes=40):
        log("mode.txt=test but kickoff near - forcing live mode")
        mode = "live"
    log(f"mode={mode} now={now.isoformat()} seconds={a.seconds}")

    # Push-triggered short runs: test_minutes extends ONLY the short test.
    if a.seconds and a.seconds <= 180:
        tm = HERE / "state" / "test_minutes.txt"
        if tm.exists():
            try: mins = int(tm.read_text().strip())
            except ValueError: mins = 0
            if 1 <= mins <= 200:
                a.seconds = mins * 60
                log(f"test window extended to {mins} minutes")

    # Real live run started early: wait until 5 min before kickoff to connect,
    # so YouTube auto-start fires at the scheduled time, not early.
    if a.live and mode == "live" and a.seconds and a.seconds > 900:
        connect_at = KICKOFF - timedelta(minutes=5)
        while datetime.now(RIYADH) < connect_at:
            left = (connect_at - datetime.now(RIYADH)).total_seconds()
            log(f"waiting to connect: {int(left//60)}m{int(left%60):02d}s left")
            time.sleep(min(60, max(1, left)))

    load_clips()
    if a.live:
        key = load_key()
        if not key:
            sys.exit("No stream key (env YT_STREAM_KEY). Never paste it in chat.")
        url = f"{a.ingest.rstrip('/')}/{key}"
        log(f"Pushing RTMP to {a.ingest}/<key hidden> ...")
    else:
        url = a.out
        log(f"Dry run -> {url}")

    rfd, wfd = os.pipe()
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "warning", "-stats",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "pipe:0",
           "-f", "s16le", "-ar", str(SR), "-ac", "2", "-i", f"pipe:{rfd}",
           "-filter_complex", "[0:v]fps=30[v];[1:a]aresample=48000[a]",
           "-map", "[v]", "-map", "[a]",
           "-c:v", "libx264", "-preset", "ultrafast", "-tune", "zerolatency",
           "-profile:v", "high", "-pix_fmt", "yuv420p",
           "-b:v", "2500k", "-maxrate", "2500k", "-bufsize", "5000k",
           "-g", "60", "-keyint_min", "60", "-sc_threshold", "0",
           "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2",
           "-max_muxing_queue_size", "1024",
           "-f", "flv", url]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, pass_fds=(rfd,))
    os.close(rfd)
    threading.Thread(target=audio_writer, args=(wfd,), daemon=True).start()
    threading.Thread(target=announcer, daemon=True).start()
    threading.Thread(target=lambda: tts_pcm("اختبار صوت"), daemon=True).start()
    threading.Thread(target=poller, args=(mode,), daemon=True).start()
    if mode == "test":
        ST.update(status="اختبار خاص - أحداث تجريبية",
                  headline="اختبار نظام التعليق الحي قبل مباراة الأهلي")
        threading.Thread(target=simulator, daemon=True).start()
        speak("ده اختبار خاص لنظام التعليق الحي قبل مباراة الأهلي ومنتخب السويس. هتسمعوا أحداث تجريبية: هدف، وبطاقة، واستراحة، ونهاية. الشاشة والصوت هيتحدثوا مع كل حدث.", "opening")
    else:
        clock_status()
        speak("أهلًا بيكم في بث مباشر مباراة الأهلي ومنتخب السويس في كأس مصر دور الستاشر. معاكم تعليق وتحليل حي بيتحدث مع كل حدث في المباراة، والمشاهدة الرسمية على أون سبورت.", "opening")

    frame = render(); ST.dirty = False
    start, sent, filler_i = time.monotonic(), 0, 0
    LAST_SPOKE[0] = time.time()
    try:
        while True:
            elapsed = time.monotonic() - start
            if a.seconds and elapsed >= a.seconds:
                log("duration cap reached"); break
            if ST.fulltime_at and time.time() - ST.fulltime_at > 8 * 60:
                log("fulltime +8min - auto-stop"); break
            if mode == "live" and datetime.now(RIYADH) > KICKOFF + timedelta(minutes=170):
                log("hard stop kickoff+170min"); break
            if proc.poll() is not None:
                log(f"ffmpeg exited early rc={proc.returncode} after {elapsed:.0f}s")
                break
            if sent % FPS == 0:
                if mode == "live":
                    clock_status()
                if ST.dirty:
                    frame = render(); ST.dirty = False
                    log("scene:", ST.snap())
                if time.time() - LAST_SPOKE[0] > 80 and SPEAK_Q.empty():
                    LAST_SPOKE[0] = time.time()
                    speak(FILLERS[filler_i % len(FILLERS)].format(score=score_line()),
                          f"filler{filler_i % 4 + 1}")
                    filler_i += 1
                if sent % (FPS * 30) == 0:
                    log(f"streaming: {elapsed:.0f}s elapsed, score {ST.home}-{ST.away}, phase {ST.phase}")
            proc.stdin.write(frame)
            sent += 1
            delay = start + sent / FPS - time.monotonic()
            if delay > 0: time.sleep(delay)
    except (KeyboardInterrupt, BrokenPipeError):
        pass
    finally:
        STOP.set()
        try: proc.stdin.close()
        except BrokenPipeError: pass
        try: proc.wait(timeout=30)
        except subprocess.TimeoutExpired: proc.kill()
    log(f"done: {sent} frames, ffmpeg exit {proc.returncode}")
    return proc.returncode

if __name__ == "__main__":
    sys.exit(main())
