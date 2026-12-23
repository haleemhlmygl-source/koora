// GoalZone — صفحة فريق: تحديث حي للمباريات والأخبار والملخصات من نفس
// ملفات بيانات الموقع (data/*.json) ومباريات أوروبا من Worker الموقع،
// فوق محتوى ثابت قابل للزحف موجود أصلًا في HTML.
(function () {
  'use strict';
  var TEAMS = {
    'al-ahly': { ar: 'الأهلي', favId: 'x1577', ids: ['x1577', '1029'], names: ['Al Ahly', 'الأهلي'], kw: ['الأهلي'], exclude: ['السعودي', 'جدة'], europe: false },
    'zamalek': { ar: 'الزمالك', favId: 'x1040', ids: ['x1040', '1040'], names: ['Zamalek', 'Zamalek SC', 'الزمالك'], kw: ['الزمالك'], exclude: [], europe: false },
    'al-hilal': { ar: 'الهلال', favId: 'x2932', ids: ['x2932', '2932'], names: ['Al Hilal', 'Al-Hilal', 'الهلال'], kw: ['الهلال'], exclude: [], europe: false },
    'al-nassr': { ar: 'النصر', favId: 'x2939', ids: ['x2939', '2939'], names: ['Al Nassr', 'Al-Nassr', 'النصر'], kw: ['النصر'], exclude: [], europe: false },
    'al-ittihad': { ar: 'الاتحاد', favId: 'x2938', ids: ['x2938', '2938'], names: ['Al-Ittihad', 'الاتحاد السعودي'], kw: ['الاتحاد'], exclude: ['السكندري', 'الإسكندرية'], europe: false },
    'real-madrid': { ar: 'ريال مدريد', favId: '86', ids: ['86'], names: ['Real Madrid', 'Real Madrid CF', 'ريال مدريد'], kw: ['ريال مدريد'], exclude: [], europe: true },
    'barcelona': { ar: 'برشلونة', favId: '81', ids: ['81'], names: ['FC Barcelona', 'Barça', 'Barcelona', 'برشلونة'], kw: ['برشلونة'], exclude: [], europe: true },
    'liverpool': { ar: 'ليفربول', favId: '64', ids: ['64'], names: ['Liverpool', 'Liverpool FC', 'ليفربول'], kw: ['ليفربول'], exclude: [], europe: true },
    'manchester-city': { ar: 'مانشستر سيتي', favId: '65', ids: ['65'], names: ['Manchester City', 'Manchester City FC', 'Man City', 'مانشستر سيتي'], kw: ['مانشستر سيتي', 'السيتي'], exclude: [], europe: true },
    'arsenal': { ar: 'أرسنال', favId: '57', ids: ['57'], names: ['Arsenal', 'Arsenal FC', 'أرسنال'], kw: ['أرسنال'], exclude: [], europe: true }
  };
  var TEAM_AR = { 'Al Ahly': 'الأهلي', 'Zamalek SC': 'الزمالك', 'Al-Hilal': 'الهلال', 'Al-Nassr': 'النصر',
    'Al-Ittihad': 'الاتحاد', 'Al-Ahli Jeddah': 'الأهلي السعودي', 'Real Madrid CF': 'ريال مدريد',
    'FC Barcelona': 'برشلونة', 'Liverpool FC': 'ليفربول', 'Manchester City FC': 'مانشستر سيتي', 'Arsenal FC': 'أرسنال' };
  var STATUS = { FINISHED: 'انتهت', IN_PLAY: 'مباشر', PAUSED: 'استراحة', SCHEDULED: 'لم تبدأ', TIMED: 'لم تبدأ', POSTPONED: 'مؤجلة' };

  var slug = document.body && document.body.dataset ? document.body.dataset.teamSlug : '';
  var team = TEAMS[slug];
  if (!team) return;

  function esc(s) { var d = document.createElement('div'); d.textContent = s == null ? '' : String(s); return d.innerHTML; }
  function arName(t) {
    if (!t) return '';
    return TEAM_AR[t.shortName] || TEAM_AR[t.name] || t.shortName || t.name || '';
  }
  function isTeam(t) {
    if (!t) return false;
    return team.ids.indexOf(String(t.id)) !== -1 ||
      team.names.indexOf(t.name) !== -1 || team.names.indexOf(t.shortName) !== -1;
  }
  function kwMatch(title) {
    title = title || '';
    return team.kw.some(function (k) { return title.indexOf(k) !== -1; }) &&
      !team.exclude.some(function (x) { return title.indexOf(x) !== -1; });
  }
  function fmtWhen(iso) {
    try {
      return new Date(iso).toLocaleString('ar-EG', { weekday: 'long', day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit', hour12: true, timeZone: 'Asia/Riyadh' });
    } catch (e) { return (iso || '').slice(0, 10); }
  }
  function riyadhDate(offset) {
    return new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Riyadh', year: 'numeric', month: '2-digit', day: '2-digit' })
      .format(new Date(Date.now() + offset * 86400000));
  }
  function getJson(url) {
    return fetch(url, { cache: 'no-cache' }).then(function (r) {
      if (!r.ok) throw new Error(r.status);
      return r.json();
    });
  }

  // ===== زر المفضلة (نفس صيغة gz_following في الرئيسية) =====
  var favBtn = document.getElementById('teamFavBtn');
  function favorites() {
    try { return JSON.parse(localStorage.getItem('gz_following') || '[]'); } catch (e) { return []; }
  }
  function isFav() {
    return favorites().some(function (t) {
      return String(t.id) === String(team.favId) || team.ids.indexOf(String(t.id)) !== -1 || t.name === team.ar;
    });
  }
  function renderFav() {
    if (!favBtn) return;
    var active = isFav();
    favBtn.classList.toggle('active', active);
    favBtn.textContent = active
      ? '⭐ ' + team.ar + ' في مفضلتك — إشعارات أهدافه ونتائجه مفعّلة'
      : '⭐ ضيف ' + team.ar + ' للمفضلة — إشعارات أهدافه ونتائجه بس';
  }
  if (favBtn) {
    renderFav();
    favBtn.addEventListener('click', function () {
      var list = favorites();
      if (isFav()) {
        list = list.filter(function (t) {
          return !(String(t.id) === String(team.favId) || team.ids.indexOf(String(t.id)) !== -1 || t.name === team.ar);
        });
      } else {
        list.push({ id: team.favId, name: team.ar, crest: '' });
      }
      try { localStorage.setItem('gz_following', JSON.stringify(list)); } catch (e) {}
      window.dispatchEvent(new CustomEvent('gz-favorites-changed'));
      if (window.GZExtras) window.GZExtras.syncFavorites();
      renderFav();
    });
  }

  // ===== المباريات =====
  function renderMatches(list) {
    var box = document.getElementById('liveMatches');
    if (!box || !list.length) return; // نبقي المحتوى الثابت إن لم يصل جديد
    list.sort(function (a, b) { return String(b.utcDate).localeCompare(String(a.utcDate)); });
    box.innerHTML = list.slice(0, 8).map(function (m) {
      var ft = (m.score && m.score.fullTime) || {};
      var score = (ft.home !== null && ft.home !== undefined) ? ft.home + ' - ' + ft.away : 'ضد';
      var comp = (m.competition && m.competition.name) || '';
      return '<div class="match"><span>' + esc(arName(m.homeTeam)) + ' <b>' + esc(score) + '</b> ' +
        esc(arName(m.awayTeam)) + '</span><span class="muted">' + esc(comp) + ' · ' +
        esc(fmtWhen(m.utcDate)) + ' · ' + esc(STATUS[m.status] || '') + ' بتوقيت الرياض</span></div>';
    }).join('');
  }
  var matchJobs = [getJson('../../data/matches.json').then(function (d) { return d.matches || []; }).catch(function () { return []; })];
  if (team.europe) {
    [-1, 0, 1].forEach(function (off) {
      matchJobs.push(getJson('https://goalzone-api.haleemhlmygl.workers.dev/v4/matches?date=' + riyadhDate(off))
        .then(function (d) { return d.matches || []; }).catch(function () { return []; }));
    });
  }
  Promise.all(matchJobs).then(function (groups) {
    var seen = {}, out = [];
    groups.forEach(function (g) {
      g.forEach(function (m) {
        if ((isTeam(m.homeTeam) || isTeam(m.awayTeam)) && !seen[m.id]) { seen[m.id] = 1; out.push(m); }
      });
    });
    renderMatches(out);
  }).catch(function () {});

  // ===== الأخبار =====
  getJson('../../data/news.json').then(function (d) {
    var items = (d.items || []).filter(function (i) { return kwMatch(i.title); }).slice(0, 8);
    var box = document.getElementById('liveNews');
    if (!box || !items.length) return;
    box.innerHTML = items.map(function (i) {
      return '<li><a href="../../news/' + encodeURIComponent(i.id) + '/">' + esc(i.title) + '</a></li>';
    }).join('');
  }).catch(function () {});

  // ===== الملخصات =====
  getJson('../../data/videos.json').then(function (d) {
    var items = (d.items || []).filter(function (v) {
      return kwMatch(v.title) || team.names.some(function (n) { return (v.title || '').indexOf(n) !== -1; });
    }).slice(0, 6);
    var box = document.getElementById('liveVideos');
    if (!box || !items.length) return;
    box.innerHTML = items.map(function (v) {
      return '<li>' + esc(v.title) + ' — قناة ' + esc(v.channel) + ' الرسمية</li>';
    }).join('');
  }).catch(function () {});
})();
