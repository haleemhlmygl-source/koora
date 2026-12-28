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
import shutil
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
SITE_URL = "https://nabdkoora.pages.dev"
OG_IMAGE = f"{SITE_URL}/og-image.png"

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
    "Brighton & Hove Albion FC": "برايتون", "Brighton": "برايتون",
    "Fulham FC": "فولهام", "Fulham": "فولهام", "West Ham United FC": "وست هام",
    "West Ham": "وست هام", "Aston Villa FC": "أستون فيلا", "Aston Villa": "أستون فيلا",
    "Everton FC": "إيفرتون", "Everton": "إيفرتون",
    "Wolverhampton Wanderers FC": "وولفرهامبتون", "Wolves": "وولفرهامبتون",
    "Crystal Palace FC": "كريستال بالاس", "Crystal Palace": "كريستال بالاس",
    "Brentford FC": "برينتفورد", "Brentford": "برينتفورد",
    "AFC Bournemouth": "بورنموث", "Bournemouth": "بورنموث",
    "Nottingham Forest FC": "نوتينجهام فورست", "Nott'm Forest": "نوتينجهام فورست",
    "Leicester City FC": "ليستر سيتي", "Ipswich Town FC": "إبسويتش تاون",
    "Southampton FC": "ساوثهامبتون", "Leeds United FC": "ليدز يونايتد",
    "Sunderland AFC": "سندرلاند", "Burnley FC": "بيرنلي",
    "Girona FC": "جيرونا", "CA Osasuna": "أوساسونا", "Osasuna": "أوساسونا",
    "RCD Mallorca": "مايوركا", "Mallorca": "مايوركا", "Getafe CF": "خيتافي",
    "Getafe": "خيتافي", "Rayo Vallecano de Madrid": "رايو فايكانو",
    "Rayo Vallecano": "رايو فايكانو", "RC Celta de Vigo": "سيلتا فيجو",
    "Celta": "سيلتا فيجو", "RCD Espanyol de Barcelona": "إسبانيول",
    "Espanyol": "إسبانيول", "Deportivo Alavés": "ألافيس", "Alavés": "ألافيس",
    "Levante UD": "ليفانتي", "Elche CF": "إلتشي", "Real Oviedo": "ريال أوفييدو",
    "Al Riyadh": "الرياض", "Al Okhdood": "الأخدود", "Damac": "ضمك",
    "Al Raed": "الرائد", "Al Wehda": "الوحدة", "Al Khaleej": "الخليج",
    "Al Najma": "النجمة", "Al Hazem": "الحزم", "NEOM SC": "نيوم", "Neom": "نيوم",
    "Ceramica Cleopatra": "سيراميكا كليوباترا", "ENPPI": "إنبي",
    "Tala'ea El Gaish": "طلائع الجيش", "Smouha": "سموحة",
    "Al Ittihad Alexandria": "الاتحاد السكندري", "Ghazl El Mahalla": "غزل المحلة",
    "Pharco": "فاركو", "Modern Sport": "مودرن سبورت",
    "National Bank of Egypt": "البنك الأهلي", "Haras El Hodoud": "حرس الحدود",
    "ZED FC": "زد", "Petrojet": "بتروجيت", "Wadi Degla": "وادي دجلة",
    "Kahraba Ismailia": "كهرباء الإسماعيلية", "Al Mokawloon": "المقاولون العرب",
    "SC Braga": "سبورتينج براجا", "Braga": "سبورتينج براجا",
    "Académico de Viseu": "أكاديميكو فيسيو", "Acad. Viseu": "أكاديميكو فيسيو",
    "Al Ahli Tripoli": "أهلي طرابلس", "MC Alger": "مولودية الجزائر",
    "USM Alger": "اتحاد الجزائر", "CS Sfaxien": "الصفاقسي",
    "Club Africain": "الإفريقي التونسي", "Simba SC": "سيمبا",
    "Young Africans": "يانج أفريكانز", "Orlando Pirates": "أورلاندو بايرتس",
    "Brighton Hove": "برايتون", "Ghazl El Mehalla": "غزل المحلة",
    "El Mokawloon": "المقاولون العرب", "Enppi": "إنبي",
    "Asyut Petrol": "بترول أسيوط", "Abu Qair Semad": "أبو قير للأسمدة",
    "Olympic El Qanah": "القناة", "El Gaish": "طلائع الجيش",
    "Al Masry Club": "المصري", "Ismaily SC": "الإسماعيلي",
    "Al Ittihad": "الاتحاد", "Al Ahli Saudi": "الأهلي السعودي",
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
        return TEAM_AR.get(str(team or ""), str(team or ""))
    for raw in (team.get("shortName"), team.get("name")):
        if raw and raw in TEAM_AR:
            return TEAM_AR[raw]
    # تجريد لواحق/سوابق شائعة ثم إعادة البحث (FC/CF/SC/AFC...).
    for raw in (team.get("name"), team.get("shortName")):
        if not raw:
            continue
        stripped = re.sub(r"^(FC|SC|AC|AS|SS|RC|RCD|CA|UD|CD)\s+", "", str(raw))
        stripped = re.sub(r"\s+(FC|CF|SC|AFC|CFC)$", "", stripped).strip()
        if stripped in TEAM_AR:
            return TEAM_AR[stripped]
    return team.get("shortName") or team.get("name") or ""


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


MIN_ARTICLE_CHARS = 450


# فقرات حشو قالبية كانت تُضاف قديمًا لرفع طول المقال؛ أُزيلت في
# 2026-12-25 ضمن إصلاحات مراجعة AdSense (محتوى قليل القيمة مكرر).
# تُحذف من المقالات المحفوظة أيضًا حتى لا تبقى في الصفحات الحالية.
FILLER_PREFIXES = (
    "ويتابع GoalZone تطورات هذا الملف",
    "ويأتي هذا ضمن متابعة GoalZone المستمرة",
    "وينشر GoalZone أي تطورات جديدة تخص هذا الملف",
)


def strip_filler(paragraphs):
    return [p for p in (paragraphs or [])
            if p and p.strip()
            and not p.strip().startswith(FILLER_PREFIXES)]


