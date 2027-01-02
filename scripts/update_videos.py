#!/usr/bin/env python3
"""قسم فيديوهات الأهداف في GoalZone — تضمين رسمي فقط.

يجلب أحدث فيديوهات قنوات رسمية (دوريات وناقلون) من خلاصات RSS
العامة ليوتيوب دون مفتاح API، ويفلتر عناوين الملخصات والأهداف فقط،
ويكتب data/videos.json الذي تعرضه صفحة videos.html بالتضمين الرسمي
(youtube-nocookie) عند الضغط. لا تنزيل ولا إعادة رفع ولا قصّ:
الفيديو يبقى عند صاحبه والمشاهدات والإعلانات تذهب له.

قابلية التضمين تُفحص عبر oEmbed الرسمي للفيديوهات الجديدة فقط
وتُحفظ نتيجتها، فلا يُعرض فيديو أغلق صاحبه التضمين.
عند فشل قناة تُبقى فيديوهاتها السابقة، ويخرج السكربت بنجاح دائمًا
حتى لا يوقف تحديث الأخبار والمباريات.
"""
import html
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "videos.json"
RIYADH = timezone(timedelta(hours=3))
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"}
MAX_TOTAL = 60
MAX_PER_CHANNEL = 10
MAX_AGE_DAYS = 21

# قنوات رسمية فقط: دوريات وناقلون رسميون. المعرفات موثقة يدويًا.
CHANNELS = [
    {"id": "UCqXAWrjSgLb0EPa_icPt-pw", "name": "دوري روشن السعودي",
     "category": "saudi"},
    {"id": "UCj-2hfXdYPPNcLqcBeW3y8g", "name": "رياضة ثمانية",
     "category": "saudi"},
    {"id": "UCo2TvjBHS1BtyIkeGGTMe6w", "name": "ON Sport",
     "category": "egypt"},
    {"id": "UCJUCcJUeh0Cz2xyKwkw5Q1w", "name": "beIN SPORTS",
     "category": "arab"},
    {"id": "UCG5qGWdu8nIRZqJ_GgDwQ-w", "name": "Premier League",
     "category": "europe"},
    {"id": "UCTv-XvfzLX3i4IGWAm4sbmA", "name": "LALIGA",
     "category": "europe"},
    {"id": "UCBJeMCIeLQos7wacox4hmLQ", "name": "Serie A",
     "category": "europe"},
    {"id": "UC6UL29enLNe4mqwTfAyeNuw", "name": "Bundesliga",
     "category": "europe"},
    {"id": "UCQsH5XtIc9hONE1BQjucM0g", "name": "Ligue 1",
     "category": "europe"},
    {"id": "UCyGa1YEx9ST66rYrJTGIKOw", "name": "UEFA",
     "category": "europe"},
]

INCLUDE = re.compile(
    r"ملخص|أهداف|اهداف|هدف|highlights?|goals?|résumé|resumen|"
    r"sintesi|zusammenfassung|extended|goles", re.IGNORECASE)
EXCLUDE = re.compile(
    r"مؤتمر|تصريحات|لقاء خاص|حوار|برنامج|حلقة|استوديو|تحليل|بودكاست|"
    r"بث مباشر|ركلات الترجيح|press conference|interview|preview|"
    r"reaction|podcast|#shorts|full match|المباراة كاملة|"
    r"قبل المباراة|تشكيلة|تدريبات|training|maxi sintesi|المنصة مع", re.IGNORECASE)

NS = {"atom": "http://www.w3.org/2005/Atom",
      "yt": "http://www.youtube.com/xml/schemas/2015",
      "media": "http://search.yahoo.com/mrss/"}


def warn(msg):
    print(f"تحذير فيديوهات: {msg}", file=sys.stderr)


def fetch(url, timeout=25):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def parse_dt(value):
    try:
        return datetime.fromisoformat((value or "").replace("Z", "+00:00"))
    except ValueError:
        return None


def fetch_channel(channel):
    url = ("https://www.youtube.com/feeds/videos.xml?channel_id="
           + channel["id"])
    last_exc = None
    for attempt in range(3):
        try:
            root = ET.fromstring(fetch(url))
            break
        except Exception as exc:
            last_exc = exc
            if attempt < 2:
                time.sleep(2 * (attempt + 1))
    else:
        raise last_exc
    items = []
    for entry in root.findall("atom:entry", NS):
        vid = entry.findtext("yt:videoId", default="", namespaces=NS).strip()
        title = entry.findtext("atom:title", default="",
                               namespaces=NS).strip()
        published = entry.findtext("atom:published", default="",
                                   namespaces=NS).strip()
        thumb = ""
        group = entry.find("media:group", NS)
        if group is not None:
            node = group.find("media:thumbnail", NS)
            if node is not None:
                thumb = node.get("url") or ""
        if not vid or not title:
            continue
        if not INCLUDE.search(title) or EXCLUDE.search(title):
            continue
        items.append({
            "id": vid,
            "title": title,
            "channel": channel["name"],
            "channelId": channel["id"],
            "category": channel["category"],
            "publishedAt": published,
            "thumbnail": thumb or
            f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
            "url": f"https://www.youtube.com/watch?v={vid}",
        })
        if len(items) >= MAX_PER_CHANNEL:
            break
    return items


