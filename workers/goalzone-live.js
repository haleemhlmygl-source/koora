// GoalZone live scores Worker (goalzone-live)
//
// GET /live -> normalized live scores for the site's API-Football leagues,
// in the same shape as data/matches.json entries, so the homepage can merge
// them by fixture id (x<fixtureId>) over the hourly file.
//
// The API-Football key is read ONLY from the Worker secret API_FOOTBALL_KEY
// (Cloudflare dashboard -> Workers -> goalzone-live -> Settings ->
// Variables and Secrets). No key ever lives in this file or the repo.
//
// Quota guard (API-Football Free = 100 requests/day, shared with the hourly
// GitHub script):
//   - One upstream request per refresh: fixtures?date=<Riyadh today> (live=all is paid-plan only; the date query works on Free and returns today's live/finished/upcoming fixtures) (all leagues,
//     filtered here to the site's coverage).
//   - Edge Cache API: refresh at most every 10 min during the match window
//     16:00-00:30 Asia/Riyadh (max ~51 upstream/day), every 2h outside it
//     (max ~8/day, and only when a visitor actually asks).
//   - No secret -> 503 JSON, no upstream call; the site falls back to
//     data/matches.json.
//   - Upstream error / quota exhausted -> serve the stale cached copy when
//     one exists (X-GZ-Stale: 1), else 502 JSON. The site never breaks.
//   - Negative cache: a failed upstream call stores a timestamped failure
//     marker (10 min inside the match window, 30 min outside it). While
//     the marker is fresh, requests serve the stale copy or the same 502
//     WITHOUT calling upstream again, so visitor traffic cannot burn the
//     remaining daily quota retrying a known failure (e.g. 429).
// Note: the Cache API is per Cloudflare colo, so the worst case scales with
// the number of colos that receive traffic; this site's traffic is small and
// mostly regional. A KV-backed global lock is the upgrade path if traffic
// ever makes that matter.

const LEAGUES = {
  233: ["EGY", "الدوري المصري الممتاز", "egypt"],
  714: ["EGYCUP", "كأس مصر", "egypt"],
  539: ["EGYSUPER", "كأس السوبر المصري", "egypt"],
  895: ["EGYLEAGUECUP", "كأس الرابطة المصرية", "egypt"],
  307: ["SAU", "دوري روشن السعودي", "saudi"],
  504: ["SAUCUP", "كأس الملك السعودي", "saudi"],
  826: ["SAUSUPER", "كأس السوبر السعودي", "saudi"],
  12: ["CAFCL", "دوري أبطال أفريقيا", "africa"],
  20: ["CAFCC", "كأس الكونفدرالية الأفريقية", "africa"],
  17: ["AFCELITE", "دوري أبطال آسيا للنخبة", "arab"],
  18: ["AFCTWO", "دوري أبطال آسيا 2", "arab"],
  301: ["UAE", "الدوري الإماراتي للمحترفين", "arab"],
  186: ["ALG", "الدوري الجزائري", "arab"],
  200: ["MAR", "الدوري المغربي", "arab"],
  542: ["IRQ", "دوري نجوم العراق", "arab"],
  387: ["JOR", "الدوري الأردني للمحترفين", "arab"],
};

const STATUS_MAP = {
  TBD: "SCHEDULED", NS: "TIMED", "1H": "IN_PLAY", HT: "PAUSED",
  "2H": "IN_PLAY", ET: "IN_PLAY", BT: "PAUSED", P: "IN_PLAY",
  SUSP: "SUSPENDED", INT: "SUSPENDED", FT: "FINISHED",
  AET: "FINISHED", PEN: "FINISHED", PST: "POSTPONED",
  CANC: "CANCELLED", ABD: "CANCELLED", AWD: "FINISHED",
  WO: "FINISHED", LIVE: "IN_PLAY",
};

const ALLOWED_ORIGINS = new Set([
  "https://nabdkoora.pages.dev",
  "https://haleemhlmygl-source.github.io",
]);

const CACHE_KEY = "https://goalzone-live.internal/live-v4"; // v4: ESPN Saudi fallback 2026-12-26
const FAIL_CACHE_KEY = "https://goalzone-live.internal/live-v4-fail";
const WINDOW_TTL = 600; // 10 min inside the match window
const OFF_TTL = 7200; // 2 h outside it
const WINDOW_FAIL_TTL = 600; // negative cache: 10 min inside the window
const OFF_FAIL_TTL = 1800; // negative cache: 30 min outside it

function corsHeaders(request) {
  const origin = request.headers.get("Origin") || "";
  const headers = { "Vary": "Origin" };
  if (ALLOWED_ORIGINS.has(origin)) {
    headers["Access-Control-Allow-Origin"] = origin;
    headers["Access-Control-Allow-Methods"] = "GET, OPTIONS";
  }
  return headers;
}

