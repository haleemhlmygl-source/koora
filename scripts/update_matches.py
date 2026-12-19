#!/usr/bin/env python3
"""تحديث مباريات مصر والسعودية وأفريقيا وآسيا العربية من API-Football.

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
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MATCHES_OUT = ROOT / "data" / "matches.json"
STANDINGS_OUT = ROOT / "data" / "standings.json"
RIYADH = timezone(timedelta(hours=3))
API = "https://v3.football.api-sports.io"

# معرفات البطولات في API-Football (تم التحقق منها في 20 ديسمبر 2026).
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


def api_get(path):
    req = urllib.request.Request(f"{API}/{path}", headers={"x-apisports-key": KEY})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)
    errors = data.get("errors")
    if errors:
        raise RuntimeError(f"API-Football {path}: {errors}")
    return data.get("response", [])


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
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"كتبنا {path.name}.")
    return True


def update_matches(now):
    matches, seen = [], set()
    for offset in (-2, -1, 0):
        day = (now + timedelta(days=offset)).strftime("%Y-%m-%d")
        fixtures = api_get(f"fixtures?date={day}&timezone=Asia/Riyadh")
        kept = [normalize_fixture(f) for f in fixtures if f["league"]["id"] in LEAGUES]
        for m in kept:
            if m["id"] not in seen:
                seen.add(m["id"])
                matches.append(m)
        print(f"{day}: {len(fixtures)} مباراة إجمالًا، {len(kept)} ضمن تغطيتنا")
        time.sleep(7)  # احترام حد 10 طلبات/دقيقة
    matches.sort(key=lambda m: m["utcDate"])
    write_if_changed(MATCHES_OUT, {
        "generatedAt": now.isoformat(),
        "source": "API-Football (خطة مجانية)",
        "matches": matches,
    }, "matches")


def update_standings(now):
    result = {}
    for league_id, category in STANDINGS_LEAGUES.items():
        code, comp_name, _ = LEAGUES[league_id]
        table = None
        for season in (now.year, now.year - 1):
            resp = api_get(f"standings?league={league_id}&season={season}")
            time.sleep(7)
            groups = (resp[0]["league"]["standings"] if resp else [])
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
    update_matches(now)
    # ترتيب الموسم الحالي غير متاح في الخطة المجانية (مواسم 2022-2024 فقط)؛
    # يُفعَّل يدويًا بـ --standings بعد الترقية لخطة مدفوعة.
    if "--standings" in sys.argv:
        try:
            update_standings(now)
        except RuntimeError as exc:
            print(f"تخطينا الترتيب: {exc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