def check_embeddable(video_id):
    """oEmbed الرسمي: يفشل إذا أغلق صاحب الفيديو التضمين أو حذفه."""
    url = ("https://www.youtube.com/oembed?format=json&url="
           + urllib.parse.quote(
               f"https://www.youtube.com/watch?v={video_id}", safe=""))
    try:
        fetch(url, timeout=15)
        return True
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403, 404):
            return False
        return True  # خطأ عابر: لا نحذف الفيديو بسببه
    except Exception:
        return True


def inject_static_videos(items):
    """أحدث الملخصات ثابتة في videos.html حتى يراها الزاحف دون
    JavaScript؛ تُحدَّث مع كل دورة ساعية (خطوة الحفظ في Workflow
    تشمل videos.html)."""
    page = ROOT / "videos.html"
    try:
        text = page.read_text(encoding="utf-8")
    except OSError:
        return
    start = "<!-- gz-static-videos:start -->"
    end = "<!-- gz-static-videos:end -->"
    if start not in text or end not in text or not items:
        return
    rows = []
    for item in items[:24]:
        title = html.escape(item.get("title") or "")
        channel = html.escape(item.get("channel") or "")
        if title:
            rows.append(f"      <li>{title} — قناة {channel} "
                        f"الرسمية على يوتيوب</li>")
    if not rows:
        return
    block = start + "\n" + "\n".join(rows) + "\n    " + end
    new_text = re.sub(re.escape(start) + r".*?" + re.escape(end),
                      lambda _m: block, text, flags=re.S)
    if new_text != text:
        page.write_text(new_text, encoding="utf-8")


def load_existing():
    try:
        data = json.loads(OUT.read_text(encoding="utf-8"))
        return data.get("items") or []
    except (OSError, ValueError, AttributeError):
        return []


def main():
    now = datetime.now(RIYADH)
    cutoff = now - timedelta(days=MAX_AGE_DAYS)
    old_items = load_existing()
    old_by_id = {i.get("id"): i for i in old_items if i.get("id")}

    collected, failures, successes = [], [], 0
    for channel in CHANNELS:
        try:
            collected += fetch_channel(channel)
            successes += 1
        except Exception as exc:  # قناة واحدة لا توقف الباقي
            failures.append(channel["name"])
            warn(f"تعذر جلب {channel['name']}: {exc}")
            collected += [i for i in old_items
                          if i.get("channelId") == channel["id"]]

    # تراكم: فيديوهات سابقة تبقى حتى حد العمر، فلا تختفي ملخصات
    # مصر/السعودية لمجرد خروجها من أحدث 15 فيديو في خلاصة القناة.
    collected += old_items
    seen, items = set(), []
    for item in sorted(collected,
                       key=lambda i: i.get("publishedAt") or "",
                       reverse=True):
        if item["id"] in seen:
            continue
        seen.add(item["id"])
        if EXCLUDE.search(item.get("title") or ""):
            continue
        dt = parse_dt(item.get("publishedAt"))
        if dt and dt.astimezone(RIYADH) < cutoff:
            continue
        old = old_by_id.get(item["id"])
        if old is not None and "embeddable" in old:
            item["embeddable"] = old["embeddable"]
        else:
            item["embeddable"] = check_embeddable(item["id"])
        if item["embeddable"]:
            items.append(item)
        if len(items) >= MAX_TOTAL:
            break

    if not items and old_items:
        inject_static_videos(old_items)
        warn("لا فيديوهات جديدة متاحة؛ أبقينا القائمة الحالية.")
        return 0

    payload = {
        "generatedAt": now.isoformat(),
        "note": "فيديوهات مضمّنة رسميًا من قنوات دوريات وناقلين رسميين "
                "على يوتيوب؛ ملك أصحابها وتُعرض بالتضمين فقط.",
        "items": items,
    }
    old_payload = None
    try:
        old_payload = json.loads(OUT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    if old_payload and old_payload.get("items") == items:
        if successes:
            text = json.dumps(payload, ensure_ascii=False, indent=1)
            OUT.parent.mkdir(parents=True, exist_ok=True)
            OUT.write_text(text, encoding="utf-8")
            mirror = ROOT / "news" / "videos.json"
            mirror.parent.mkdir(parents=True, exist_ok=True)
            mirror.write_text(text, encoding="utf-8")
        inject_static_videos(items)
        print(f"فيديوهات الأهداف لم تتغير ({len(items)} فيديو، "
              f"قنوات ناجحة: {successes}/{len(CHANNELS)}، "
              f"فاشلة: {failures or 'لا شيء'}).")
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, indent=1)
    OUT.write_text(text, encoding="utf-8")
    # مرآة داخل news/: خطوة الحفظ في التحديث الساعي تحفظ مجلد news
    # ولا تشمل data/videos.json بعد، فالمرآة تضمن وصول التحديث
    # للموقع كل ساعة دون تعديل ملف الـWorkflow.
    mirror = ROOT / "news" / "videos.json"
    mirror.parent.mkdir(parents=True, exist_ok=True)
    mirror.write_text(text, encoding="utf-8")
    inject_static_videos(items)
    cats = sorted({i["category"] for i in items})
    print(f"كتبنا {OUT} بعدد {len(items)} فيديو أهداف/ملخصات، "
          f"تصنيفات: {cats}، قنوات فاشلة: {failures or 'لا شيء'}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
