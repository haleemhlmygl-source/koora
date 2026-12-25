#!/usr/bin/env python3
"""نشر تلقائي على قناة تليجرام GoalZone من بيانات الموقع المفلترة رياضيًا.

- التوكن من متغير البيئة TELEGRAM_BOT_TOKEN فقط (سر GitHub)، لا يُكتب في الكود.
- كل الروابط ترجع لموقع GoalZone نفسه؛ لا روابط خارجية.
- فشل تليجرام لا يوقف تحديث الموقع: السكربت يخرج دائمًا بنجاح.
- ملف الحالة news/telegram_state.json يمنع التكرار ويُحفظ مع دورة التحديث
  (مجلد news ضمن خطوة الحفظ الحالية في الـWorkflow).
"""
import html
import json
import os
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://nabdkoora.pages.dev"
CHANNEL = os.environ.get("TELEGRAM_CHANNEL", "@GoalZoneNabd")
STATE_PATH = ROOT / "news" / "telegram_state.json"
RIYADH = timezone(timedelta(hours=3))


def load_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def send(token, text, url, button="اقرأ على GoalZone"):
    payload = {
        "chat_id": CHANNEL,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": False,
        "reply_markup": {"inline_keyboard": [[{"text": button, "url": url}]]},
    }
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if not data.get("ok"):
        raise RuntimeError(f"Telegram API: {data.get('description', 'unknown error')}")
    return data["result"]["message_id"]


def send_photo(token, photo_url, caption, url, button):
    """منشور صورة واحد بزر يرجع لصفحة على موقع GoalZone."""
    payload = {
        "chat_id": CHANNEL,
        "photo": photo_url,
        "caption": caption,
        "reply_markup": {"inline_keyboard": [[{"text": button, "url": url}]]},
    }
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendPhoto",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if not data.get("ok"):
        raise RuntimeError(f"Telegram API: {data.get('description', 'unknown error')}")
    return data["result"]["message_id"]


