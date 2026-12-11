import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import create_engine, String, Integer, DateTime, Boolean, ForeignKey, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker, Session
from werkzeug.security import generate_password_hash, check_password_hash
from jose import jwt, JWTError

BASE_DIR = Path(__file__).resolve().parent
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./arenax.db")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg://", 1)
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

SECRET_KEY = os.getenv("SECRET_KEY", "CHANGE_THIS_SECRET_BEFORE_DEPLOYING_please")
ALGORITHM = "HS256"
TOKEN_HOURS = int(os.getenv("TOKEN_HOURS", "24"))
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "").strip().lower()

class Base(DeclarativeBase): pass

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    display_name: Mapped[str] = mapped_column(String(80))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="user")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class Tournament(Base):
    __tablename__ = "tournaments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(120))
    game: Mapped[str] = mapped_column(String(60))
    mode: Mapped[str] = mapped_column(String(40), default="Solo")
    date_label: Mapped[str] = mapped_column(String(60))
    entry_fee: Mapped[int] = mapped_column(Integer, default=0)
    prize_pool: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(30), default="upcoming")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

class Registration(Base):
    __tablename__ = "registrations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    tournament_id: Mapped[int] = mapped_column(ForeignKey("tournaments.id"))
    status: Mapped[str] = mapped_column(String(30), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class Announcement(Base):
    __tablename__ = "announcements"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(140))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(140))
    body: Mapped[str] = mapped_column(Text)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    tournament_id: Mapped[int] = mapped_column(ForeignKey("tournaments.id"), index=True)
    amount: Mapped[int] = mapped_column(Integer)
    method: Mapped[str] = mapped_column(String(40))
    sender_account: Mapped[str] = mapped_column(String(40), default="")
    transaction_id: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    admin_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

class SupportMessage(Base):
    __tablename__ = "support_messages"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    sender_role: Mapped[str] = mapped_column(String(20), default="user")
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class SiteSetting(Base):
    __tablename__ = "site_settings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    value: Mapped[str] = mapped_column(Text, default="")

