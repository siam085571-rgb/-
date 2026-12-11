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
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgres://", "postgresql+psycopg://", 1
    )
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgresql://", "postgresql+psycopg://", 1
    )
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

class AnnouncementIn(BaseModel):
    title: str = Field(min_length=3, max_length=140)
    body: str = Field(min_length=1, max_length=3000)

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
    reg = Registration(user_id=user.id, tournament_id=tournament_id)
    db.add(reg); db.commit(); db.refresh(reg)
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
    a = Announcement(**data.model_dump()); db.add(a); db.commit(); db.refresh(a)
    return {"id": a.id, "message": "Announcement published."}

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