function jsonResponse(request, body, status, extraHeaders) {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "public, max-age=60",
      ...corsHeaders(request),
      ...(extraHeaders || {}),
    },
  });
}

// Minutes since midnight in Asia/Riyadh (UTC+3, no DST).
function riyadhMinutes(now) {
  const utc = now.getUTCHours() * 60 + now.getUTCMinutes();
  return (utc + 180) % 1440;
}

function inMatchWindow(now) {
  const m = riyadhMinutes(now);
  return m >= 16 * 60 || m < 30; // 16:00-00:30 Riyadh
}

function ttlSeconds(now) {
  return inMatchWindow(now) ? WINDOW_TTL : OFF_TTL;
}

function failTtlSeconds(now) {
  return inMatchWindow(now) ? WINDOW_FAIL_TTL : OFF_FAIL_TTL;
}

function normalizeFixture(f) {
  const league = LEAGUES[f.league.id];
  if (!league) return null;
  const [code, compName, category] = league;
  return {
    id: `x${f.fixture.id}`,
    utcDate: f.fixture.date,
    status: STATUS_MAP[f.fixture.status.short] || "SCHEDULED",
    statusDetail: f.fixture.status.elapsed,
    competition: { code, name: compName, leagueId: f.league.id },
    category,
    round: f.league.round || null,
    venue: (f.fixture.venue && f.fixture.venue.name) || null,
    homeTeam: {
      id: `x${f.teams.home.id}`,
      name: f.teams.home.name,
      shortName: f.teams.home.name,
      crest: f.teams.home.logo || null,
    },
    awayTeam: {
      id: `x${f.teams.away.id}`,
      name: f.teams.away.name,
      shortName: f.teams.away.name,
      crest: f.teams.away.logo || null,
    },
    score: { fullTime: { home: f.goals.home, away: f.goals.away } },
    source: "api-football-live",
  };
}


// Temporary fallback (2026-12-26, owner-approved): API-Football account
// suspended pending support review. ESPN's public scoreboard for the
// Saudi Pro League (ksa.1) needs no key and carries live state/clock/
// score. It is unofficial and may stop at any time; any failure falls
// back silently to the hourly data/matches.json on the site. Only the
// Saudi league is covered here; other Arab leagues come from the hourly
// TheSportsDB fallback in scripts/update_matches.py.
function normalizeEspnEvent(e) {
  const comp = (e.competitions || [])[0];
  if (!comp) return null;
  const home = (comp.competitors || []).find((c) => c.homeAway === "home");
  const away = (comp.competitors || []).find((c) => c.homeAway === "away");
  if (!home || !away) return null;
  const type = (comp.status && comp.status.type) || {};
  let status = "TIMED";
  if (type.state === "in") {
    status = /HALFTIME/i.test(type.name || "") ? "PAUSED" : "IN_PLAY";
  } else if (type.state === "post") {
    status = /POSTPONED/i.test(type.name || "") ? "POSTPONED" : "FINISHED";
  }
  const clockText = (comp.status && comp.status.displayClock) || "";
  const minute = parseInt(clockText, 10);
  const score = (c) => {
    const n = parseInt(c.score, 10);
    return Number.isNaN(n) || type.state === "pre" ? null : n;
  };
  const team = (c) => ({
    id: `e${c.team.id}`,
    name: c.team.displayName || c.team.name || "",
    shortName: c.team.displayName || c.team.name || "",
    crest: c.team.logo || null,
  });
  return {
    id: `e${e.id}`,
    utcDate: e.date,
    status,
    statusDetail: status === "IN_PLAY" && !Number.isNaN(minute) ? minute : null,
    competition: { code: "SAU", name: "دوري روشن السعودي", leagueId: 307 },
    category: "saudi",
    round: null,
    venue: (comp.venue && comp.venue.fullName) || null,
    homeTeam: team(home),
    awayTeam: team(away),
    score: { fullTime: { home: score(home), away: score(away) } },
    source: "espn-live",
  };
}

async function fetchEspnSaudi() {
  const riyadhDate = new Date(Date.now() + 3 * 3600 * 1000)
    .toISOString().slice(0, 10).replace(/-/g, "");
  const res = await fetch(
    `https://site.api.espn.com/apis/site/v2/sports/soccer/ksa.1/scoreboard?dates=${riyadhDate}`,
    { headers: { "User-Agent": "GoalZone/1.0" } }
  );
  const data = await res.json().catch(() => null);
  if (!res.ok || !data || !Array.isArray(data.events)) {
    throw new Error(`espn_${res.status}`);
  }
  const matches = data.events
    .map(normalizeEspnEvent)
    .filter(Boolean)
    .sort((a, b) => new Date(a.utcDate) - new Date(b.utcDate));
  return {
    generatedAt: new Date().toISOString(),
    source: "ESPN Saudi live (Worker fallback)",
    matches,
  };
}

