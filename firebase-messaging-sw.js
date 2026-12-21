// GoalZone — Service Worker لاستقبال إشعارات Firebase Cloud Messaging
// والموقع مقفول. الإعدادات العامة فقط، لا أسرار هنا.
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
  self.registration.showNotification(n.title || 'GoalZone | نبض الملاعب', {
    body: n.body || '',
    icon: 'icon-192.png',
    badge: 'icon-192.png',
    dir: 'rtl',
    lang: 'ar',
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
