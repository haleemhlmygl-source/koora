// GoalZone extras: زر تثبيت التطبيق (PWA) + أزرار مشاركة واتساب/تيليجرام
// + مزامنة الفرق المفضلة إلى Cache يقرأه عامل الخدمة لفلترة إشعارات
// المباريات حسب المفضلة + تحليلات زوار اختيارية (معطّلة حتى يُملأ التوكن).
(function () {
  'use strict';
  var scriptEl = document.currentScript;
  var base = scriptEl && scriptEl.src ? scriptEl.src.replace(/extras\.js.*$/, '') : './';

  // ===== تحليلات الزوار (Cloudflare Web Analytics) =====
  // معطّلة بأمان: لا يُحمَّل أي سكربت تتبع حتى يملأ المالك التوكن من
  // لوحة Cloudflare ← Web Analytics ← إضافة موقع nabdkoora.pages.dev
  // ثم نسخ قيمة token من مقتطف القياس ولصقها هنا بين علامتي التنصيص.
  var CF_ANALYTICS_TOKEN = '63bc2e19acdc447fab947c504ae5a6b2';
  if (CF_ANALYTICS_TOKEN) {
    var beacon = document.createElement('script');
    beacon.defer = true;
    beacon.src = 'https://static.cloudflareinsights.com/beacon.min.js';
    beacon.setAttribute('data-cf-beacon', JSON.stringify({ token: CF_ANALYTICS_TOKEN }));
    document.head.appendChild(beacon);
  }

  // ===== مزامنة المفضلة لعامل الخدمة =====
  // عامل الخدمة لا يقرأ localStorage، فتُنسخ المفضلة إلى Cache Storage.
  var lastFavJson = null;
  function syncFavorites() {
    try {
      var raw = localStorage.getItem('gz_following') || '[]';
      if (raw === lastFavJson) return;
      lastFavJson = raw;
      if (!('caches' in window)) return;
      var list = [];
      try { list = JSON.parse(raw) || []; } catch (e) { list = []; }
      caches.open('goalzone-favorites').then(function (cache) {
        return cache.put('/__gz_favorites.json', new Response(JSON.stringify(list), {
          headers: { 'Content-Type': 'application/json' }
        }));
      }).catch(function () {});
    } catch (e) { /* المفضلة اختيارية، لا نكسر الصفحة */ }
  }
  syncFavorites();
  window.addEventListener('gz-favorites-changed', syncFavorites);
  // زر النجمة في الرئيسية يغيّر localStorage دون حدث، فنتحقق دوريًا بخفة.
  setInterval(syncFavorites, 4000);
  window.GZExtras = { syncFavorites: syncFavorites };

  // تسجيل عامل الخدمة من أي صفحة (يلزم لقابلية التثبيت خارج الرئيسية).
  if ('serviceWorker' in navigator) {
    window.addEventListener('load', function () {
      navigator.serviceWorker.register(new URL('sw.js', base).href).catch(function () {});
    });
  }

  // ===== أزرار مشاركة واتساب / تيليجرام =====
  function addShareRow() {
    if (document.querySelector('.gz-share-row')) return;
    var footer = document.querySelector('footer');
    if (!footer) return;
    var title = document.title.replace(/\s*\|\s*GoalZone.*$/, '');
    var url = location.href.split('#')[0];
    var text = encodeURIComponent(title + ' | GoalZone نبض الملاعب');
    var row = document.createElement('div');
    row.className = 'gz-share-row';
    row.style.cssText = 'display:flex;gap:.5rem;flex-wrap:wrap;justify-content:center;align-items:center;margin:1.2rem auto;max-width:820px;padding:0 1rem;font-family:Cairo,system-ui,sans-serif';
    var chip = 'background:#182640;border:1px solid rgba(148,175,220,.28);color:#eef3ff;border-radius:999px;padding:.35rem 1rem;font-weight:800;font-size:.85rem;text-decoration:none';
    row.innerHTML = '<span style="font-weight:900;color:#eef3ff">شارك الصفحة:</span>' +
      '<a style="' + chip + '" target="_blank" rel="noopener" href="https://wa.me/?text=' + text + '%20' + encodeURIComponent(url) + '">واتساب</a>' +
      '<a style="' + chip + '" target="_blank" rel="noopener" href="https://t.me/share/url?url=' + encodeURIComponent(url) + '&text=' + text + '">تيليجرام</a>';
    footer.parentNode.insertBefore(row, footer);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', addShareRow);
  else addShareRow();

  // ===== زر «ثبّت التطبيق» =====
  // الرئيسية فيها بانر تثبيت خاص بها؛ هنا نضيف الزر لباقي الصفحات فقط،
  // ويظهر فقط عندما يعرض المتصفح التثبيت فعلًا (beforeinstallprompt)،
  // ويختفي إن كان التطبيق مثبّتًا أو يعمل بوضع standalone.
  var installed = window.matchMedia && window.matchMedia('(display-mode: standalone)').matches;
  if (installed || document.getElementById('installBanner')) return;
  var deferred = null;
  var btn = document.createElement('button');
  btn.type = 'button';
  btn.id = 'gzInstallBtn';
  btn.textContent = '📱 ثبّت تطبيق GoalZone';
  btn.style.cssText = 'display:none;position:fixed;bottom:92px;inset-inline-start:14px;z-index:80;' +
    'background:linear-gradient(145deg,#2ee66b,#12c98a);border:none;color:#04140a;' +
    'font-family:Cairo,system-ui,sans-serif;font-weight:900;font-size:.85rem;' +
    'padding:10px 16px;border-radius:999px;cursor:pointer;box-shadow:0 8px 24px rgba(0,0,0,.4)';
  document.body.appendChild(btn);
  window.addEventListener('beforeinstallprompt', function (e) {
    e.preventDefault();
    deferred = e;
    btn.style.display = 'block';
  });
  btn.addEventListener('click', function () {
    btn.style.display = 'none';
    if (!deferred) return;
    deferred.prompt();
    deferred.userChoice.then(function () { deferred = null; }).catch(function () { deferred = null; });
  });
  window.addEventListener('appinstalled', function () {
    btn.style.display = 'none';
    deferred = null;
  });
})();


/* زر مشاركة شامل: يحمّل assets/share.js مرة واحدة في كل صفحة تضم extras.js
   (الرئيسية، الأخبار ومقالاتها المولّدة، الفرق، الفيديوهات، المنصات الرسمية). */
(function () {
  if (window.__gzShareLoading) return;
  window.__gzShareLoading = true;
  var s = document.createElement('script');
  var cur = document.currentScript && document.currentScript.src;
  s.src = cur ? cur.replace(/extras\.js(\?.*)?$/, 'assets/share.js') : 'assets/share.js';
  s.defer = true;
  document.head.appendChild(s);
})();

/* GoalZone Plus */
(function(){if(window.__gzPlusLoading)return;window.__gzPlusLoading=true;var s=document.createElement('script');var cur=document.currentScript&&document.currentScript.src;s.src=cur?cur.replace(/extras\.js(\?.*)?$/,'assets/gz-plus.js?v=20261228e'):'assets/gz-plus.js';s.defer=true;document.head.appendChild(s)})();

/* GoalZone: ترتيب الأخبار */
(function(){if(window.__gzNewsOrderLoading)return;window.__gzNewsOrderLoading=true;var s=document.createElement('script');var cur=document.currentScript&&document.currentScript.src;s.src=cur?cur.replace(/extras\.js(\?.*)?$/,'assets/news-order.js?v=20261228i'):'assets/news-order.js?v=20261228i';s.defer=true;document.head.appendChild(s)})();
