#!/usr/bin/env python3
"""يرسل أخبار لوحة التحكم المنشورة إلى تيليجرام مرة واحدة.

يقرأ manual_news العامة من Firestore REST (المنشور الذي حان موعده فقط
بحسب قواعد الأمان)، ويتتبع ما أُرسل في data/manual_telegram_state.json
حتى لا يتكرر منشور. التوكن من سر GitHub فقط، لا يظهر في الكود.
"""
import json
import os
import sys
import urllib.request
import base64
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "data" / "manual_telegram_state.json"
QUERY_URL = ("https://firestore.googleapis.com/v1/projects/goalzone-40333"
             "/databases/(default)/documents:runQuery")
SITE = "https://nabdkoora.pages.dev"


def fetch_published():
    body = json.dumps({"structuredQuery": {
        "from": [{"collectionId": "manual_news"}],
        "where": {"compositeFilter": {"op": "AND", "filters": [
            {"fieldFilter": {"field": {"fieldPath": "status"},
                             "op": "EQUAL",
                             "value": {"stringValue": "published"}}},
            {"fieldFilter": {"field": {"fieldPath": "publishAt"},
                             "op": "LESS_THAN_OR_EQUAL",
                             "value": {"timestampValue":
                                       datetime.now(timezone.utc)
                                       .isoformat().replace("+00:00", "Z")}}}]}},
        "orderBy": [{"field": {"fieldPath": "publishAt"},
                     "direction": "DESCENDING"}],
        "limit": 20}}).encode()
    req = urllib.request.Request(QUERY_URL, data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        rows = json.load(r)
    out = []
    now = datetime.now(timezone.utc)
    for row in rows:
        doc = row.get("document")
        if not doc:
            continue
        f = doc.get("fields", {})

        def v(k):
            x = f.get(k, {})
            return x.get("stringValue") or x.get("timestampValue") or ""

        publish_at = v("publishAt")
        try:
            due = datetime.fromisoformat(publish_at.replace("Z", "+00:00")) <= now
        except ValueError:
            due = False
        if due and f.get("toTelegram", {}).get("booleanValue", True):
            out.append({"id": doc["name"].split("/")[-1],
                        "title": v("title"), "body": v("body"), "imageData": v("imageData")})
    return out


def send(token, text):
    data = json.dumps({"chat_id": "@GoalZoneNabd", "text": text,
                       "disable_web_page_preview": False}).encode()
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage", data=data,
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r).get("ok", False)


def send_photo(token, image_data, caption):
    try:
        raw = base64.b64decode(image_data.split(",", 1)[1])
    except Exception:
        return False
    boundary = "gz" + uuid.uuid4().hex
    parts = []
    for name, value in [("chat_id", "@GoalZoneNabd"), ("caption", caption[:1024])]:
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode())
    parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"photo\"; filename=\"news.jpg\"\r\nContent-Type: image/jpeg\r\n\r\n".encode() + raw + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendPhoto", data=b"".join(parts),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r).get("ok", False)


def main():
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    if not token:
        print("TELEGRAM_BOT_TOKEN غير موجود، تخطي.")
        return 0
    sent = []
    if STATE.exists():
        sent = json.loads(STATE.read_text(encoding="utf-8")).get("sent", [])
    try:
        items = fetch_published()
    except Exception as e:  # قواعد الأمان لم تُفعّل بعد أو الشبكة
        print(f"تعذر قراءة الأخبار اليدوية: {e}")
        return 0
    changed = False
    for item in reversed(items):  # الأقدم أولًا
        if item["id"] in sent:
            continue
        text = (f"📰 {item['title']}\n\n{item['body'][:600]}\n\n"
                f"اقرأ على GoalZone: {SITE}/manual/?id={item['id']}")
        ok = send_photo(token, item["imageData"], text) if item.get("imageData") else send(token, text)
        if ok:
            sent.append(item["id"])
            changed = True
            print(f"أُرسل: {item['title']}")
    if changed:
        STATE.parent.mkdir(exist_ok=True)
        STATE.write_text(json.dumps({"sent": sent[-200:]},
                                     ensure_ascii=False, indent=1),
                         encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