def article(aid, title, category, paragraphs, now):
    # جسم المقال فقرات الخبر الحقيقية فقط، دون حشو مكرر.
    paragraphs = strip_filler(paragraphs)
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
            f"نتائج مباريات {CAT_NAMES.get(cat, cat)} {when} {fmt_day(day)}: "
            f"{len(lst)} مباراة و{goals} هدفًا",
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
        first = lst[0]
        first_day = riyadh_day(first["dt"])
        first_when = ("اليوم" if first_day == today
                      else "غدًا" if first_day == today + timedelta(days=1)
                      else fmt_day(first_day))
        articles.append(article(
            f"fixtures-{cat}-{today.isoformat()}",
            f"مواعيد مباريات {CAT_NAMES.get(cat, cat)} {first_when} بتوقيت الرياض: "
            f"{first['home']} ضد {first['away']} وأبرز المواجهات",
            cat, paragraphs, now))

    # مباريات مباشرة الآن.
    if live:
        paragraphs = ["تُقام الآن مباريات مباشرة يرصدها GoalZone لحظة بلحظة:"]
        for m in sorted(live, key=lambda x: x["dt"])[:10]:
            score = (f"{m['home_goals']}-{m['away_goals']}"
                     if m["home_goals"] is not None else "جارية")
            paragraphs.append(f"{m['home']} {score} {m['away']} في {m['comp']}.")
        paragraphs.append("تابعوا النتائج المباشرة من صفحة المباريات على GoalZone.")
        live_sorted = sorted(live, key=lambda x: x["dt"])
        live_names = "، ".join(f"{m['home']} ضد {m['away']}"
                                for m in live_sorted[:2])
        articles.append(article(
            f"live-{today.isoformat()}",
            f"نتائج المباريات المباشرة الآن: {live_names}",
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
            f"ترتيب {name} اليوم: {team_ar(leader.get('team'))} في الصدارة بفارق {gap} نقطة",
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
    # خلاصات عامة (ليست أقسام رياضة): مصدر التسريبات السياسية،
    # فلا يدخل منها إلا عنوان رياضي صريح (strict_title).
    {"url": "https://www.aljazeera.net/rss",
     "default_category": "arab", "sport_filter": True, "strict_title": True},
    {"url": "https://www.skynewsarabia.com/rss",
     "default_category": "arab", "sport_filter": True, "strict_title": True},
    {"url": "https://www.alarabiya.net/feed/rss2/ar/sport.xml",
     "default_category": "saudi"},
]

FOOTBALL_WORDS = ["كرة", "مباراة", "مباريات", "دوري", "أهداف", "لاعب",
                  "مدرب", "منتخب", "بطولة", "كأس", "فريق", "نادي", "ملعب",
                  "الليجا", "البريميرليج", "تشامبيونز", "كونفدرالية"]
# إشارة رياضية واضحة في العنوان: كلمات اللعبة وأدوارها ونتائجها.
# تُستكمل بكلمات تصنيفات الفرق والبطولات في CATEGORY_RULES أدناه.
SPORT_SIGNAL_WORDS = FOOTBALL_WORDS + [
    "هداف", "مهاجم", "حارس مرمى", "خط الدفاع", "خط الوسط", "جناح", "ظهير",
    "ميركاتو", "انتقالات", "صفقة", "تعاقد", "تجديد عقد", "رحيل", "إعارة",
    "تدريبات", "تشكيلة", "التشكيل الأساسي", "قائمة الفريق", "استبعاد",
    "حكم المباراة", "تحكيم", "الـVAR", "VAR", "ركلة جزاء", "ركلات الترجيح",
    "شباك", "مرمى", "سجل هدف", "أحرز", "ثنائية", "ثلاثية", "رباعية",
    "خماسية", "سداسية", "فوز", "تعادل", "خسارة", "هزيمة", "انتصار",
    "صدارة", "ترتيب", "نهائي", "نصف النهائي",
    "ربع النهائي", "سوبر", "تأهل", "هبوط", "صعود", "لقب", "تتويج",
    "ديربي", "كلاسيكو",
    # كلمات عامة حُذفت من الإشارات (22 ديسمبر 2026): قمة/جولة/موسم/
    # مجموعة/نقطة/نجم ترد في السياسة والفن والاقتصاد كما في الرياضة.
    # أفعال اللقاءات (يلتقي/يواجه/يستضيف/مواجهة) ليست إشارة رياضية:
    # بها تسرّب خبر لقاء سياسي 22 ديسمبر 2026، وعناوين المباريات
    # تحمل عادة اسم فريق أو بطولة أو كلمة لعبة أخرى.
    "جمهور", "جماهير", "مشجع", "مشجعة", "إصابة", "اتحاد الكرة", "أندية",
    # «هدف» وحدها ليست إشارة: هدف عسكري/هدف ثابت (تسرّب 24 ديسمبر 2026).
    # عبارات الهدف الكروية فقط.
    "هدف الفوز", "هدف التعادل", "هدف قاتل", "سجل هدف", "أحرز هدف",
    "هدفين", "بهدف", "هدفه", "أهدافه",
    "كرة الطائرة", "اسكواش", "القوس والسهم", "أمم أفريقيا", "أبطال أوروبا",
    "كروي", "كروية", "المدير الفني", "الجهاز الفني", "كابتن", "مونديال",
    "اليونايتد", "آرسنال", "سبور",
]
# كلمات عنوان غامضة: لها معنى رياضي ومعنى عام شائع، فلا تكفي وحدها
# إشارةً في العنوان وتحتاج سياقًا كرويًا صريحًا في العنوان أو المقتطف.
# بها تسرّب خبر «تركيا تحذر أوروبا من تداعيات استبعادها الصناعي
# والدفاعي» 24 ديسمبر 2026: «استبعاد» (من قائمة فريق) طابقت
# «استبعادها» السياسية، ولم يحمل العنوان أو المقتطف أي كلمة كرة.
# الجغرافيا وحدها (أوروبا/تركيا/أفريقيا...) ليست إشارة أصلًا في
# القوائم أعلاه، فلا تُقبل إلا بعبارات بطولات كاملة (أبطال أوروبا).
AMBIGUOUS_TITLE_SIGNALS = {
    # «رباعية» غامضة: رباعية أهداف في مباراة، وسيارة رباعية الدفع في
    # حوادث الطرق (تسرّب خبر سقوط سيارة في نيبال 26 ديسمبر 2026).
    "رباعية",
    "استبعاد", "رحيل", "إصابة", "جناح", "ترتيب", "لقب", "صعود", "هبوط",
    "سوبر", "جمهور", "جماهير", "مشجع", "مشجعة", "كابتن", "صدارة",
    "فوز", "تعادل", "خسارة", "هزيمة", "انتصار", "نهائي", "تأهل",
    "تعاقد", "صفقة", "إعارة", "شباك", "مرمى", "أحرز", "تتويج",
}
# إشارة قوية في المقتطف تكفي وحدها إن غابت عن العنوان.
STRONG_SPORT_PHRASES = ["كرة القدم", "مباراة", "الدوري", "منتخب", "نادي",
                        "فريق", "لاعب", "مدرب", "بطولة", "كأس", "هدف",
                        "أهداف", "تدريب", "نجم", "مهاجم", "مدافع", "حارس",
                        "كابتن", "تشكيلة", "انتقالات", "صفقة", "ملعب",
                        "جمهور", "ترتيب", "الليجا", "ريال مدريد", "سبور"]
# محتوى غير رياضي يُستبعد دائمًا مهما ورد في أي خلاصة، حتى الرياضية
# منها: سياسة وحرب واقتصاد عام وكوارث وجرائم. عبارات محددة لا كلمات
# مشتركة مع الرياضة (رئيس النادي، طلائع الجيش، هجوم الفريق، بترول أسيوط).
NON_SPORT_WORDS = [
    # عسكري وحرب
    "استهداف", "استهدفت", "استُهدفت", "سفينة", "سفينتين", "سفن", "مضيق",
    "مقذوف", "صاروخ", "صواريخ", "قصف", "غارة", "غارات", "أسلحة",
    "هجوم مسلح", "هجمات مسلحة", "هجمات على السفن", "اشتباكات", "احتلال",
    "عدوان", "إرهاب", "تفجير", "انفجار", "قتلى", "ضحايا", "شهداء",
    "وقف إطلاق النار", "الملف النووي", "قوات الجيش", "الجيش الإسرائيلي",
    "وزارة الدفاع", "حرب غزة", "حرب أوكرانيا", "حرب إيران", "إعدام",
    # سياسة وحكومة
    "حكومة", "مجلس الوزراء", "رئيس الوزراء", "رئيس الجمهورية", "رئيس الدولة",
    "البرلمان", "مجلس النواب", "انتخابات", "وزير الخارجية", "وزير الداخلية",
    "سفارة", "دبلوماسي", "عقوبات دولية", "اتفاقية سلام", "مفاوضات سلام",
    # شخصيات ومؤسسات سياسية صريحة (تسرّب خبر آيزنكوت وترامب 22 ديسمبر
    # 2026 لأنه لم يحمل أي كلمة من القائمة). لا أسماء عواصم أو دول
    # وحدها: واشنطن وتل أبيب وفلسطين ترد في أخبار مباريات وفرق.
    "ترامب", "آيزنكوت", "ايزنكوت", "إيزنكوت", "نتنياهو", "بايدن",
    "زيلينسكي", "البيت الأبيض", "الكنيست", "الحكومة الإسرائيلية",
    "أصدقاء إسرائيل", "رئيس وزراء إسرائيل", "الموساد", "الشاباك",
    "مجلس الأمن", "الأمم المتحدة", "قمة عربية", "قمة خليجية",
    "قمة المناخ", "قمة مجموعة السبع", "قمة مجموعة العشرين",
    "الانتخابات الرئاسية", "تشكيل الحكومة", "ائتلاف حكومي",
    "الأحزاب السياسية", "حزب سياسي", "وزارة الخارجية", "الكرملين",
    "قصر الإليزيه", "الكونغرس الأمريكي", "الكونجرس الأمريكي",
    "مجلس الشيوخ الأمريكي", "حلف شمال الأطلسي", "الناتو",
    "البنتاغون", "الخارجية الأمريكية", "حزب الله", "حركة حماس", "الحوثي",
    "طالبان", "داعش", "ميليشيا", "انقلاب عسكري", "مظاهرات", "أزمة سياسية",
    "توتر سياسي", "علاقات دبلوماسية", "زيارة رسمية", "مباحثات رسمية",
    "قمة ثنائية", "قمة ثلاثية", "منتدى دافوس", "دافوس", "الملف الإيراني",
    "الملف الفلسطيني", "قطاع غزة", "الضفة الغربية", "المستوطنات",
    # اقتصاد عام
    "أسعار النفط", "النفط", "أسعار الذهب", "بورصة", "البنك المركزي",
    "وزارة المالية", "التضخم", "الدولار مقابل", "الجنيه مقابل",
    # كوارث وجرائم وطقس
    "زلزال", "فيضان", "إعصار", "طقس", "محكمة", "قضية قتل", "جريمة",
    "اعتقال", "مخدرات", "حريق ضخم", "انهيار مبنى",
    # تقنية
    "البرمجة", "طباعة ثلاثية الأبعاد", "الذكاء الاصطناعي", "كلود", "شات جي بي تي",
    "روبوت", "الهواتف الذكية", "آيفون", "أندرويد", "تطبيق إلكتروني",
    "منصة إلكترونية", "الأمن السيبراني", "اختراق حساب", "عملات رقمية", "بيتكوين",
    "الرقائق", "رقائق الذاكرة", "أشباه الموصلات", "معدات تصنيع",
    "شركات التكنولوجيا", "سلاسل الإمداد",
    # قيود وعقوبات تجارية واقتصاد دولي (مرّ خبر رقائق الصين 22 ديسمبر
    # 2026 لأن «لمواجهة» تحمل إشارة «مواجهة» الرياضية)
    "قيود أميركية", "قيود أمريكية", "قيود على التصدير", "حظر التصدير",
    "ضوابط التصدير", "تصدير معدات", "عقوبات تجارية", "حرب تجارية",
    "رسوم جمركية", "تعريفات جمركية", "تشريع أميركي", "تشريع أمريكي",
    "أسعار الفائدة", "الاحتياطي الفيدرالي", "الناتج المحلي", "مؤشرات الأسهم",
    # صحة عامة وفن ووفيات (مرّ خبرا صداع ورحيل فنانة 22 ديسمبر 2026)
    "الصداع", "آلام الظهر", "عادة يومية", "دراسة طبية", "أطباء يحذرون",
    "ضغط الدم", "الكوليسترول", "فيتامين", "تغذية صحية", "نمط حياة صحي",
    "أمراض القلب", "السرطان", "مرض السكري",
    "الفنانة", "الفنان", "رحيل الفنان", "وفاة الفنان", "الأعمال البدوية",
    "مسلسل", "دراما", "سينما", "مطرب", "مطربة", "ممثل", "ممثلة",
    "نعي", "توفي", "وفاة", "جنازة", "عزاء",
    # حوادث ونقل (مرّ خبر خروج قطار عن مساره في طوكيو 23 ديسمبر 2026
    # لأن «إصابة» في عنوانه إشارة رياضية). عبارات محددة لا «حادث» وحدها
    # حتى لا تلتقط «حادثة» الجدلية في عناوين المباريات، ولا «مطار/رحلة»
    # حتى لا تُحجب أخبار سفر الفرق.
    "قطار", "القطارات", "سكك حديد", "السكك الحديدية", "خروج عن مساره",
    "خرج عن مساره", "مترو الأنفاق", "حوادث", "حادث مروري", "حوادث المرور",
    "حادث سير", "حوادث السير", "حوادث الطرق", "تصادم", "انقلاب سيارة",
    "سقوط سيارة", "سقطت سيارة", "سيارة رباعية الدفع", "من منحدر",
    "لقي مصرعه", "لقيت مصرعها", "لقيا مصرعهما", "مصرعهما",
    "انقلاب حافلة", "انقلاب مركبة", "تحطم طائرة", "هبوط اضطراري",
    "وسائل النقل", "المواصلات", "ازدحام مروري", "إصابة أشخاص جراء",
    # لجوء وترحيل (مرّ خبر اللاجئين الصوماليين 23 ديسمبر 2026 لأن
    # إعادة الصياغة حوّلت «مواجهة الترحيل» إلى «مباراة الترحيل»،
    # و«ترمب» بلا ألف لم تطابق «ترامب» في القائمة)
    "اللاجئين", "لاجئ", "الترحيل", "ترحيل", "طالبي اللجوء", "مهاجرين",
    "الهجرة غير الشرعية", "ترمب",
    # تعليم وحرب (مرّ خبر طلاب تعز 23 ديسمبر 2026)
    "طلاب", "التعليم عن بعد", "التعليم عن بُعد", "الدراسة الحضورية",
    "انقطاع الإنترنت", "مخاطر الحرب", "العام الدراسي",
    # غناء وموسيقى (مرّ خبر رحيل محمد منير 23 ديسمبر 2026 لأن
    # «رحيل» إشارة رياضية في العنوان)
    "محمد منير", "خالد يوسف", "الغناء", "أغنية", "أغاني", "ألبوم غنائي",
    "حفل غنائي", "ملحن", "الموسيقى", "رفيق المشوار", "المطربين",
    # شركات وطاقة واستخبارات (مرّ خبرا أدنوك للحفر والاستخبارات
    # الأمريكية 23 ديسمبر 2026 لأن «تفوز» في عنوان الأول إشارة رياضية).
    # عبارات شركات محددة لا «عقد بقيمة» ولا «مليار دولار» وحدهما حتى لا
    # تُحجب عقود اللاعبين والمدربين وقيم صفقات الانتقال.
    "أدنوك", "تفوز بعقد", "يفوز بعقد", "فازت بعقد", "الفوز بعقد",
    "مليار درهم", "خطابات ترسية", "الأوراق المالية", "رؤوس الآبار",
    "شركات الطاقة", "النفط والغاز",
    "الاستخبارات", "وكالة المخابرات المركزية",
    # سياسة أفريقيا وعسكرية وشرطة (تسرّبات 23-24 ديسمبر 2026: تحالف
    # الساحل/إيكواس، مسيّرة غاطسة، شرطة البرازيل قبل تنصيب دا سيلفا).
    # عبارات محددة لا «شراكة» (رعاية رياضية) ولا «هجوم» (لعب هجومي)
    # ولا «شرطة» وحدها (نادي الشرطة العراقي) ولا «يستهدف» وحدها
    # (يستهدف الفوز/الصدارة).
    "تحالف الساحل", "دول الساحل", "إيكواس", "الهيمنة", "بروتوكولات أمنية",
    "النفوذ الغربي", "مسيرة غاطسة", "مركبة غاطسة", "غاطسة", "غواصة",
    "غواصات", "سباق التسلح", "اختبار عسكري", "تجربة عسكرية",
    "الأنظمة غير المأهولة", "المهام البحرية", "أهداف عسكرية", "هدف عسكري",
    "الكونغرس", "الكونجرس", "مخطط هجمات", "هجمات إرهابية", "شن هجمات",
    "هجوم إرهابي", "تحبط مخطط", "إحباط مخطط", "مخطط إجرامي",
    "أعلنت الشرطة", "الشرطة البرازيلية", "شرطة البرازيل", "قوات الشرطة",
    "عملية أمنية", "شبكة إجرامية",
    "قبيل تنصيب", "حفل تنصيب", "تنصيب الرئيس", "مراسم التنصيب", "دا سيلفا",
    # صناعة دفاعية وسياسة أوروبية (تسرّب خبر تركيا/الاتحاد الأوروبي
    # 24 ديسمبر 2026). عبارات محددة لا «الدفاعي» وحدها (الأداء
    # الدفاعي رياضي) ولا «الاتحاد الأوروبي» وحده (الاتحاد الأوروبي
    # لكرة القدم) ولا «العقوبات» وحدها (عقوبات فيفا على الأندية)
    # ولا «تداعيات» وحدها (تداعيات الخسارة/الإصابة).
    "الصناعي والدفاعي", "الصناعات الدفاعية", "القطاع الدفاعي",
    "التعاون الدفاعي", "صنع في أوروبا", "المحتوى المحلي",
    "سياسات الاتحاد الأوروبي", "مفوضية الاتحاد الأوروبي",
    "قادة الاتحاد الأوروبي", "دول الاتحاد الأوروبي",
    "تداعيات اقتصادية", "تداعيات سياسية", "تداعيات الاستبعاد",
    "تحذر من تداعيات", "حذرت من تداعيات", "تحذر أوروبا",
    "عقوبات اقتصادية", "عقوبات أمريكية", "عقوبات أميركية",
    "عقوبات أوروبية",
    "الرسوم الجمركية",
]
# «إسرائيل» وحدها ليست حظرًا مطلقًا: قد ترد رياضيًا (منتخب أو لاعب
# أو مباراة)، لكنها بلا سياق كروي صريح في العنوان خبر سياسي يُستبعد.
POLITICAL_CONTEXT_WORDS = ["إسرائيل", "إسرائيلي", "الإسرائيليين"]
FOOTBALL_CONTEXT_WORDS = ["كرة القدم", "مباراة", "منتخب", "دوري", "نادي",
                          "لاعب", "هدف", "بطولة", "كأس", "فريق", "ملعب",
                          "تصفيات", "مدرب", "تشكيلة"]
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
                "يوفنتوس", "روما", "ميلان", "إنتر", "توتنهام", "دورتموند", "ريال بيتيس"]),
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


