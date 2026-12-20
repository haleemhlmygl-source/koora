#!/usr/bin/env python3
"""توليد أخبار GoalZone الداخلية من بيانات المباريات والترتيب فقط.

موقع GoalZone هو مصدر الأخبار: لا RSS ولا عناوين أو نصوص أو روابط من
مواقع أخرى. يكتب السكربت مقالات عربية أصلية الصياغة مبنية حصرًا على
وقائع البيانات المتاحة (نتائج ومواعيد ونقاط ترتيب) في data/news.json،
وهو الملف الذي تحفظه جدولة GitHub Actions الحالية كل ساعة. الواجهة
تعرض المقالات وتفتحها داخل الموقع نفسه.

مصادر البيانات:
- مباريات أوروبا وترتيب دورياتها من نفس الـWorker الذي يستخدمه الموقع
  (football-data) دون أي مفاتيح في هذا السكربت.
- مباريات مصر/السعودية/أفريقيا/العربية من data/matches.json المحلي
  متى امتلأ (يولّده scripts/update_matches.py).

عند فشل جلب البيانات تُبقى المقالات الحالية ويخرج السكربت بنجاح حتى
لا يفشل الـWorkflow. إعادة التشغيل لا تكرر المقالات: لكل موضوع معرّف
ثابت يُحدَّث في مكانه، ولا يُكتب الملف إذا لم يتغير المحتوى.
"""
import json
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "news.json"
EXTRA_MATCHES = ROOT / "data" / "matches.json"
API_BASE = "https://goalzone-api.haleemhlmygl.workers.dev"
RIYADH = timezone(timedelta(hours=3))
SOURCE_NAME = "GoalZone | نبض الملاعب"
MAX_GENERATED = 60

COMP_AR = {
    "Premier League": "الدوري الإنجليزي", "Primera Division": "الدوري الإسباني",
    "Serie A": "الدوري الإيطالي", "Bundesliga": "الدوري الألماني",
    "Ligue 1": "الدوري الفرنسي", "UEFA Champions League": "دوري أبطال أوروبا",
    "Championship": "تشامبيونشيب إنجلترا", "Eredivisie": "الدوري الهولندي",
    "Primeira Liga": "الدوري البرتغالي",
    "Campeonato Brasileiro Série A": "الدوري البرازيلي", "FIFA World Cup": "كأس العالم",
}
TEAM_AR = {
    "FC Barcelona": "برشلونة", "Barça": "برشلونة", "Real Madrid CF": "ريال مدريد",
    "Real Madrid": "ريال مدريد", "Club Atlético de Madrid": "أتلتيكو مدريد",
    "Atlético Madrid": "أتلتيكو مدريد", "Sevilla FC": "إشبيلية", "Valencia CF": "فالنسيا",
    "Villarreal CF": "فياريال", "Real Sociedad de Fútbol": "ريال سوسيداد",
    "Real Sociedad": "ريال سوسيداد", "Athletic Club": "أتلتيك بلباو",
    "Real Betis Balompié": "ريال بيتيس", "Liverpool FC": "ليفربول", "Liverpool": "ليفربول",
    "Manchester City FC": "مانشستر سيتي", "Man City": "مانشستر سيتي",
    "Manchester United FC": "مانشستر يونايتد", "Man United": "مانشستر يونايتد",
    "Arsenal FC": "أرسنال", "Arsenal": "أرسنال", "Chelsea FC": "تشيلسي",
    "Chelsea": "تشيلسي", "Tottenham Hotspur FC": "توتنهام", "Tottenham": "توتنهام",
    "Newcastle United FC": "نيوكاسل", "FC Bayern München": "بايرن ميونخ",
    "Bayern": "بايرن ميونخ", "Borussia Dortmund": "بوروسيا دورتموند",
    "Dortmund": "بوروسيا دورتموند", "Paris Saint-Germain FC": "باريس سان جيرمان",
    "PSG": "باريس سان جيرمان", "Inter": "إنتر ميلان",
    "FC Internazionale Milano": "إنتر ميلان", "AC Milan": "ميلان",
    "Juventus FC": "يوفنتوس", "SSC Napoli": "نابولي", "AS Roma": "روما",
    "Al Ahly": "الأهلي", "Zamalek": "الزمالك", "Pyramids": "بيراميدز",
    "Al Masry": "المصري", "Ismaily": "الإسماعيلي", "Al Hilal": "الهلال",
    "Al Nassr": "النصر", "Al Ittihad": "الاتحاد", "Al Ahli": "الأهلي السعودي",
    "Al Shabab": "الشباب", "Al Qadsiah": "القادسية", "Al Taawoun": "التعاون",
    "Al Fateh": "الفتح", "Al Ettifaq": "الاتفاق", "Al Fayha": "الفيحاء",
    "Espérance de Tunis": "الترجي", "Wydad AC": "الوداد", "Raja CA": "الرجاء",
    "Mamelodi Sundowns": "صن داونز", "TP Mazembe": "مازيمبي", "SS Lazio": "لاتسيو", "Lazio": "لاتسيو",
    "Bayer 04 Leverkusen": "باير ليفركوزن", "Leverkusen": "باير ليفركوزن",
    "Racing Santander": "راسينج سانتاندير", "Santander": "راسينج سانتاندير",
    "AFC Ajax": "أياكس", "Ajax": "أياكس", "Feyenoord Rotterdam": "فينورد",
    "PSV": "آيندهوفن", "Olympique de Marseille": "مارسيليا", "Marseille": "مارسيليا",
    "AS Monaco FC": "موناكو", "Monaco": "موناكو", "SL Benfica": "بنفيكا",
    "Benfica": "بنفيكا", "FC Porto": "بورتو", "Porto": "بورتو",
    "Sporting CP": "سبورتينج لشبونة", "Celtic FC": "سلتيك", "Rangers FC": "رينجرز",
}
CAT_NAMES = {"egypt": "مصر", "saudi": "السعودية", "arab": "الكرة العربية",
             "africa": "أفريقيا", "europe": "أوروبا"}