class TournamentResult(Base):
    __tablename__ = "tournament_results"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tournament_id: Mapped[int] = mapped_column(ForeignKey("tournaments.id"), index=True)
    player_name: Mapped[str] = mapped_column(String(80))
    placement: Mapped[int] = mapped_column(Integer)
    points: Mapped[int] = mapped_column(Integer, default=0)
    note: Mapped[str] = mapped_column(String(250), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

Base.metadata.create_all(bind=engine)

def get_db():
    db = SessionLocal()
    try: yield db
    finally: db.close()

security = HTTPBearer(auto_error=False)

def create_token(user: User):
    payload = {"sub": str(user.id), "role": user.role,
               "exp": datetime.now(timezone.utc) + timedelta(hours=TOKEN_HOURS)}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

def current_user(credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
                 db: Session = Depends(get_db)):
    if not credentials:
        raise HTTPException(status_code=401, detail="Please sign in.")
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload.get("sub", "0"))
    except (JWTError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid or expired session.")
    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Account unavailable.")
    return user

def admin_user(user: User = Depends(current_user)):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required.")
    return user

class RegisterIn(BaseModel):
    display_name: str = Field(min_length=2, max_length=80)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

class TournamentIn(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    game: str = Field(min_length=2, max_length=60)
    mode: str = Field(default="Solo", max_length=40)
    date_label: str = Field(min_length=3, max_length=60)
    entry_fee: int = Field(default=0, ge=0, le=100000)
    prize_pool: int = Field(default=0, ge=0, le=100000000)
    status: str = Field(default="upcoming", pattern="^(upcoming|live|completed|cancelled)$")

class AnnouncementIn(BaseModel):
    title: str = Field(min_length=3, max_length=140)
    body: str = Field(min_length=1, max_length=3000)

class UserAdminUpdate(BaseModel):
    is_active: Optional[bool] = None
    role: Optional[str] = Field(default=None, pattern="^(user|admin)$")

class RegistrationAdminUpdate(BaseModel):
    status: str = Field(pattern="^(pending|approved|rejected|completed)$")

class PaymentIn(BaseModel):
    tournament_id: int
    method: str = Field(min_length=2, max_length=40)
    sender_account: str = Field(default="", max_length=40)
    transaction_id: str = Field(min_length=5, max_length=120)
    guardian_authorized: bool

class PaymentReview(BaseModel):
    status: str = Field(pattern="^(approved|rejected)$")
    admin_note: str = Field(default="", max_length=500)

class PaymentSettingsIn(BaseModel):
    enabled: bool
    method_name: str = Field(min_length=2, max_length=40)
    receiver_account: str = Field(default="", max_length=40)
    instructions: str = Field(min_length=5, max_length=1000)

class SupportIn(BaseModel):
    body: str = Field(min_length=1, max_length=2000)

class ResultIn(BaseModel):
    tournament_id: int
    player_name: str = Field(min_length=2, max_length=80)
    placement: int = Field(ge=1, le=1000)
    points: int = Field(default=0, ge=0, le=100000)
    note: str = Field(default="", max_length=250)

class ProfileUpdate(BaseModel):
    display_name: str = Field(min_length=2, max_length=80)

app = FastAPI(title="ArenaX API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=os.getenv("CORS_ORIGINS", "*").split(","),
                   allow_credentials=False, allow_methods=["*"], allow_headers=["*"])
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

@app.get("/")
def home(): return FileResponse(BASE_DIR / "static" / "index.html")

@app.get("/health")
def health(): return {"status": "ok"}

@app.post("/api/auth/register")
def register(data: RegisterIn, db: Session = Depends(get_db)):
    email = data.email.lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="This email is already registered.")
    role = "admin" if ADMIN_EMAIL and email == ADMIN_EMAIL else "user"
    user = User(display_name=data.display_name.strip(), email=email,
                password_hash=generate_password_hash(data.password), role=role)
    db.add(user); db.commit(); db.refresh(user)
    return {"access_token": create_token(user), "token_type": "bearer",
            "user": {"id": user.id, "display_name": user.display_name, "email": user.email, "role": user.role}}

@app.post("/api/auth/login")
def login(data: LoginIn, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == data.email.lower()).first()
    if not user or not check_password_hash(user.password_hash, data.password):
        raise HTTPException(status_code=401, detail="Email or password is incorrect.")
    if not user.is_active: raise HTTPException(status_code=403, detail="Account disabled.")
    if ADMIN_EMAIL and user.email == ADMIN_EMAIL and user.role != "admin":
        user.role = "admin"
        db.commit()
        db.refresh(user)
    return {"access_token": create_token(user), "token_type": "bearer",
            "user": {"id": user.id, "display_name": user.display_name, "email": user.email, "role": user.role}}

@app.get("/api/auth/me")
def me(user: User = Depends(current_user)):
    return {"id": user.id, "display_name": user.display_name, "email": user.email, "role": user.role}

@app.get("/api/tournaments")
def tournaments(db: Session = Depends(get_db)):
    rows = db.query(Tournament).filter(Tournament.is_active == True).order_by(Tournament.id).all()
    return [{"id": t.id, "title": t.title, "game": t.game, "mode": t.mode,
             "date_label": t.date_label, "entry_fee": t.entry_fee,
             "entry_fee_label": "Free" if t.entry_fee == 0 else f"৳ {t.entry_fee}",
             "prize_pool": t.prize_pool, "status": t.status} for t in rows]

@app.post("/api/tournaments/{tournament_id}/register")
def register_tournament(tournament_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    tournament = db.get(Tournament, tournament_id)
    if not tournament or not tournament.is_active: raise HTTPException(status_code=404, detail="Tournament not found.")
    existing = db.query(Registration).filter_by(user_id=user.id, tournament_id=tournament_id).first()
    if existing: raise HTTPException(status_code=409, detail="You are already registered.")
    if tournament.entry_fee > 0:
        raise HTTPException(status_code=402, detail="This tournament requires manual payment first. Open Payments to submit your transaction reference.")
    reg = Registration(user_id=user.id, tournament_id=tournament_id)
    db.add(reg); db.flush()
    add_notification(db, user.id, "Registration submitted", f"Your registration for {tournament.title} is waiting for review.")
    db.commit(); db.refresh(reg)
    return {"id": reg.id, "status": reg.status, "message": "Registration request submitted."}

@app.get("/api/registrations")
def my_registrations(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.query(Registration).filter_by(user_id=user.id).order_by(Registration.id.desc()).all()
    result = []
    for r in rows:
        t = db.get(Tournament, r.tournament_id)
        result.append({"id": r.id, "tournament": t.title if t else "Removed tournament", "status": r.status})
    return result

@app.get("/api/announcements")
def announcements(db: Session = Depends(get_db)):
    return [{"id": a.id, "title": a.title, "body": a.body, "created_at": a.created_at.isoformat()}
            for a in db.query(Announcement).order_by(Announcement.id.desc()).limit(30).all()]

@app.post("/api/admin/tournaments")
def create_tournament(data: TournamentIn, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    t = Tournament(**data.model_dump())
    db.add(t); db.commit(); db.refresh(t)
    return {"id": t.id, "title": t.title, "status": "created"}

@app.get("/api/admin/registrations")
def all_registrations(admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    rows = db.query(Registration).order_by(Registration.id.desc()).all()
    out = []
    for r in rows:
        u, t = db.get(User, r.user_id), db.get(Tournament, r.tournament_id)
        out.append({"id": r.id, "user": u.display_name if u else "Unknown",
                    "email": u.email if u else "", "tournament": t.title if t else "Removed",
                    "status": r.status})
    return out

@app.post("/api/admin/announcements")
def create_announcement(data: AnnouncementIn, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    a = Announcement(**data.model_dump()); db.add(a)
    for u in db.query(User).all(): add_notification(db, u.id, a.title, a.body)
    db.commit(); db.refresh(a)
    return {"id": a.id, "message": "Announcement published."}

@app.get("/api/admin/stats")
def admin_stats(admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    return {
        "users": db.query(User).count(),
        "active_users": db.query(User).filter(User.is_active == True).count(),
        "tournaments": db.query(Tournament).count(),
        "active_tournaments": db.query(Tournament).filter(Tournament.is_active == True).count(),
        "registrations": db.query(Registration).count(),
        "pending_registrations": db.query(Registration).filter(Registration.status == "pending").count(),
        "announcements": db.query(Announcement).count(),
        "payments": db.query(Payment).count(),
        "pending_payments": db.query(Payment).filter(Payment.status == "pending").count(),
    }

@app.get("/api/admin/users")
def admin_users(admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    rows = db.query(User).order_by(User.created_at.desc(), User.id.desc()).all()
    return [{"id": u.id, "display_name": u.display_name, "email": u.email,
             "role": u.role, "is_active": u.is_active,
             "created_at": u.created_at.isoformat() if u.created_at else None}
            for u in rows]

@app.patch("/api/admin/users/{user_id}")
def update_user(user_id: int, data: UserAdminUpdate, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found.")
    changes = data.model_dump(exclude_unset=True)
    if target.id == admin.id and changes.get("is_active") is False:
        raise HTTPException(status_code=400, detail="You cannot disable your own account.")
    if target.id == admin.id and changes.get("role") == "user":
        raise HTTPException(status_code=400, detail="You cannot remove your own admin role.")
    for key, value in changes.items():
        setattr(target, key, value)
    db.commit()
    return {"id": target.id, "role": target.role, "is_active": target.is_active}

@app.get("/api/admin/tournaments")
def admin_tournaments(admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    rows = db.query(Tournament).order_by(Tournament.id.desc()).all()
    return [{"id": t.id, "title": t.title, "game": t.game, "mode": t.mode,
             "date_label": t.date_label, "entry_fee": t.entry_fee,
             "prize_pool": t.prize_pool, "status": t.status, "is_active": t.is_active}
            for t in rows]

@app.put("/api/admin/tournaments/{tournament_id}")
def update_tournament(tournament_id: int, data: TournamentIn, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    t = db.get(Tournament, tournament_id)
    if not t:
        raise HTTPException(status_code=404, detail="Tournament not found.")
    for key, value in data.model_dump().items():
        setattr(t, key, value)
    db.commit()
    return {"id": t.id, "message": "Tournament updated."}

@app.delete("/api/admin/tournaments/{tournament_id}")
def delete_tournament(tournament_id: int, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    t = db.get(Tournament, tournament_id)
    if not t:
        raise HTTPException(status_code=404, detail="Tournament not found.")
    t.is_active = False
    db.commit()
    return {"message": "Tournament hidden from players."}

@app.patch("/api/admin/registrations/{registration_id}")
def update_registration(registration_id: int, data: RegistrationAdminUpdate, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    reg = db.get(Registration, registration_id)
    if not reg:
        raise HTTPException(status_code=404, detail="Registration not found.")
    reg.status = data.status
    db.commit()
    return {"id": reg.id, "status": reg.status}

@app.get("/api/admin/announcements")
def admin_announcements(admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    return [{"id": a.id, "title": a.title, "body": a.body, "created_at": a.created_at.isoformat()}
            for a in db.query(Announcement).order_by(Announcement.id.desc()).all()]

@app.delete("/api/admin/announcements/{announcement_id}")
def delete_announcement(announcement_id: int, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    a = db.get(Announcement, announcement_id)
    if not a:
        raise HTTPException(status_code=404, detail="Announcement not found.")
    db.delete(a)
    db.commit()
    return {"message": "Announcement deleted."}

def add_notification(db: Session, user_id: int, title: str, body: str):
    db.add(Notification(user_id=user_id, title=title, body=body))

@app.get("/api/notifications")
def my_notifications(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.query(Notification).filter_by(user_id=user.id).order_by(Notification.id.desc()).limit(60).all()
    return [{"id": n.id, "title": n.title, "body": n.body, "is_read": n.is_read,
             "created_at": n.created_at.isoformat()} for n in rows]

@app.post("/api/notifications/read-all")
def read_all_notifications(user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.query(Notification).filter_by(user_id=user.id, is_read=False).update({"is_read": True})
    db.commit()
    return {"message": "Notifications marked as read."}

@app.patch("/api/profile")
def update_profile(data: ProfileUpdate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    user.display_name = data.display_name.strip()
    db.commit(); db.refresh(user)
    return {"id": user.id, "display_name": user.display_name, "email": user.email, "role": user.role}

@app.get("/api/payments/settings")
def public_payment_settings(db: Session = Depends(get_db)):
    values = {x.key: x.value for x in db.query(SiteSetting).all()}
    return {"enabled": values.get("payment_enabled", "false") == "true",
            "method_name": values.get("payment_method_name", "Manual payment"),
            "receiver_account": values.get("payment_receiver_account", ""),
            "instructions": values.get("payment_instructions", "Contact the tournament admin for payment instructions.")}

@app.post("/api/payments")
def submit_payment(data: PaymentIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    settings = public_payment_settings(db)
    if not settings["enabled"]:
        raise HTTPException(status_code=403, detail="Manual payment submissions are currently closed.")
    if not data.guardian_authorized:
        raise HTTPException(status_code=400, detail="Please confirm that the payment is authorized by the account holder or guardian.")
    tournament = db.get(Tournament, data.tournament_id)
    if not tournament or not tournament.is_active:
        raise HTTPException(status_code=404, detail="Tournament not found.")
    if tournament.entry_fee <= 0:
        raise HTTPException(status_code=400, detail="This tournament does not require a payment.")
    if data.method != settings["method_name"]:
        raise HTTPException(status_code=400, detail="Payment method does not match current instructions.")
    if db.query(Payment).filter_by(transaction_id=data.transaction_id.strip()).first():
        raise HTTPException(status_code=409, detail="This transaction ID has already been submitted.")
    existing = db.query(Registration).filter_by(user_id=user.id, tournament_id=tournament.id).first()
    if existing and existing.status in ("approved", "completed"):
        raise HTTPException(status_code=409, detail="You are already registered for this tournament.")
    if db.query(Payment).filter_by(user_id=user.id, tournament_id=tournament.id, status="pending").first():
        raise HTTPException(status_code=409, detail="A payment request is already pending review.")
    if not existing:
        existing = Registration(user_id=user.id, tournament_id=tournament.id, status="pending")
        db.add(existing); db.flush()
    payment = Payment(user_id=user.id, tournament_id=tournament.id, amount=tournament.entry_fee,
                      method=data.method, sender_account=data.sender_account.strip(),
                      transaction_id=data.transaction_id.strip())
    db.add(payment)
    for a in db.query(User).filter_by(role="admin", is_active=True).all():
        add_notification(db, a.id, "Payment review needed", f"{user.display_name} submitted a payment reference for {tournament.title}.")
    add_notification(db, user.id, "Payment submitted", f"Your payment for {tournament.title} is waiting for admin review.")
    db.commit(); db.refresh(payment)
    return {"id": payment.id, "status": payment.status, "message": "Payment submitted for manual review."}

@app.get("/api/payments/mine")
def my_payments(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.query(Payment).filter_by(user_id=user.id).order_by(Payment.id.desc()).all()
    return [{"id": p.id, "tournament": db.get(Tournament, p.tournament_id).title if db.get(Tournament, p.tournament_id) else "Removed",
             "amount": p.amount, "method": p.method, "transaction_id": p.transaction_id,
             "status": p.status, "admin_note": p.admin_note, "created_at": p.created_at.isoformat()} for p in rows]

@app.get("/api/support")
def support_history(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.query(SupportMessage).filter_by(user_id=user.id).order_by(SupportMessage.id.asc()).all()
    return [{"id": m.id, "sender_role": m.sender_role, "body": m.body, "created_at": m.created_at.isoformat()} for m in rows]

@app.post("/api/support")
def send_support(data: SupportIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    msg = SupportMessage(user_id=user.id, sender_role="user", body=data.body.strip())
    db.add(msg)
    admins = db.query(User).filter_by(role="admin", is_active=True).all()
    for a in admins: add_notification(db, a.id, "New support message", f"{user.display_name} sent a support message.")
    db.commit(); db.refresh(msg)
    return {"id": msg.id, "message": "Message sent to support."}

@app.get("/api/leaderboard")
def public_leaderboard(db: Session = Depends(get_db)):
    rows = db.query(TournamentResult).order_by(TournamentResult.placement.asc(), TournamentResult.points.desc()).limit(100).all()
    return [{"player_name": r.player_name, "tournament": db.get(Tournament, r.tournament_id).title if db.get(Tournament, r.tournament_id) else "Removed",
             "placement": r.placement, "points": r.points, "note": r.note} for r in rows]

@app.get("/api/admin/payments")
def admin_payments(admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    rows = db.query(Payment).order_by(Payment.id.desc()).all()
    out=[]
    for p in rows:
        u=db.get(User,p.user_id); t=db.get(Tournament,p.tournament_id)
        out.append({"id":p.id,"user":u.display_name if u else "Unknown","email":u.email if u else "",
                    "tournament":t.title if t else "Removed","amount":p.amount,"method":p.method,
                    "sender_account":p.sender_account,"transaction_id":p.transaction_id,
                    "status":p.status,"admin_note":p.admin_note,"created_at":p.created_at.isoformat()})
    return out

@app.patch("/api/admin/payments/{payment_id}")
def review_payment(payment_id: int, data: PaymentReview, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    p=db.get(Payment,payment_id)
    if not p: raise HTTPException(status_code=404,detail="Payment not found.")
    if p.status != "pending": raise HTTPException(status_code=409,detail="This payment has already been reviewed.")
    p.status=data.status; p.admin_note=data.admin_note.strip(); p.reviewed_at=datetime.utcnow()
    reg=db.query(Registration).filter_by(user_id=p.user_id,tournament_id=p.tournament_id).first()
    if reg: reg.status="approved" if data.status=="approved" else "rejected"
    t=db.get(Tournament,p.tournament_id)
    add_notification(db,p.user_id,"Payment "+data.status,
        f"Your payment for {t.title if t else 'the tournament'} was {data.status}." + (f" Admin note: {p.admin_note}" if p.admin_note else ""))
    db.commit()
    return {"id":p.id,"status":p.status}

@app.get("/api/admin/payment-settings")
def admin_get_payment_settings(admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    return public_payment_settings(db)

@app.put("/api/admin/payment-settings")
def admin_set_payment_settings(data: PaymentSettingsIn, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    values={"payment_enabled":str(data.enabled).lower(),"payment_method_name":data.method_name.strip(),
            "payment_receiver_account":data.receiver_account.strip(),"payment_instructions":data.instructions.strip()}
    for key,value in values.items():
        row=db.query(SiteSetting).filter_by(key=key).first()
        if row: row.value=value
        else: db.add(SiteSetting(key=key,value=value))
    db.commit()
    return {"message":"Manual payment settings saved."}

@app.get("/api/admin/support")
def admin_support(admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    rows=db.query(SupportMessage).order_by(SupportMessage.id.desc()).all()
    seen=set(); out=[]
    for m in rows:
        u=db.get(User,m.user_id)
        if m.user_id not in seen:
            out.append({"user_id":m.user_id,"user":u.display_name if u else "Unknown","email":u.email if u else "",
                        "messages":[{"id":m.id,"sender_role":m.sender_role,"body":m.body,"created_at":m.created_at.isoformat()}]})
            seen.add(m.user_id)
        else:
            target=next(x for x in out if x["user_id"]==m.user_id)
            target["messages"].append({"id":m.id,"sender_role":m.sender_role,"body":m.body,"created_at":m.created_at.isoformat()})
    for x in out: x["messages"].reverse()
    return out

@app.post("/api/admin/support/{user_id}")
def admin_reply_support(user_id: int, data: SupportIn, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    target=db.get(User,user_id)
    if not target: raise HTTPException(status_code=404,detail="User not found.")
    db.add(SupportMessage(user_id=user_id,sender_role="admin",body=data.body.strip()))
    add_notification(db,user_id,"Support replied","The ArenaX support team replied to your message.")
    db.commit()
    return {"message":"Reply sent."}

@app.post("/api/admin/results")
def admin_add_result(data: ResultIn, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    t=db.get(Tournament,data.tournament_id)
    if not t: raise HTTPException(status_code=404,detail="Tournament not found.")
    row=TournamentResult(**data.model_dump()); db.add(row)
    users=db.query(User).all()
    for u in users: add_notification(db,u.id,"Tournament result published",f"Results for {t.title} have been updated.")
    db.commit(); db.refresh(row)
    return {"id":row.id,"message":"Result published."}

@app.get("/api/admin/results")
def admin_results(admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    return [{"id":r.id,"tournament_id":r.tournament_id,"tournament":db.get(Tournament,r.tournament_id).title if db.get(Tournament,r.tournament_id) else "Removed",
             "player_name":r.player_name,"placement":r.placement,"points":r.points,"note":r.note} for r in db.query(TournamentResult).order_by(TournamentResult.id.desc()).all()]

@app.delete("/api/admin/results/{result_id}")
def admin_delete_result(result_id: int, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    row=db.get(TournamentResult,result_id)
    if not row: raise HTTPException(status_code=404,detail="Result not found.")
    db.delete(row); db.commit(); return {"message":"Result deleted."}

def seed():
    with SessionLocal() as db:
        if db.query(Tournament).count() == 0:
            db.add_all([
                Tournament(title="BGMI Championship", game="BGMI", mode="Solo", date_label="Dec 15, 2026", entry_fee=0, prize_pool=5000),
                Tournament(title="Free Fire Pro League", game="Free Fire", mode="Squad", date_label="Dec 18, 2026", entry_fee=0, prize_pool=10000),
                Tournament(title="eFootball Tournament", game="eFootball", mode="1v1", date_label="Dec 20, 2026", entry_fee=0, prize_pool=3000),
            ])
            db.commit()
seed()