def url_live(url, content_type):
    """True only when the live URL serves the expected content type.

    Cloudflare Pages returns the homepage HTML fallback for missing paths,
    so a bare 200 is not proof the binary asset is published yet.
    """
    try:
        req = urllib.request.Request(url, method="HEAD",
                                     headers={"User-Agent": "GoalZone-telegram-check"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status == 200 and content_type in resp.headers.get("Content-Type", "")
    except Exception:
        return False


def main():
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        print("TELEGRAM_BOT_TOKEN غير موجود؛ تخطي النشر على تليجرام.")
        return

    news = load_json(ROOT / "data" / "news.json", {}).get("items", [])
    videos = load_json(ROOT / "news" / "videos.json", {}).get("items", [])
    matches = load_json(ROOT / "data" / "matches.json", {}).get("matches", [])
    state = load_json(STATE_PATH, {})
    state.setdefault("news_ids", [])
    state.setdefault("video_ids", [])
    state.setdefault("match_ids", [])
    state.setdefault("fixtures_date", "")
    state.setdefault("welcomed", False)
    state.setdefault("hasad_2026_posted", False)
    state.setdefault("boxing_day_2026_posted", False)

    posted = 0
    try:
        # منشور خاص مرة واحدة بموافقة صاحب الموقع (2026-12-25):
        # تقرير «حصاد 2026»، وعلامة الحالة تمنع تكراره في أي دورة تالية.
        if not state["hasad_2026_posted"]:
            send_photo(
                token,
                f"{SITE}/hasad-2026/cover.jpg",
                "🏆 حصاد 2026 | تقرير خاص من GoalZone\n"
                "عام عودة الغائبين: إسبانيا على عرش العالم، وباريس ملك أوروبا، "
                "وأرسنال يعود بعد 22 عامًا، والنصر والزمالك في القمة عربيًا.\n"
                "شاهد الفيديو واقرأ التقرير الكامل على موقعنا 👇",
                f"{SITE}/hasad-2026/",
                button="🎬 شاهد حصاد 2026",
            )
            state["hasad_2026_posted"] = True
            posted += 1
        # منشور خاص مرة واحدة بموافقة صاحب الموقع (2026-12-25):
        # تقرير «بوكسينج داي 2026»، وعلامة الحالة تمنع تكراره.
        # لا يُرسل إلا بعد أن تصبح الصفحة حية بملفي الفيديو والغلاف.
        if (not state["boxing_day_2026_posted"]
                and url_live(f"{SITE}/boxing-day-2026/cover.jpg", "image/")
                and url_live(f"{SITE}/boxing-day-2026/boxing-day-2026.mp4", "video/")):
            send_photo(
                token,
                f"{SITE}/boxing-day-2026/cover.jpg",
                "⚽ بوكسينج داي 2026 | الدوري الإنجليزي يعود\n"
                "7 مباريات اليوم السبت، والمواعيد بتوقيت الرياض: الافتتاحية "
                "أستون فيلا وليدز 3:30 عصرًا، وليفربول عند هال 8:30 مساءً، "
                "وقمة نيوكاسل ومانشستر سيتي 11 مساءً.\n"
                "شاهد الفيديو واقرأ المواعيد والتقرير الكامل على موقعنا 👇",
                f"{SITE}/boxing-day-2026/",
                button="🎬 شاهد بوكسينج داي",
            )
            state["boxing_day_2026_posted"] = True
            posted += 1
        if not state["welcomed"]:
            send(
                token,
                "⚽ <b>أهلًا بيكم في GoalZone | نبض الملاعب</b>\n"
                "نتائج وأهداف وملخصات المباريات وأهم الأخبار، أولًا بأول.",
                SITE,
                button="افتح GoalZone",
            )
            posted += 1
            state["welcomed"] = True
            # لا نغرق القناة بالقديم: نعلّم الحالي كمنشور ونبدأ من الجديد.
            state["news_ids"] = [i["id"] for i in news if i.get("id")]
            state["video_ids"] = [v["id"] for v in videos if v.get("id")]
            state["match_ids"] = [
                m["id"] for m in matches if m.get("id") and m.get("status") == "FINISHED"
            ]
        else:
            seen_news = set(state["news_ids"])
            for item in [i for i in news if i.get("id") not in seen_news][:3]:
                title = html.escape(item.get("title", "").strip())
                excerpt = html.escape(item.get("excerpt", "").strip())
                text = f"📰 <b>{title}</b>" + (f"\n{excerpt}" if excerpt else "")
                send(token, text, f"{SITE}/news/{item['id']}/")
                state["news_ids"].append(item["id"])
                posted += 1

            seen_videos = set(state["video_ids"])
            for video in [v for v in videos if v.get("id") not in seen_videos][:2]:
                title = html.escape(video.get("title", "").strip())
                send(token, f"🎬 <b>{title}</b>\nملخصات وأهداف على GoalZone.",
                     f"{SITE}/videos.html", button="شاهد على GoalZone")
                state["video_ids"].append(video["id"])
                posted += 1

            seen_matches = set(state["match_ids"])
            finished = [
                m for m in matches
                if m.get("status") == "FINISHED" and m.get("id") not in seen_matches
            ]
            for m in finished[:3]:
                score = (m.get("score") or {}).get("fullTime") or {}
                home = html.escape((m.get("homeTeam") or {}).get("name", ""))
                away = html.escape((m.get("awayTeam") or {}).get("name", ""))
                comp = html.escape((m.get("competition") or {}).get("name", ""))
                text = (f"🏁 <b>{home} {score.get('home', '-')} - "
                        f"{score.get('away', '-')} {away}</b>"
                        + (f"\n{comp}" if comp else ""))
                send(token, text, SITE, button="النتائج على GoalZone")
                state["match_ids"].append(m["id"])
                posted += 1
            # علّم الباقي كمنشور حتى لا يتراكم.
            for m in finished[3:]:
                state["match_ids"].append(m["id"])

            now = datetime.now(RIYADH)
            today = now.date().isoformat()
            if 7 <= now.hour <= 10 and state["fixtures_date"] != today:
                todays = [m for m in matches
                          if str(m.get("utcDate", "")).startswith(today)
                          and m.get("status") not in ("FINISHED",)]
                if todays:
                    lines = []
                    for m in todays[:10]:
                        home = html.escape((m.get("homeTeam") or {}).get("name", ""))
                        away = html.escape((m.get("awayTeam") or {}).get("name", ""))
                        when = str(m.get("utcDate", ""))[11:16]
                        lines.append(f"• {when} — {home} × {away}")
                    send(token, "📅 <b>مباريات اليوم</b> (بتوقيت الرياض)\n"
                         + "\n".join(lines), SITE, button="الجدول على GoalZone")
                    posted += 1
                state["fixtures_date"] = today
    except Exception as exc:  # فشل تليجرام لا يوقف تحديث الموقع
        print(f"تعذر النشر على تليجرام: {exc}")

    # تقليم الحالة حتى لا تكبر بلا حد.
    for key in ("news_ids", "video_ids", "match_ids"):
        state[key] = state[key][-400:]
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=1),
                          encoding="utf-8")
    print(f"تليجرام: نُشر {posted} منشورًا على {CHANNEL}.")


if __name__ == "__main__":
    main()