async function fetchApiFootball(env) {
  const riyadhDate = new Date(Date.now() + 3 * 3600 * 1000).toISOString().slice(0, 10);
  const res = await fetch(
    `https://v3.football.api-sports.io/fixtures?date=${riyadhDate}&timezone=Asia/Riyadh`,
    { headers: { "x-apisports-key": env.API_FOOTBALL_KEY } }
  );
  const data = await res.json().catch(() => null);
  if (!res.ok || !data || (data.errors && Object.keys(data.errors).length)) {
    // Quota exhaustion and plan errors land here; never echo the key or
    // upstream error details to visitors.
    throw new Error(`upstream_${res.status}`);
  }
  const matches = (data.response || [])
    .map(normalizeFixture)
    .filter(Boolean)
    .sort((a, b) => new Date(a.utcDate) - new Date(b.utcDate));
  return {
    generatedAt: new Date().toISOString(),
    source: "API-Football live (Worker)",
    matches,
  };
}

async function fetchUpstream(env) {
  // Primary source stays API-Football so it resumes automatically when
  // the suspension is lifted; ESPN Saudi is only the temporary fallback.
  if (env.API_FOOTBALL_KEY) {
    try {
      return await fetchApiFootball(env);
    } catch (err) {
      // fall through to ESPN
    }
  }
  return fetchEspnSaudi();
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);

    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: corsHeaders(request) });
    }
    if (url.pathname === "/" || url.pathname === "/health") {
      return jsonResponse(request, { ok: true, service: "goalzone-live" }, 200);
    }
    if (url.pathname !== "/live" || request.method !== "GET") {
      return jsonResponse(request, { error: "not_found", matches: [] }, 404);
    }
    // No API-Football secret is no longer fatal: the ESPN Saudi fallback
    // needs no key, and the site still falls back to data/matches.json.

    const cache = caches.default;
    const cacheRequest = new Request(CACHE_KEY);
    const failRequest = new Request(FAIL_CACHE_KEY);
    const now = new Date();
    const ttl = ttlSeconds(now);

    const cached = await cache.match(cacheRequest);
    if (cached) {
      const fetchedAt = Number(cached.headers.get("X-GZ-Fetched-At") || 0);
      if (Date.now() - fetchedAt < ttl * 1000) {
        const body = await cached.json();
        return jsonResponse(request, body, 200, { "X-GZ-Cache": "hit" });
      }
    }

    // Negative cache: a recent upstream failure means do not call upstream
    // again yet; serve the stale copy when one exists, else the same 502.
    const failMarker = await cache.match(failRequest);
    if (failMarker) {
      const failedAt = Number(failMarker.headers.get("X-GZ-Failed-At") || 0);
      if (Date.now() - failedAt < failTtlSeconds(now) * 1000) {
        if (cached) {
          const body = await cached.json();
          return jsonResponse(request, body, 200, {
            "X-GZ-Cache": "stale",
            "X-GZ-Stale": "1",
          });
        }
        return jsonResponse(
          request,
          { error: "upstream_unavailable", matches: [] },
          502,
          { "Cache-Control": "no-store" }
        );
      }
    }

    try {
      const payload = await fetchUpstream(env);
      const stored = new Response(JSON.stringify(payload), {
        headers: {
          "Content-Type": "application/json; charset=utf-8",
          // Keep the stale copy around for stale-on-error well past the TTL.
          "Cache-Control": "public, max-age=86400",
          "X-GZ-Fetched-At": String(Date.now()),
        },
      });
      ctx.waitUntil(cache.put(cacheRequest, stored));
      ctx.waitUntil(cache.delete(failRequest));
      return jsonResponse(request, payload, 200, { "X-GZ-Cache": "miss" });
    } catch (err) {
      // Remember the failure so following requests do not retry upstream
      // (and burn quota) until the negative-cache TTL passes.
      const marker = new Response(JSON.stringify({ failedAt: Date.now() }), {
        headers: {
          "Content-Type": "application/json; charset=utf-8",
          // Freshness is judged by X-GZ-Failed-At, not this max-age.
          "Cache-Control": "public, max-age=86400",
          "X-GZ-Failed-At": String(Date.now()),
        },
      });
      ctx.waitUntil(cache.put(failRequest, marker));
      if (cached) {
        const body = await cached.json();
        return jsonResponse(request, body, 200, {
          "X-GZ-Cache": "stale",
          "X-GZ-Stale": "1",
        });
      }
      return jsonResponse(
        request,
        { error: "upstream_unavailable", matches: [] },
        502,
        { "Cache-Control": "no-store" }
      );
    }
  },
};
