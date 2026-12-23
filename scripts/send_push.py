#!/usr/bin/env python3
"""إرسال إشعارات GoalZone للمشتركين: أهداف ونتائج كل المباريات وأخبار مهمة.

يعمل داخل GitHub Actions بعد تحديث الأخبار والمباريات:
- يقرأ data/matches.json (مصر/السعودية/أفريقيا/عربي) ومباريات أوروبا
  الحية من Worker الموقع، وdata/news.json.
- يقارن بآخر حالة محفوظة في data/push_state.json لمنع التكرار.
- يرسل عبر Firebase Cloud Messaging HTTP v1 لتوكنات Firestore
  (مجموعة pushTokens) باستخدام حساب خدمة من سر GitHub
  FIREBASE_SERVICE_ACCOUNT. بدون السر يخرج بهدوء دون إرسال أو تغيير حالة.
- حدود ضد الإغراق: حد أقصى للإشعارات في الدورة وفي اليوم، وخبر واحد
  مهم كحد أقصى في الدورة.
ملحوظة صدق: التحديث ساعي، فالإشعار يصل عند أول تحديث بعد الحدث،
لا لحظة حدوثه بالضبط.
"""
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MATCHES = ROOT / "data" / "matches.json"
NEWS = ROOT / "data" / "news.json"
STATE = ROOT / "data" / "push_state.json"
RIYADH = timezone(timedelta(hours=3))
EUROPE_API = "https://goalzone-api.haleemhlmygl.workers.dev/v4/matches"
PROJECT = "goalzone-40333"
MAX_PER_RUN = 6
MAX_PER_DAY = 20
NEWS_MAX_AGE_HOURS = 2
IMPORTANT_WORDS = ("يفوز", "يخسر", "يتأهل", "يحسم", "يتوج", "بطل", "صفقة",
                   "ينتقل", "يوقع", "إقالة", "يستقيل", "هدف", "ريمونتادا",
                   "ديربي", "كلاسيكو", "نهائي")


def load_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def score(m):
    ft = ((m.get("score") or {}).get("fullTime") or {})
    h, a = ft.get("home"), ft.get("away")
    if h is None or a is None:
        return None
    return h, a


def team(m, side):
    t = m.get(side) or {}
    return t.get("name") or t.get("shortName") or "فريق"


def europe_matches(today):
    out = []
    for day in (today - timedelta(days=1), today):
        try:
            req = urllib.request.Request(
                f"{EUROPE_API}?date={day.isoformat()}",
                headers={"User-Agent": "GoalZone-push/1.0"})
            with urllib.request.urlopen(req, timeout=20) as r:
                data = json.loads(r.read().decode("utf-8"))
            out.extend(data.get("matches") or [])
        except Exception as exc:
            print(f"تحذير: تعذر جلب مباريات أوروبا ليوم {day}: {exc}")
    return out


def collect_events(now, state):
    """يرجع (إشعارات، حالة جديدة) دون إرسال."""
    today = now.date()
    extra = load_json(MATCHES, {}).get("matches") or []
    matches = extra + europe_matches(today)
    old = state.get("matches") or {}
    new_state_matches = {}
    events = []
    for m in matches:
        mid = str(m.get("id"))
        sc = score(m)
        status = m.get("status") or ""
        prev = old.get(mid)
        new_state_matches[mid] = {
            "score": list(sc) if sc else None,
            "status": status,
            "date": (m.get("utcDate") or "")[:10],
        }
        if prev is None or sc is None:
            continue  # أول مرة نرى المباراة: نسجل فقط، لا إشعار بأثر رجعي
        prev_sc = prev.get("score")
        home, away = team(m, "homeTeam"), team(m, "awayTeam")
        if prev_sc and sum(sc) > sum(prev_sc) and status in ("IN_PLAY", "PAUSED", "FINISHED"):
            events.append({
                "title": "⚽ هدف جديد!",
                "body": f"{home} {sc[0]} - {sc[1]} {away}",
                "url": "./#/matches",
                "kind": "match", "home": home, "away": away,
                "homeId": str((m.get("homeTeam") or {}).get("id") or ""),
                "awayId": str((m.get("awayTeam") or {}).get("id") or ""),
            })
        elif status == "FINISHED" and prev.get("status") != "FINISHED":
            events.append({
                "title": "🏁 انتهت المباراة",
                "body": f"{home} {sc[0]} - {sc[1]} {away}",
                "url": "./#/matches",
                "kind": "match", "home": home, "away": away,
                "homeId": str((m.get("homeTeam") or {}).get("id") or ""),
                "awayId": str((m.get("awayTeam") or {}).get("id") or ""),
            })
    # تنظيف مباريات أقدم من 3 أيام من الحالة
    cutoff = (today - timedelta(days=3)).isoformat()
    new_state_matches = {k: v for k, v in new_state_matches.items()
                         if (v.get("date") or "9999") >= cutoff}

    news = load_json(NEWS, {}).get("items") or []
    known = set(state.get("news_ids") or [])
    fresh = []
    for item in news:
        nid = item.get("id")
        if not nid or nid in known:
            continue
        try:
            published = datetime.fromisoformat(item.get("publishedAt") or "")
        except ValueError:
            continue
        if now - published <= timedelta(hours=NEWS_MAX_AGE_HOURS):
            fresh.append(item)
    important = [i for i in fresh
                 if any(w in (i.get("title") or "") for w in IMPORTANT_WORDS)]
    if important:
        top = important[0]
        events.append({
            "title": "📰 خبر مهم | GoalZone",
            "body": (top.get("title") or "")[:140],
            "url": f"./news/{top['id']}/",
            "kind": "news",
        })
    new_state = {
        "matches": new_state_matches,
        "news_ids": sorted({i.get("id") for i in news if i.get("id")})[-200:],
        "sent": state.get("sent") or [],
        "test_nonce": state.get("test_nonce") or "",
    }
    return events, new_state


