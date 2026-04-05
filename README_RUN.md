# GesCom – تشغيل المشروع (Windows)

## 1) افتح PowerShell داخل مجلد المشروع

لازم تكون داخل المجلد اللي فيه **manage.py**.

مثال (حسب مكان ملفك):
```powershell
cd C:\Users\zeine\GesCom\GesCom
```
ثم تأكد:
```powershell
dir manage.py
```

## 2) تفعيل البيئة الافتراضية (اختياري)
إذا عندك venv:
```powershell
.\venv\Scripts\activate
```

## 3) تثبيت المتطلبات
```powershell
pip install -r requirements.txt
```
(إذا ما عندك requirements.txt ثبت Django و psycopg2 حسب إعداداتك)

## 4) تشغيل migrations (مهم جدًا بعد التحديث)
```powershell
python manage.py makemigrations
python manage.py migrate
```

> التحديث الحالي أضاف علاقة بين **Facture** و **Commande** لكي تصير الفاتورة تلقائية.

## 5) تشغيل السيرفر
```powershell
python manage.py runserver
```

## أين أجد الفواتير؟
- عند تأكيد الطلبية (statut: confirmée) يتم إنشاء **Facture** تلقائيًا.
- المحاسب يجدها في: **Factures**.
- وفي تفاصيل الطلبية ستظهر خانة **Facture**.
