const CACHE_VERSION = 'v8';
const FAV_CACHE = 'goalzone-favorites'; // لا يُحذف عند التفعيل: فيه مفضلة المستخدم لفلترة الإشعارات
const CACHE_NAME = `goalzone-${CACHE_VERSION}`;
const SHELL_FILES = ['./', './index.html', './manifest.json'];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(SHELL_FILES))
  );
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME && k !== FAV_CACHE).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener('fetch', (event) => {
  const req = event.request;

  // لا نتدخل في طلبات الـ API — دايماً لايف من السيرفر
  if (req.url.includes('workers.dev')) return;

  // ملفات البيانات المولّدة (أخبار/مباريات): الشبكة أولًا حتى يصل التحديث التلقائي
  if (req.url.includes('/data/') && req.url.endsWith('.json')) {
    event.respondWith(fetch(req).catch(() => caches.match(req)));
    return;
  }

  // الصفحات (HTML): نجيبها لايف من السيرفر أولاً عشان أي تحديث يظهر فورًا.
  // لو مفيش نت (أوفلاين)، نرجع لآخر نسخة متخزنة كحل احتياطي فقط.
  const isHTML = req.mode === 'navigate' || (req.headers.get('accept') || '').includes('text/html');
  if (isHTML) {
    event.respondWith(
      fetch(req)
        .then((res) => {
          const resClone = res.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(req, resClone));
          return res;
        })
        .catch(() =>
          caches.match(req).then((cached) => cached || caches.match('./index.html'))
        )
    );
    return;
  }

  // باقي الملفات (صور، خطوط، JS خارجي..): كاش أولاً، وأسرع في التحميل
  event.respondWith(
    caches.match(req).then((cached) => cached || fetch(req))
  );
});

// ===== Firebase Cloud Messaging (نفس عامل الخدمة، نطاق واحد) =====
// كان فيه عاملان بنفس النطاق (sw.js وfirebase-messaging-sw.js) بيبدّلوا
// بعض مع كل زيارة، فاشتراك الإشعارات كان بيموت بعد إعادة فتح الموقع.
importScripts('https://www.gstatic.com/firebasejs/10.14.1/firebase-app-compat.js');
importScripts('https://www.gstatic.com/firebasejs/10.14.1/firebase-messaging-compat.js');
firebase.initializeApp({
  apiKey: 'AIzaSyCPpMhIrWCaItJD7GHZOLq1mUYD1Hm3mEY',
  authDomain: 'goalzone-40333.firebaseapp.com',
  projectId: 'goalzone-40333',
  storageBucket: 'goalzone-40333.firebasestorage.app',
  messagingSenderId: '594107113928',
  appId: '1:594107113928:web:12a50def1f6ef7ccb960fd'
});
const messaging = firebase.messaging();
// فلترة إشعارات المباريات حسب الفرق المفضلة: الصفحة تنسخ المفضلة إلى
// Cache (extras.js) لأن عامل الخدمة لا يقرأ localStorage. من ليس لديه
// مفضلة يصله الكل كما كان، وإشعارات الأخبار لا تُفلتر أبدًا.
const GZ_TEAM_ALIASES = [
  ['x1577','1029','al ahly','الأهلي'], ['x1040','1040','zamalek','zamalek sc','الزمالك'],
  ['x2932','2932','al hilal','al-hilal','الهلال'], ['x2939','2939','al nassr','al-nassr','النصر'],
  ['x2938','2938','al ittihad','al-ittihad','الاتحاد'],
  ['86','real madrid','real madrid cf','ريال مدريد'], ['81','fc barcelona','barça','barcelona','برشلونة'],
  ['64','liverpool','liverpool fc','ليفربول'], ['65','manchester city','manchester city fc','man city','مانشستر سيتي'],
  ['57','arsenal','arsenal fc','أرسنال']
];
function gzCanon(value) {
  const v = String(value == null ? '' : value).trim().toLowerCase();
  if (!v) return '';
  for (const group of GZ_TEAM_ALIASES) if (group.includes(v)) return group[0];
  return v;
}
async function gzShouldShow(data) {
  if (!data || data.kind !== 'match') return true; // أخبار/تجريبي/قديم: كما كان
  try {
    const cache = await caches.open(FAV_CACHE);
    const res = await cache.match('/__gz_favorites.json');
    if (!res) return true;
    const favs = await res.json();
    if (!Array.isArray(favs) || !favs.length) return true;
    const wanted = new Set();
    favs.forEach((t) => { wanted.add(gzCanon(t && t.id)); wanted.add(gzCanon(t && t.name)); });
    wanted.delete('');
    return [data.homeId, data.awayId, data.home, data.away]
      .some((v) => wanted.has(gzCanon(v)));
  } catch (e) { return true; } // عند أي شك نعرض، لا نكسر الإشعارات
}
messaging.onBackgroundMessage(async (payload) => {
  const n = payload.notification || {};
  const data = payload.data || {};
  if (!(await gzShouldShow(data))) return;
  return self.registration.showNotification(data.title || n.title || 'GoalZone | نبض الملاعب', {
    body: data.body || n.body || '',
    icon: 'icon-192.png',
    badge: 'icon-192.png',
    dir: 'rtl',
    lang: 'ar',
    tag: 'goalzone-' + Date.now(),
    renotify: true,
    vibrate: [200, 100, 200],
    data: { url: data.url || './' }
  });
});
self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const url = (event.notification.data && event.notification.data.url) || './';
  event.waitUntil(
    clients.matchAll({ type: 'window', includeUncontrolled: true }).then((list) => {
      for (const client of list) {
        if ('focus' in client) {
          client.navigate(url).catch(() => {});
          return client.focus();
        }
      }
      return clients.openWindow(url);
    })
  );
});
