# GoalZone live scores Worker

`goalzone-live.js` is a standalone Cloudflare Worker (separate from the
Europe `goalzone-api` Worker, which is untouched). It serves
`GET https://goalzone-live.haleemhlmygl.workers.dev/live` with normalized
live scores for the site's API-Football leagues; the homepage merges them
over the hourly `data/matches.json` every 60s while open.

## Deploy (dashboard paste, no wrangler needed)

1. Cloudflare dashboard (account haleemhlmygl@gmail.com) → Workers & Pages
   → Create → Worker → name it exactly `goalzone-live` → Deploy the hello
   world, then Edit code, replace everything with `goalzone-live.js`, Deploy.
2. Owner adds the secret himself: goalzone-live → Settings → Variables and
   Secrets → Add → type **Secret**, name `API_FOOTBALL_KEY`, value copied
   from his API-Football dashboard (account haleemo347@gmail.com). The value
   never goes in chat, code, or the repo.
3. Verify: open `/live` — JSON with `generatedAt` and `matches` (empty list
   when nothing is live is correct). Before the secret is added it returns
   `503 {"error":"missing_secret"}` and the site silently uses the hourly
   file, so deploy order does not matter.

## Quota budget (API-Football Free, 100/day shared)

| Consumer | Worst case/day |
|---|---|
| Hourly script (today hourly + history 4×/day) | 32 |
| This Worker, match window 16:00–00:30 Riyadh, 10-min edge cache | ~51 |
| This Worker outside window, 2-h cache, visitor-driven only | ~8 |
| **Total worst case** | **~91** |

Headroom ~9 covers manual workflow dispatches. On quota exhaustion the
Worker serves its stale cached copy; with no cache it returns 502 and the
site falls back to `data/matches.json`. Note the Cache API is per-colo, so
upstream calls scale with traffic-bearing colos; a KV global lock is the
upgrade path if that ever matters.

## Known separate issue

The Europe Worker's football-data key is plaintext in `worker.js` (and
`api/football.js` reportedly holds keys too) in this public repo. Rotate
that key and move it to a Worker secret (`FOOTBALL_DATA_KEY`) in a separate
change; this live Worker deliberately does not touch it.
