// GoalZone — تسجيل دخول حقيقي (Firebase Auth) وحفظ الفرق المفضلة (Firestore)
// إعدادات الويب العامة لمشروع Firebase الخاص بالموقع.
import { initializeApp } from 'https://www.gstatic.com/firebasejs/10.14.1/firebase-app.js';
import {
  getAuth, onAuthStateChanged, GoogleAuthProvider, signInWithPopup,
  signInWithEmailAndPassword, createUserWithEmailAndPassword,
  sendPasswordResetEmail, signOut
} from 'https://www.gstatic.com/firebasejs/10.14.1/firebase-auth.js';
import {
  getFirestore, doc, getDoc, setDoc, serverTimestamp
} from 'https://www.gstatic.com/firebasejs/10.14.1/firebase-firestore.js';

const firebaseConfig = {
  apiKey: 'AIzaSyCPpMhIrWCaItJD7GHZOLq1mUYD1Hm3mEY',
  authDomain: 'goalzone-40333.firebaseapp.com',
  projectId: 'goalzone-40333',
  storageBucket: 'goalzone-40333.firebasestorage.app',
  messagingSenderId: '594107113928',
  appId: '1:594107113928:web:12a50def1f6ef7ccb960fd'
};

const app = initializeApp(firebaseConfig);
const auth = getAuth(app);
auth.languageCode = 'ar';
const db = getFirestore(app);

const ERRORS_AR = {
  'auth/invalid-email': 'البريد الإلكتروني غير صحيح، راجعه وحاول تاني.',
  'auth/user-not-found': 'مفيش حساب بالبريد ده. اعمل حساب جديد أو راجع البريد.',
  'auth/wrong-password': 'كلمة المرور غلط، حاول تاني.',
  'auth/invalid-credential': 'البريد أو كلمة المرور غلط، راجعهم وحاول تاني.',
  'auth/email-already-in-use': 'البريد ده مسجل قبل كده، سجّل دخولك بدل إنشاء حساب.',
  'auth/weak-password': 'كلمة المرور ضعيفة، خليها 6 حروف على الأقل.',
  'auth/too-many-requests': 'محاولات كتير، استنى شوية وحاول تاني.',
  'auth/popup-closed-by-user': 'قفلت نافذة الدخول قبل ما تكمل.',
  'auth/popup-blocked': 'المتصفح منع نافذة الدخول، اسمح بالنوافذ المنبثقة وحاول تاني.',
  'auth/network-request-failed': 'مشكلة في الاتصال بالإنترنت، حاول تاني.',
  'auth/unauthorized-domain': 'النطاق ده غير مصرح به لتسجيل الدخول بعد.',
  'auth/operation-not-allowed': 'طريقة الدخول دي غير مفعّلة حاليًا.'
};
const errAr = (e) => ERRORS_AR[e?.code] || 'حصل خطأ، حاول تاني بعد شوية.';

// ===== واجهة: زر الترويسة + نافذة الدخول =====
const headerIcons = document.querySelector('.header-icons');
const existingAuthBtn = document.getElementById('authBtn');
const authBtn = existingAuthBtn || document.createElement('button');
authBtn.className = 'auth-btn';
authBtn.id = 'authBtn';
authBtn.type = 'button';
if (!existingAuthBtn) {
  authBtn.innerHTML = '<i class="fa-solid fa-user"></i><span>تسجيل الدخول</span>';
  if (headerIcons) headerIcons.prepend(authBtn);
}
authBtn.removeAttribute('aria-busy');

const modal = document.createElement('div');
modal.className = 'auth-modal';
modal.id = 'authModal';
modal.hidden = true;
modal.innerHTML = `
  <div class="auth-backdrop" data-close></div>
  <div class="auth-card" role="dialog" aria-modal="true" aria-labelledby="authTitle">
    <button class="auth-close" data-close aria-label="إغلاق"><i class="fa-solid fa-xmark"></i></button>
    <div class="auth-logo"><i class="fa-solid fa-futbol"></i></div>
    <h2 id="authTitle">أهلًا بيك في GoalZone</h2>
    <p class="auth-sub" id="authSub">سجّل دخولك عشان تحفظ فرقك المفضلة وتلاقيها على أي جهاز.</p>
    <button class="auth-google" id="authGoogle" type="button">
      <i class="fa-brands fa-google"></i> الدخول بحساب جوجل
    </button>
    <div class="auth-or"><span>أو بالبريد الإلكتروني</span></div>
    <form id="authForm" novalidate>
      <input type="email" id="authEmail" placeholder="البريد الإلكتروني" autocomplete="email" required>
      <input type="password" id="authPassword" placeholder="كلمة المرور" autocomplete="current-password" required>
      <p class="auth-error" id="authError" hidden></p>
      <button class="auth-submit" id="authSubmit" type="submit">تسجيل الدخول</button>
    </form>
    <div class="auth-links">
      <button type="button" id="authToggle">معندكش حساب؟ اعمل حساب جديد</button>
      <button type="button" id="authReset">نسيت كلمة المرور؟</button>
    </div>
  </div>`;
document.body.appendChild(modal);

const $ = (id) => document.getElementById(id);
let mode = 'login'; // login | signup

