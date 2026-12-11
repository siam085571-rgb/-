# ArenaX — Full Player & Admin Portal

এই প্রজেক্টে FastAPI backend, PostgreSQL/SQLite database এবং responsive web UI রয়েছে।

## Player pages
- Dashboard ও Tournament listing
- My Registrations
- Manual Payments & Payment History
- Leaderboard / Published Results
- Announcements
- Notifications (read-all)
- Support Chat
- Profile

## Admin control center
- Overview statistics
- User list, role change, account enable/disable
- Tournament create/edit/hide
- Registration status review
- Manual payment settings (open/close submissions, method label, receiver account, instructions)
- Manual payment reference review (approve/reject with admin note)
- Announcements broadcast to player notifications
- Tournament result publishing/deletion
- Support inbox and replies

## Deploy / update on Render
1. ZIP extract করে সব ফাইল GitHub repository-তে পুরোনো project files-এর জায়গায় upload/replace করো।
2. Commit changes করো।
3. Render Web Service → Manual Deploy → Deploy latest commit।
4. Existing Environment Variables (`ADMIN_EMAIL`, `SECRET_KEY`, `DATABASE_URL`) রেখে দাও। নতুন করে database তৈরি বা password rotate করার দরকার নেই।
5. Startup-এ SQLAlchemy `create_all` নতুন tables তৈরি করবে। Existing users/tournaments/registrations delete করা হয় না।
6. `ADMIN_EMAIL`-এ যে email আছে, সেই email দিয়ে sign in করো। আগের account থাকলেও login-এর সময় configured email-কে admin role দেওয়া হবে।

## Manual payment safety
- এটি কোনো integrated payment gateway নয়। Player কেবল transaction/reference ID জমা দেয়; Admin-কে official provider app/statement-এ নিজে যাচাই করে approve/reject করতে হবে।
- Payment PIN, password, OTP, card details কখনো collect বা store করা হয় না।
- Payment submissions default-এ বন্ধ থাকে। Admin → Payment Settings থেকে enable করে method name, authorized receiver account ও instructions সেট করতে হয়।
- Tournament fee থাকলে player-এর guardian/account-holder authorization checkbox বাধ্যতামূলক। বাস্তবে টাকা পাঠানোর আগে অভিভাবকের অনুমতি এবং স্থানীয় আইন/প্ল্যাটফর্মের নিয়ম মেনে চলতে হবে।
- এখানে betting, wagering, cash-out বা stored-value wallet নেই। Prize pool field কেবল event display; prize payment এই starter app-এর বাইরে।

## Important
- Chatটি basic support inbox, realtime websocket chat নয়।
- Notifications app-এর ভিতরের database notifications; browser push notification নয়।
- Admin-দের payment references যাচাই করার আলাদা দায়িত্ব আছে; শুধু transaction ID দেখেই approve করা উচিত নয়।
- HTTPS Render domain ব্যবহার করো এবং `SECRET_KEY` গোপন রাখো।

## Tournament Community + Team System (নতুন)

এই সংস্করণে প্রতিটি Tournament-এর জন্য Admin আলাদাভাবে সর্বোচ্চ Team Member ১–৪ নির্ধারণ করতে পারবেন। নতুন টেবিলগুলো প্রথমবার চালুর সময় SQLAlchemy `create_all` দিয়ে স্বয়ংক্রিয়ভাবে তৈরি হবে; পুরোনো টেবিলের কলাম পরিবর্তন করা হয়নি, তাই বিদ্যমান Tournament/Payment/User ডেটা মুছে ফেলার migration প্রয়োজন নেই।

### Admin
- Tournament Create/Edit থেকে Solo/Duo/Trio/Squad (১–৪ জন) সেট করুন।
- Poster image আপলোড করুন; ব্রাউজারে ছবিটি resize/compress করে ডেটাবেসে রাখা হয়।
- Room ID ও Room Password সেট করুন। এগুলো শুধু approved participant দেখতে পাবে।
- Tournament তালিকা থেকে Notice পাঠান; ওই Tournament-এর approved participant-দের Notification-এ যাবে।
- Teams ট্যাব থেকে টিম ও সদস্যদের তালিকা দেখুন এবং প্রয়োজন হলে Team remove করুন।
- Registrations/Payments থেকে participant approve করুন। Payment approval হলে registration-ও approved হয়।

### Player
- Payment/Registration Admin approve করলে Tournament Community খুলতে পারবে।
- Team size ২–৪ হলে Team তৈরি, নাম নির্ধারণ ও approved participant-কে invite করা যাবে।
- Invite পাওয়া Player Notifications নয়, Tournament Community-এর Team Requests অংশে Accept/Reject করতে পারবে।
- Community-তে Tournament Notice, Room Details এবং Chat থাকবে।

### গুরুত্বপূর্ণ
- Payment এখানে manual reference submission; Admin-কে payment provider-এর official app-এ reference যাচাই করে approve করতে হবে। কোনো PIN, OTP বা password চাইবেন না।
- Chat বর্তমানে refresh/send করলে নতুন মেসেজ লোড হয়; এটি WebSocket live chat নয়।
- Poster-এর জন্য JPG/PNG/WebP image ব্যবহার করুন।
- Render-এ আগের মতোই `pip install -r requirements.txt` এবং `uvicorn app.main:app --host 0.0.0.0 --port $PORT` ব্যবহার করুন। বিদ্যমান `DATABASE_URL`, `SECRET_KEY`, `ADMIN_EMAIL` অপরিবর্তিত রাখুন।
