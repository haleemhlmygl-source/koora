#!/usr/bin/env python3
"""تحديث مباريات مصر والسعودية والدوريات العربية وأفريقيا وآسيا من API-Football.

المباريات الأوروبية تأتي مباشرة في المتصفح من football-data عبر الـWorker،
أما هذه البطولات فلا يوفرها المصدر الحالي، لذا تولّد GitHub Actions ملف
data/matches.json كل ساعة (3 طلبات: آخر 3 أيام بتوقيت الرياض؛ الخطة المجانية
لا تتيح مباريات الغد ولا ترتيب الموسم الحالي)، ضمن حد الخطة المجانية
100 طلب/يوم و10 طلبات/دقيقة.

المفتاح يُقرأ من متغير البيئة API_FOOTBALL_KEY (سر في GitHub Actions)
ولا يُكتب في الكود أو الملفات المولّدة.

بديل مؤقت (26 ديسمبر 2026، بموافقة صاحب الموقع): حساب API-Football
موقوف بانتظار مراجعة الدعم، فإذا فشل المصدر الأساسي أو رد بإيقاف أو
بلا مباريات، يرجع السكربت تلقائيًا إلى TheSportsDB بالمفتاح التجريبي
العام الرسمي 123 (بلا حساب، حد 30 طلبًا/دقيقة) لجلب جولات الدوريات
العربية السبعة. مسار API-Football يبقى الأساسي ويعود تلقائيًا عند
رفع الإيقاف. بيانات TheSportsDB جماهيرية: مواعيد ونتائج نهائية،
ولا تُعرض دقيقة لعب منه.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MATCHES_OUT = ROOT / "data" / "matches.json"
STANDINGS_OUT = ROOT / "data" / "standings.json"
RIYADH = timezone(timedelta(hours=3))
API = "https://v3.football.api-sports.io"

# معرفات البطولات في API-Football (الأصلية 20 ديسمبر 2026؛ الدوريات العربية
# الخمسة أُضيفت وتحُقّق من معرفاتها في 25 ديسمبر 2026: الإماراتي 301،
# الجزائري 186، المغربي 200، العراقي 542، الأردني 387).
LEAGUES = {
    233: ("EGY", "الدوري المصري الممتاز", "egypt"),
    714: ("EGYCUP", "كأس مصر", "egypt"),
    539: ("EGYSUPER", "كأس السوبر المصري", "egypt"),
    895: ("EGYLEAGUECUP", "كأس الرابطة المصرية", "egypt"),
    307: ("SAU", "دوري روشن السعودي", "saudi"),
    504: ("SAUCUP", "كأس الملك السعودي", "saudi"),
    826: ("SAUSUPER", "كأس السوبر السعودي", "saudi"),
    12: ("CAFCL", "دوري أبطال أفريقيا", "africa"),
    20: ("CAFCC", "كأس الكونفدرالية الأفريقية", "africa"),
    17: ("AFCELITE", "دوري أبطال آسيا للنخبة", "arab"),
    18: ("AFCTWO", "دوري أبطال آسيا 2", "arab"),
    301: ("UAE", "الدوري الإماراتي للمحترفين", "arab"),
    186: ("ALG", "الدوري الجزائري", "arab"),
    200: ("MAR", "الدوري المغربي", "arab"),
    542: ("IRQ", "دوري نجوم العراق", "arab"),
    387: ("JOR", "الدوري الأردني للمحترفين", "arab"),
}
STANDINGS_LEAGUES = {233: "egypt", 307: "saudi"}

STATUS_MAP = {
    "TBD": "SCHEDULED", "NS": "TIMED", "1H": "IN_PLAY", "HT": "PAUSED",
    "2H": "IN_PLAY", "ET": "IN_PLAY", "BT": "PAUSED", "P": "IN_PLAY",
    "SUSP": "SUSPENDED", "INT": "SUSPENDED", "FT": "FINISHED",
    "AET": "FINISHED", "PEN": "FINISHED", "PST": "POSTPONED",
    "CANC": "CANCELLED", "ABD": "CANCELLED", "AWD": "FINISHED",
    "WO": "FINISHED", "LIVE": "IN_PLAY",
}

KEY = os.environ.get("API_FOOTBALL_KEY", "").strip()


def warn(message):
    print(f"⚠️ تحذير: {message}", file=sys.stderr)


def api_get(path):
    """طلب واحد من API-Football؛ أي فشل يتحول إلى RuntimeError برسالة واضحة.

    لا تُطبع قيمة المفتاح أبدًا. أخطاء المصدر المتوقعة: مفتاح غير صالح أو
    حساب موقوف (403)، تجاوز حد الطلبات (429)، قيود الخطة المجانية على
    الموسم/التاريخ (تظهر في حقل errors)، وفشل الشبكة أو JSON غير صالح.
    """
    req = urllib.request.Request(f"{API}/{path}", headers={"x-apisports-key": KEY})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            body = json.loads(exc.read().decode("utf-8", "replace"))
            if isinstance(body, dict) and body.get("errors"):
                detail = f" — {body['errors']}"
        except (ValueError, OSError):
            pass
        raise RuntimeError(f"API-Football {path}: HTTP {exc.code}{detail}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise RuntimeError(f"API-Football {path}: فشل اتصال ({exc})") from None
    except ValueError:
        raise RuntimeError(f"API-Football {path}: رد غير صالح (ليس JSON)") from None
    if not isinstance(data, dict):
        raise RuntimeError(f"API-Football {path}: رد غير متوقع")
    errors = data.get("errors")
    if errors:
        raise RuntimeError(f"API-Football {path}: {errors}")
    return data.get("response") or []


def normalize_fixture(f):
    league_id = f["league"]["id"]
    code, comp_name, category = LEAGUES[league_id]
    status = STATUS_MAP.get(f["fixture"]["status"]["short"], "SCHEDULED")
    return {
        "id": f"x{f['fixture']['id']}",
        "utcDate": f["fixture"]["date"],
        "status": status,
        "statusDetail": f["fixture"]["status"].get("elapsed"),
        "competition": {"code": code, "name": comp_name, "leagueId": league_id},
        "category": category,
        "round": f["league"].get("round"),
        "venue": (f["fixture"].get("venue") or {}).get("name"),
        "homeTeam": {"id": f"x{f['teams']['home']['id']}",
                     "name": f["teams"]["home"]["name"],
                     "shortName": f["teams"]["home"]["name"],
                     "crest": f["teams"]["home"].get("logo")},
        "awayTeam": {"id": f"x{f['teams']['away']['id']}",
                     "name": f["teams"]["away"]["name"],
                     "shortName": f["teams"]["away"]["name"],
                     "crest": f["teams"]["away"].get("logo")},
        "score": {"fullTime": {"home": f["goals"]["home"], "away": f["goals"]["away"]}},
        "source": "api-football",
    }


def write_if_changed(path, payload, compare_key, force=False):
    try:
        old = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        old = None
    if not force and old is not None and old.get(compare_key) == payload.get(compare_key):
        print(f"{path.name}: لا تغيير، لا كتابة.")
        return False
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError as exc:
        warn(f"تعذّرت كتابة {path.name}: {exc}")
        return False
    print(f"كتبنا {path.name}.")
    return True


def load_existing_matches():
    try:
        old = json.loads(MATCHES_OUT.read_text(encoding="utf-8"))
        return old.get("matches") or []
    except (OSError, ValueError, AttributeError):
        return []


def update_matches(now):
    """يحدّث المباريات يومًا بيوم ومتسامحًا مع فشل المصدر.

    فشل يوم واحد لا يمنع حفظ باقي الأيام، وفشل كل الأيام (مفتاح غير صالح
    أو حساب موقوف أو انقطاع شبكة) يبقي الملف الحالي كما هو ويخرج بنجاح،
    حتى لا يفشل الـWorkflow كل ساعة ولا تُفقد تحديثات الأخبار.
    """
    matches, seen = [], set()
    succeeded_days, failed_days = [], []
    # توفير حصة الخطة المجانية (100 طلب/يوم) لصالح Worker النتائج الحية:
    # اليوم الحالي يُجلب كل ساعة، واليومان السابقان (نتائج منتهية لا تتغير
    # عمليًا) يُعاد جلبهما 4 مرات يوميًا فقط، وتُحفظ بياناتهما من الملف
    # الحالي في باقي الدورات. الاستهلاك: 24 + 8 = 32 طلبًا/يوم بدل 72.
    offsets = (-2, -1, 0) if now.hour in (0, 6, 12, 18) else (0,)
    for offset in offsets:
        day = (now + timedelta(days=offset)).strftime("%Y-%m-%d")
        try:
            fixtures = api_get(f"fixtures?date={day}&timezone=Asia/Riyadh")
        except RuntimeError as exc:
            warn(f"تخطينا مباريات {day}: {exc}")
            failed_days.append(day)
            continue
        kept = []
        for f in fixtures:
            try:
                if f["league"]["id"] in LEAGUES:
                    kept.append(normalize_fixture(f))
            except (KeyError, TypeError, AttributeError):
                warn(f"تخطينا مباراة بصيغة غير متوقعة في {day}")
        for m in kept:
            if m["id"] not in seen:
                seen.add(m["id"])
                matches.append(m)
        succeeded_days.append(day)
        print(f"{day}: {len(fixtures)} مباراة إجمالًا، {len(kept)} ضمن تغطيتنا")
        time.sleep(7)  # احترام حد 10 طلبات/دقيقة
    if not succeeded_days:
        warn("فشل مصدر المباريات لكل الأيام (حساب موقوف أو مفتاح أو شبكة)؛ "
             "سنحاول البديل المؤقت TheSportsDB.")
        return False
    # نحتفظ من الملف الحالي بمباريات الأيام التي لم تُجلب في هذه الدورة
    # (فشل يوم، أو يوم سابق خارج دورات إعادة الجلب) حتى لا تختفي.
    keep_days = set(failed_days) | {
        (now + timedelta(days=o)).strftime("%Y-%m-%d")
        for o in (-2, -1, 0) if o not in offsets
    }
    if keep_days:
        window = {(now + timedelta(days=o)).strftime("%Y-%m-%d") for o in (-2, -1, 0)}
        for m in load_existing_matches():
            try:
                day = datetime.fromisoformat(m["utcDate"]).astimezone(RIYADH).strftime("%Y-%m-%d")
            except (KeyError, TypeError, ValueError):
                continue
            if day in keep_days and day in window and m.get("id") not in seen:
                seen.add(m["id"])
                matches.append(m)
    if failed_days:
        warn(f"نجاح جزئي: حُدّثت أيام {succeeded_days} وأُبقيت بيانات {failed_days} السابقة.")
    if not matches:
        warn("API-Football لم يرجع مباريات ضمن تغطيتنا؛ سنحاول البديل المؤقت.")
        return False
    matches.sort(key=lambda m: m["utcDate"])
    write_if_changed(MATCHES_OUT, {
        "generatedAt": now.isoformat(),
        "source": "API-Football (خطة مجانية)",
        "matches": matches,
    }, "matches")
    return True



# --- بديل مؤقت: TheSportsDB (مفتاح تجريبي عام رسمي، بلا حساب) ---
SPORTSDB_API = "https://www.thesportsdb.com/api/v1/json/123"
# معرف TheSportsDB -> (كودنا، الاسم العربي، التصنيف، معرف API-Football)
SPORTSDB_LEAGUES = {
    4668: ("SAU", "دوري روشن السعودي", "saudi", 307),
    4829: ("EGY", "الدوري المصري الممتاز", "egypt", 233),
    4678: ("UAE", "الدوري الإماراتي للمحترفين", "arab", 301),
    4753: ("ALG", "الدوري الجزائري", "arab", 186),
    4520: ("MAR", "الدوري المغربي", "arab", 200),
    5056: ("IRQ", "دوري نجوم العراق", "arab", 542),
    5055: ("JOR", "الدوري الأردني للمحترفين", "arab", 387),
}
SPORTSDB_LIVE = {"1H", "2H", "HT", "ET", "P", "LIVE", "BT"}
# المفتاح التجريبي 123 مشترك علنًا، وحدّه يُستهلك أيضًا من مستخدمين آخرين
# على عناوين GitHub المشتركة؛ الرشقة السريعة ردّت 429 لأربعة دوريات في
# تشغيل 26 ديسمبر 2026 رغم نجاح الاختبار المحلي. لذلك: تباعد ثابت بين
# كل طلبين، وإعادة محاولة بتراجع متصاعد طويل، وتدوير ترتيب الدوريات كل
# ساعة حتى لا تسقط دوريات الذيل دائمًا، وتخزين الجولة/الموسم لتقليل
# الطلبات، ودمج بيانات الدوري السابق عند فشله بدل إسقاطه.
SPORTSDB_MIN_INTERVAL = 8       # ثوانٍ بين أي طلبين متتاليين
SPORTSDB_MAX_ATTEMPTS = 4       # محاولة أولى + 3 إعادات عند 429/الشبكة
SPORTSDB_RETRY_WAITS = (30, 60, 90)
SPORTSDB_STATE_MAX_AGE_HOURS = 6
_sportsdb_last_request = 0.0


def _sportsdb_pace():
    global _sportsdb_last_request
    wait = SPORTSDB_MIN_INTERVAL - (time.monotonic() - _sportsdb_last_request)
    if wait > 0:
        time.sleep(wait)
    _sportsdb_last_request = time.monotonic()


def sportsdb_get(path):
    """طلب من TheSportsDB بتباعد ثابت وإعادة محاولة بتراجع متصاعد.

    عند 429 نحترم Retry-After إن وُجد (بسقف دقيقتين)، وإلا ننتظر
    30 ثم 60 ثم 90 ثانية. أسوأ حالة لدوري واحد داخل دورة ساعية مقبولة،
    وأفضل من إسقاط مباريات اليوم العربية كاملة.
    """
    last_error = None
    for attempt in range(SPORTSDB_MAX_ATTEMPTS):
        _sportsdb_pace()
        req = urllib.request.Request(
            f"{SPORTSDB_API}/{path}", headers={"User-Agent": "GoalZone/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                data = json.load(resp)
            if not isinstance(data, dict):
                raise RuntimeError(f"TheSportsDB {path}: رد غير متوقع")
            return data.get("events") or []
        except urllib.error.HTTPError as exc:
            last_error = RuntimeError(f"TheSportsDB {path}: HTTP {exc.code}")
            if exc.code != 429 or attempt == SPORTSDB_MAX_ATTEMPTS - 1:
                raise last_error from None
            retry_after = exc.headers.get("Retry-After") if exc.headers else None
            try:
                wait = min(max(int(retry_after), 5), 120)
            except (TypeError, ValueError):
                wait = SPORTSDB_RETRY_WAITS[attempt]
            warn(f"TheSportsDB {path}: HTTP 429، إعادة بعد {wait} ثانية "
                 f"(محاولة {attempt + 2}/{SPORTSDB_MAX_ATTEMPTS})")
            time.sleep(wait)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = RuntimeError(f"TheSportsDB {path}: فشل اتصال ({exc})")
            if attempt == SPORTSDB_MAX_ATTEMPTS - 1:
                raise last_error from None
            wait = SPORTSDB_RETRY_WAITS[attempt]
            warn(f"TheSportsDB {path}: فشل اتصال، إعادة بعد {wait} ثانية")
            time.sleep(wait)
        except ValueError:
            raise RuntimeError(f"TheSportsDB {path}: رد غير صالح (ليس JSON)") from None
    raise last_error or RuntimeError(f"TheSportsDB {path}: فشل غير معروف")


def _sportsdb_score(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def normalize_sportsdb_event(e, league_meta, now):
    code, comp_name, category, league_id = league_meta
    ts = (e.get("strTimestamp") or "").strip()
    kickoff = datetime.fromisoformat(ts).replace(tzinfo=timezone.utc)
    home_score = _sportsdb_score(e.get("intHomeScore"))
    away_score = _sportsdb_score(e.get("intAwayScore"))
    raw_status = (e.get("strStatus") or "NS").strip().upper()
    if raw_status in ("FT", "AET", "PEN", "AWD", "WO"):
        status = "FINISHED"
    elif raw_status in ("PST", "POSTPONED"):
        status = "POSTPONED"
    elif raw_status in ("CANC", "CANCELLED", "ABD"):
        status = "CANCELLED"
    elif raw_status in SPORTSDB_LIVE and kickoff <= now <= kickoff + timedelta(hours=3):
        # حالة جماهيرية قد تتجمد (مباراة بقيت 2H بعد يومين)؛ لا نعرض
        # "مباشر" إلا داخل نافذة المباراة، وبلا دقيقة لعب مخترعة.
        status = "PAUSED" if raw_status in ("HT", "BT") else "IN_PLAY"
    elif kickoff + timedelta(hours=3) < now and home_score is not None:
        status = "FINISHED"
    else:
        status = "TIMED"
    api_id = (e.get("idAPIfootball") or "").strip()
    return {
        "id": f"x{api_id}" if api_id else f"s{e.get('idEvent')}",
        "utcDate": kickoff.isoformat(),
        "status": status,
        "statusDetail": None,
        "competition": {"code": code, "name": comp_name, "leagueId": league_id},
        "category": category,
        "round": f"الجولة {e.get('intRound')}" if e.get("intRound") else None,
        "venue": e.get("strVenue") or None,
        "homeTeam": {"id": f"s{e.get('idHomeTeam')}",
                     "name": e.get("strHomeTeam") or "",
                     "shortName": e.get("strHomeTeam") or "",
                     "crest": e.get("strHomeTeamBadge") or None},
        "awayTeam": {"id": f"s{e.get('idAwayTeam')}",
                     "name": e.get("strAwayTeam") or "",
                     "shortName": e.get("strAwayTeam") or "",
                     "crest": e.get("strAwayTeamBadge") or None},
        "score": {"fullTime": {"home": home_score, "away": away_score}},
        "source": "thesportsdb",
    }


def _load_sportsdb_state(now):
    """الجولة/الموسم المعروفان من الدورة السابقة إن كانا حديثين.

    يوفّر طلب eventsnextleague لكل دوري في أغلب الدورات (14 طلبًا بدل 21).
    يُعاد الاكتشاف كل 6 ساعات، أو فورًا إذا انتهت كل مباريات الجولة
    المخزنة، حتى لا نفقد انتقال الجولة.
    """
    try:
        old = json.loads(MATCHES_OUT.read_text(encoding="utf-8"))
        state = old.get("sportsdbState") or {}
        saved_at = datetime.fromisoformat(state.get("savedAt"))
    except (OSError, ValueError, TypeError, AttributeError):
        return {}
    if now - saved_at > timedelta(hours=SPORTSDB_STATE_MAX_AGE_HOURS):
        return {}
    leagues = state.get("leagues")
    return leagues if isinstance(leagues, dict) else {}


def _match_day(match):
    return datetime.fromisoformat(match["utcDate"]).astimezone(
        RIYADH).strftime("%Y-%m-%d")


def update_matches_sportsdb(now):
    """بديل مؤقت: جولة كل دوري عربي الحالية والسابقة من TheSportsDB.

    تباعد 8 ثوانٍ بين الطلبات وإعادة عند 429 بتراجع 30/60/90 ثانية،
    وتدوير ترتيب الدوريات بساعة اليوم، وتخزين الجولة/الموسم 6 ساعات
    لتقليل الطلبات. فشل دوري بعد كل المحاولات لا يسقطه: تُدمج مبارياته
    من الملف السابق داخل نافذة أمس..بعد غد الرياض وتُعلَّم في المصدر.
    """
    matches, seen, ok_leagues, stale_leagues = [], set(), [], []
    # نافذة الجلب كما كانت قبل الإصلاح (قبل أمس..بعد بعد غد) حتى لا نفقد
    # مباريات قادمة قريبة كالإماراتي 29 ديسمبر؛ أما الدمج الاحتياطي من
    # الملف السابق فيقتصر على أمس..بعد غد حتى لا نُحيي بيانات قديمة.
    window = {(now + timedelta(days=o)).strftime("%Y-%m-%d") for o in range(-2, 4)}
    fallback_window = {(now + timedelta(days=o)).strftime("%Y-%m-%d")
                       for o in range(-1, 3)}
    previous = load_existing_matches()
    cached_state = _load_sportsdb_state(now)
    new_state = {}
    league_items = list(SPORTSDB_LEAGUES.items())
    rotation = now.hour % len(league_items)
    league_items = league_items[rotation:] + league_items[:rotation]

    def add(match):
        key = (match["competition"]["code"], match["utcDate"],
                match["homeTeam"]["name"], match["awayTeam"]["name"])
        if match["id"] in seen or key in seen:
            return False
        seen.add(match["id"])
        seen.add(key)
        matches.append(match)
        return True

    for league_id, meta in league_items:
        code = meta[0]
        try:
            cached = cached_state.get(code) or {}
            current_round = cached.get("round")
            season = cached.get("season") or ""
            if not current_round or not season:
                nxt = sportsdb_get(f"eventsnextleague.php?id={league_id}")
                if not nxt:
                    warn(f"TheSportsDB {meta[1]}: لا مباراة قادمة لتحديد الجولة")
                    raise RuntimeError("لا مباراة قادمة لتحديد الجولة")
                current_round = int(nxt[0]["intRound"])
                season = nxt[0].get("strSeason") or ""
            league_matches = []
            for rnd in (current_round - 1, current_round):
                if rnd < 1:
                    continue
                events = sportsdb_get(
                    f"eventsround.php?id={league_id}&r={rnd}&s={season}")
                for e in events:
                    try:
                        m = normalize_sportsdb_event(e, meta, now)
                    except (KeyError, TypeError, ValueError, AttributeError):
                        continue
                    if _match_day(m) in window:
                        league_matches.append(m)
            # انتقال جولة أثناء عمر التخزين: إن انتهت كل مباريات الجولة
            # الحالية المخزنة، اكتشف الجولة التالية الآن بدل انتظار 6 ساعات.
            current = [m for m in league_matches
                       if m.get("round") == f"الجولة {current_round}"]
            if cached and current and all(
                    m["status"] in ("FINISHED", "POSTPONED", "CANCELLED")
                    for m in current):
                nxt = sportsdb_get(f"eventsnextleague.php?id={league_id}")
                if nxt and int(nxt[0]["intRound"]) != current_round:
                    current_round = int(nxt[0]["intRound"])
                    season = nxt[0].get("strSeason") or season
                    events = sportsdb_get(
                        f"eventsround.php?id={league_id}&r={current_round}&s={season}")
                    for e in events:
                        try:
                            m = normalize_sportsdb_event(e, meta, now)
                        except (KeyError, TypeError, ValueError, AttributeError):
                            continue
                        if _match_day(m) in window:
                            league_matches.append(m)
            added = sum(1 for m in league_matches if add(m))
            ok_leagues.append(code)
            new_state[code] = {"round": current_round, "season": season}
            print(f"TheSportsDB {meta[1]}: جولة {current_round}، "
                  f"{added} مباراة في النافذة")
        except (RuntimeError, KeyError, TypeError, ValueError) as exc:
            warn(f"TheSportsDB {meta[1]}: {exc}")
            # دمج احتياطي: مباريات الدوري من الملف السابق داخل النافذة فقط،
            # بلا تكرار وبلا إحياء مباريات خارج أمس..بعد غد.
            kept = 0
            for m in previous:
                try:
                    if (m["competition"]["code"] == code
                            and _match_day(m) in fallback_window and add(m)):
                        kept += 1
                except (KeyError, TypeError, ValueError, AttributeError):
                    continue
            if kept:
                stale_leagues.append(code)
                if code in cached_state:
                    new_state[code] = cached_state[code]
                warn(f"TheSportsDB {meta[1]}: أبقينا {kept} مباراة سابقة "
                     "بدل إسقاط الدوري")
    if not matches:
        warn("البديل المؤقت TheSportsDB لم يرجع مباريات؛ أبقينا الملف الحالي.")
        return False
    matches.sort(key=lambda m: m["utcDate"])
    source = "TheSportsDB (بديل مؤقت)"
    if stale_leagues:
        source += f" + بيانات سابقة لدوريات فشل تحديثها: {', '.join(stale_leagues)}"
    write_if_changed(MATCHES_OUT, {
        "generatedAt": now.isoformat(),
        "source": source,
        "staleLeagues": stale_leagues,
        "sportsdbState": {"savedAt": now.isoformat(), "leagues": new_state},
        "matches": matches,
    }, "matches", force=bool(stale_leagues))
    print(f"البديل المؤقت: {len(matches)} مباراة، نجح {ok_leagues}، "
          f"بيانات سابقة {stale_leagues}")
    return True


def update_standings(now):
    result = {}
    for league_id, category in STANDINGS_LEAGUES.items():
        code, comp_name, _ = LEAGUES[league_id]
        table = None
        for season in (now.year, now.year - 1):
            try:
                resp = api_get(f"standings?league={league_id}&season={season}")
            except RuntimeError as exc:
                # قيود الخطة المجانية على الموسم أو حساب موقوف: نتخطى بهدوء.
                warn(f"تخطينا ترتيب {comp_name} موسم {season}: {exc}")
                continue
            time.sleep(7)
            try:
                groups = (resp[0]["league"]["standings"] if resp else [])
            except (KeyError, TypeError, IndexError):
                groups = []
            if groups and groups[0]:
                table = (season, groups[0])
                break
        if not table:
            print(f"{comp_name}: لا ترتيب متاح")
            continue
        season, rows = table
        result[code] = {
            "competition": comp_name,
            "category": category,
            "season": season,
            "table": [{
                "position": r["rank"],
                "team": {"id": f"x{r['team']['id']}", "name": r["team"]["name"],
                         "shortName": r["team"]["name"], "crest": r["team"].get("logo")},
                "playedGames": r["all"]["played"],
                "won": r["all"]["win"], "draw": r["all"]["draw"], "lost": r["all"]["lose"],
                "goalsFor": r["all"]["goals"]["for"], "goalsAgainst": r["all"]["goals"]["against"],
                "goalDifference": r["goalsDiff"], "points": r["points"],
                "form": r.get("form"),
            } for r in rows],
        }
        print(f"{comp_name}: ترتيب موسم {season} بعدد {len(rows)} فريقًا")
    if result:
        write_if_changed(STANDINGS_OUT, {
            "generatedAt": now.isoformat(),
            "source": "API-Football (خطة مجانية)",
            "standings": result,
        }, "standings")


def main():
    now = datetime.now(RIYADH)
    done = False
    if KEY:
        try:
            done = update_matches(now)
        except Exception as exc:  # لا نفشل الـWorkflow أبدًا بسبب المصدر
            warn(f"فشل API-Football: {exc}")
    else:
        print("API_FOOTBALL_KEY غير موجود؛ نستخدم البديل المؤقت TheSportsDB.")
    if not done:
        try:
            done = update_matches_sportsdb(now)
        except Exception as exc:
            warn(f"فشل البديل المؤقت وأبقينا البيانات الحالية: {exc}")
    if not done:
        warn("لا مصدر مباريات نجح هذه الدورة؛ أبقينا data/matches.json كما هو.")
    # ترتيب الموسم الحالي غير متاح في الخطة المجانية (مواسم 2022-2024 فقط)؛
    # يُفعَّل يدويًا بـ --standings بعد الترقية لخطة مدفوعة.
    if "--standings" in sys.argv:
        try:
            update_standings(now)
        except Exception as exc:
            warn(f"تخطينا الترتيب: {exc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
