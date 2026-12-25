#!/usr/bin/env python3
"""تحديث مباريات مصر والسعودية والدوريات العربية وأفريقيا وآسيا من API-Football.

المباريات الأوروبية تأتي مباشرة في المتصفح من football-data عبر الـWorker،
أما هذه البطولات فلا يوفرها المصدر الحالي، لذا تولّد GitHub Actions ملف
data/matches.json كل ساعة (3 طلبات: آخر 3 أيام بتوقيت الرياض؛ الخطة المجانية
لا تتيح مباريات الغد ولا ترتيب الموسم الحالي)، ضمن حد الخطة المجانية
100 طلب/يوم و10 طلبات/دقيقة.

المفتاح يُقرأ من متغير البيئة API_FOOTBALL_KEY (سر في GitHub Actions)
ولا يُكتب في الكود أو الملفات المولّدة. بدون مفتاح يخرج السكربت بهدوء
دون تغيير، حتى لا يفشل الـWorkflow قبل إضافة السر.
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


def write_if_changed(path, payload, compare_key):
    try:
        old = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        old = None
    if old is not None and old.get(compare_key) == payload.get(compare_key):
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
        warn("فشل مصدر المباريات لكل الأيام؛ أبقينا data/matches.json الحالي كما هو. "
             "تحقق من صلاحية مفتاح API_FOOTBALL_KEY وحالة الحساب.")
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
    matches.sort(key=lambda m: m["utcDate"])
    write_if_changed(MATCHES_OUT, {
        "generatedAt": now.isoformat(),
        "source": "API-Football (خطة مجانية)",
        "matches": matches,
    }, "matches")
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
    if not KEY:
        print("API_FOOTBALL_KEY غير موجود؛ تخطينا تحديث المباريات العربية/الأفريقية. "
              "أضف السر في GitHub Actions لتفعيلها.")
        return 0
    now = datetime.now(RIYADH)
    try:
        update_matches(now)
    except Exception as exc:  # شبكة أمان أخيرة: لا نفشل الـWorkflow أبدًا بسبب المصدر
        warn(f"فشل تحديث المباريات وأبقينا البيانات الحالية: {exc}")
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
