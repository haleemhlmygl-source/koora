/* GoalZone | Google Analytics 4 (قياس الزوار).
   هذا الملف هو الموضع المشترك الوحيد الذي يصل لكل الصفحات: الصفحات
   الثابتة تحمّله مباشرة، وبقية الصفحات تحمّل extras.js الذي يحمّله
   مرة واحدة. الحارس يضمن تهيئة واحدة فقط في الصفحة، والتحميل async
   غير حاجب، ولا يمس الإعلانات أو تحليلات Cloudflare أو الإشعارات. */
(function () {
  'use strict';
  if (window.__gzGaLoaded) return;
  window.__gzGaLoaded = true;
  var s = document.createElement('script');
  s.async = true;
  s.src = 'https://www.googletagmanager.com/gtag/js?id=G-R0CWXCW8NN';
  document.head.appendChild(s);
  window.dataLayer = window.dataLayer || [];
  function gtag() { window.dataLayer.push(arguments); }
  window.gtag = window.gtag || gtag;
  gtag('js', new Date());
  gtag('config', 'G-R0CWXCW8NN');
})();

/* GoalZone | زر مشاركة شامل لكل الصفحات ووسائل التواصل.
   يعمل وحده دون مكتبات خارجية أو تسجيل دخول.
   على الهاتف يفتح مشاركة النظام الأصلية إن توفرت، وإلا قائمة عربية:
   واتساب، تيليجرام، إكس، فيسبوك، نسخ الرابط. */
