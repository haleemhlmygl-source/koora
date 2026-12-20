#!/usr/bin/env python3
"""توليد أخبار GoalZone الداخلية ونشرها داخل الموقع فقط.

موقع GoalZone هو مصدر الأخبار للزائر: لا روابط ولا أسماء مصادر خارجية
في الواجهة، والمقالات تُفتح داخل الموقع. يجمع السكربت نوعين:
1) مقالات من بيانات المباريات والترتيب (نتائج ومواعيد وصدارة).
2) موجزات معاد صياغتها آليًا بأسلوب GoalZone من وقائع أحدث الأخبار
   الرياضية في خلاصات RSS عربية متحقق منها، دون نسخ العناوين أو
   العبارات حرفيًا ودون نشر رابط المصدر؛ يُحتفظ ببصمة داخلية فقط
   لمنع التكرار. المقالات المحررة يدويًا (curated) لا تُستبدل أبدًا.
يكتب السكربت في data/news.json، وهو الملف الذي تحفظه جدولة
GitHub Actions الحالية كل ساعة.

مصادر البيانات:
- مباريات أوروبا وترتيب دورياتها من نفس الـWorker الذي يستخدمه الموقع
  (football-data) دون أي مفاتيح في هذا السكربت.
- مباريات مصر/السعودية/أفريقيا/العربية من data/matches.json المحلي
  متى امتلأ (يولّده scripts/update_matches.py).

عند فشل جلب البيانات تُبقى المقالات الحالية ويخرج السكربت بنجاح حتى
لا يفشل الـWorkflow. إعادة التشغيل لا تكرر المقالات: لكل موضوع معرّف
ثابت يُحدَّث في مكانه، ولا يُكتب الملف إذا لم يتغير المحتوى.
"""
import hashlib
import html
import json
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "news.json"
EXTRA_MATCHES = ROOT / "data" / "matches.json"
API_BASE = "https://goalzone-api.haleemhlmygl.workers.dev"
RIYADH = timezone(timedelta(hours=3))
SOURCE_NAME = "GoalZone | نبض الملاعب"
MAX_GENERATED = 90
MAX_REWRITTEN = 70
MAX_NEW_REWRITTEN_PER_RUN = 10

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


# ---------- موجزات معاد صياغتها من خلاصات RSS متحقق منها ----------
# الخلاصات تحققنا منها فعليًا في 20 ديسمبر 2026. العربية رياضة ترد 403
# لبعض العناوين، فيُتجاوز فشلها وتُبقى المقالات المنشورة.
RSS_SOURCES = [
    {"url": "https://feeds.footballco.com/kooora/feed/6p5bsxot7te8yick",
     "default_category": "arab"},
    {"url": "https://www.youm7.com/rss/SectionRss?SectionID=298",
     "default_category": "egypt"},
    {"url": "https://www.youm7.com/rss/SectionRss?SectionID=332",
     "default_category": "europe"},
    {"url": "http://www.almasryalyoum.com/rss/rssfeed?sectionId=8",
     "default_category": "egypt", "sport_filter": True},
    {"url": "https://feeds.bbci.co.uk/arabic/sports/rss.xml",
     "default_category": "europe", "sport_filter": True},
    {"url": "https://www.aljazeera.net/rss",
     "default_category": "arab", "sport_filter": True},
    {"url": "https://www.skynewsarabia.com/rss",
     "default_category": "arab", "sport_filter": True},
    {"url": "https://www.alarabiya.net/feed/rss2/ar/sport.xml",
     "default_category": "saudi"},
]

FOOTBALL_WORDS = ["كرة", "مباراة", "مباريات", "دوري", "هدف", "أهداف", "لاعب",
                  "مدرب", "منتخب", "بطولة", "كأس", "فريق", "نادي", "ملعب",
                  "الليجا", "البريميرليج", "تشامبيونز", "كونفدرالية"]
NON_SPORT_WORDS = ["أسلحة", "إعدام", "حرب", "غارات", "انتخابات", "برلمان",
                   "اقتصاد", "بورصة", "طقس", "زلزال", "محكمة", "قضية قتل"]
EVERGREEN_WORDS = ["جدول مباريات", "جدول ترتيب هدافي", "القنوات الناقلة",
                   "مواعيد مباريات اليوم", "كل ما تريد معرفته"]

