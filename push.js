// GoalZone — إشعارات ويب (Firebase Cloud Messaging) لكل المباريات:
// أهداف، نتائج نهائية، وأخبار مهمة. الاشتراك اختياري بزر واضح.
import { initializeApp } from 'https://www.gstatic.com/firebasejs/10.14.1/firebase-app.js';
import { getMessaging, getToken, onMessage, isSupported }
  from 'https://www.gstatic.com/firebasejs/10.14.1/firebase-messaging.js';
import { getFirestore, doc, setDoc, deleteDoc, serverTimestamp }
  from 'https://www.gstatic.com/firebasejs/10.14.1/firebase-firestore.js';

// إعدادات الويب العامة لنفس مشروع Firebase الخاص بالموقع (ليست أسرارًا).
const firebaseConfig = {
  apiKey: 'AIzaSyCPpMhIrWCaItJD7GHZOLq1mUYD1Hm3mEY',
  authDomain: 'goalzone-40333.firebaseapp.com',
  projectId: 'goalzone-40333',
  storageBucket: 'goalzone-40333.firebasestorage.app',
  messagingSenderId: '594107113928',
  appId: '1:594107113928:web:12a50def1f6ef7ccb960fd'
};

// مفتاح Web Push (VAPID) العام من Firebase Console ← Project settings ←
// Cloud Messaging ← Web Push certificates. يُملأ مرة واحدة عند التفعيل؛
// بدونه يظهر الزر لكن الاشتراك لا يكتمل.
const VAPID_KEY = 'BNoznbbYrCQBS9SmOPPSXAzANsw_x8amCRr2kTlB70RAkhEbfv4BZ4FZv30H9uS1PQXZT8cSqZGImDfhs5YnadM';

const btn = document.getElementById('pushSubscribeBtn');
const bell = document.getElementById('notifBtn');
const note = document.getElementById('pushNote');

function setState(text, done) {
  if (btn) {
    btn.innerHTML = done
      ? '<i class="fa-solid fa-bell"></i> الإشعارات مفعّلة'
      : '<i class="fa-regular fa-bell"></i> فعّل إشعارات الأهداف والنتائج';
    btn.disabled = !!done;
    btn.classList.toggle('push-on', !!done);
  }
  if (bell) bell.classList.toggle('active', !!done);
  if (note && text) note.textContent = text;
}

async function tokenDocId(token) {
  const buf = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(token));
  return [...new Uint8Array(buf)].map(b => b.toString(16).padStart(2, '0')).join('');
}

async function subscribe() {
  if (!('Notification' in window) || !('serviceWorker' in navigator)) {
    setState('متصفحك لا يدعم الإشعارات. جرّب Chrome على الموبايل.', false);
    return;
  }
  if (!VAPID_KEY) {
    setState('الإشعارات بتتجهز دلوقتي وهتتفعل قريب، تابعنا.', false);
    return;
  }
  try {
    if (!(await isSupported())) {
      setState('متصفحك لا يدعم إشعارات الويب.', false);
      return;
    }
    const perm = await Notification.requestPermission();
    if (perm !== 'granted') {
      setState('الإشعارات مقفولة من المتصفح. فعّلها من إعدادات الموقع ثم حاول تاني.', false);
      return;
    }
    const app = initializeApp(firebaseConfig, 'goalzone-push');
    const messaging = getMessaging(app);
    const registration = await navigator.serviceWorker.register('sw.js');
    const token = await getToken(messaging, { vapidKey: VAPID_KEY, serviceWorkerRegistration: registration });
    if (!token) {
      setState('ما قدرناش نكمل الاشتراك، حاول تاني.', false);
      return;
    }
    const db = getFirestore(app);
    await setDoc(doc(db, 'pushTokens', await tokenDocId(token)), {
      token,
      createdAt: serverTimestamp(),
      ua: navigator.userAgent.slice(0, 200)
    }, { merge: true });
    localStorage.setItem('gz_push_token', token);
    onMessage(messaging, (payload) => {
      const n = payload.data || payload.notification || {};
      // فلترة المباريات حسب المفضلة في المقدمة أيضًا (نفس منطق عامل الخدمة):
      // بلا مفضلة يصل الكل، والأخبار لا تُفلتر.
      if (n.kind === 'match') {
        try {
          const favs = JSON.parse(localStorage.getItem('gz_following') || '[]');
          if (Array.isArray(favs) && favs.length) {
            const wanted = new Set();
            favs.forEach(t => { wanted.add(String(t.id).toLowerCase()); wanted.add(String(t.name || '').toLowerCase()); });
            const hit = [n.homeId, n.awayId, n.home, n.away]
              .some(v => v && wanted.has(String(v).toLowerCase()));
            if (!hit) return;
          }
        } catch (e) { /* عند الشك نعرض الإشعار */ }
      }
      // على أندرويد new Notification() لا يعمل؛ العرض لازم يكون من
      // عامل الخدمة نفسه، خصوصًا والموقع مفتوح في المقدمة.
      if (Notification.permission === 'granted') {
        registration.showNotification(n.title || 'GoalZone | نبض الملاعب', {
          body: n.body || '',
          icon: 'icon-192.png',
          badge: 'icon-192.png',
          dir: 'rtl',
          lang: 'ar',
          tag: 'goalzone-' + Date.now(),
          renotify: true,
          vibrate: [200, 100, 200],
          data: { url: n.url || './' }
        }).catch(() => {});
      }
    });
    setState('تمام! هتوصلك إشعارات الأهداف والنتائج والأخبار المهمة. لو اخترت فرقًا مفضلة، إشعارات المباريات هتكون لفرقك بس.', true);
  } catch (e) {
    console.error(e);
    setState('حصل خطأ أثناء تفعيل الإشعارات، حاول تاني.', false);
  }
}

if ('Notification' in window && Notification.permission === 'granted') {
  // تجديد صامت للتوكن مع كل زيارة: بيصلّح اشتراكات قديمة ماتت لما كان
  // فيه عاملا خدمة بيبدّلوا بعض، وبيحدّث التوكن لو اتغيّر.
  setState('إشعارات الأهداف والنتائج والأخبار مفعّلة على الجهاز ده.', true);
  subscribe();
} else {
  setState('', false);
}
if (btn) btn.addEventListener('click', subscribe);
if (bell) bell.addEventListener('click', (e) => { e.stopPropagation(); subscribe(); }, true);
