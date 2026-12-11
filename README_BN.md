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
