# إشعارات GoalZone — التفعيل

الكود جاهز: زر «فعّل إشعارات الأهداف والنتائج» في الرئيسية (`push.js`)،
واستقبال الإشعارات والموقع مقفول (`firebase-messaging-sw.js`)، وإرسال
تلقائي (`scripts/send_push.py`) عند هدف أو نتيجة نهائية في أي مباراة
(أوروبا + مصر/السعودية/أفريقيا/عربي) أو خبر مهم، بحد 6 إشعارات في
الدورة و20 في اليوم، ومنع تكرار عبر `data/push_state.json`.
التحديث ساعي، فالإشعار يصل عند أول تحديث بعد الحدث.

## خطوات التفعيل مرة واحدة (حساب صاحب الموقع)

1. **مفتاح VAPID العام:** Firebase Console ← مشروع `goalzone-40333` ←
   Project settings ← Cloud Messaging ← Web Push certificates ←
   Generate key pair، وانسخ المفتاح العام في ثابت `VAPID_KEY` في `push.js`.
2. **قواعد Firestore:** أضف لقواعد القائمة (دون حذف قاعدة `users/{uid}`):

   ```
   match /pushTokens/{tokenId} {
     allow create, update: if request.resource.data.keys().hasOnly(['token','createdAt','ua'])
       && request.resource.data.token is string
       && request.resource.data.token.size() > 20
       && request.resource.data.token.size() < 500;
     allow read, delete: if false;
   }
   ```

3. **سر الإرسال:** Firebase Console ← Project settings ← Service accounts ←
   Generate new private key، واحفظ محتوى ملف JSON كاملًا في سر GitHub
   Actions باسم `FIREBASE_SERVICE_ACCOUNT` في مستودع `koora`.
   لا يُكتب هذا السر في الكود ولا يُرسل في الشات أبدًا.
4. **خطوة Workflow:** حدّث `.github/workflows/update-data.yml` بنسخة
   `docs/update-data-workflow.yml` (خطوة إرسال الإشعارات وحفظ
   `data/push_state.json`) من واجهة GitHub إن لم تكن صلاحية Workflows متاحة.
5. **اختبار:** افتح الموقع من الموبايل، دوس «فعّل إشعارات الأهداف
   والنتائج» ووافق، ثم شغّل Workflow يدويًا أو ابعت إشعارًا تجريبيًا من
   Firebase Console ← Messaging لحسابك، وتأكد وصوله والموقع مقفول.