STANDINGS = [("PD", "الدوري الإسباني"), ("PL", "الدوري الإنجليزي"),
             ("SA", "الدوري الإيطالي"), ("BL1", "الدوري الألماني"),
             ("FL1", "الدوري الفرنسي")]
AR_DAYS = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]
AR_MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو",
             "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]


def warn(msg):
    print(f"⚠️ تحذير: {msg}", file=sys.stderr)


def api_get(path):
    req = urllib.request.Request(
        f"{API_BASE}{path}",
        headers={"User-Agent": "GoalZone-NewsGenerator/1.0"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def team_ar(team):
    if not isinstance(team, dict):
        return str(team or "")
    return (TEAM_AR.get(team.get("shortName")) or TEAM_AR.get(team.get("name"))
            or team.get("shortName") or team.get("name") or "")


def parse_dt(raw):
    try:
        return datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def riyadh_day(dt):
    return dt.astimezone(RIYADH).date()


def fmt_day(day):
    return f"{AR_DAYS[day.weekday()]} {day.day} {AR_MONTHS[day.month - 1]} {day.year}"


def fmt_time(dt):
    local = dt.astimezone(RIYADH)
    hour = local.hour % 12 or 12
    suffix = "صباحًا" if local.hour < 12 else "مساءً"
    return f"{hour}:{local.minute:02d} {suffix}"


def normalize(m, default_category="europe"):
    dt = parse_dt(m.get("utcDate"))
    if dt is None:
        return None
    score = (m.get("score") or {}).get("fullTime") or {}
    comp = m.get("competition") or {}
    return {
        "home": team_ar(m.get("homeTeam")), "away": team_ar(m.get("awayTeam")),
        "comp": COMP_AR.get(comp.get("name")) or comp.get("name") or "بطولة",
        "code": comp.get("code") or "",
        "category": m.get("category") or default_category,
        "dt": dt, "status": m.get("status") or "",
        "home_goals": score.get("home"), "away_goals": score.get("away"),
        "matchday": m.get("matchday"),
    }


def fetch_europe_matches(days):
    # طلب واحد لنطاق الأيام الثلاثة احترامًا لحد معدل المصدر المشترك مع زوار الموقع.
    try:
        data = api_get(f"/v4/matches?dateFrom={days[0].isoformat()}"
                       f"&dateTo={(days[-1] + timedelta(days=1)).isoformat()}")
    except Exception as exc:
        warn(f"تعذر جلب مباريات أوروبا: {exc}")
        return [], 1
    matches = []
    for m in data.get("matches") or []:
        n = normalize(m)
        if n and riyadh_day(n["dt"]) in days:
            matches.append(n)
    return matches, 0


def load_extra_matches(days):
    try:
        data = json.loads(EXTRA_MATCHES.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out = []
    for m in data.get("matches") or []:
        n = normalize(m, default_category=m.get("category") or "arab")
        if n and riyadh_day(n["dt"]) in days:
            out.append(n)
    return out


def result_sentence(m):
    h, a = m["home_goals"], m["away_goals"]
    if h is None or a is None:
        return f"{m['home']} أمام {m['away']}"
    if h > a:
        return f"فاز {m['home']} على {m['away']} بنتيجة {h}-{a}"
    if a > h:
        return f"فاز {m['away']} على {m['home']} خارج ملعبه بنتيجة {a}-{h}"
    return f"تعادل {m['home']} مع {m['away']} بنتيجة {h}-{a}"


def article(aid, title, category, paragraphs, now):
    excerpt = paragraphs[0]
    if len(excerpt) > 180:
        excerpt = excerpt[:180].rsplit(" ", 1)[0] + "…"
    return {
        "id": aid, "title": title, "excerpt": excerpt, "body": paragraphs,
        "category": category, "source": SOURCE_NAME, "generated": True,
        "publishedAt": now.isoformat(), "date": now.date().isoformat(),
    }


def build_articles(matches, standings, today, now):
    articles = []
    finished = [m for m in matches if m["status"] == "FINISHED"
                and m["home_goals"] is not None]
    upcoming = [m for m in matches if m["status"] in ("TIMED", "SCHEDULED")
                and m["dt"] >= now - timedelta(hours=2)]
    live = [m for m in matches if m["status"] in ("IN_PLAY", "PAUSED")]

    # حصاد النتائج لكل تصنيف ولكل يوم له نتائج منتهية.
    by_cat_day = {}
    for m in finished:
        by_cat_day.setdefault((m["category"], riyadh_day(m["dt"])), []).append(m)
    for (cat, day), lst in sorted(by_cat_day.items()):
        lst.sort(key=lambda m: (m["dt"], m["comp"], m["home"], m["away"]))
        comps = {}
        for m in lst:
            comps.setdefault(m["comp"], []).append(m)
        when = "اليوم" if day == today else "أمس" if day == today - timedelta(days=1) else fmt_day(day)
        goals = sum((m["home_goals"] or 0) + (m["away_goals"] or 0) for m in lst)
        paragraphs = [
            f"شهدت ملاعب {CAT_NAMES.get(cat, cat)} {when} {len(lst)} مباراة منتهية "
            f"سُجل خلالها {goals} هدفًا، ويرصد لكم GoalZone أبرز ما انتهت إليه المواجهات."
        ]
        for comp, comp_matches in sorted(comps.items()):
            sentences = "، و".join(result_sentence(m) for m in comp_matches[:8])
            paragraphs.append(f"في {comp}: {sentences}.")
            if len(comp_matches) > 8:
                paragraphs.append(
                    f"واستكملت بقية مباريات {comp} في اليوم نفسه، "
                    "ويمكن متابعة كل النتائج لحظة بلحظة من صفحة المباريات على GoalZone.")
        biggest = max(lst, key=lambda m: abs(m["home_goals"] - m["away_goals"]))
        if abs(biggest["home_goals"] - biggest["away_goals"]) >= 3:
            paragraphs.append(
                f"وكانت أوسع النتائج فوزًا ما حققه "
                f"{biggest['home'] if biggest['home_goals'] > biggest['away_goals'] else biggest['away']} "
                f"في مواجهة {biggest['home']} و{biggest['away']} التي انتهت "
                f"{biggest['home_goals']}-{biggest['away_goals']} ضمن {biggest['comp']}.")
        paragraphs.append("تابعوا النتائج والترتيب أولًا بأول على GoalZone | نبض الملاعب.")
        articles.append(article(
            f"results-{cat}-{day.isoformat()}",
            f"حصاد نتائج {CAT_NAMES.get(cat, cat)} {when}: {len(lst)} مباراة و{goals} هدفًا",
            cat, paragraphs, now))

    # أبرز نتيجة منفردة.
    if finished:
        top = max(finished, key=lambda m: (abs(m["home_goals"] - m["away_goals"]),
                                           m["home_goals"] + m["away_goals"]))
        if abs(top["home_goals"] - top["away_goals"]) >= 2:
            winner = top["home"] if top["home_goals"] > top["away_goals"] else top["away"]
            loser = top["away"] if winner == top["home"] else top["home"]
            w_goals = max(top["home_goals"], top["away_goals"])
            l_goals = min(top["home_goals"], top["away_goals"])
            day = riyadh_day(top["dt"])
            paragraphs = [
                f"حقق {winner} فوزًا عريضًا على {loser} بنتيجة {w_goals}-{l_goals} "
                f"في {top['comp']}، في واحدة من أبرز نتائج {fmt_day(day)}.",
                f"وجاءت المواجهة ضمن مباريات {top['comp']}"
                + (f" في الجولة {top['matchday']}" if top.get("matchday") else "")
                + f"، وانتهت بفارق {abs(top['home_goals'] - top['away_goals'])} أهداف لصالح {winner}.",
                "يرصد GoalZone نتائج البطولات العربية والأفريقية والأوروبية أولًا بأول، "
                "ويمكن متابعة أثر النتيجة في جدول الترتيب من صفحة الترتيب على الموقع.",
            ]
            articles.append(article(
                f"headline-{day.isoformat()}",
                f"{winner} يكتسح {loser} {w_goals}-{l_goals} في {top['comp']}",
                top["category"], paragraphs, now))

    # مباريات قادمة لكل تصنيف (اليوم وغدًا).
    by_cat = {}
    for m in upcoming:
        by_cat.setdefault(m["category"], []).append(m)
    for cat, lst in sorted(by_cat.items()):
        lst.sort(key=lambda m: (m["dt"], m["comp"], m["home"], m["away"]))
        paragraphs = [
            f"تتواصل منافسات {CAT_NAMES.get(cat, cat)} بمباريات مرتقبة، "
            "ويرصد لكم GoalZone أبرز المواعيد بتوقيت الرياض."
        ]
        for m in lst[:10]:
            day = riyadh_day(m["dt"])
            when = "اليوم" if day == today else "غدًا" if day == today + timedelta(days=1) else fmt_day(day)
            paragraphs.append(
                f"يلتقي {m['home']} مع {m['away']} {when} في تمام {fmt_time(m['dt'])} "
                f"بتوقيت الرياض ضمن {m['comp']}.")
        if len(lst) > 10:
            paragraphs.append(
                "وهناك مباريات أخرى في الجدول نفسه، تجدون مواعيدها كاملة في صفحة المباريات على GoalZone.")
        articles.append(article(
            f"fixtures-{cat}-{today.isoformat()}",
            f"مواعيد مباريات {CAT_NAMES.get(cat, cat)} القادمة بتوقيت الرياض",
            cat, paragraphs, now))

    # مباريات مباشرة الآن.
    if live:
        paragraphs = ["تُقام الآن مباريات مباشرة يرصدها GoalZone لحظة بلحظة:"]
        for m in sorted(live, key=lambda x: x["dt"])[:10]:
            score = (f"{m['home_goals']}-{m['away_goals']}"
                     if m["home_goals"] is not None else "جارية")
            paragraphs.append(f"{m['home']} {score} {m['away']} في {m['comp']}.")
        paragraphs.append("تابعوا النتائج المباشرة من صفحة المباريات على GoalZone.")
        articles.append(article(
            f"live-{today.isoformat()}",
            "نتائج مباشرة الآن على GoalZone",
            live[0]["category"], paragraphs, now))

    # صراع الصدارة من الترتيب الأوروبي.
    for code, name, table in standings:
        if len(table) < 3:
            continue
        top = table[:4]
        leader = top[0]
        gap = (leader.get("points") or 0) - (top[1].get("points") or 0)
        paragraphs = [
            f"يتصدر {team_ar(leader.get('team'))} جدول {name} برصيد "
            f"{leader.get('points')} نقطة من {leader.get('playedGames')} مباراة، "
            f"متقدمًا بفارق {gap} نقطة عن أقرب ملاحقيه {team_ar(top[1].get('team'))} "
            f"صاحب {top[1].get('points')} نقطة."
        ]
        for row in top:
            paragraphs.append(
                f"{row.get('position')}. {team_ar(row.get('team'))}: "
                f"{row.get('points')} نقطة من {row.get('playedGames')} مباراة "
                f"({row.get('won')} فوز، {row.get('draw')} تعادل، {row.get('lost')} خسارة، "
                f"سجل {row.get('goalsFor')} واستقبل {row.get('goalsAgainst')}).")
        paragraphs.append(
            "ويواصل GoalZone متابعة صراع الصدارة والترتيب الكامل أولًا بأول من صفحة الترتيب على الموقع.")
        articles.append(article(
            f"standings-{code.lower()}-{today.isoformat()}",
            f"صراع صدارة {name}: {team_ar(leader.get('team'))} في القمة بفارق {gap} نقطة",
            "europe", paragraphs, now))
    return articles


def fetch_standings(existing_ids=(), today=None, hour=0):
    # حد أقصى 3 طلبات ترتيب في الدورة: دوريات ينقصها مقال اليوم أولًا،
    # ثم تدوير بالساعة، حتى لا نستهلك حد معدل المصدر المشترك مع الزوار.
    missing = [(c, n) for c, n in STANDINGS
               if today and f"standings-{c.lower()}-{today.isoformat()}" not in existing_ids]
    rotated = [STANDINGS[(hour + i) % len(STANDINGS)] for i in range(len(STANDINGS))]
    chosen = []
    for item in missing + rotated:
        if item not in chosen:
            chosen.append(item)
        if len(chosen) >= 3:
            break
    out = []
    for code, name in chosen:
        time.sleep(1)
        try:
            data = api_get(f"/v4/competitions/{code}/standings")
            table = next((s.get("table") or [] for s in data.get("standings") or []
                          if s.get("type") == "TOTAL"), [])
            if table:
                out.append((code, name, table))
        except Exception as exc:
            warn(f"تعذر جلب ترتيب {name}: {exc}")
    return out


def load_existing():
    try:
        data = json.loads(OUT.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {"items": []}
    except (OSError, ValueError):
        return {"items": []}


def main():
    now = datetime.now(RIYADH)
    today = now.date()
    days = [today - timedelta(days=1), today, today + timedelta(days=1)]

    europe, failures = fetch_europe_matches(days)
    extra = load_extra_matches(days)
    matches = europe + extra
    # إزالة تكرار محتمل بين المصدرين بمفتاح الفرق والموعد.
    seen, unique = set(), []
    for m in matches:
        key = (m["home"], m["away"], m["dt"].isoformat())
        if key not in seen:
            seen.add(key)
            unique.append(m)
    existing = load_existing()
    existing_ids = {i.get("id") for i in existing.get("items") or []}
    standings = fetch_standings(existing_ids, today, now.hour) if europe else []
    old_items = [i for i in existing.get("items") or [] if i.get("generated")]
    if not unique and not standings:
        warn("لا بيانات مباريات متاحة الآن؛ أبقينا مقالات GoalZone الحالية دون تغيير.")
        return 0

    generated = build_articles(unique, standings, today, now)
    if not generated:
        warn("لا محتوى قابلًا للتوليد من البيانات الحالية؛ أبقينا المقالات كما هي.")
        return 0

    old_by_id = {i.get("id"): i for i in old_items}
    for art in generated:
        old = old_by_id.get(art["id"])
        if old and old.get("title") == art["title"] and old.get("body") == art["body"]:
            art["publishedAt"] = old.get("publishedAt") or art["publishedAt"]
            art["date"] = old.get("date") or art["date"]
    merged_by_id = dict(old_by_id)
    for art in generated:
        merged_by_id[art["id"]] = art
    items = sorted(merged_by_id.values(),
                   key=lambda i: i.get("publishedAt") or "", reverse=True)[:MAX_GENERATED]

    if items == old_items:
        print("مقالات GoalZone لم تتغير؛ لا كتابة ولا Commit.")
        return 0
    payload = {
        "generatedAt": now.isoformat(),
        "source": SOURCE_NAME,
        "note": "مقالات أصلية من GoalZone مولّدة من بيانات المباريات والترتيب؛ لا روابط خارجية.",
        "items": items,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    cats = sorted({m["category"] for m in unique})
    print(f"كتبنا {OUT} بعدد {len(items)} مقالًا داخليًا "
          f"({len(generated)} محدّثًا/جديدًا) من {len(unique)} مباراة، تصنيفات: {cats}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