# نصوص تنقّل/شريط عاجل من صفحات المصادر تسربت داخل أجسام مقالات
# رياضية (28 ديسمبر 2026: مقال بيراميدز×الزمالك حمل عناوين سياسية
# عن الرئيس الكوبي وترمب/آيزنكوت قبل نص المباراة). تُقطع من النص
# قبل أي إعادة صياغة، وتُسقط الجمل الحاملة لها وحدها.
BOILERPLATE_MARKERS = ("البث الحي", "قراءات طويلة", "وقت القراءة",
                       "متابعة متابع", "حفظ شارِكْ", "حفظ شارك")
JUNK_SENTENCE_MARKERS = BOILERPLATE_MARKERS + (
    "اقرأ أيضًا", "اقرأ ايضا", "المزيد من التفاصيل", "محتوى أقل",
    "رابطة الأندية تضرب بقوة", "ترمب", "الرئيس الكوبي", "آيزنكوت",
    "ايزنكوت", "نتنياهو", "حزب الله", "قوات الاحتلال",
    "الجيش الإيراني", "وزير الخارجية", "وزير الدفاع",
    "القوات المسلحة", "مكافحة الشغب", "الحرب الإلكترونية")


def strip_boilerplate(text):
    """قطع مقدمة التنقّل والشريط العاجل من نص مصدر مستخرج كاملًا.

    بنية التسرب: تنقّل + شريط عاجل بعناوين سياسية + عنوان المقال
    وتاريخه + «حفظ شارِكْ وقت القراءة: ...» ثم نص المقال الحقيقي.
    """
    text = re.sub(r"\s+", " ", text or "").strip()
    if any(m in text for m in BOILERPLATE_MARKERS):
        m = re.search(r"وقت القراءة\s*:\s*\S+(?:\s+\S+)?\s*"
                      r"(?:\d+:\d+\s*){0,3}(?:1x\s*)?", text)
        if m:
            text = text[m.end():].strip()
        else:
            m = re.search(r"حفظ شار[ِ]?كْ?\s*", text)
            if m:
                text = text[m.end():].strip()
    text = re.sub(r"^(?:الملخص\s+)?(?:المزيد من التفاصيل\s+)?"
                  r"(?:محتوى أقل\s+)?(?:المزيد من التفاصيل\s+)?",
                  "", text).strip()
    return text


def clean_rss_text(raw):
    if not raw:
        return ""
    text = re.sub(r"<[^>]+>", " ", raw)
    text = html.unescape(text)
    text = re.sub(r"المصدر\s*:\s*\S+(?:\s+\S+)?", " ", text)
    for name in SOURCE_NAME_WORDS:
        text = text.replace(name, " ")
    return strip_boilerplate(re.sub(r"\s+", " ", text).strip(" .،"))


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


# إشارات كروية صريحة في المقتطف: لا يكفي تراكم كلمات عامة
# (نجم/هدف/ترتيب) لتمرير خبر عام بلا إشارة في عنوانه.
FOOTBALL_STRONG_PHRASES = ["كرة القدم", "مباراة", "الدوري", "منتخب", "نادي",
                           "بطولة", "كأس", "ملعب", "تشكيلة", "انتقالات",
                           "صفقة", "الليجا", "ريال مدريد", "سبور", "لاعب",
                           "مدرب", "مهاجم", "حارس",
                           # سياق كروي صريح لرباعية الأهداف حتى لا يحجبها
                           # جعل «رباعية» وحدها إشارة غامضة.
                           "رباعية نظيفة", "فاز برباعية", "يفوز برباعية",
                           "انتصر برباعية", "سجل رباعية", "أحرز رباعية"]