CATEGORY_RULES = [
    ("africa", ["دوري أبطال أفريقيا", "أبطال أفريقيا", "الكونفدرالية",
                "أمم أفريقيا", "كأس الكونفدرالية", "يانج أفريكانز",
                "صن داونز", "مازيمبي", "دوربان", "عزام يونايتد", "حورويا", "سيمبا"]),
    ("saudi", ["دوري روشن", "السوبر السعودي", "الدوري السعودي",
               "الأهلي السعودي", "منتخب السعودية", "الأخضر السعودي",
               "الهلال", "النصر السعودي", "الشباب السعودي", "كأس الملك السعودي",
               "رونالدو", "بنزيما", "ميندي", "التعاون وإمام", "مفاوضات التعاون"]),
    ("egypt", ["الأهلي", "الزمالك", "بيراميدز", "الدوري المصري", "منتخب مصر",
               "الإسماعيلي", "كأس مصر", "سيراميكا", "البنك الأهلي",
               "الاتحاد السكندري", "طلائع الجيش", "إنبي", "بترول أسيوط",
               "وادي دجلة", "المصري البورسعيدي", "النادي المصري", "السوبر المصري"]),
    ("arab", ["مولودية", "اتحاد الجزائر", "الصفاقسي", "الإفريقي التونسي",
              "الترجي", "الوداد", "الدوري المغربي", "الدوري الجزائري",
              "الدوري التونسي", "الدوري القطري", "الدوري الإماراتي",
              "دوري أبطال آسيا", "كأس العرب", "أهلي طرابلس"]),
    ("europe", ["الدوري الإنجليزي", "البريميرليج", "الليجا", "الدوري الإسباني",
                "دوري أبطال أوروبا", "الدوري الإيطالي", "الدوري الألماني",
                "الدوري الفرنسي", "برشلونة", "ريال مدريد", "ليفربول",
                "مانشستر", "أرسنال", "تشيلسي", "بايرن", "باريس سان جيرمان",
                "يوفنتوس", "روما", "ميلان", "إنتر", "توتنهام", "دورتموند"]),
]

# مرادفات لإعادة الصياغة: تغيير الصياغة دون تغيير الوقائع.
SYNONYMS = [
    ("يستعد", "يجهّز نفسه"), ("يخوض", "يلعب"), ("مواجهة", "مباراة"),
    ("أمام", "ضد"), ("المقبلة", "القادمة"), ("المقبل", "القادم"),
    ("حقق", "سجّل"), ("يحقق", "يسجّل"), ("فاز على", "انتصر على"),
    ("يهزم", "يتغلب على"), ("هزم", "تغلب على"), ("يكتسح", "يتفوق بفارق كبير على"),
    ("اكتسح", "تفوق بفارق كبير على"), ("يستضيف", "يستقبل على ملعبه"),
    ("ضيفه", "منافسه"), ("كشف", "أوضح"), ("أكد", "شدّد على"),
    ("يدرس", "يفكّر في"), ("يترقب", "ينتظر"), ("خلال", "في"),
    ("ضمن منافسات", "في إطار"), ("منافسات", "مباريات"),
    ("الفريق الأول لكرة القدم بنادي", "فريق"), ("الفريق الأول لكرة القدم", "الفريق"),
    ("المدير الفني", "المدرب"), ("الجهاز الفني", "الطاقم التدريبي"),
    ("فى", "في"), ("إلى قائمة", "لقائمة"), ("يعود إلى", "يرجع إلى"), ("قمة نارية", "مواجهة قوية"),
    ("نارية", "قوية"), ("مثيرة", "مشوقة"), ("ثمينًا", "مهمًا"),
    ("ثمينا", "مهمًا"), ("عريضًا", "واسعًا"), ("عريضا", "واسعًا"),
    ("نظيفة", "دون رد"), ("نظيف", "دون رد"), ("بهدف نظيف", "بهدف دون رد"),
    ("بثلاثية نظيفة", "بثلاثة أهداف دون رد"), ("بخماسية نظيفة", "بخمسة أهداف دون رد"),
    ("بسداسية", "بستة أهداف"), ("بثنائية", "بهدفين"), ("بثلاثية", "بثلاثة أهداف"),
    ("...", "،"), ("..", "،"),
]
SOURCE_NAME_WORDS = ["اليوم السابع", "كووورة", "المصري اليوم", "بي بي سي",
                     "الجزيرة نت", "سكاي نيوز عربية", "العربية رياضة"]


def clean_rss_text(raw):
    if not raw:
        return ""
    text = re.sub(r"<[^>]+>", " ", raw)
    text = html.unescape(text)
    text = re.sub(r"المصدر\s*:\s*\S+(?:\s+\S+)?", " ", text)
    for name in SOURCE_NAME_WORDS:
        text = text.replace(name, " ")
    return re.sub(r"\s+", " ", text).strip(" .،")


