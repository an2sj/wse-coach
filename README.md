# WSE Smart Coach

1. فك الضغط عن الملف في مجلد مستقل.
2. ثبّت المتطلبات:
   `pip install -r requirements.txt`
3. عيّن مفتاح Gemini API:
   - PowerShell: `$env:GEMINI_API_KEY="YOUR_KEY"`
4. شغّل الخادم:
   `uvicorn main:app --reload --port 8000`
5. افتح `http://127.0.0.1:8000` والصق لقطة الشاشة بـ `Ctrl+V`.
