#!/usr/bin/env python3
"""تحديث أخبار GoalZone من خلاصات RSS عربية موثوقة.

يولّد data/news.json بعناوين ومقتطفات قصيرة وروابط للمصدر الأصلي فقط
(لا نصوص مقالات كاملة ولا صور). يُشغَّل كل ساعة من GitHub Actions،
ويُبقي آخر نسخة ناجحة لكل مصدر إذا فشل جلبه في دورة معينة.
لا يكتب الملف إذا لم تتغير الأخبار، حتى لا تتولد Commits فارغة.
"""
import html
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "news.json"
MAX_ITEMS = 60
EXCERPT_LEN = 180
RIYADH = timezone(timedelta(hours=3))

# مصادر تم التحقق من خلاصاتها فعليًا في 20 ديسمبر 2026.
SOURCES = [
    {"name": "كووورة", "url": "https://feeds.footballco.com/kooora/feed/6p5bsxot7te8yick",
     "default_category": "arab"},
    {"name": "العربية رياضة", "url": "https://www.alarabiya.net/feed/rss2/ar/sport.xml",
     "default_category": "saudi"},
    {"name": "اليوم السابع", "url": "https://www.youm7.com/rss/SectionRss?SectionID=298",
     "default_category": "egypt"},
    {"name": "اليوم السابع - كرة عالمية", "url": "https://www.youm7.com/rss/SectionRss?SectionID=332",
     "default_category": "europe"},
    {"name": "المصري اليوم", "url": "http://www.almasryalyoum.com/rss/rssfeed?sectionId=8",
     "default_category": "egypt"},
    {"name": "بي بي سي عربي رياضة", "url": "https://feeds.bbci.co.uk/arabic/sports/rss.xml",
     "default_category": "europe"},
    # خلاصة عامة: تُصفّى بصرامة على روابط/تصنيف الرياضة فقط.
    {"name": "الجزيرة نت", "url": "https://www.aljazeera.net/rss",
     "default_category": "arab", "sport_filter": True},
    # احتياطي مصفّى رياضيًا (العربية قد ترد 403 لبعض عناوين IP).
    {"name": "سكاي نيوز عربية", "url": "https://www.skynewsarabia.com/rss",
     "default_category": "arab", "sport_filter": True},
]

CATEGORY_KEYWORDS = [
    ("egypt", ["الأهلي", "الزمالك", "بيراميدز", "الدوري المصري", "منتخب مصر",
               "المصري البورسعيدي", "الإسماعيلي", "كأس مصر", "محمد صلاح", "سيراميكا", "إنبي", "سموحة", "الجونة", "غزل المحلة", "الاتحاد السكندري", "طلائع الجيش", "حرس الحدود", "فاركو", "بتروجت", "البنك الأهلي"]),
    ("saudi", ["الهلال", "النصر", "الاتحاد", "الأهلي السعودي", "دوري روشن",
               "الدوري السعودي", "منتخب السعودية", "الأخضر السعودي", "الشباب السعودي", "التعاون", "الفتح", "الفيحاء", "ضمك", "القادسية", "نيوم", "الحزم", "الأخدود", "رونالدو", "بنزيما", "كأس الملك السعودي"]),
    ("africa", ["دوري أبطال أفريقيا", "الكونفدرالية", "أمم أفريقيا", "كاف",
                "الترجي", "الوداد", "الرجاء", "صن داونز", "مازيمبي"]),
    ("europe", ["الدوري الإنجليزي", "البريميرليج", "الليجا", "الدوري الإسباني",
                "دوري أبطال أوروبا", "الدوري الإيطالي", "الدوري الألماني",
                "الدوري الفرنسي", "برشلونة", "ريال مدريد", "ليفربول",
                "مانشستر", "أرسنال", "تشيلسي", "بايرن", "باريس سان جيرمان"]),
    ("arab", ["دوري أبطال آسيا", "كأس العرب", "الدوري الإماراتي", "الدوري القطري",
              "الدوري المغربي", "الدوري الجزائري", "الدوري التونسي"]),
]

AR_MONTHS = {"يناير": 1, "فبراير": 2, "مارس": 3, "أبريل": 4, "ابريل": 4, "مايو": 5,
             "يونيو": 6, "يوليو": 7, "أغسطس": 8, "اغسطس": 8, "سبتمبر": 9,
             "أكتوبر": 10, "اكتوبر": 10, "نوفمبر": 11, "ديسمبر": 12}


