# ArenaX — Ready-to-run starter project

এই ZIP-এ mockup-এর কাছাকাছি responsive Dashboard UI এবং Python FastAPI backend আছে। Local-এ SQLite দিয়ে চালানো যাবে। Render-এ deploy করার জন্য `render.yaml` ও `Procfile` দেওয়া আছে।

## ১) কম্পিউটার / Termux-এ চালানো

Python 3.10+ লাগবে।

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux / macOS / Termux:
source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

তারপর ব্রাউজারে `http://127.0.0.1:8000` খুলুন। API documentation: `http://127.0.0.1:8000/docs`

Termux-এ Python package install সমস্যা হলে Android-এর বদলে PC/Codespaces ব্যবহার করা সহজ হতে পারে।

## ২) প্রথম Admin তৈরি

1. `.env.example` কপি করে `.env` বানান।
2. `ADMIN_EMAIL`-এ যে ইমেইল দিয়ে প্রথমে account খুলবেন সেটি দিন।
3. `SECRET_KEY`-এ দীর্ঘ random secret দিন।
4. Server restart করুন।
5. ওই ইমেইল দিয়ে website-এ Register করুন। ওই account `admin` role পাবে।

**সতর্কতা:** Admin email public repository-তে প্রকাশ করবেন না। `.env` কখনো GitHub-এ push করবেন না। Admin account-এ শক্তিশালী আলাদা password ব্যবহার করুন।

## ৩) Render-এ deploy

1. ZIP extract করে GitHub repository-তে সব ফাইল upload/push করুন।
2. Render → New → Blueprint নির্বাচন করে repository connect করুন; `render.yaml` ব্যবহার হবে।
3. Render Dashboard-এ `ADMIN_EMAIL` সেট করুন।
4. Production-এর জন্য Render PostgreSQL database তৈরি করে তার Internal Database URL `DATABASE_URL`-এ বসান।
5. `SECRET_KEY` Render-এ generate করুন। `.env` বা secret GitHub-এ দেবেন না।
6. Deploy শেষ হলে Render URL খুলুন।

SQLite স্থানীয় পরীক্ষার জন্য। Render-এর ephemeral filesystem-এ SQLite production data স্থায়ী নাও থাকতে পারে; তাই production-এ PostgreSQL ব্যবহার করুন।

## ৪) বর্তমানে কী কাজ করে

- Responsive dashboard mockup UI
- Backend থেকে tournament list load
- Register / Login (password hashing + JWT)
- Current user profile endpoint
- Tournament registration endpoint
- নিজের registration list endpoint
- Admin role check
- Admin tournament create API
- Admin registration list API
- Admin announcement create API
- API docs at `/docs`

## ৫) এখনো demo / অসম্পূর্ণ

এই starter-এ wallet balance, real-money payment, bKash verification, chat, push notification, leaderboard calculation, tournament result management এবং সব navigation page পূর্ণাঙ্গভাবে তৈরি হয়নি। Dashboard-এর কিছু button placeholder। Payment বা prize distribution চালুর আগে প্রযোজ্য আইন, platform rules, বয়সসংক্রান্ত শর্ত, guardian consent এবং নিরাপত্তা ব্যবস্থা যাচাই করুন। কোনো real payment credential/API key এই ZIP-এ নেই।

## ৬) গুরুত্বপূর্ণ নিরাপত্তা

- Production-এ `SECRET_KEY` অবশ্যই বদলাবেন।
- `CORS_ORIGINS` production-এ আপনার আসল domain-এ সীমাবদ্ধ করুন।
- Admin email ও secret GitHub-এ commit করবেন না।
- Database backup ও HTTPS চালু রাখুন।
- Public deployment-এর আগে rate limiting, email verification, password reset, moderation ও আরও security review যোগ করুন।
