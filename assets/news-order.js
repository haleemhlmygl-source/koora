/* GoalZone: ترتيب الأخبار — خبر رئيسي، آخر الأخبار الحقيقية أولًا،
   وفصل مقالات المواعيد/النتائج/الترتيب المولّدة آليًا عنها، مع إخفاء
   التكرارات في العرض فقط (روابط المقالات لا تتغير). */
(function () {
  'use strict';
  if (window.__gzNewsOrder) return;
  window.__gzNewsOrder = true;
  var cur = document.currentScript && document.currentScript.src;
  var base = cur ? cur.replace(/assets\/news-order\.js(\?.*)?$/, '') : '/';
  var CATS = { egypt: 'مصر', saudi: 'السعودية', arab: 'عربي', africa: 'أفريقيا', europe: 'أوروبا' };
  var AUTO = /^(مواعيد|نتائج|ترتيب|جدول|مباريات اليوم|مباريات غدًا|مباريات أمس)/;

  function esc(s) { return String(s || '').replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function isAuto(i) { return AUTO.test(String(i.title || '').trim()); }
  function normTitle(t) {
    return String(t || '').toLowerCase().replace(/[إأآ]/g, 'ا').replace(/ة/g, 'ه').replace(/ى/g, 'ي')
      .replace(/[^\p{L}\p{N} ]/gu, ' ').replace(/\s+/g, ' ').trim();
  }
  function dedupe(items) {
    var seen = {}, out = [];
    items.forEach(function (i) {
      var k = normTitle(i.title);
      if (!k || seen[k]) return;
      seen[k] = 1; out.push(i);
    });
    return out;
  }
  function byNewest(a, b) { return String(b.publishedAt || '').localeCompare(String(a.publishedAt || '')); }
  function split(items) {
    var sorted = dedupe((items || []).filter(function (i) { return i && i.id && i.title; }).slice().sort(byNewest));
    return { real: sorted.filter(function (i) { return !isAuto(i); }), auto: sorted.filter(isAuto) };
  }
  function fmt(iso) {
    try { return new Date(iso).toLocaleString('ar-EG', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', hour12: true, timeZone: 'Asia/Riyadh' }); }
    catch (e) { return ''; }
  }
  function href(i, prefix) { return i.manual ? prefix + 'manual/?id=' + encodeURIComponent(i.manualId) : prefix + 'news/' + encodeURIComponent(i.id) + '/'; }
  /* صور حقيقية مرخصة مجانًا من Wikimedia Commons (استخدام تجاري مسموح
     مع نسبة المصور والرخصة). لا تظهر صورة لاعب إلا على خبر يذكره،
     وعند غياب صورة مناسبة يبقى الغلاف المصمم. */
  var PHOTOS = [
    { k: ['محمد صلاح'], f: 'Mohamed Salah Argentina v Egypt 7 July 2026-152.jpg', alt: 'محمد صلاح مع منتخب مصر', credit: 'Bryan Berlin / WikiPortraits · CC BY-SA 4.0' },
    { k: ['رونالدو'], f: 'Cristiano Ronaldo with Al Nassr, 19 September 2023 - 20.jpg', alt: 'كريستيانو رونالدو مع النصر', credit: 'Mehdi Marizad / Fars Media Corporation · CC BY 4.0' },
    { k: ['ميسي'], f: 'Lionel-Messi-Argentina-2022-FIFA-World-Cup.jpg', alt: 'ليونيل ميسي مع الأرجنتين', credit: 'Hossein Zohrevand / Tasnim · CC BY 4.0' },
    { k: ['مبابي'], f: "Kylian Mbappe at Real Madrid's game versus Juventus Turin on 22 October 2025 (3).jpeg", alt: 'كيليان مبابي مع ريال مدريد', credit: 'SdHb · CC BY-SA 4.0' },
    { k: ['هالاند'], f: '2023-10-04 Fußball, Männer, UEFA Champions League, RB Leipzig - Manchester City FC 1DX 2616.jpg', alt: 'إرلينج هالاند مع مانشستر سيتي', credit: 'Steffen Prößdorf · CC BY-SA 4.0' },
    { k: ['يامال'], f: 'Lamine Yamal Argentina v Spain 19 July 2026-214.jpg', alt: 'لامين يامال', credit: 'Bryan Berlin / WikiPortraits · CC BY-SA 4.0' },
    { k: ['فينيسيوس'], f: 'Vinicius Junior Brazil V Morocco 13 June 2026-94.jpg', alt: 'فينيسيوس جونيور', credit: 'Bryan Berlin / WikiPortraits · CC BY-SA 4.0' },
    { k: ['نيمار'], f: 'Neymar Junior Brazil V Morocco 13 June 2026-40.jpg', alt: 'نيمار جونيور مع البرازيل', credit: 'Bryan Berlin / WikiPortraits · CC BY-SA 4.0' },
    { k: ['دي بروين'], f: 'Kevin De Bruyne Belgium v USA 6 July 2026-034.jpg', alt: 'كيفين دي بروين مع بلجيكا', credit: 'Bryan Berlin / WikiPortraits · CC BY-SA 4.0' },
    { k: ['ساديو ماني', 'مانيه'], f: 'Sadio Mane France v Senegal 16 June 2026-450.jpg', alt: 'ساديو ماني مع السنغال', credit: 'Bryan Berlin / WikiPortraits · CC BY-SA 4.0' },
    { k: ['حكيمي'], f: 'Achraf Hakimi France v Morocco 9 July 2026-037.jpg', alt: 'أشرف حكيمي مع المغرب', credit: 'Bryan Berlin / WikiPortraits · CC BY-SA 4.0' },
    { k: ['مانشستر سيتي'], f: 'City of Manchester Stadium - panoramio.jpg', alt: 'ملعب الاتحاد معقل مانشستر سيتي', credit: 'Gene Hunt · CC BY 3.0' },
    { k: ['مانشستر يونايتد'], f: 'Manchester United Old Trafford.jpg', alt: 'ملعب أولد ترافورد معقل مانشستر يونايتد', credit: 'Arne Müseler / arne-mueseler.com · CC BY-SA 3.0' },
    { k: ['بايرن'], f: 'Allianz Arena, Munich.jpg', alt: 'ملعب أليانز أرينا معقل بايرن ميونخ', credit: 'Travelinho, travelinho.com · CC BY-SA' },
    { k: ['الاتحاد'], f: 'Ittihad stadium, Saudi Arabia, Jeddah.jpg', alt: 'ملعب الاتحاد في جدة', credit: 'Alen Marošević · CC BY-SA' },
    { k: ['منتخب مصر', 'الفراعنة'], f: 'Cairo stadium Egypt vs Senegal.jpg', alt: 'استاد القاهرة قبل مباراة منتخب مصر', credit: 'Crosskimo · CC BY-SA' },
    { k: ['ليفربول'], f: 'Liverpool anfield road stadium.jpg', alt: 'ملعب أنفيلد معقل ليفربول', credit: 'Arne Müseler / arne-mueseler.com · CC BY-SA 3.0' },
    { k: ['برشلونة', 'الكتالوني', 'كتالونيا'], f: 'Camp Nou (Joan Gamper 2019).jpg', alt: 'ملعب كامب نو معقل برشلونة', credit: 'Andrés Aburto · CC BY-SA' },
    { k: ['ريال مدريد', 'الريال'], f: 'Estadio Santiago Bernabéu - Real Madrid-Monaco.jpg', alt: 'ملعب سانتياجو برنابيو معقل ريال مدريد', credit: 'Badefa · CC0' },
    { k: ['أرسنال', 'ارسنال'], f: 'London Emirates Stadium arsenal.jpg', alt: 'ملعب الإمارات معقل أرسنال', credit: 'Arne Müseler / arne-mueseler.com · CC BY-SA 3.0' },
    { k: ['الزمالك'], f: 'Zamalek SC supporters at Cairo International Stadium 2026.jpg', alt: 'جماهير الزمالك في استاد القاهرة', credit: 'عبدالرحمن مصطفى · CC0' },
    { k: ['الأهلي', 'الاهلي', 'الأهلى'], f: 'Al Ahly Vs Sundowns 2020.jpg', alt: 'استاد القاهرة قبل مباراة الأهلي', credit: 'Crosskimo · CC BY-SA' }
  ];
  function photoFor(i) {
    var t = String(i.title || '') + ' ' + String(i.excerpt || '');
    for (var n = 0; n < PHOTOS.length; n++) {
      for (var m = 0; m < PHOTOS[n].k.length; m++) {
        if (t.indexOf(PHOTOS[n].k[m]) !== -1) return PHOTOS[n];
      }
    }
    var GENERIC = {
      egypt: [{ f: 'Cairo International Stadium 2019.jpg', alt: 'استاد القاهرة الدولي', credit: 'Crosskimo · Public domain' }, { f: 'Crowd in Cairo Stadium.jpg', alt: 'جماهير في استاد القاهرة', credit: 'Citadelite · CC BY-SA 3.0' }, { f: 'Well lit soccer stadium (Unsplash).jpg', alt: 'ملعب كرة قدم مضاء ليلًا وسط الجماهير', credit: 'Mario Klassen · CC0' }],
      arab: [{ f: 'Cairo International Stadium 2019.jpg', alt: 'استاد القاهرة الدولي', credit: 'Crosskimo · Public domain' }, { f: 'Crowd in Cairo Stadium.jpg', alt: 'جماهير في استاد القاهرة', credit: 'Citadelite · CC BY-SA 3.0' }, { f: 'Well lit soccer stadium (Unsplash).jpg', alt: 'ملعب كرة قدم مضاء ليلًا وسط الجماهير', credit: 'Mario Klassen · CC0' }],
      africa: [{ f: 'Crowd in Cairo Stadium.jpg', alt: 'جماهير في استاد القاهرة', credit: 'Citadelite · CC BY-SA 3.0' }, { f: 'Cairo International Stadium 2019.jpg', alt: 'استاد القاهرة الدولي', credit: 'Crosskimo · Public domain' }, { f: 'Well lit soccer stadium (Unsplash).jpg', alt: 'ملعب كرة قدم مضاء ليلًا وسط الجماهير', credit: 'Mario Klassen · CC0' }],
      saudi: [{ f: 'Well lit soccer stadium (Unsplash).jpg', alt: 'ملعب كرة قدم مضاء ليلًا وسط الجماهير', credit: 'Mario Klassen · CC0' }, { f: 'Incheon Soccer Stadium 2.JPG', alt: 'ملعب كرة قدم', credit: 'Waka77 · CC0' }, { f: 'Cairo International Stadium 2019.jpg', alt: 'استاد القاهرة الدولي', credit: 'Crosskimo · Public domain' }],
      europe: [{ f: 'Well lit soccer stadium (Unsplash).jpg', alt: 'ملعب كرة قدم مضاء ليلًا وسط الجماهير', credit: 'Mario Klassen · CC0' }, { f: 'Incheon Soccer Stadium 2.JPG', alt: 'ملعب كرة قدم', credit: 'Waka77 · CC0' }]
    };
    var pool = GENERIC[i.category] || GENERIC.europe;
    var seed = 0, key = String(i.id || i.title || '');
    for (var c = 0; c < key.length; c++) seed = (seed * 31 + key.charCodeAt(c)) >>> 0;
    return pool[seed % pool.length];
  }
  function photoSrc(p, w) {
    return 'https://commons.wikimedia.org/wiki/Special:FilePath/' + encodeURIComponent(p.f) + '?width=' + w;
  }
  function card(i, prefix, lead) {
    var ph = i.manual ? null : photoFor(i);
    var img = (i.manual && i.imageData)
      ? '<img src="' + esc(i.imageData) + '" alt="' + esc(i.title) + '" loading="lazy" onerror="this.remove()">'
      : i.manual ? ''
      : ph ? '<img src="' + esc(photoSrc(ph, lead ? 960 : 400)) + '" alt="' + esc(ph.alt) + '" loading="lazy" onerror="this.remove()">'
      : '<img src="' + prefix + 'covers/' + esc(i.id) + '.jpg" alt="' + esc(i.title) + '" width="1200" height="630" loading="lazy" onerror="this.remove()">';
    return '<a class="gz-order-card' + (lead ? ' gz-order-lead' : '') + '" href="' + href(i, prefix) + '">' + img +
      '<span class="gz-order-meta">' + esc(CATS[i.category] || '') + ' · ' + esc(fmt(i.publishedAt)) + '</span>' +
      '<strong>' + esc(i.title) + '</strong>' +
      (i.excerpt ? '<span class="gz-order-ex">' + esc(i.excerpt) + '</span>' : '') +
      (ph ? '<span class="gz-order-credit">📷 ' + esc(ph.credit) + ' · Wikimedia Commons</span>' : '') + '</a>';
  }
  function autoRow(i, prefix) {
    return '<a class="gz-order-auto" href="' + href(i, prefix) + '"><span>مواعيد ونتائج</span>' + esc(i.title) + '</a>';
  }

  var css = document.createElement('style');
  css.textContent =
    '.gz-order-sec{margin:1.1rem 0}.gz-order-sec>h3{font-size:1.02rem;font-weight:900;margin:0 0 .6rem;color:var(--ink,#eef3ff)}' +
    '.gz-order-grid{display:grid;grid-template-columns:1fr;gap:.7rem}@media(min-width:760px){.gz-order-grid{grid-template-columns:1fr 1fr}.gz-order-lead{grid-column:1/-1}}' +
    '.gz-order-card{display:block;background:var(--card,#101827);border:1px solid var(--border,rgba(148,175,220,.2));border-radius:16px;padding:.85rem;text-decoration:none;color:inherit}' +
    '.gz-order-card{display:grid;grid-template-columns:80px 1fr;column-gap:.65rem;align-items:start}.gz-order-card img{width:80px;height:56px;aspect-ratio:auto;object-fit:cover;border-radius:8px;display:block;margin:0;grid-row:1/4}.gz-order-lead{grid-template-columns:1fr}.gz-order-lead img{width:100%;height:auto;aspect-ratio:1200/630;margin-bottom:.55rem}' +
    '.gz-order-lead strong{font-size:1.18rem}.gz-order-card strong{display:block;line-height:1.65}' +
    '.gz-order-meta{display:block;font-size:.7rem;font-weight:800;color:#2ee66b;margin-bottom:.2rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}' +
    '.gz-order-ex{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;font-size:.82rem;line-height:1.65;color:var(--text-dim,#9fb3c8);margin-top:.25rem}' +
    '.gz-order-auto{display:block;padding:.55rem .2rem;border-bottom:1px solid rgba(148,175,220,.15);text-decoration:none;color:inherit;font-weight:700;line-height:1.7}' +
    '.gz-order-auto span{display:inline-block;background:rgba(245,182,13,.16);color:#f5b60d;font-size:.66rem;font-weight:900;padding:2px 9px;border-radius:999px;margin-inline-end:6px}' +
    '.gz-order-note{font-size:.78rem;color:var(--text-dim,#9fb3c8);line-height:1.9}' +
    '.gz-order-credit{display:block;font-size:.62rem;color:var(--text-dim,#9fb3c8);margin-top:.3rem;direction:ltr;text-align:end}';
  document.head.appendChild(css);

  var cache = null;
  function loadManual() {
    // أخبار صاحب الموقع اليدوية من لوحة التحكم: المنشور وحان موعده فقط.
    // قواعد Firestore تمنع قراءة المسودات والمجدول أصلًا، وهذا فلتر إضافي.
    var q = { structuredQuery: { from: [{ collectionId: 'manual_news' }],
      where: { compositeFilter: { op: 'AND', filters: [
        { fieldFilter: { field: { fieldPath: 'status' }, op: 'EQUAL', value: { stringValue: 'published' } } },
        { fieldFilter: { field: { fieldPath: 'publishAt' }, op: 'LESS_THAN_OR_EQUAL',
          value: { timestampValue: new Date().toISOString() } } }
      ] } },
      orderBy: [{ field: { fieldPath: 'publishAt' }, direction: 'DESCENDING' }], limit: 20 } };
    return fetch('https://firestore.googleapis.com/v1/projects/goalzone-40333/databases/(default)/documents:runQuery',
      { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(q) })
      .then(function (r) { return r.ok ? r.json() : []; })
      .then(function (rows) {
        var now = Date.now();
        return (rows || []).filter(function (r) { return r.document; }).map(function (r) {
          var f = r.document.fields || {}, v = function (k) { var x = f[k] || {}; return x.stringValue || x.timestampValue || ''; };
          return { id: 'manual-' + r.document.name.split('/').pop(), manual: true,
            manualId: r.document.name.split('/').pop(), title: v('title'),
            excerpt: String(v('body') || '').slice(0, 110), category: v('category') || 'arab',
            publishedAt: v('publishAt'), imageData: v('imageData') };
        }).filter(function (i) { return i.title && new Date(i.publishedAt).getTime() <= now; });
      }).catch(function () { return []; });
  }
  function load() {
    if (!cache) cache = Promise.all([
      fetch(base + 'data/news.json', { cache: 'no-cache' }).then(function (r) { return r.json(); }),
      loadManual()
    ]).then(function (parts) {
      var data = parts[0] || {};
      data.items = (parts[1] || []).concat(data.items || []);
      return data;
    });
    return cache;
  }

  /* ===== الرئيسية: عاجل، مباريات اليوم، آخر الأخبار، مصر، السعودية، عربي، أوروبا، ثم البانرات/المراكز ===== */
  function orderHome() {
    var box = document.getElementById('homeNews');
    if (!box || box.dataset.gzOrdered) return;
    var panel = box.closest('.panel') || box.parentElement;
    var app = document.getElementById('app');
    if (!app || !panel) return;
    box.dataset.gzOrdered = '1';
    // نقل لوحة الأخبار بعد مباريات اليوم مباشرة (قبل الترتيب والترددات)
    var ticker = document.getElementById('tickerBox');
    if (ticker && panel.parentElement === app) ticker.after(panel);
    // بانرا حصاد وبوكسينج داي بعد الأخبار (قسم فيديو/تقارير)
    ['hasad-2026/', 'boxing-day-2026/'].forEach(function (h) {
      var a = app.querySelector('a[href="' + h + '"]');
      if (a && a.parentElement === app) panel.after(a);
    });
    load().then(function (data) {
      var parts = split(data.items);
      var real = parts.real, used = {};
      function take(list, n) {
        var out = [];
        list.forEach(function (i) { if (out.length < n && !used[i.id]) { used[i.id] = 1; out.push(i); } });
        return out;
      }
      var manual = take(real.filter(function (i) { return i.manual; }), 4);
      var lead = take(real, 1);
      var latest = take(real, 4);
      var html = '';
      if (manual.length) html += '<div class="gz-order-sec"><h3>من تحرير الموقع</h3><div class="gz-order-grid">' + manual.map(function (i) { return card(i, ''); }).join('') + '</div></div>';
      if (lead.length) html += '<div class="gz-order-sec gz-lead-sec"><div class="gz-order-grid">' + card(lead[0], '', true) + '</div></div>';
      if (latest.length) html += '<div class="gz-order-sec"><h3>آخر الأخبار</h3><div class="gz-order-grid">' + latest.map(function (i) { return card(i, ''); }).join('') + '</div></div>';
      [['egypt', 'أخبار مصر'], ['saudi', 'أخبار السعودية'], ['arab', 'أخبار عربية'], ['europe', 'أخبار أوروبا']].forEach(function (c) {
        var list = take(real.filter(function (i) { return i.category === c[0]; }), 2);
        if (list.length) html += '<div class="gz-order-sec"><h3>' + c[1] + '</h3><div class="gz-order-grid">' + list.map(function (i) { return card(i, ''); }).join('') + '</div></div>';
      });
      var auto = parts.auto.slice(0, 4);
      if (auto.length) html += '<div class="gz-order-sec"><h3>مواعيد ونتائج وترتيب</h3>' +
        '<p class="gz-order-note">مقالات مولّدة آليًا من بيانات مباريات الموقع الحالية، منفصلة عن الأخبار.</p>' +
        auto.map(function (i) { return autoRow(i, ''); }).join('') + '</div>';
      if (html) box.innerHTML = html;
    }).catch(function () { /* تبقى قائمة الموقع الأصلية */ });
  }

  /* ===== صفحة الأخبار: فلاتر واضحة + فصل المولّد + إخفاء لقطة مكررة ===== */
  function orderNewsPage() {
    var box = document.getElementById('liveNews');
    var chips = document.getElementById('newsChips');
    if (!box || !chips || box.dataset.gzOrdered) return;
    box.dataset.gzOrdered = '1';
    if (!chips.querySelector('[data-cat="auto"]')) {
      var b = document.createElement('button');
      b.className = 'chip'; b.dataset.cat = 'auto'; b.textContent = 'مواعيد ونتائج';
      chips.appendChild(b);
    }
    var staticBox = document.getElementById('staticNews');
    load().then(function (data) {
      var parts = split(data.items);
      if (staticBox) { // لقطة SEO تكرر نفس العناوين تحت القائمة الحية
        staticBox.style.display = 'none';
        var head = staticBox.previousElementSibling;
        if (head && /أحدث عناوين/.test(head.textContent)) head.style.display = 'none';
      }
      function render(cat) {
        var q = ((document.getElementById('newsSearch') || {}).value || '').trim();
        function match(i) { return !q || (i.title + ' ' + (i.excerpt || '')).indexOf(q) !== -1; }
        var html = '';
        if (cat === 'auto') {
          var auto = parts.auto.filter(match).slice(0, 20);
          html = '<div class="gz-order-sec" style="grid-column:1/-1"><h3>مواعيد ونتائج وترتيب</h3>' +
            '<p class="gz-order-note">مقالات مولّدة آليًا من بيانات مباريات الموقع الحالية، منفصلة عن الأخبار الحقيقية.</p>' +
            (auto.length ? auto.map(function (i) { return autoRow(i, '../'); }).join('') : '<p class="gz-order-note">لا توجد مقالات مواعيد ونتائج حاليًا.</p>') + '</div>';
        } else {
          var real = parts.real.filter(function (i) {
            return (cat === 'all' || i.category === cat || (cat === 'arab' && (i.category === 'egypt' || i.category === 'saudi'))) && match(i);
          });
          var manual = (cat === 'all' && !q) ? real.filter(function (i) { return i.manual; }).slice(0, 4) : [];
          if (manual.length) { var mids = {}; manual.forEach(function (i) { mids[i.id] = 1; }); real = real.filter(function (i) { return !mids[i.id]; }); }
          var lead = real.slice(0, 1), rest = real.slice(1, 21);
          if (manual.length) html += '<div class="gz-order-sec" style="grid-column:1/-1"><h3>من تحرير الموقع</h3><div class="gz-order-grid">' + manual.map(function (i) { return card(i, '../'); }).join('') + '</div></div>';
          if (lead.length) html += '<div class="gz-order-sec" style="grid-column:1/-1"><h3>الخبر الرئيسي</h3><div class="gz-order-grid">' + card(lead[0], '../', true) + '</div></div>';
          if (rest.length) html += '<div class="gz-order-sec" style="grid-column:1/-1"><h3>آخر الأخبار</h3><div class="gz-order-grid">' + rest.map(function (i) { return card(i, '../'); }).join('') + '</div></div>';
          if (!real.length) html = '<div class="article-card"><p>لا توجد أخبار في هذا التصنيف حاليًا.</p></div>';
          if (cat === 'all' && !q && parts.auto.length) {
            html += '<div class="gz-order-sec" style="grid-column:1/-1"><h3>مواعيد ونتائج وترتيب</h3>' +
              '<p class="gz-order-note">مقالات مولّدة آليًا من بيانات مباريات الموقع الحالية، منفصلة عن الأخبار.</p>' +
              parts.auto.slice(0, 6).map(function (i) { return autoRow(i, '../'); }).join('') + '</div>';
          }
        }
        box.innerHTML = html;
      }
      var active = 'all';
      chips.addEventListener('click', function (e) {
        var btn = e.target.closest('.chip'); if (!btn) return;
        active = btn.dataset.cat;
        chips.querySelectorAll('.chip').forEach(function (c) { c.classList.toggle('active', c === btn); });
        render(active);
      }, true);
      var search = document.getElementById('newsSearch');
      if (search) search.addEventListener('input', function () { render(active); });
      render('all');
    }).catch(function () { /* تبقى قائمة الصفحة الأصلية */ });
  }

  function run() { orderHome(); orderNewsPage(); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', run); else run();
  new MutationObserver(function () { run(); }).observe(document.documentElement, { childList: true, subtree: true });

  // للاختبار فقط
  window.__gzNewsOrderTest = { split: split, isAuto: isAuto, dedupe: dedupe };
})();