def _term_in(text, term):
    """مطابقة مصطلح بحدود كلمات عربية، لا مطابقة جزئية داخل كلمة أخرى.

    المطابقة الجزئية سرّبت أخبارًا غير رياضية: «هدف» داخل «تستهدف»
    و«فريق» داخل «أفريقيا» (24 ديسمبر 2026). تُقبل السوابق الشائعة
    (ال/و/ف/ب/ل/ك ومركّباتها) واللواحق (ضمائر وجمع ومثنى)، وتُقبل
    صورة التاء المفتوحة للمصطلح المنتهي بتاء مربوطة (إصابته/مباراته).
    """
    text = re.sub(r"[\u064b-\u0652\u0640]", "", text or "")
    variants = [term]
    if term.endswith("ة"):
        variants.append(term[:-1] + "ت")
    for variant in variants:
        body = r"\s+".join(re.escape(part) for part in variant.split())
        pattern = (r"(?<![\u0621-\u064A])"
                   r"(?:وال|بال|فال|كال|لل|ال|و|ف|ب|ل|ك)?" + body +
                   r"(?:ها|هم|هن|كم|كن|نا|ه|ي|ين|ون|ان|ات|ة|اً|ا)?"
                   r"(?![\u0621-\u064A])")
        if re.search(pattern, text):
            return True
    return False


def is_sport_news(title, excerpt="", categories=(), link="", strict_title=False):
    """لا يدخل الموقع إلا خبر رياضي واضح.

    يُستبعد أي محتوى سياسي/عسكري/اقتصادي عام أولًا، ثم يُشترط وجود
    إشارة رياضية في العنوان (كلمة لعبة أو فريق أو بطولة معروفة)، أو
    إشارة كروية قوية في المقتطف مع تصنيف/رابط رياضي من الخلاصة.
    """
    text = f"{title} {excerpt}"
    if any(w in text for w in NON_SPORT_WORDS):
        return False
    if (any(w in text for w in POLITICAL_CONTEXT_WORDS)
            and not any(_term_in(title, w) for w in FOOTBALL_CONTEXT_WORDS)):
        return False
    category_words = [k for _cat, keywords in CATEGORY_RULES for k in keywords]
    title_signals = [w for w in SPORT_SIGNAL_WORDS + category_words
                     if _term_in(title, w)]
    if any(w not in AMBIGUOUS_TITLE_SIGNALS for w in title_signals):
        return True
    if title_signals:
        # إشارات غامضة فقط (استبعاد/رحيل/فوز...): لا تُقبل إلا بسياق
        # كروي صريح في العنوان أو المقتطف (فريق/بطولة/كلمة لعبة).
        context_words = (FOOTBALL_CONTEXT_WORDS + FOOTBALL_STRONG_PHRASES
                         + category_words)
        if any(_term_in(text, w) for w in context_words):
            return True
        if strict_title:
            return False
        # بلا سياق: يسقط إلى حكم المقتطف أدناه كعنوان بلا إشارة.
    if strict_title:
        # خلاصة عامة: العنوان وحده هو الحكم، لا يكفي مقتطف رياضي
        # الملامح لخبر سياسي أو عام.
        return False
    sport_source = ("/sport" in (link or "")
                    or any("رياض" in c or "كرة" in c for c in categories))
    strong = sum(1 for w in STRONG_SPORT_PHRASES if _term_in(excerpt, w))
    football_strong = any(_term_in(excerpt, w) for w in FOOTBALL_STRONG_PHRASES)
    # عنوان بلا إشارة: ثلاث إشارات قوية في المقتطف منها واحدة كروية
    # صريحة، أو إشارتان كذلك مع تصنيف/رابط رياضي أو اسم نادٍ/بطولة
    # معروف في المقتطف (أسماء لاعبين ومدربين لا تحمل كلمة لعبة في
    # العنوان، وبدون اسم النادي كانت تسقط في التنقية الذاتية الساعية
    # رغم دخولها من خلاصة رياضية).
    excerpt_club = any(_term_in(excerpt, w) for w in category_words)
    return football_strong and (strong >= 3
                                or ((sport_source or excerpt_club)
                                    and strong >= 2))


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
    t = re.sub(r"^(فيديو|شاهد|صور)\s*[:：.]+\s*", "", t)
    t = re.sub(r"\s*\(فيديو\)\s*$", "", t)
    # نبقي عبارة «موعد مباراة» كما هي: هي صياغة البحث الأولى لدى الجمهور.
    t = re.sub(r"\s+والقناة الناقلة\s*$", "", t)
    t = re.sub(r"\s+والقنوات الناقلة\s*$", "", t)
    return paraphrase(t).strip(" .")


def _complete_sentences(text):
    """جمل كاملة فقط: لا جزء مقطوع منتصف كلمة أو جملة في آخر النص."""
    text = re.sub(r"\s+", " ", text or "").strip()
    # حذف ذيل مشوّه مثل «المعاون.وي.» ناتج قطع سابق منتصف كلمة.
    text = re.sub(r"([.؟!])[^\s.؟!]{1,4}\.$", r"\1", text)
    parts = [s.strip() for s in re.split(r"(?<=[.؟!])\s+", text)]
    out = []
    for part in parts:
        if len(part) <= 25:
            continue
        if any(m in part for m in JUNK_SENTENCE_MARKERS):
            continue  # جملة تنقّل/شريط عاجل/روابط ذات صلة من المصدر
        if not part.endswith((".", "؟", "!")):
            continue  # جملة أخيرة ناقصة مقطوعة من المصدر
        out.append(part)
    return out


