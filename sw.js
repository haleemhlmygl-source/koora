const CACHE_VERSION = 'v7';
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
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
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
messaging.onBackgroundMessage((payload) => {
  const n = payload.notification || {};
  const data = payload.data || {};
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