(function () {
  'use strict';
  if (window.__gzShareReady) return;
  window.__gzShareReady = true;

  var css = [
    '.gz-share-btn{position:fixed;bottom:calc(92px + env(safe-area-inset-bottom,0px));inset-inline-end:14px;z-index:90;',
    'display:inline-flex;align-items:center;gap:.45rem;padding:.65rem 1.05rem;border:0;border-radius:999px;cursor:pointer;',
    'background:linear-gradient(135deg,#16c784,#0ea5a4);color:#04120c;font:800 15px/1 "Cairo",system-ui,sans-serif;',
    'box-shadow:0 8px 24px rgba(0,0,0,.45);transition:transform .15s ease}',
    '.gz-share-btn:hover{transform:translateY(-2px)}',
    '.gz-share-btn svg{width:18px;height:18px;flex:none}',
    '.gz-share-menu{position:fixed;bottom:calc(148px + env(safe-area-inset-bottom,0px));inset-inline-end:14px;z-index:91;',
    'min-width:220px;padding:.55rem;border-radius:16px;background:#0d1626;color:#eef4ff;',
    'border:1px solid rgba(255,255,255,.14);box-shadow:0 16px 40px rgba(0,0,0,.55);',
    'font:700 15px/1.4 "Cairo",system-ui,sans-serif;display:none}',
    '.gz-share-menu.open{display:block}',
    '.gz-share-menu h3{margin:.25rem .6rem .5rem;font-size:14px;color:#9fb3c8;font-weight:800}',
    '.gz-share-menu a,.gz-share-menu button{display:flex;align-items:center;gap:.6rem;width:100%;box-sizing:border-box;',
    'padding:.6rem .65rem;border:0;border-radius:10px;background:transparent;color:inherit;text-decoration:none;',
    'font:inherit;cursor:pointer;text-align:start}',
    '.gz-share-menu a:hover,.gz-share-menu button:hover{background:rgba(255,255,255,.08)}',
    '.gz-share-dot{width:26px;height:26px;flex:none;border-radius:50%;display:inline-flex;align-items:center;',
    'justify-content:center;font-size:13px;font-weight:900;color:#fff}',
    '.gz-share-toast{position:fixed;bottom:calc(148px + env(safe-area-inset-bottom,0px));inset-inline-end:14px;z-index:92;',
    'padding:.6rem 1rem;border-radius:999px;background:#16c784;color:#04120c;',
    'font:800 14px/1 "Cairo",system-ui,sans-serif;box-shadow:0 8px 24px rgba(0,0,0,.45);display:none}'
  ].join('');
  /* زر أصغر وأسفل الشاشة مع حشو سفلي في كل الصفحات حتى لا يغطي
     آخر المحتوى على الهاتف (صفحة خبر عبد 27 ديسمبر). */
  css += 'body{padding-bottom:120px}.gz-share-btn{bottom:calc(88px + env(safe-area-inset-bottom,0px))!important;width:44px;height:44px;padding:0!important;justify-content:center;border-radius:50%!important;opacity:.96}.gz-share-btn span{display:none}.gz-share-menu,.gz-share-toast{bottom:calc(140px + env(safe-area-inset-bottom,0px))!important}';

  function shareData() {
    return {
      title: (document.title || 'GoalZone | نبض الملاعب').trim(),
      url: window.location.href
    };
  }

  function links() {
    var d = shareData();
    var t = encodeURIComponent(d.title);
    var u = encodeURIComponent(d.url);
    return [
      { label: 'واتساب', color: '#25d366', mark: 'W',
        href: 'https://wa.me/?text=' + encodeURIComponent(d.title + ' ' + d.url) },
      { label: 'تيليجرام', color: '#229ed9', mark: 'T',
        href: 'https://t.me/share/url?url=' + u + '&text=' + t },
      { label: 'إكس (X)', color: '#000000', mark: 'X',
        href: 'https://twitter.com/intent/tweet?text=' + t + '&url=' + u },
      { label: 'فيسبوك', color: '#1877f2', mark: 'f',
        href: 'https://www.facebook.com/sharer/sharer.php?u=' + u }
    ];
  }

  function init() {
    if (!document.body || document.querySelector('.gz-share-btn')) return;
    if (/^\/(index\.html)?$/.test(window.location.pathname)) return; /* الرئيسية: زر المشاركة في الترويسة يكفي، لا عائم يغطي المحتوى */

    var style = document.createElement('style');
    style.textContent = css;
    document.head.appendChild(style);

    var btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'gz-share-btn';
    btn.setAttribute('aria-label', 'مشاركة هذه الصفحة');
    btn.setAttribute('aria-haspopup', 'true');
    btn.innerHTML =
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" ' +
      'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
      '<circle cx="18" cy="5" r="3"></circle><circle cx="6" cy="12" r="3"></circle>' +
      '<circle cx="18" cy="19" r="3"></circle>' +
      '<path d="M8.6 13.5l6.8 4M15.4 6.5l-6.8 4"></path></svg><span>شارك</span>';

    var menu = document.createElement('div');
    menu.className = 'gz-share-menu';
    menu.setAttribute('role', 'menu');
    menu.setAttribute('aria-label', 'خيارات المشاركة');

    var toast = document.createElement('div');
    toast.className = 'gz-share-toast';
    toast.textContent = 'تم نسخ الرابط ✓';

    function closeMenu() { menu.classList.remove('open'); }

    function buildMenu() {
      menu.innerHTML = '<h3>شارك عبر</h3>';
      links().forEach(function (item) {
        var a = document.createElement('a');
        a.href = item.href;
        a.target = '_blank';
        a.rel = 'noopener noreferrer';
        a.setAttribute('role', 'menuitem');
        a.innerHTML = '<span class="gz-share-dot" style="background:' + item.color + '">' +
          item.mark + '</span><span>' + item.label + '</span>';
        a.addEventListener('click', closeMenu);
        menu.appendChild(a);
      });
      var copy = document.createElement('button');
      copy.type = 'button';
      copy.setAttribute('role', 'menuitem');
      copy.innerHTML = '<span class="gz-share-dot" style="background:#475569">⧉</span><span>نسخ الرابط</span>';
      copy.addEventListener('click', function () {
        var url = shareData().url;
        function done() {
          closeMenu();
          toast.style.display = 'block';
          setTimeout(function () { toast.style.display = 'none'; }, 2200);
        }
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(url).then(done).catch(function () { fallback(); });
        } else { fallback(); }
        function fallback() {
          var ta = document.createElement('textarea');
          ta.value = url;
          ta.style.position = 'fixed';
          ta.style.opacity = '0';
          document.body.appendChild(ta);
          ta.select();
          try { document.execCommand('copy'); } catch (e) { /* الرابط ظاهر في شريط العنوان */ }
          ta.remove();
          done();
        }
      });
      menu.appendChild(copy);
    }

    btn.addEventListener('click', function (e) {
      e.stopPropagation();
      var d = shareData();
      if (navigator.share) {
        navigator.share({ title: d.title, text: d.title, url: d.url }).catch(function () {
          /* أغلق المستخدم قائمة النظام؛ لا شيء آخر */
        });
        return;
      }
      if (menu.classList.contains('open')) { closeMenu(); return; }
      buildMenu();
      menu.classList.add('open');
    });

    document.addEventListener('click', function (e) {
      if (!menu.contains(e.target) && e.target !== btn) closeMenu();
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') closeMenu();
    });

    document.body.appendChild(btn);
    document.body.appendChild(menu);
    document.body.appendChild(toast);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