def rewrite_body(title, excerpt, category):
    text = clean_rss_text(excerpt)
    if text.startswith(clean_rss_text(title)[:40]):
        text = text[len(clean_rss_text(title)):].strip(" .،")
    sentences = _complete_sentences(text)
    chosen, total = [], 0
    for sentence in sentences:
        if len(chosen) >= 8 or (total >= MIN_ARTICLE_CHARS and len(chosen) >= 4):
            break
        if total + len(sentence) > 1400 and chosen:
            break
        chosen.append(paraphrase(sentence).rstrip(".") + ".")
        total += len(sentence)
    if not chosen:
        chosen.append(paraphrase(rewrite_title(title)).rstrip(".") + ".")
    # فقرات متعددة: جملتان في كل فقرة، والجملة الطويلة جدًا تُقسم عند
    # الفواصل حتى لا يظهر المقال فقرة واحدة عملاقة.
    paras = [" ".join(chosen[i:i + 2]) for i in range(0, len(chosen), 2)]
    if len(paras) == 1 and len(paras[0]) > 450:
        clauses = [c.strip() for c in paras[0].split("،") if len(c.strip()) > 30]
        if len(clauses) >= 3:
            third = max(1, len(clauses) // 3)
            paras = ["، ".join(clauses[i:i + third]).rstrip(".") + "."
                     for i in range(0, len(clauses), third)]
    return paras


def repair_body(paragraphs):
    """إصلاح مقالات محفوظة: حذف ذيل مشوّه وتقسيم الفقرة الواحدة الطويلة."""
    text = strip_boilerplate(" ".join(paragraphs or []))
    sentences = _complete_sentences(text)
    if not sentences:
        return strip_filler(paragraphs)
    return [" ".join(sentences[i:i + 2]) for i in range(0, len(sentences), 2)]


def fetch_rss_items(source):
    req = urllib.request.Request(
        source["url"],
        headers={"User-Agent": "GoalZone-NewsBot/1.0 (+https://nabdkoora.pages.dev/)"},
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
        full = clean_rss_text(node.findtext(
            "{http://purl.org/rss/1.0/modules/content/}encoded"))
        if len(full) > len(excerpt):
            excerpt = full
        if excerpt == title:
            excerpt = ""
        if any(w in title for w in EVERGREEN_WORDS):
            continue
        categories = [clean_rss_text(c.text) for c in node.findall("category")]
        # الفلتر الرياضي على كل الخلاصات بلا استثناء: خلاصة قسم رياضي
        # قد تسرّب خبرًا عامًا، فلا يُعتمد على اسم القسم وحده.
        if not is_sport_news(title, excerpt, categories, link,
                             strict_title=source.get("strict_title", False)):
            continue
        published = parse_rss_date(node.findtext("pubDate") or node.findtext(
            "{http://purl.org/dc/elements/1.1/}date"))
        items.append({
            "title": title, "excerpt": excerpt[:3000], "link": link,
            "category": categorize_news(title, excerpt, source["default_category"]),
            "published": published,
        })
    return items



def fetch_article_text(link):
    """نص المقال الكامل من صفحة المصدر داخليًا (JSON-LD أو فقرات الصفحة).

    يُستخدم فقط لاستكمال خبر ناقص؛ لا يظهر الرابط أو اسم المصدر للزائر،
    والنص يُعاد صياغته في rewrite_body بجمل مختارة لا نسخًا حرفيًا طويلًا.
    """
    try:
        req = urllib.request.Request(link, headers={
            "User-Agent": "Mozilla/5.0 (compatible; GoalZone-NewsBot/1.0)"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read(900_000).decode("utf-8", "ignore")
    except Exception:
        return ""
    # JSON-LD articleBody هو الأنظف إن وُجد.
    for block in re.findall(
            r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>',
            raw, re.S | re.I):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            node = stack.pop()
            if isinstance(node, dict):
                body = node.get("articleBody")
                if isinstance(body, str) and len(body) > 400:
                    return clean_rss_text(body)[:6000]
                stack.extend(node.values())
            elif isinstance(node, list):
                stack.extend(node)
    # فقرات الصفحة: فقرات عربية طويلة فقط، بلا قوائم وروابط جانبية.
    paras = []
    for frag in re.findall(r"<p[^>]*>(.*?)</p>", raw, re.S | re.I):
        text = strip_boilerplate(clean_rss_text(frag))
        if len(text) >= 80 and sum("\u0600" <= c <= "\u06ff" for c in text) > 40:
            if text not in paras:
                paras.append(text)
    return strip_boilerplate(" ".join(paras))[:6000]


def _body_len(body):
    return sum(len(p) for p in (body or []))


def _is_complete(item):
    """خبر معروض كامل: حد أدنى من الحروف وفقرات متعددة."""
    body = item.get("body") or []
    return _body_len(body) >= MIN_ARTICLE_CHARS and len(body) >= 2

_AR_LATIN = {
    "ا": "a", "أ": "a", "إ": "i", "آ": "a", "ب": "b", "ت": "t", "ث": "th",
    "ج": "j", "ح": "h", "خ": "kh", "د": "d", "ذ": "th", "ر": "r", "ز": "z",
    "س": "s", "ش": "sh", "ص": "s", "ض": "d", "ط": "t", "ظ": "z", "ع": "a",
    "غ": "gh", "ف": "f", "ق": "q", "ك": "k", "ل": "l", "م": "m", "ن": "n",
    "ه": "h", "ة": "a", "و": "w", "ي": "y", "ى": "a", "ؤ": "o", "ئ": "e",
    "ء": "", "ـ": "",
}
_SLUG_STOP = {"في", "من", "إلى", "على", "عن", "مع", "بعد", "قبل", "عند",
              "لدى", "بين", "غير", "أمام", "ضد", "اليوم", "غدًا", "أمس"}


def descriptive_slug(title, key):
    """رابط وصفي من العنوان (نقحرة عربية) + بصمة قصيرة لمنع التصادم."""
    words = []
    for raw in re.split(r"[^\w\u0600-\u06FF]+", title or ""):
        if not raw or raw in _SLUG_STOP:
            continue
        latin = "".join(_AR_LATIN.get(ch, ch if ch.isascii() else "")
                        for ch in raw.lower())
        latin = re.sub(r"[^a-z0-9]", "", latin)
        if len(latin) >= 2:
            words.append(latin)
        if len(words) >= 6:
            break
    base = "-".join(words)[:60].strip("-") or "football-news"
    return f"{base}-{key[:6]}"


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
            candidates.extend(items[:40])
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
    # استكمال مقالات حالية قصيرة ما زالت في الخلاصات بنصها الكامل.
    by_key = {}
    for item in candidates:
        k = hashlib.sha1(item["link"].split("?")[0].rstrip("/").lower()
                         .encode("utf-8")).hexdigest()[:16]
        by_key[k] = item
    for old in existing_items:
        if old.get("kind") != "rewritten":
            continue
        item = by_key.get(old.get("dedupeKey"))
        if not item:
            continue
        if sum(len(p) for p in (old.get("body") or [])) >= MIN_ARTICLE_CHARS:
            continue
        body = rewrite_body(item["title"], item["excerpt"], old.get("category"))
        if _body_len(body) < MIN_ARTICLE_CHARS:
            full = fetch_article_text(item["link"])
            if full:
                richer = rewrite_body(item["title"], full, old.get("category"))
                if _body_len(richer) > _body_len(body):
                    body = richer
        if sum(len(p) for p in body) > sum(len(p) for p in (old.get("body") or [])):
            old["body"] = body
            old["excerpt"] = body[0][:180].rsplit(" ", 1)[0] + "…" if len(body[0]) > 180 else body[0]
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
        if len(item.get("excerpt") or "") < 60:
            continue
        category = item["category"]
        if taken.get(category, 0) >= caps.get(category, 2):
            continue
        known_keys.add(key)
        known_titles.add(title.lower())
        body = rewrite_body(item["title"], item["excerpt"], category)
        if _body_len(body) < MIN_ARTICLE_CHARS:
            full = fetch_article_text(item["link"])
            if full:
                richer = rewrite_body(item["title"], full, category)
                if _body_len(richer) > _body_len(body):
                    body = richer
        # لا مقال ناقص أبدًا: حد كامل وفقرات متعددة أو يُترك الخبر.
        if _body_len(body) < MIN_ARTICLE_CHARS or len(body) < 2:
            continue
        taken[category] = taken.get(category, 0) + 1
        published_local = (published.astimezone(RIYADH) if published else now)
        art = article(descriptive_slug(title, key), title, category, body,
                      published_local)
        art["kind"] = "rewritten"
        art["dedupeKey"] = key
        articles.append(art)
    return articles, failures


# ---------- صفحات مقالات ثابتة وخرائط موقع للفهرسة في Google ----------
# كل مقال له صفحة HTML ثابتة برابط نظيف news/<id>/ بمحتوى كامل وبيانات
# منظمة NewsArticle، إضافة إلى sitemap.xml وnews-sitemap.xml وfeed.xml
# وrobots.txt. تُولَّد مع كل تحديث من نفس بيانات data/news.json.

def article_slug(item):
    return re.sub(r"[^a-z0-9\-]", "-", str(item.get("id") or "").lower()).strip("-")


def article_url(item):
    return f"{SITE_URL}/news/{article_slug(item)}/"


def _write_if_changed(path, content):
    try:
        if path.read_text(encoding="utf-8") == content:
            return False
    except OSError:
        pass
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return True


def _esc(text):
    return html.escape(str(text or ""), quote=True)


def _article_page(item, related):
    title = item.get("title") or "خبر كرة قدم"
    desc = re.sub(r"\s+", " ", item.get("excerpt") or title).strip()
    cat_name = CAT_NAMES.get(item.get("category"), "كرة القدم")
    if len(desc) < 110:
        desc = (f"{desc} تابع أخبار {cat_name} ومواعيد ونتائج المباريات "
                f"أولًا بأول على GoalZone نبض الملاعب.")
    if len(desc) > 160:
        desc = desc[:160].rsplit(" ", 1)[0] + "…"
    url = article_url(item)
    cover = item.get("cover") or ""
    cover_url = f"{SITE_URL}/{cover}" if cover else OG_IMAGE
    cover_img = (f'  <img class="cover" src="../../{_esc(cover)}" '
                 f'alt="{_esc(title)}" width="1200" height="630" loading="eager">\n'
                 if cover else "")
    published = item.get("publishedAt") or item.get("date") or ""
    cat = CAT_NAMES.get(item.get("category"), "كرة القدم")
    paragraphs = strip_filler(item.get("body")) or [item.get("excerpt") or ""]
    body_html = "\n".join(f"      <p>{_esc(par)}</p>" for par in paragraphs if par)
    dt = parse_dt(published)
    date_ar = fmt_day(dt.astimezone(RIYADH).date()) if dt else _esc(item.get("date"))
    ld = {
        "@context": "https://schema.org", "@type": "NewsArticle",
        "headline": title, "description": desc, "inLanguage": "ar",
        "datePublished": published, "dateModified": published,
        "mainEntityOfPage": {"@type": "WebPage", "@id": url},
        "author": {"@type": "Organization", "name": "GoalZone | نبض الملاعب",
                   "url": f"{SITE_URL}/"},
        "publisher": {"@type": "Organization", "name": "GoalZone | نبض الملاعب",
                      "logo": {"@type": "ImageObject",
                               "url": f"{SITE_URL}/icon-512.png"}},
        "image": [cover_url], "articleSection": cat,
        "keywords": f"أخبار {cat}، مواعيد المباريات، نتائج المباريات، {title}",
    }
    ld_json = json.dumps(ld, ensure_ascii=False).replace("</", "<\\/")
    breadcrumb = {
        "@context": "https://schema.org", "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "GoalZone | نبض الملاعب",
             "item": f"{SITE_URL}/"},
            {"@type": "ListItem", "position": 2, "name": "أخبار كرة القدم",
             "item": f"{SITE_URL}/news/"},
            {"@type": "ListItem", "position": 3, "name": title, "item": url},
        ],
    }
    breadcrumb_json = json.dumps(breadcrumb, ensure_ascii=False).replace("</", "<\\/")
    related_html = "\n".join(
        f'        <li><a href="../{article_slug(r)}/">{_esc(r.get("title"))}</a></li>'
        for r in related)
    return f"""<!DOCTYPE html>
<!-- goalzone-generated-article -->
<html lang="ar" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="theme-color" content="#070b14">
<title>{_esc(title)} | GoalZone نبض الملاعب</title>
<meta name="description" content="{_esc(desc)}">
<link rel="canonical" href="{url}">
<meta name="robots" content="index,follow,max-image-preview:large">
<meta property="og:type" content="article">
<meta property="og:site_name" content="GoalZone | نبض الملاعب">
<meta property="og:title" content="{_esc(title)}">
<meta property="og:description" content="{_esc(desc)}">
<meta property="og:image" content="{cover_url}">
<meta property="og:url" content="{url}">
<meta property="og:locale" content="ar_AR">
<meta property="article:published_time" content="{_esc(published)}">
<meta property="article:section" content="{_esc(cat)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{_esc(title)}">
<meta name="twitter:description" content="{_esc(desc)}">
<meta name="twitter:image" content="{cover_url}">
<script type="application/ld+json">{ld_json}</script>
<script type="application/ld+json">{breadcrumb_json}</script>
<link href="https://fonts.googleapis.com/css2?family=Cairo:wght@400;600;700;800;900&display=swap" rel="stylesheet">
<style>
  *{{margin:0;padding:0;box-sizing:border-box}}
  body{{background:radial-gradient(900px 480px at 85% -120px,rgba(46,230,107,.13),transparent 60%),linear-gradient(180deg,#0a101f,#070b14 340px);color:#eef3ff;font-family:'Cairo',system-ui,sans-serif;padding:1.4rem 1rem 4rem;max-width:820px;margin:0 auto;min-height:100vh;line-height:1.9}}
  a{{color:inherit;text-decoration:none}}
  header{{display:flex;justify-content:space-between;align-items:center;gap:1rem;margin-bottom:1.6rem}}
  .brand{{font-weight:900;font-size:1.25rem}} .brand span{{color:#2ee66b}}
  nav a{{color:#93a3bf;font-weight:700;margin-inline-start:1rem}} nav a:hover{{color:#2ee66b}}
  .back{{display:inline-block;color:#2ee66b;font-weight:800;margin-bottom:1rem}}
  article{{background:linear-gradient(160deg,#141f33,#101827);border:1px solid rgba(148,175,220,.16);border-radius:20px;padding:1.6rem 1.4rem;box-shadow:0 18px 40px rgba(0,0,0,.42)}}
  .cat{{display:inline-block;background:rgba(46,230,107,.14);color:#2ee66b;border-radius:999px;padding:.1rem .8rem;font-weight:800;font-size:.8rem}}
  h1{{font-size:1.55rem;line-height:1.65;font-weight:900;margin:.8rem 0 .5rem}}
  .meta{{color:#93a3bf;font-size:.85rem;font-weight:700;margin-bottom:1.2rem}}
  .cover{{width:100%;height:auto;border-radius:14px;margin-bottom:1.2rem;display:block}}
  article p{{margin-bottom:1rem;font-size:1.05rem}}
  .related{{margin-top:1.6rem;background:linear-gradient(160deg,#141f33,#101827);border:1px solid rgba(148,175,220,.16);border-radius:20px;padding:1.2rem 1.4rem}}
  .related h2{{font-size:1.1rem;margin-bottom:.6rem}} .related li{{margin:.45rem 1.1rem}} .related a:hover{{color:#2ee66b}}
  footer{{text-align:center;color:#93a3bf;margin-top:2rem;font-size:.85rem}}
</style>
<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-6129201920835565" crossorigin="anonymous"></script>
<meta name="google-adsense-account" content="ca-pub-6129201920835565">
</head>
<body>
<header>
  <a class="brand" href="../../">Goal<span>Zone</span> | نبض الملاعب</a>
  <nav><a href="../../">المباريات</a><a href="../">الأخبار</a><a href="../../live.html">منصات رسمية</a></nav>
</header>
<a class="back" href="../">← كل الأخبار</a>
<article>
  <span class="cat">{_esc(cat)}</span>
  <h1>{_esc(title)}</h1>
  <div class="meta">GoalZone | نبض الملاعب · <time datetime="{_esc(published)}">{date_ar}</time> بتوقيت الرياض</div>
{cover_img}{body_html}
  <div class="gz-share-row" style="display:flex;gap:.5rem;flex-wrap:wrap;margin-top:1rem">
    <span style="font-weight:900">شارك الخبر:</span>
    <a target="_blank" rel="noopener" style="background:#182640;border:1px solid rgba(148,175,220,.28);color:#eef3ff;border-radius:999px;padding:.3rem 1rem;font-weight:800;font-size:.85rem" href="https://wa.me/?text={_esc(title)}%20|%20GoalZone%20{url}">واتساب</a>
    <a target="_blank" rel="noopener" style="background:#182640;border:1px solid rgba(148,175,220,.28);color:#eef3ff;border-radius:999px;padding:.3rem 1rem;font-weight:800;font-size:.85rem" href="https://t.me/share/url?url={url}&text={_esc(title)}">تيليجرام</a>
  </div>
</article>
<section class="related">
  <h2>مواعيد ونتائج وترتيب على GoalZone</h2>
  <ul>
    <li><a href="../../#/matches">مواعيد ونتائج مباريات اليوم مباشرة</a></li>
    <li><a href="../../#/standings/PD">ترتيب الدوريات الأوروبية الكبرى</a></li>
    <li><a href="../">أخبار {_esc(cat)} وكرة القدم العربية والأوروبية</a></li>
  </ul>
</section>
<section class="related">
  <h2>اقرأ أيضًا على GoalZone</h2>
  <ul>
{related_html}
  </ul>
</section>
<footer><a href="../../about/">من نحن</a> · <a href="../../privacy/">سياسة الخصوصية</a> · <a href="../../contact/">اتصل بنا</a> · <a href="../../terms/">شروط الاستخدام</a> · <a href="../../editorial/">السياسة التحريرية</a> · <a href="../../guides/">أدلة كرة القدم</a><br>جميع الحقوق محفوظة © GoalZone | نبض الملاعب</footer>
<script src="../../extras.js" defer></script>
</body>
</html>
"""


LEAGUES = [
    {"slug": "saudi-league", "name": "الدوري السعودي", "aka": "دوري روشن السعودي",
     "category": "saudi", "standings_code": None,
     "keywords": ["روشن", "السعودي", "الهلال", "النصر", "الاتحاد", "الأهلي السعودي"],
     "intro": "ترتيب الدوري السعودي دوري روشن ومواعيد ونتائج مباريات الهلال "
              "والنصر والاتحاد والأهلي وبقية الفرق، مع أحدث أخبار الكرة السعودية "
              "وملخصات الأهداف، بتحديث تلقائي كل ساعة على GoalZone نبض الملاعب."},
    {"slug": "egypt-league", "name": "الدوري المصري", "aka": "الدوري المصري الممتاز",
     "category": "egypt", "standings_code": None,
     "keywords": ["المصري", "الأهلي", "الزمالك", "بيراميدز"],
     "intro": "ترتيب الدوري المصري الممتاز ومواعيد ونتائج مباريات الأهلي "
              "والزمالك وبيراميدز وبقية الفرق، مع أحدث أخبار الكرة المصرية "
              "وملخصات الأهداف، بتحديث تلقائي كل ساعة على GoalZone نبض الملاعب."},
    {"slug": "premier-league", "name": "الدوري الإنجليزي", "aka": "البريميرليج",
     "category": "europe", "standings_code": "pl",
     "keywords": ["الإنجليزي", "البريميرليج", "ليفربول", "أرسنال", "مانشستر"],
     "intro": "ترتيب الدوري الإنجليزي البريميرليج ومواعيد ونتائج مباريات "
              "ليفربول وأرسنال ومانشستر سيتي ومانشستر يونايتد وتشيلسي، مع أحدث "
              "الأخبار وملخصات الأهداف، بتحديث تلقائي كل ساعة على GoalZone."},
    {"slug": "la-liga", "name": "الدوري الإسباني", "aka": "الليجا",
     "category": "europe", "standings_code": "pd",
     "keywords": ["الإسباني", "الليجا", "برشلونة", "ريال مدريد", "أتلتيكو"],
     "intro": "ترتيب الدوري الإسباني الليجا ومواعيد ونتائج مباريات برشلونة "
              "وريال مدريد وأتلتيكو مدريد، مع أحدث الأخبار وملخصات الأهداف، "
              "بتحديث تلقائي كل ساعة على GoalZone نبض الملاعب."},
]


def _load_json_file(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _league_page(league, items):
    name, slug = league["name"], league["slug"]
    url = f"{SITE_URL}/news/{slug}/"
    title = f"ترتيب {name} ومواعيد ونتائج المباريات اليوم"
    desc = league["intro"][:160]
    sections = [f"<p>{_esc(league['intro'])}</p>"]
    # الترتيب: من أحدث مقال ترتيب مولّد لهذا الدوري إن وجد.
    code = league.get("standings_code")
    if code:
        standing = next((i for i in items
                         if str(i.get("id") or "").startswith(f"standings-{code}-")),
                        None)
        if standing:
            rows = "".join(f"<p>{_esc(p)}</p>"
                           for p in (standing.get("body") or [])[:6])
            sections.append(
                f"<h2>ترتيب {name} اليوم</h2>{rows}"
                f'<p><a href="../{article_slug(standing)}/">تفاصيل ترتيب {name} كاملة</a>'
                f' · <a href="../../#/standings/{code.upper()}">جدول الترتيب المباشر</a></p>')
    else:
        sections.append(
            f"<h2>ترتيب {name}</h2><p>تابع ترتيب {name} ونتائج الجولة أولًا بأول "
            f'من <a href="../../#/matches">صفحة المباريات والنتائج المباشرة</a> '
            "على GoalZone، حيث تُحدَّث المواعيد والنتائج تلقائيًا بتوقيت الرياض.</p>")
    # أحدث المباريات/النتائج من بيانات المباريات المحلية.
    matches = _load_json_file(EXTRA_MATCHES).get("matches") or []
    league_matches = []
    for m in matches:
        comp = (m.get("competition") or {}).get("name") or ""
        if m.get("category") == league["category"] or any(
                k in comp for k in league["keywords"]):
            n = normalize(m, default_category=league["category"])
            if n:
                league_matches.append(n)
    league_matches.sort(key=lambda m: m["dt"], reverse=True)
    if league_matches:
        rows = []
        for m in league_matches[:12]:
            score = (f"{m['home_goals']}-{m['away_goals']}"
                     if m["home_goals"] is not None else fmt_time(m["dt"]))
            rows.append(f"<li>{_esc(m['home'])} {score} {_esc(m['away'])}"
                        f" — {_esc(m['comp'])}، {fmt_day(riyadh_day(m['dt']))}</li>")
        sections.append(f"<h2>مواعيد ونتائج مباريات {name}</h2><ul>"
                        + "".join(rows) + "</ul>")
    # أحدث الأخبار المرتبطة.
    related = [i for i in items
               if i.get("category") == league["category"]
               and (league["category"] != "europe"
                    or any(k in (i.get("title") or "") for k in league["keywords"]))][:10]
    if related:
        rows = "".join(
            f'<li><a href="../{article_slug(i)}/">{_esc(i.get("title"))}</a></li>'
            for i in related)
        sections.append(f"<h2>أحدث أخبار {name}</h2><ul>{rows}</ul>")
    # ملخصات فيديو.
    videos = (_load_json_file(ROOT / "news" / "videos.json").get("items")
              or _load_json_file(ROOT / "data" / "videos.json").get("items") or [])
    league_videos = [v for v in videos
                     if v.get("category") == league["category"]][:8]
    if league_videos:
        rows = "".join(f"<li>{_esc(v.get('title'))} — قناة {_esc(v.get('channel'))} الرسمية</li>"
                       for v in league_videos)
        sections.append(
            f"<h2>ملخصات وأهداف {name}</h2><ul>{rows}</ul>"
            '<p><a href="../../videos.html">شاهد ملخصات الأهداف في قسم الفيديوهات</a> '
            "(تضمين رسمي من قنوات الدوريات على يوتيوب).</p>")
    _league_teams = {
        "saudi-league": [("al-hilal", "الهلال"), ("al-nassr", "النصر"), ("al-ittihad", "الاتحاد")],
        "egypt-league": [("al-ahly", "الأهلي"), ("zamalek", "الزمالك")],
        "premier-league": [("liverpool", "ليفربول"), ("manchester-city", "مانشستر سيتي"), ("arsenal", "أرسنال")],
        "la-liga": [("real-madrid", "ريال مدريد"), ("barcelona", "برشلونة")],
    }.get(slug, [])
    if _league_teams:
        _tlinks = " · ".join(
            f'<a href="../../teams/{s}/">أخبار {n} ومواعيد مبارياته</a>'
            for s, n in _league_teams)
        sections.append(f"<h2>صفحات فرق {name}</h2><p>{_tlinks} · "
                        '<a href="../../teams/">كل صفحات الفرق</a></p>')
    other = "".join(
        f'<li><a href="../{o["slug"]}/">ترتيب {o["name"]} ومواعيد مبارياته</a></li>'
        for o in LEAGUES if o["slug"] != slug)
    sections.append(f"<h2>دوريات أخرى على GoalZone</h2><ul>{other}</ul>")
    body = "\n".join(sections)
    ld = {"@context": "https://schema.org", "@type": "WebPage",
          "name": title, "description": desc, "url": url, "inLanguage": "ar",
          "isPartOf": {"@type": "WebSite", "name": "GoalZone | نبض الملاعب",
                       "url": f"{SITE_URL}/"}}
    ld_json = json.dumps(ld, ensure_ascii=False).replace("</", "<\\/")
    return f"""<!DOCTYPE html>
<!-- goalzone-generated-league -->
<html lang="ar" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="theme-color" content="#070b14">
<title>{_esc(title)} | GoalZone نبض الملاعب</title>
<meta name="description" content="{_esc(desc)}">
<link rel="canonical" href="{url}">
<meta name="robots" content="index,follow,max-image-preview:large">
<meta property="og:type" content="website">
<meta property="og:site_name" content="GoalZone | نبض الملاعب">
<meta property="og:title" content="{_esc(title)}">
<meta property="og:description" content="{_esc(desc)}">
<meta property="og:image" content="{OG_IMAGE}">
<meta property="og:url" content="{url}">
<meta property="og:locale" content="ar_AR">
<script type="application/ld+json">{ld_json}</script>
<link href="https://fonts.googleapis.com/css2?family=Cairo:wght@400;600;700;800;900&display=swap" rel="stylesheet">
<style>
  *{{margin:0;padding:0;box-sizing:border-box}}
  body{{background:linear-gradient(180deg,#0a101f,#070b14 340px);color:#eef3ff;font-family:'Cairo',system-ui,sans-serif;padding:1.4rem 1rem 4rem;max-width:820px;margin:0 auto;min-height:100vh;line-height:1.9}}
  a{{color:#2ee66b;text-decoration:none}} a:hover{{text-decoration:underline}}
  header{{display:flex;justify-content:space-between;align-items:center;gap:1rem;margin-bottom:1.6rem}}
  .brand{{font-weight:900;font-size:1.25rem;color:#eef3ff}} .brand span{{color:#2ee66b}}
  nav a{{color:#93a3bf;font-weight:700;margin-inline-start:1rem}}
  article{{background:linear-gradient(160deg,#141f33,#101827);border:1px solid rgba(148,175,220,.16);border-radius:20px;padding:1.6rem 1.4rem}}
  h1{{font-size:1.55rem;line-height:1.65;font-weight:900;margin-bottom:.8rem}}
  h2{{font-size:1.15rem;margin:1.4rem 0 .5rem;color:#2ee66b}}
  p,li{{margin-bottom:.6rem}} li{{margin-inline-start:1.2rem}}
  footer{{text-align:center;color:#93a3bf;margin-top:2rem;font-size:.85rem}}
</style>
<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-6129201920835565" crossorigin="anonymous"></script>
<meta name="google-adsense-account" content="ca-pub-6129201920835565">
</head>
<body>
<header>
  <a class="brand" href="../../">Goal<span>Zone</span> | نبض الملاعب</a>
  <nav><a href="../../">المباريات</a><a href="../">الأخبار</a><a href="../../videos.html">فيديوهات</a><a href="../../live.html">منصات رسمية</a></nav>
</header>
<article>
  <h1>{_esc(title)}</h1>
{body}
</article>
<footer><a href="../../about/">من نحن</a> · <a href="../../privacy/">سياسة الخصوصية</a> · <a href="../../contact/">اتصل بنا</a> · <a href="../../terms/">شروط الاستخدام</a> · <a href="../../editorial/">السياسة التحريرية</a> · <a href="../../guides/">أدلة كرة القدم</a><br>جميع الحقوق محفوظة © GoalZone | نبض الملاعب</footer>
<script src="../../extras.js" defer></script>
</body>
</html>
"""


def _inject_static_news(items):
    """أحدث العناوين ثابتة في صفحة الأخبار نفسها حتى يراها الزاحف
    دون انتظار JavaScript؛ تُحدَّث مع كل دورة ساعية."""
    page = ROOT / "news" / "index.html"
    try:
        html_text = page.read_text(encoding="utf-8")
    except OSError:
        return 0
    start, end = "<!-- gz-static-news:start -->", "<!-- gz-static-news:end -->"
    if start not in html_text or end not in html_text:
        return 0
    cards = []
    for item in items[:20]:
        dt = parse_dt(item.get("publishedAt"))
        date_ar = fmt_day(dt.astimezone(RIYADH).date()) if dt else ""
        cover = item.get("cover") or ""
        img = (f'    <img class="card-cover" src="../{_esc(cover)}" '
               f'alt="{_esc(item.get("title"))}" width="1200" height="630" loading="lazy">\n'
               if cover else "")
        cards.append(
            f'  <a href="{article_slug(item)}/" class="article-card">\n'
            + img +
            f'    <span class="date">{_esc(CAT_NAMES.get(item.get("category"), ""))}'
            f' · {_esc(date_ar)}</span>\n'
            f'    <h2>{_esc(item.get("title"))}</h2>\n'
            f'    <p>{_esc(item.get("excerpt"))}</p>\n  </a>')
    block = (start + "\n" + "\n".join(cards) + "\n  " + end)
    new_text = re.sub(re.escape(start) + r".*?" + re.escape(end),
                      lambda _m: block, html_text, flags=re.S)
    return _write_if_changed(page, new_text)


def _inject_static_home(items):
    """أحدث العناوين الحقيقية ثابتة في الرئيسية حتى يراها الزاحف
    دون انتظار JavaScript؛ تُحدَّث مع كل دورة ساعية. الأخبار المعاد
    صياغتها فقط (kind=rewritten)، دون مولّدة المواعيد والنتائج
    ودون تكرار العنوان."""
    page = ROOT / "index.html"
    try:
        html_text = page.read_text(encoding="utf-8")
    except OSError:
        return 0
    start, end = "<!-- gz-static-home:start -->", "<!-- gz-static-home:end -->"
    if start not in html_text or end not in html_text:
        return 0
    seen, rows = set(), []
    for item in sorted(items, key=lambda i: i.get("publishedAt") or "",
                       reverse=True):
        if item.get("kind") != "rewritten":
            continue
        title = (item.get("title") or "").strip()
        if not title or title in seen:
            continue
        seen.add(title)
        rows.append(f'      <li><a href="news/{article_slug(item)}/">'
                    f'{_esc(title)}</a></li>')
        if len(rows) >= 10:
            break
    if not rows:
        return 0
    block = (start + "\n"
             '    <h3 style="margin:.8rem 0 .4rem;">أحدث أخبار كرة القدم</h3>\n'
             '    <ul style="line-height:2;">\n'
             + "\n".join(rows) + "\n    </ul>\n    " + end)
    new_text = re.sub(re.escape(start) + r".*?" + re.escape(end),
                      lambda _m: block, html_text, flags=re.S)
    return _write_if_changed(page, new_text)


def generate_seo_files(items):
    """يولّد صفحات المقالات الثابتة وخرائط الموقع والأخبار وخلاصة RSS."""
    items = [i for i in items if i.get("id") and i.get("title")]
    try:
        import news_covers
        news_covers.ensure_covers(items)
    except Exception as exc:
        warn(f"تعذر توليد أغلفة الأخبار: {exc}")
    changed = 0
    ids = {article_slug(i) for i in items}
    def _title_words(it):
        return {w for w in re.split(r"[^\w\u0600-\u06FF]+", it.get("title") or "")
                if len(w) > 2}
    for item in items:
        words = _title_words(item)
        def _score(r, words=words, item=item):
            return (len(words & _title_words(r)) * 2
                    + (1 if r.get("category") == item.get("category") else 0))
        related = sorted((r for r in items if r is not item),
                         key=_score, reverse=True)[:4]
        page = ROOT / "news" / article_slug(item) / "index.html"
        changed += _write_if_changed(page, _article_page(item, related))
    # صفحات هبوط الدوريات + عناوين ثابتة في صفحة الأخبار (قابلة للزحف).
    for league in LEAGUES:
        page = ROOT / "news" / league["slug"] / "index.html"
        changed += _write_if_changed(page, _league_page(league, items))
    changed += _inject_static_news(items)
    changed += _inject_static_home(items)
    # حذف صفحات مقالات خرجت من قائمة الاحتفاظ (علامة التوليد فقط).
    news_dir = ROOT / "news"
    league_slugs = {league["slug"] for league in LEAGUES}
    if news_dir.is_dir():
        for child in news_dir.iterdir():
            page = child / "index.html"
            if (child.is_dir() and child.name not in ids
                    and child.name not in league_slugs and page.is_file()):
                try:
                    if "goalzone-generated-article" in page.read_text(encoding="utf-8"):
                        shutil.rmtree(child)
                        changed += 1
                except OSError:
                    pass
    now = datetime.now(RIYADH)
    latest = max((parse_dt(i.get("publishedAt")) for i in items), default=None)
    home_mod = (latest.astimezone(RIYADH).date().isoformat()
                if latest else now.date().isoformat())
    urls = [(f"{SITE_URL}/", home_mod, "1.0"), (f"{SITE_URL}/news/", home_mod, "0.9"),
            (f"{SITE_URL}/videos.html", home_mod, "0.9"),
            (f"{SITE_URL}/live.html", home_mod, "0.9")]
    for league in LEAGUES:
        urls.append((f"{SITE_URL}/news/{league['slug']}/", home_mod, "0.9"))
    # صفحات الفرق الثابتة (teams/<slug>/): تبقى في الخريطة مع كل توليد ساعي.
    urls.append((f"{SITE_URL}/teams/", home_mod, "0.9"))
    for _team_slug in ("al-ahly", "zamalek", "al-hilal", "al-nassr", "al-ittihad",
                       "real-madrid", "barcelona", "liverpool",
                       "manchester-city", "arsenal"):
        urls.append((f"{SITE_URL}/teams/{_team_slug}/", home_mod, "0.9"))
    for _slug in ("about", "privacy", "contact", "terms"):
        urls.append((f"{SITE_URL}/{_slug}/", "2026-12-20", "0.5"))
    urls.append((f"{SITE_URL}/editorial/", "2026-12-25", "0.6"))
    urls.append((f"{SITE_URL}/hasad-2026/", "2026-12-25", "0.8"))
    urls.append((f"{SITE_URL}/boxing-day-2026/", "2026-12-26", "0.8"))
    urls.append((f"{SITE_URL}/ahly-super-withdrawal/", "2026-12-26", "0.9"))
    urls.append((f"{SITE_URL}/pyramids-zamalek-preview/", "2026-12-26", "0.9"))
    urls.append((f"{SITE_URL}/results-2026-12-26/", "2026-12-27", "0.9"))
    urls.append((f"{SITE_URL}/results-2026-12-27/", "2026-12-28", "0.9"))
    for _center in ("matches", "standings", "transfers", "players", "teams-all", "advertise"):
        urls.append((f"{SITE_URL}/{_center}/", home_mod, "0.9"))
    urls.append((f"{SITE_URL}/guides/", "2026-12-25", "0.7"))
    for _guide in ("saudi-pro-league", "egyptian-premier-league",
                   "premier-league", "la-liga", "champions-league",
                   "africa-cup-of-nations", "standings-tiebreakers",
                   "transfer-windows"):
        urls.append((f"{SITE_URL}/guides/{_guide}/", "2026-12-25", "0.7"))
    for item in items:
        dt = parse_dt(item.get("publishedAt"))
        urls.append((article_url(item),
                     dt.astimezone(RIYADH).date().isoformat() if dt else home_mod,
                     "0.8"))
    if news_dir.is_dir():
        for f in sorted(news_dir.glob("*.html")):
            if f.name != "index.html":
                urls.append((f"{SITE_URL}/news/{f.name}", "2026-12-20", "0.6"))
    sitemap = ['<?xml version="1.0" encoding="UTF-8"?>',
               '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for loc, mod, pri in urls:
        sitemap += ["<url>", f"<loc>{_esc(loc)}</loc>",
                    f"<lastmod>{mod}</lastmod>", f"<priority>{pri}</priority>", "</url>"]
    sitemap.append("</urlset>")
    changed += _write_if_changed(ROOT / "sitemap.xml", "\n".join(sitemap) + "\n")
    # خريطة أخبار Google: مقالات آخر يومين فقط.
    cutoff = now - timedelta(days=2)
    news_map = ['<?xml version="1.0" encoding="UTF-8"?>',
                '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
                'xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">']
    for item in items:
        dt = parse_dt(item.get("publishedAt"))
        if not dt or dt.astimezone(RIYADH) < cutoff:
            continue
        news_map += ["<url>", f"<loc>{_esc(article_url(item))}</loc>", "<news:news>",
                     "<news:publication><news:name>GoalZone | نبض الملاعب</news:name>"
                     "<news:language>ar</news:language></news:publication>",
                     f"<news:publication_date>{_esc(item.get('publishedAt'))}</news:publication_date>",
                     f"<news:title>{_esc(item.get('title'))}</news:title>",
                     "</news:news>", "</url>"]
    news_map.append("</urlset>")
    changed += _write_if_changed(ROOT / "news-sitemap.xml", "\n".join(news_map) + "\n")
    # خلاصة RSS داخلية الروابط (تفيد Publisher Center وقارئات الأخبار).
    feed = ['<?xml version="1.0" encoding="UTF-8"?>',
            '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>',
            f'<atom:link href="{SITE_URL}/feed.xml" rel="self" type="application/rss+xml"/>',
            "<title>GoalZone | نبض الملاعب — أخبار كرة القدم</title>",
            f"<link>{SITE_URL}/news/</link>",
            "<description>أخبار كرة القدم العربية والأفريقية والأوروبية بأسلوب GoalZone</description>",
            "<language>ar</language>"]
    for item in items[:30]:
        dt = parse_dt(item.get("publishedAt"))
        pub = dt.strftime("%a, %d %b %Y %H:%M:%S %z") if dt else ""
        feed += (["<item>", f"<title>{_esc(item.get('title'))}</title>",
                 f"<link>{_esc(article_url(item))}</link>",
                 f'<guid isPermaLink="true">{_esc(article_url(item))}</guid>',
                 f"<description>{_esc(item.get('excerpt'))}</description>",
                 f"<category>{_esc(CAT_NAMES.get(item.get('category'), 'كرة القدم'))}</category>",
                 f"<pubDate>{pub}</pubDate>"] +
                ([f'<enclosure url="{SITE_URL}/{_esc(item.get("cover"))}" '
                  f'type="image/jpeg"/>'] if item.get("cover") else []) +
                ["</item>"])
    feed += ["</channel></rss>"]
    changed += _write_if_changed(ROOT / "feed.xml", "\n".join(feed) + "\n")
    robots = ("User-agent: *\nAllow: /\n\n"
              f"Sitemap: {SITE_URL}/sitemap.xml\n"
              f"Sitemap: {SITE_URL}/news-sitemap.xml\n")
    changed += _write_if_changed(ROOT / "robots.txt", robots)
    return changed


def load_existing():
    try:
        data = json.loads(OUT.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {"items": []}
    except (OSError, ValueError):
        return {"items": []}


def main():
    # فيديوهات الأهداف تُحدَّث مع نفس الدورة الساعية؛ فشلها لا يوقف الأخبار.
    try:
        import update_videos
        update_videos.main()
    except Exception as exc:
        warn(f"تعذر تحديث فيديوهات الأهداف: {exc}")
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
    old_items_all = [i for i in existing.get("items") or [] if i.get("generated")]
    # تنقية ذاتية: أي موجز غير رياضي تسرّب سابقًا يُحذف من القائمة،
    # فتُحذف صفحته الثابتة وتخرج من الخرائط والخلاصة في نفس الدورة.
    old_items = [i for i in old_items_all
                 if i.get("kind") != "rewritten"
                 or is_sport_news(i.get("title") or "", i.get("excerpt") or "")]
    cleaned_items = []
    for _old in old_items:
        if _old.get("body"):
            _before = " ".join(_old["body"]) + " " + (_old.get("excerpt") or "")
            _old["body"] = repair_body(strip_filler(_old["body"]))
            if any(m in _before for m in BOILERPLATE_MARKERS):
                # وصف ملوث بنص تنقّل المصدر يُبنى من الجسم المنظّف.
                _first = (_old["body"] or [""])[0]
                _old["excerpt"] = (_first[:180].rsplit(" ", 1)[0] + "…"
                                   if len(_first) > 180 else _first)
                if not _is_complete(_old):
                    # منظّف لكنه ناقص: يُحذف بدل عرض بقايا مبتورة،
                    # وقد يعيد الدخول كاملًا من خلاصته باستخراج نظيف.
                    warn(f"حذفنا مقالًا ملوثًا بنص تنقّل المصدر ولم يبقَ "
                         f"منه نص كامل: {_old.get('id')}")
                    continue
            elif _old.get("excerpt"):
                _old["excerpt"] = re.sub(r"([.؟!])[^\s.؟!]{1,4}\.$", r"\1",
                                         _old["excerpt"].strip())
        cleaned_items.append(_old)
    old_items = cleaned_items
    purged = len(old_items_all) - len(old_items)
    if purged:
        warn(f"حذفنا {purged} مقالًا غير رياضي من أخبار GoalZone.")
    generated = build_articles(unique, standings, today, now) if (unique or standings) else []
    rewritten, rss_failures = build_rewritten_articles(old_items, now)
    if not generated and not rewritten and not purged:
        if all(_is_complete(i) for i in old_items):
            warn("لا بيانات مباريات ولا أخبار جديدة متاحة الآن؛ أبقينا مقالات GoalZone الحالية دون تغيير.")
            generate_seo_files(old_items)
            return 0
        # أخبار ناقصة بلا بيانات جديدة: نكمل للتنقية أدناه حتى تختفي.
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
    # لا خبر ناقص معروض: ما لم يُستكمل بصدق يخرج من العرض والخرائط
    # والخلاصة، وتُحذف صفحته في generate_seo_files في الدورة نفسها.
    complete = [i for i in items if _is_complete(i)]
    if len(complete) < len(items):
        warn(f"أخفينا {len(items) - len(complete)} خبرًا ناقصًا لم يمكن استكماله.")
        purged += len(items) - len(complete)
    items = complete

    if items == old_items and not purged:
        seo_changed = generate_seo_files(items)
        print(f"مقالات GoalZone لم تتغير؛ ملفات SEO المحدثة: {seo_changed}.")
        return 0
    payload = {
        "generatedAt": now.isoformat(),
        "source": SOURCE_NAME,
        "note": "أخبار GoalZone منشورة داخل الموقع فقط: مقالات من بيانات المباريات والترتيب وموجزات معاد صياغتها بأسلوب GoalZone؛ لا روابط خارجية للزائر.",
        "items": items,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    seo_changed = generate_seo_files(items)
    print(f"ملفات SEO المحدثة: {seo_changed} (صفحات مقالات وخرائط وخلاصة).")
    cats = sorted({m["category"] for m in unique})
    print(f"كتبنا {OUT} بعدد {len(items)} مقالًا داخليًا "
          f"({len(generated)} محدّثًا/جديدًا منها {len(rewritten)} موجزًا معاد صياغته، "
          f"فشل {rss_failures} خلاصة) من {len(unique)} مباراة، تصنيفات المباريات: {cats}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