function showError(msg) {
  const box = $('authError');
  box.textContent = msg || '';
  box.hidden = !msg;
}
function setBusy(busy) {
  $('authSubmit').disabled = busy;
  $('authGoogle').disabled = busy;
  $('authSubmit').textContent = busy ? 'جاري التنفيذ…' : (mode === 'login' ? 'تسجيل الدخول' : 'إنشاء الحساب');
}
function openLogin(message) {
  if (message) $('authSub').textContent = message;
  showError('');
  modal.hidden = false;
  document.body.style.overflow = 'hidden';
  setTimeout(() => $('authEmail').focus(), 50);
}
function closeLogin() {
  modal.hidden = true;
  document.body.style.overflow = '';
}
modal.addEventListener('click', (e) => { if (e.target.closest('[data-close]')) closeLogin(); });
document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !modal.hidden) closeLogin(); });

$('authToggle').addEventListener('click', () => {
  mode = mode === 'login' ? 'signup' : 'login';
  $('authToggle').textContent = mode === 'login' ? 'معندكش حساب؟ اعمل حساب جديد' : 'عندك حساب؟ سجّل دخولك';
  $('authPassword').autocomplete = mode === 'login' ? 'current-password' : 'new-password';
  showError('');
  setBusy(false);
});

$('authGoogle').addEventListener('click', async () => {
  showError(''); setBusy(true);
  try {
    await signInWithPopup(auth, new GoogleAuthProvider());
    closeLogin();
  } catch (e) {
    showError(errAr(e));
  } finally { setBusy(false); }
});

$('authForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  const email = $('authEmail').value.trim();
  const password = $('authPassword').value;
  if (!email || !password) { showError('اكتب البريد الإلكتروني وكلمة المرور.'); return; }
  showError(''); setBusy(true);
  try {
    if (mode === 'login') await signInWithEmailAndPassword(auth, email, password);
    else await createUserWithEmailAndPassword(auth, email, password);
    closeLogin();
  } catch (err) {
    showError(errAr(err));
  } finally { setBusy(false); }
});

$('authReset').addEventListener('click', async () => {
  const email = $('authEmail').value.trim();
  if (!email) { showError('اكتب بريدك الإلكتروني الأول عشان نبعتلك رابط تغيير كلمة المرور.'); return; }
  try {
    await sendPasswordResetEmail(auth, email);
    showError('بعتنا رابط تغيير كلمة المرور على بريدك، افتحه وكمل من هناك.');
  } catch (e) { showError(errAr(e)); }
});

// ===== المفضلة في Firestore: users/{uid}.favorites =====
function localFavorites() {
  try { return JSON.parse(localStorage.getItem('gz_following') || '[]'); } catch (e) { return []; }
}
function setLocalFavorites(list) {
  localStorage.setItem('gz_following', JSON.stringify(list));
  window.dispatchEvent(new CustomEvent('gz-favorites-changed'));
}
let saveTimer = null;
function saveFavorites(list) {
  const user = auth.currentUser;
  if (!user) return;
  clearTimeout(saveTimer);
  saveTimer = setTimeout(async () => {
    try {
      await setDoc(doc(db, 'users', user.uid), {
        favorites: list,
        email: user.email || '',
        updatedAt: serverTimestamp()
      }, { merge: true });
    } catch (e) { console.error('تعذر حفظ المفضلة', e); }
  }, 400);
}

async function syncFavorites(user) {
  try {
    const snap = await getDoc(doc(db, 'users', user.uid));
    const remote = snap.exists() && Array.isArray(snap.data().favorites) ? snap.data().favorites : [];
    const merged = new Map();
    [...remote, ...localFavorites()].forEach(t => { if (t && t.id != null) merged.set(String(t.id), t); });
    const list = Array.from(merged.values());
    setLocalFavorites(list);
    saveFavorites(list);
  } catch (e) { console.error('تعذر استرجاع المفضلة', e); }
}

function renderAuthButton(user) {
  if (user) {
    const name = user.displayName || user.email || 'حسابي';
    authBtn.innerHTML = `<i class="fa-solid fa-circle-user"></i><span class="auth-name">${name.replace(/[<>&"]/g, '')}</span><i class="fa-solid fa-right-from-bracket" title="تسجيل الخروج"></i>`;
    authBtn.title = 'تسجيل الخروج';
    authBtn.setAttribute('aria-label', 'تسجيل الخروج');
  } else {
    authBtn.innerHTML = '<i class="fa-solid fa-user"></i><span>تسجيل الدخول</span>';
    authBtn.title = 'تسجيل الدخول';
    authBtn.setAttribute('aria-label', 'تسجيل الدخول');
  }
}

authBtn.addEventListener('click', async () => {
  if (auth.currentUser) {
    if (confirm('تسجّل خروجك من GoalZone؟ فرقك المفضلة هتفضل محفوظة في حسابك.')) {
      await signOut(auth);
    }
  } else {
    openLogin();
  }
});

window.GZAuth = {
  user: null,
  openLogin,
  closeLogin,
  saveFavorites,
  requireLogin(message) {
    if (auth.currentUser) return true;
    openLogin(message || 'سجّل دخولك عشان تحفظ فرقك المفضلة وتلاقيها على أي جهاز.');
    return false;
  }
};

onAuthStateChanged(auth, async (user) => {
  window.GZAuth.user = user;
  renderAuthButton(user);
  window.dispatchEvent(new CustomEvent('gz-auth-changed', { detail: { user } }));
  if (user) await syncFavorites(user);
});