def parse_rss_date(raw):
    if not raw:
        return None
    raw = raw.strip()
    try:
        dt = parsedate_to_datetime(raw)
        if dt is not None:
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        pass
    months = {"يناير": 1, "فبراير": 2, "مارس": 3, "أبريل": 4, "ابريل": 4,
              "مايو": 5, "يونيو": 6, "يوليو": 7, "أغسطس": 8, "اغسطس": 8,
              "سبتمبر": 9, "أكتوبر": 10, "اكتوبر": 10, "نوفمبر": 11, "ديسمبر": 12}
    m = re.search(r"(\d{1,2})\s+(\S+)\s+(\d{4})\s+(\d{1,2}):(\d{2})\s*(ص|م)?", raw)
    if m and m.group(2) in months:
        hour = int(m.group(4))
        if m.group(6) == "م" and hour < 12:
            hour += 12
        if m.group(6) == "ص" and hour == 12:
            hour = 0
        return datetime(int(m.group(3)), months[m.group(2)], int(m.group(1)),
                        hour, int(m.group(5)),
                        tzinfo=timezone(timedelta(hours=2)))
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None


def categorize_news(title, excerpt, default):
    text = f"{title} {excerpt}"
    for category, keywords in CATEGORY_RULES:
        if any(k in text for k in keywords):
            return category
    return default


def paraphrase(text):
    out = f" {text} "
    for old, new in SYNONYMS:
        # حدود كلمات عربية حتى لا يُستبدل جزء داخل كلمة أخرى (سعادته/عاد).
        out = re.sub(r"(?<![\u0600-\u06FF])" + re.escape(old) +
                     r"(?![\u0600-\u06FF])", new, out)
    out = re.sub(r"\s+", " ", out).strip()
    out = re.sub(r"\s+([.،؛؟!])", r"\1", out)
    return out


def rewrite_title(title):
    t = clean_rss_text(title)
    t = re.sub(r"^(فيديو|شاهد|صور)\s*[:：]\s*", "", t)
    t = re.sub(r"\s*\(فيديو\)\s*$", "", t)
    t = t.replace("موعد مباراة", "موعد مواجهة")
    t = re.sub(r"\s+والقناة الناقلة\s*$", "", t)
    t = re.sub(r"\s+والقنوات الناقلة\s*$", "", t)
    return paraphrase(t).strip(" .")


def rewrite_body(title, excerpt, category):
    text = clean_rss_text(excerpt)
    # إزالة تكرار العنوان داخل المقتطف.
    if text.startswith(clean_rss_text(title)[:40]):
        text = text[len(clean_rss_text(title)):].strip(" .،")
    sentences = [s.strip() for s in re.split(r"(?<=[.؟!])\s+", text) if len(s.strip()) > 25]
    paragraphs = []
    for sentence in sentences[:2]:
        paragraphs.append(paraphrase(sentence).rstrip(".") + ".")
    if not paragraphs:
        paragraphs.append(paraphrase(rewrite_title(title)).rstrip(".") + ".")
    paragraphs.append(
        f"ويتابع GoalZone تطورات هذا الملف ضمن تغطيته لمنافسات "
        f"{CAT_NAMES.get(category, category)} أولًا بأول، وينشر أي جديد "
        f"يخصه هنا على الموقع فور توفره.")
    return paragraphs