def clean_text(raw):
    if not raw:
        return ""
    text = re.sub(r"<[^>]+>", " ", raw)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def parse_date(raw):
    """يدعم RFC 822 القياسي وتواريخ اليوم السابع العربية النصية."""
    if not raw:
        return None
    raw = raw.strip()
    try:
        dt = parsedate_to_datetime(raw)
        if dt is not None:
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
    except (TypeError, ValueError):
        pass
    m = re.search(r"(\d{1,2})\s+(\S+)\s+(\d{4})\s+(\d{1,2}):(\d{2})\s*(ص|م)?", raw)
    if m and m.group(2) in AR_MONTHS:
        day, month, year = int(m.group(1)), AR_MONTHS[m.group(2)], int(m.group(3))
        hour, minute = int(m.group(4)), int(m.group(5))
        if m.group(6) == "م" and hour < 12:
            hour += 12
        if m.group(6) == "ص" and hour == 12:
            hour = 0
        # توقيت مصر تقريبًا؛ يُستخدم للفرز فقط.
        return datetime(year, month, day, hour, minute, tzinfo=timezone(timedelta(hours=2)))
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None


def categorize(title, excerpt, default):
    text = f"{title} {excerpt}"
    for category, keywords in CATEGORY_KEYWORDS:
        if any(k in text for k in keywords):
            return category
    return default


def fetch_source(source):
    req = urllib.request.Request(
        source["url"],
        headers={"User-Agent": "GoalZone-NewsBot/1.0 (+https://haleemhlmygl-source.github.io/koora/)"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
    # إزالة أحرف تحكم قد تفسد XML (لوحظت في بعض الخلاصات).
    raw = re.sub(rb"[\x00-\x08\x0b\x0c\x0e-\x1f]", b"", raw)
    # اليوم السابع يلحق سكربت تتبع بعد </rss>؛ نقصّ عند نهاية الخلاصة.
    end = raw.rfind(b"</rss>")
    if end != -1:
        raw = raw[:end + len(b"</rss>")]
    # كيانات HTML غير معرّفة في XML (مثل &nbsp; في المصري اليوم).
    raw = re.sub(rb"&(?!amp;|lt;|gt;|quot;|apos;|#\d+;|#x[0-9a-fA-F]+;)", b"&amp;", raw)
    root = ET.fromstring(raw)
    items = []
    for node in root.iter("item"):
        title = clean_text(node.findtext("title"))
        link = (node.findtext("link") or "").strip()
        if not title or not link.startswith("http"):
            continue
        categories = [clean_text(c.text) for c in node.findall("category")]
        if source.get("sport_filter"):
            if "/sport/" not in link and not any("رياض" in c for c in categories):
                continue
        excerpt = clean_text(node.findtext("description"))
        if excerpt == title:
            excerpt = ""
        if len(excerpt) > EXCERPT_LEN:
            excerpt = excerpt[:EXCERPT_LEN].rsplit(" ", 1)[0] + "…"
        published = parse_date(node.findtext("pubDate") or node.findtext(
            "{http://purl.org/dc/elements/1.1/}date"))
        items.append({
            "title": title,
            "excerpt": excerpt,
            "url": link,
            "source": source["name"],
            "category": categorize(title, excerpt, source["default_category"]),
            "publishedAt": published.astimezone(timezone.utc).isoformat() if published else None,
        })
    return items


def load_existing():
    try:
        return json.loads(OUT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"items": []}


def main():
    existing = load_existing()
    old_by_source = {}
    for item in existing.get("items", []):
        old_by_source.setdefault(item.get("source"), []).append(item)

    merged, failures = [], []
    for source in SOURCES:
        try:
            items = fetch_source(source)
            if not items:
                raise ValueError("خلاصة فارغة")
            items.sort(key=lambda i: i["publishedAt"] or "", reverse=True)
            merged.extend(items[:12])  # حد لكل مصدر حتى لا يطغى مصدر غزير
            print(f"OK  {source['name']}: {len(items)} خبرًا")
        except Exception as exc:  # نبقي آخر نسخة ناجحة لهذا المصدر
            failures.append(source["name"])
            kept = old_by_source.get(source["name"], [])
            merged.extend(kept)
            print(f"FAIL {source['name']}: {exc} (أبقينا {len(kept)} خبرًا سابقًا)")

    if not merged:
        print("لا أخبار على الإطلاق؛ لن نكتب ملفًا فارغًا.", file=sys.stderr)
        return 1

    seen, unique = set(), []
    for item in merged:
        key = re.sub(r"[?#].*$", "", item["url"]).rstrip("/").lower()
        title_key = re.sub(r"\s+", " ", item["title"]).strip().lower()
        if key in seen or title_key in seen:
            continue
        seen.add(key)
        seen.add(title_key)
        unique.append(item)

    unique.sort(key=lambda i: i["publishedAt"] or "", reverse=True)
    unique = unique[:MAX_ITEMS]

    if unique == existing.get("items"):
        print("الأخبار لم تتغير؛ لا كتابة ولا Commit.")
        return 0

    payload = {
        "generatedAt": datetime.now(RIYADH).isoformat(),
        "sources": [s["name"] for s in SOURCES],
        "failedSources": failures,
        "items": unique,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"كتبنا {OUT} بعدد {len(unique)} خبرًا.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