def access_token(service_account):
    from google.oauth2 import service_account as sa
    import google.auth.transport.requests
    creds = sa.Credentials.from_service_account_info(
        service_account,
        scopes=["https://www.googleapis.com/auth/firebase.messaging",
                "https://www.googleapis.com/auth/datastore"])
    creds.refresh(google.auth.transport.requests.Request())
    return creds.token


def http_json(url, token, payload=None, method=None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method or ("POST" if data else "GET"),
                                 headers={"Authorization": f"Bearer {token}",
                                          "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8") or "{}")


def list_tokens(token):
    url = (f"https://firestore.googleapis.com/v1/projects/{PROJECT}"
           f"/databases/(default)/documents/pushTokens?pageSize=1000")
    docs = http_json(url, token).get("documents") or []
    tokens = []
    for d in docs:
        fields = d.get("fields") or {}
        value = (fields.get("token") or {}).get("stringValue")
        if value:
            tokens.append(value)
            ua = (fields.get("ua") or {}).get("stringValue") or "?"
            created = (fields.get("createdAt") or {}).get("timestampValue") or "?"
            print(f"مشترك: ua={ua[:120]} createdAt={created}")
    return tokens


def send(token, device_token, event):
    url = f"https://fcm.googleapis.com/v1/projects/{PROJECT}/messages:send"
    # data-only: عامل الخدمة هو اللي بيعرض الإشعار مرة واحدة
    # (وجود notification كان ممكن يعرضه مرتين).
    payload = {"message": {
        "token": device_token,
        # kind/home/away/homeId/awayId تتيح لعامل الخدمة فلترة إشعارات
        # المباريات حسب فرق المستخدم المفضلة (الأخبار بلا فلترة).
        "data": {"title": event["title"], "body": event["body"], "url": event["url"],
                 "kind": event.get("kind", ""), "home": event.get("home", ""),
                 "away": event.get("away", ""), "homeId": event.get("homeId", ""),
                 "awayId": event.get("awayId", "")},
        "webpush": {"headers": {"Urgency": "high", "TTL": "3600"},
                    "fcm_options": {"link": "https://nabdkoora.pages.dev/" + event["url"].lstrip("./")}},
    }}
    http_json(url, token, payload)


def main():
    now = datetime.now(RIYADH)
    raw = os.environ.get("FIREBASE_SERVICE_ACCOUNT") or ""
    if not raw:
        print("FIREBASE_SERVICE_ACCOUNT غير موجود؛ تخطينا إرسال الإشعارات "
              "حتى يُضاف السر في GitHub Actions.")
        return 0
    state = load_json(STATE, {"matches": {}, "news_ids": [], "sent": []})
    flag = ROOT / "data" / "test_push.txt"
    nonce = flag.read_text(encoding="utf-8").strip() if flag.exists() else ""
    if os.environ.get("TEST_PUSH") == "1" or (nonce and nonce != state.get("test_nonce")):
        token = access_token(json.loads(raw))
        devices = list_tokens(token)
        event = {"title": "🔔 إشعار تجريبي | GoalZone",
                 "body": "الإشعارات شغالة! هتوصلك الأهداف والنتائج والأخبار المهمة.",
                 "url": "./", "kind": "test"}
        ok = 0
        for device in devices:
            try:
                send(token, device, event); ok += 1
            except Exception as exc:
                print(f"تحذير: فشل إرسال تجريبي لجهاز: {exc}")
        print(f"إشعار تجريبي: مشتركون {len(devices)}، نجح {ok}")
        if nonce:
            state["test_nonce"] = nonce
            STATE.write_text(json.dumps(state, ensure_ascii=False, indent=1),
                             encoding="utf-8")
        return 0
    events, new_state = collect_events(now, state)
    today_key = now.date().isoformat()
    sent_today = sum(1 for s in new_state["sent"] if s.startswith(today_key))
    events = events[:max(0, min(MAX_PER_RUN, MAX_PER_DAY - sent_today))]
    if events:
        try:
            token = access_token(json.loads(raw))
            devices = list_tokens(token)
        except Exception as exc:
            print(f"تحذير: تعذر تجهيز الإرسال ({exc})؛ لم نغيّر الحالة.")
            return 0
        print(f"إشعارات جديدة: {len(events)}، مشتركون: {len(devices)}")
        for event in events:
            ok = 0
            for device in devices:
                try:
                    send(token, device, event)
                    ok += 1
                except Exception as exc:
                    print(f"تحذير: فشل إرسال لجهاز: {exc}")
            print(f"- {event['title']} {event['body']} ← {ok} جهاز")
            new_state["sent"].append(now.isoformat())
    else:
        print("لا أهداف أو نتائج أو أخبار مهمة جديدة للإشعار.")
    new_state["sent"] = new_state["sent"][-100:]
    STATE.write_text(json.dumps(new_state, ensure_ascii=False, indent=1),
                     encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