def fetch_rss_items(source):
    req = urllib.request.Request(
        source["url"],
        headers={"User-Agent": "GoalZone-NewsBot/1.0 (+https://haleemhlmygl-source.github.io/koora/)"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
    raw = re.sub(rb"[\x00-\x08\x0b\x0c\x0e-\x1f]", b"", raw)
    end = raw.rfind(b"</rss>")
    if end != -1:
        raw = raw[:end + len(b"</rss>")]
    raw = re.sub(rb"&(?!amp;|lt;|gt;|quot;|apos;|#\d+;|#x[0-9a-fA-F]+;)",
                 b"&amp;", raw)
    root = ET.fromstring(raw)
    items = []
    for node in root.iter("item"):
        title = clean_rss_text(node.findtext("title"))
        link = (node.findtext("link") or "").strip()
        if not title or not link.startswith("http"):
            continue
        excerpt = clean_rss_text(node.findtext("description"))
        if excerpt == title:
            excerpt = ""
        text = f"{title} {excerpt}"
        if any(w in text for w in NON_SPORT_WORDS):
            continue
        if any(w in title for w in EVERGREEN_WORDS):
            continue
        categories = [clean_rss_text(c.text) for c in node.findall("category")]
        if source.get("sport_filter"):
            sport_link = "/sport" in link or "رياض" in " ".join(categories)
            if not sport_link and not any(w in text for w in FOOTBALL_WORDS):
                continue
            if not any(w in text for w in FOOTBALL_WORDS):
                continue
        published = parse_rss_date(node.findtext("pubDate") or node.findtext(
            "{http://purl.org/dc/elements/1.1/}date"))
        items.append({
            "title": title, "excerpt": excerpt[:600], "link": link,
            "category": categorize_news(title, excerpt, source["default_category"]),
            "published": published,
        })
    return items


def build_rewritten_articles(existing_items, now):
    """موجزات جديدة معاد صياغتها؛ تُبقى المحررة يدويًا كما هي."""
    known_keys = {i.get("dedupeKey") for i in existing_items if i.get("dedupeKey")}
    known_titles = {re.sub(r"\s+", " ", i.get("title") or "").strip().lower()
                    for i in existing_items}
    candidates, failures = [], 0
    for source in RSS_SOURCES:
        try:
            items = fetch_rss_items(source)
            items.sort(key=lambda i: i["published"] or datetime.min.replace(tzinfo=timezone.utc),
                       reverse=True)
            candidates.extend(items[:15])
        except Exception as exc:
            failures += 1
            warn(f"تعذر جلب خلاصة أخبار ({source['url'].split('/')[2]}): {exc}")
    if not candidates:
        return [], failures

    cutoff = now - timedelta(hours=48)
    # علامة مائية: لا نلتقط إلا ما نُشر بعد أحدث موجز موجود (بهامش 3 ساعات
    # لاختلاف توقيت الخلاصات)، حتى لا تتراكم أخبار قديمة كل ساعة.
    latest = max((parse_dt(i.get("publishedAt")) for i in existing_items
                  if i.get("kind") == "rewritten"), default=None)
    if latest:
        cutoff = max(cutoff, latest.astimezone(RIYADH) - timedelta(hours=3))
    caps = {"egypt": 4, "saudi": 3, "arab": 3, "africa": 3, "europe": 4}
    taken = {c: 0 for c in caps}
    articles = []
    candidates.sort(key=lambda i: i["published"] or datetime.min.replace(tzinfo=timezone.utc),
                    reverse=True)
    for item in candidates:
        if len(articles) >= MAX_NEW_REWRITTEN_PER_RUN:
            break
        published = item["published"]
        if published and published.astimezone(RIYADH) < cutoff:
            continue
        key = hashlib.sha1(item["link"].split("?")[0].rstrip("/").lower()
                           .encode("utf-8")).hexdigest()[:16]
        title = rewrite_title(item["title"])
        if key in known_keys or title.lower() in known_titles:
            continue
        category = item["category"]
        if taken.get(category, 0) >= caps.get(category, 2):
            continue
        taken[category] = taken.get(category, 0) + 1
        known_keys.add(key)
        known_titles.add(title.lower())
        body = rewrite_body(item["title"], item["excerpt"], category)
        published_local = (published.astimezone(RIYADH) if published else now)
        art = article(f"news-{key}", title, category, body, published_local)
        art["kind"] = "rewritten"
        art["dedupeKey"] = key
        articles.append(art)
    return articles, failures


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
    generated = build_articles(unique, standings, today, now) if (unique or standings) else []
    rewritten, rss_failures = build_rewritten_articles(old_items, now)
    if not generated and not rewritten:
        warn("لا بيانات مباريات ولا أخبار جديدة متاحة الآن؛ أبقينا مقالات GoalZone الحالية دون تغيير.")
        return 0
    generated = generated + rewritten

    old_by_id = {i.get("id"): i for i in old_items}
    for art in generated:
        old = old_by_id.get(art["id"])
        if old and old.get("title") == art["title"] and old.get("body") == art["body"]:
            art["publishedAt"] = old.get("publishedAt") or art["publishedAt"]
            art["date"] = old.get("date") or art["date"]
    merged_by_id = dict(old_by_id)
    for art in generated:
        merged_by_id[art["id"]] = art
    all_items = sorted(merged_by_id.values(),
                       key=lambda i: i.get("publishedAt") or "", reverse=True)
    rewritten_items = [i for i in all_items if i.get("kind") == "rewritten"][:MAX_REWRITTEN]
    match_items = [i for i in all_items if i.get("kind") != "rewritten"]
    items = sorted(rewritten_items + match_items,
                   key=lambda i: i.get("publishedAt") or "", reverse=True)[:MAX_GENERATED]

    if items == old_items:
        print("مقالات GoalZone لم تتغير؛ لا كتابة ولا Commit.")
        return 0
    payload = {
        "generatedAt": now.isoformat(),
        "source": SOURCE_NAME,
        "note": "أخبار GoalZone منشورة داخل الموقع فقط: مقالات من بيانات المباريات والترتيب وموجزات معاد صياغتها بأسلوب GoalZone؛ لا روابط خارجية للزائر.",
        "items": items,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    cats = sorted({m["category"] for m in unique})
    print(f"كتبنا {OUT} بعدد {len(items)} مقالًا داخليًا "
          f"({len(generated)} محدّثًا/جديدًا منها {len(rewritten)} موجزًا معاد صياغته، "
          f"فشل {rss_failures} خلاصة) من {len(unique)} مباراة، تصنيفات المباريات: {cats}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
