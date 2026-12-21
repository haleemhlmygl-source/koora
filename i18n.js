// GoalZone — تبديل لغة الواجهة عربي/English مع حفظ اختيار الزائر.
// يترجم عناصر الواجهة الأساسية؛ أسماء الفرق والمقالات العربية تبقى كما هي.
(function () {
  const DICT = {
    'الرئيسية': 'Home', 'المباريات': 'Matches', 'الأخبار': 'News',
    'الترتيب': 'Standings', 'المفضلة': 'Favorites', 'فرقي المفضلة': 'My Teams',
    'تسجيل الدخول': 'Log in', 'تسجيل الخروج': 'Log out', 'إنشاء حساب': 'Sign up',
    'فعّل إشعارات الأهداف والنتائج': 'Enable goal & result alerts',
    'الإشعارات مفعّلة': 'Alerts on', 'إشعارات GoalZone': 'GoalZone alerts',
    'هدف أو نتيجة أو خبر مهم في أي مباراة، يوصلك على موبايلك حتى والموقع مقفول.':
      'A goal, result or big story from any match, straight to your phone.',
    'دور على فريق...': 'Search for a team...', 'دور على لاعب...': 'Search for a player...',
    'مشاركة': 'Share', 'الوضع الداكن': 'Dark mode', 'الوضع الفاتح': 'Light mode',
    'تفعيل الإشعارات': 'Enable notifications', 'ثبّت GoalZone كتطبيق على موبايلك': 'Install GoalZone as an app',
    'تثبيت': 'Install', 'جاري التحميل…': 'Loading…', 'جاري التحميل': 'Loading',
    'اليوم': 'Today', 'أمس': 'Yesterday', 'غدًا': 'Tomorrow', 'الكل': 'All',
    'أوروبا': 'Europe', 'مصر': 'Egypt', 'السعودية': 'Saudi Arabia',
    'أفريقيا': 'Africa', 'عربي': 'Arab', 'مباشر': 'Live', 'استراحة': 'Half-time',
    'لم تبدأ': 'Not started', 'انتهت': 'Finished', 'مؤجلة': 'Postponed',
    'متوقفة': 'Suspended', 'ملغاة': 'Cancelled',
    'آخر الأخبار': 'Latest news', 'آخر المباريات': 'Latest matches',
    'آخر النتائج': 'Latest results', 'المباريات القادمة': 'Upcoming matches',
    'جدول الترتيب': 'League table', 'الفريق': 'Team', 'القناة': 'Channel',
    'التردد': 'Frequency', 'القمر': 'Satellite', 'الترميز': 'Symbol rate',
    'ترددات القنوات الرياضية': 'Sports channel frequencies',
    'من نحن': 'About us', 'سياسة الخصوصية': 'Privacy policy',
    'اتصل بنا': 'Contact us', 'شروط الاستخدام': 'Terms of use',
    'جميع الحقوق محفوظة': 'All rights reserved',
    'بتوقيت الرياض': 'Riyadh time', 'آخر تحديث': 'Last updated',
    'تعادل': 'Draw', 'فوز': 'Win', 'خسارة': 'Loss',
    'القناة الناقلة غير مؤكدة من المصدر': 'Broadcaster not confirmed',
    'تعذر تحميل المباريات': 'Could not load matches',
    'تعذر تحميل الأخبار الآن': 'Could not load news',
    'تعذر تحميل الترتيب — سنعيد المحاولة عند تحديث الصفحة': 'Could not load standings',
    'المقال غير موجود': 'Article not found',
    'سجّل دخولك عشان تحفظ فرقك المفضلة وتلاقيها على أي جهاز.':
      'Log in to save your favorite teams on any device.',
    'ضيف للمفضلة': 'Add to favorites', 'في المفضلة': 'In favorites',
    'رجوع لكل الفرق': 'Back to teams', 'رجوع للاعبين': 'Back to players',
    'نبض الملاعب': 'Pulse of the Pitch',
    'مباريات وأخبار بتحديث تلقائي': 'Matches & news, auto-updated'
  };
  const originals = new WeakMap();
  let lang = localStorage.getItem('gz_lang') || 'ar';

  function translateNode(node) {
    const text = node.nodeValue;
    if (!text || !text.trim()) return;
    if (!originals.has(node)) originals.set(node, text);
    const orig = originals.get(node);
    if (lang === 'en') {
      const trimmed = orig.trim();
      if (DICT[trimmed]) node.nodeValue = orig.replace(trimmed, DICT[trimmed]);
    } else if (node.nodeValue !== orig) {
      node.nodeValue = orig;
    }
  }
  function translateAttrs(el) {
    ['placeholder', 'title', 'aria-label'].forEach((attr) => {
      const v = el.getAttribute && el.getAttribute(attr);
      if (!v) return;
      const key = 'gzOrig_' + attr;
      if (!el.dataset[key]) el.dataset[key] = v;
      const orig = el.dataset[key];
      el.setAttribute(attr, lang === 'en' && DICT[orig] ? DICT[orig] : orig);
    });
  }
  function apply(root) {
    const walker = document.createTreeWalker(root || document.body, NodeFilter.SHOW_TEXT);
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    nodes.forEach(translateNode);
    (root || document).querySelectorAll('[placeholder],[title],[aria-label]')
      .forEach(translateAttrs);
  }
  function setLang(next) {
    lang = next;
    localStorage.setItem('gz_lang', lang);
    document.documentElement.lang = lang === 'en' ? 'en' : 'ar';
    document.documentElement.dir = lang === 'en' ? 'ltr' : 'rtl';
    const btn = document.getElementById('langBtn');
    if (btn) btn.textContent = lang === 'en' ? 'عربي' : 'EN';
    apply(document.body);
  }

  const icons = document.querySelector('.header-icons');
  if (icons && !document.getElementById('langBtn')) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'icon-btn';
    btn.id = 'langBtn';
    btn.title = 'Language / اللغة';
    btn.setAttribute('aria-label', 'Language / اللغة');
    btn.style.cssText = 'font-weight:900;font-size:.72rem;width:auto;padding:0 10px;border-radius:999px;';
    btn.addEventListener('click', () => setLang(lang === 'en' ? 'ar' : 'en'));
    icons.prepend(btn);
  }
  setLang(lang);
  // ترجمة المحتوى الديناميكي عند إعادة رسم الأقسام
  new MutationObserver((muts) => {
    if (lang !== 'en') return;
    muts.forEach((m) => m.addedNodes.forEach((n) => {
      if (n.nodeType === 1) apply(n);
      else if (n.nodeType === 3) translateNode(n);
    }));
  }).observe(document.body, { childList: true, subtree: true });
})();
