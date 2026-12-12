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
from sqlalchemy import create_engine, String, Integer, DateTime, Boolean, ForeignKey, Text, inspect, text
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
    live_url: Mapped[str] = mapped_column(String(500), default="")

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

class TournamentConfig(Base):
    __tablename__ = "tournament_configs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tournament_id: Mapped[int] = mapped_column(ForeignKey("tournaments.id"), unique=True, index=True)
    max_members: Mapped[int] = mapped_column(Integer, default=1)
    poster_data: Mapped[str] = mapped_column(Text, default="")
    room_id: Mapped[str] = mapped_column(String(120), default="")
    room_password: Mapped[str] = mapped_column(String(120), default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class Team(Base):
    __tablename__ = "teams"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tournament_id: Mapped[int] = mapped_column(ForeignKey("tournaments.id"), index=True)
    captain_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(60))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class TeamMember(Base):
    __tablename__ = "team_members"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    role: Mapped[str] = mapped_column(String(30), default="Member")

class TeamInvite(Base):
    __tablename__ = "team_invites"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), index=True)
    from_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    to_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class TournamentNotice(Base):
    __tablename__ = "tournament_notices"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tournament_id: Mapped[int] = mapped_column(ForeignKey("tournaments.id"), index=True)
    title: Mapped[str] = mapped_column(String(140))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class TournamentChat(Base):
    __tablename__ = "tournament_chat"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tournament_id: Mapped[int] = mapped_column(ForeignKey("tournaments.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    body: Mapped[str] = mapped_column(String(1000))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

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
# Additive migration keeps existing Render databases and tournament records intact.
if "live_url" not in {column["name"] for column in inspect(engine).get_columns("tournaments")}:
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE tournaments ADD COLUMN live_url VARCHAR(500) NOT NULL DEFAULT ''"))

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
    live_url: str = Field(default="", max_length=500)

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

class TournamentConfigIn(BaseModel):
    max_members: int = Field(ge=1, le=4)
    poster_data: str = Field(default="", max_length=2800000)
    room_id: str = Field(default="", max_length=120)
    room_password: str = Field(default="", max_length=120)
class TeamCreateIn(BaseModel):
    tournament_id: int
    name: str = Field(min_length=2, max_length=60)
class TeamInviteIn(BaseModel):
    user_id: int
class InviteDecision(BaseModel):
    accept: bool
class CommunityMessageIn(BaseModel):
    body: str = Field(min_length=1, max_length=1000)
class TournamentNoticeIn(BaseModel):
    title: str = Field(min_length=3, max_length=140)
    body: str = Field(min_length=1, max_length=3000)

app = FastAPI(title="ArenaX API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=os.getenv("CORS_ORIGINS", "*").split(","),
                   allow_credentials=False, allow_methods=["*"], allow_headers=["*"])

# Tournament community, teams and admin-managed event settings.
def require_approved(db: Session, user_id: int, tournament_id: int):
    reg = db.query(Registration).filter_by(user_id=user_id, tournament_id=tournament_id).first()
    if not reg or reg.status not in ("approved", "completed"):
        raise HTTPException(status_code=403, detail="শুধু Admin-approved participant এই Tournament Community ব্যবহার করতে পারবে।")
    return reg

@app.get("/api/admin/tournaments/{tournament_id}/config")
def get_tournament_config(tournament_id:int,admin:User=Depends(admin_user),db:Session=Depends(get_db)):
    c=db.query(TournamentConfig).filter_by(tournament_id=tournament_id).first()
    return {"max_members":c.max_members if c else 1,"poster_data":c.poster_data if c else "","room_id":c.room_id if c else "","room_password":c.room_password if c else ""}

@app.put("/api/admin/tournaments/{tournament_id}/config")
def save_tournament_config(tournament_id: int, data: TournamentConfigIn, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    if not db.get(Tournament, tournament_id): raise HTTPException(404, "Tournament not found.")
    if data.poster_data and not data.poster_data.startswith("data:image/"):
        raise HTTPException(400, "Poster must be an image data URL.")
    cfg = db.query(TournamentConfig).filter_by(tournament_id=tournament_id).first()
    if not cfg: cfg = TournamentConfig(tournament_id=tournament_id); db.add(cfg)
    for k,v in data.model_dump().items(): setattr(cfg,k,v)
    cfg.updated_at=datetime.utcnow(); db.commit()
    return {"message":"Tournament settings saved."}

@app.get("/api/tournaments/{tournament_id}/community")
def tournament_community(tournament_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_approved(db,user.id,tournament_id)
    t=db.get(Tournament,tournament_id)
    if not t: raise HTTPException(404,"Tournament not found.")
    cfg=db.query(TournamentConfig).filter_by(tournament_id=tournament_id).first()
    notices=db.query(TournamentNotice).filter_by(tournament_id=tournament_id).order_by(TournamentNotice.id.desc()).limit(50).all()
    msgs=db.query(TournamentChat).filter_by(tournament_id=tournament_id).order_by(TournamentChat.id.desc()).limit(100).all()[::-1]
    team=db.query(Team).join(TeamMember).filter(Team.tournament_id==tournament_id,TeamMember.user_id==user.id).first()
    team_data=None
    if team:
        members=db.query(TeamMember).filter_by(team_id=team.id).all()
        team_data={"id":team.id,"name":team.name,"captain_id":team.captain_id,"members":[{"user_id":m.user_id,"name":db.get(User,m.user_id).display_name,"role":m.role} for m in members]}
    return {"tournament":{"id":t.id,"title":t.title},"max_members":cfg.max_members if cfg else 1,"room_id":cfg.room_id if cfg else "","room_password":cfg.room_password if cfg else "","notices":[{"id":n.id,"title":n.title,"body":n.body,"created_at":n.created_at.isoformat()} for n in notices],"messages":[{"id":m.id,"user":db.get(User,m.user_id).display_name,"user_id":m.user_id,"body":m.body,"created_at":m.created_at.isoformat()} for m in msgs],"team":team_data}

@app.post("/api/tournaments/{tournament_id}/teams")
def create_team(tournament_id:int,data:TeamCreateIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_approved(db,user.id,tournament_id)
    if data.tournament_id!=tournament_id: raise HTTPException(400,"Tournament mismatch.")
    cfg=db.query(TournamentConfig).filter_by(tournament_id=tournament_id).first(); limit=cfg.max_members if cfg else 1
    if limit<2: raise HTTPException(400,"এই Tournament-এ Admin Solo mode দিয়েছেন; Team তৈরি করা যাবে না।")
    if db.query(TeamMember).join(Team).filter(Team.tournament_id==tournament_id,TeamMember.user_id==user.id).first(): raise HTTPException(409,"আপনি ইতিমধ্যে একটি Team-এ আছেন।")
    team=Team(tournament_id=tournament_id,captain_id=user.id,name=data.name.strip());db.add(team);db.flush();db.add(TeamMember(team_id=team.id,user_id=user.id,role="Captain"));db.commit();return {"id":team.id,"message":"Team created."}

@app.post("/api/teams/{team_id}/invite")
def invite_team_member(team_id:int,data:TeamInviteIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    team=db.get(Team,team_id)
    if not team or team.captain_id!=user.id: raise HTTPException(403,"শুধু Captain invite পাঠাতে পারবেন।")
    require_approved(db,data.user_id,team.tournament_id)
    cfg=db.query(TournamentConfig).filter_by(tournament_id=team.tournament_id).first(); limit=cfg.max_members if cfg else 1
    if db.query(TeamMember).filter_by(team_id=team_id).count()>=limit: raise HTTPException(400,"Team full.")
    if db.query(TeamMember).join(Team).filter(Team.tournament_id==team.tournament_id,TeamMember.user_id==data.user_id).first(): raise HTTPException(409,"এই User ইতিমধ্যে Team-এ আছেন।")
    if db.query(TeamInvite).filter_by(team_id=team_id,to_user_id=data.user_id,status="pending").first(): raise HTTPException(409,"Invite already pending.")
    inv=TeamInvite(team_id=team_id,from_user_id=user.id,to_user_id=data.user_id);db.add(inv);add_notification(db,data.user_id,"Team invitation",f"{user.display_name} আপনাকে {team.name} Team-এ যোগ দেওয়ার আমন্ত্রণ জানিয়েছেন। Notifications থেকে সিদ্ধান্ত নিন।");db.commit();return {"message":"Invitation sent."}

@app.get("/api/teams/invitations")
def team_invitations(user:User=Depends(current_user),db:Session=Depends(get_db)):
    rows=db.query(TeamInvite).filter_by(to_user_id=user.id,status="pending").order_by(TeamInvite.id.desc()).all()
    return [{"id":x.id,"team_id":x.team_id,"team":db.get(Team,x.team_id).name,"from":db.get(User,x.from_user_id).display_name} for x in rows]

@app.post("/api/teams/invitations/{invite_id}")
def decide_invite(invite_id:int,data:InviteDecision,user:User=Depends(current_user),db:Session=Depends(get_db)):
    inv=db.get(TeamInvite,invite_id)
    if not inv or inv.to_user_id!=user.id or inv.status!="pending": raise HTTPException(404,"Invitation not found.")
    if data.accept:
        team=db.get(Team,inv.team_id);require_approved(db,user.id,team.tournament_id)
        cfg=db.query(TournamentConfig).filter_by(tournament_id=team.tournament_id).first();limit=cfg.max_members if cfg else 1
        if db.query(TeamMember).filter_by(team_id=team.id).count()>=limit: raise HTTPException(400,"Team is already full.")
        if db.query(TeamMember).join(Team).filter(Team.tournament_id==team.tournament_id,TeamMember.user_id==user.id).first(): raise HTTPException(409,"আপনি ইতিমধ্যে অন্য Team-এ আছেন।")
        db.add(TeamMember(team_id=team.id,user_id=user.id,role="Member"));add_notification(db,team.captain_id,"Team request accepted",f"{user.display_name} আপনার Team-এ যোগ দিয়েছেন।")
    inv.status="accepted" if data.accept else "rejected";db.commit();return {"message":"Accepted." if data.accept else "Rejected."}

@app.get("/api/tournaments/{tournament_id}/participants")
def approved_tournament_participants(tournament_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_approved(db,user.id,tournament_id)
    regs=db.query(Registration).filter(Registration.tournament_id==tournament_id,Registration.status.in_(["approved","completed"])).all()
    return [{"user_id":r.user_id,"name":db.get(User,r.user_id).display_name} for r in regs if r.user_id!=user.id]

@app.post("/api/tournaments/{tournament_id}/chat")
def send_tournament_chat(tournament_id:int,data:CommunityMessageIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    require_approved(db,user.id,tournament_id);m=TournamentChat(tournament_id=tournament_id,user_id=user.id,body=data.body.strip());db.add(m);db.commit();return {"message":"Sent."}

@app.post("/api/admin/tournaments/{tournament_id}/notices")
def post_tournament_notice(tournament_id:int,data:TournamentNoticeIn,admin:User=Depends(admin_user),db:Session=Depends(get_db)):
    if not db.get(Tournament,tournament_id): raise HTTPException(404,"Tournament not found.")
    n=TournamentNotice(tournament_id=tournament_id,**data.model_dump());db.add(n)
    regs=db.query(Registration).filter(Registration.tournament_id==tournament_id,Registration.status.in_(["approved","completed"])).all()
    for r in regs: add_notification(db,r.user_id,"Tournament notice: "+data.title,data.body)
    db.commit();return {"message":"Notice published."}

@app.get("/api/admin/teams")
def admin_teams(admin:User=Depends(admin_user),db:Session=Depends(get_db)):
    out=[]
    for team in db.query(Team).order_by(Team.id.desc()).all():
        t=db.get(Tournament,team.tournament_id);members=db.query(TeamMember).filter_by(team_id=team.id).all()
        out.append({"id":team.id,"name":team.name,"tournament":t.title if t else "Removed","tournament_id":team.tournament_id,"members":[{"name":db.get(User,m.user_id).display_name,"role":m.role} for m in members]})
    return out

@app.delete("/api/admin/teams/{team_id}")
def admin_delete_team(team_id:int,admin:User=Depends(admin_user),db:Session=Depends(get_db)):
    team=db.get(Team,team_id)
    if not team: raise HTTPException(404,"Team not found.")
    db.query(TeamMember).filter_by(team_id=team_id).delete()
    db.query(TeamInvite).filter_by(team_id=team_id).delete()
    db.delete(team);db.commit();return {"message":"Team removed by admin."}

@app.get("/api/admin/tournaments/{tournament_id}/participants")
def tournament_participants(tournament_id:int,admin:User=Depends(admin_user),db:Session=Depends(get_db)):
    regs=db.query(Registration).filter(Registration.tournament_id==tournament_id,Registration.status.in_(["approved","completed"])).all()
    return [{"user_id":r.user_id,"name":db.get(User,r.user_id).display_name,"email":db.get(User,r.user_id).email} for r in regs]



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
    output = []
    for t in rows:
        cfg = db.query(TournamentConfig).filter_by(tournament_id=t.id).first()
        results = db.query(TournamentResult).filter_by(tournament_id=t.id).order_by(TournamentResult.placement.asc()).all()
        output.append({
            "id": t.id, "title": t.title, "game": t.game, "mode": t.mode,
            "date_label": t.date_label, "entry_fee": t.entry_fee,
            "entry_fee_label": "Free" if t.entry_fee == 0 else f"৳ {t.entry_fee}",
            "prize_pool": t.prize_pool, "status": t.status,
            "poster_data": cfg.poster_data if cfg else "",
            "max_members": cfg.max_members if cfg else 1,
            "live_url": t.live_url or "",
            "results": [{"player_name": r.player_name, "placement": r.placement,
                         "points": r.points, "note": r.note} for r in results]
        })
    return output

@app.post("/api/tournaments/{tournament_id}/register")
def register_tournament(tournament_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    tournament = db.get(Tournament, tournament_id)
    if not tournament or not tournament.is_active: raise HTTPException(status_code=404, detail="Tournament not found.")
    if tournament.status in ("completed", "cancelled"):
        raise HTTPException(status_code=403, detail="এই Tournament শেষ/বন্ধ। এখন আর Registration করা যাবে না।")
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
        result.append({"id": r.id, "tournament_id": r.tournament_id, "tournament": t.title if t else "Removed tournament", "status": r.status})
    return result

@app.get("/api/announcements")
def announcements(db: Session = Depends(get_db)):
    return [{"id": a.id, "title": a.title, "body": a.body, "created_at": a.created_at.isoformat()}
            for a in db.query(Announcement).order_by(Announcement.id.desc()).limit(30).all()]

def validate_youtube_live_url(value: str):
    value = (value or "").strip()
    if not value:
        return
    from urllib.parse import urlparse
    parsed = urlparse(value)
    allowed = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be", "www.youtu.be"}
    if parsed.scheme != "https" or parsed.netloc.lower() not in allowed:
        raise HTTPException(status_code=400, detail="Live stream link must be a valid HTTPS YouTube URL.")

@app.post("/api/admin/tournaments")
def create_tournament(data: TournamentIn, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    validate_youtube_live_url(data.live_url)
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
             "prize_pool": t.prize_pool, "status": t.status, "is_active": t.is_active,
             "live_url": t.live_url or ""}
            for t in rows]

@app.put("/api/admin/tournaments/{tournament_id}")
def update_tournament(tournament_id: int, data: TournamentIn, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    validate_youtube_live_url(data.live_url)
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

@app.get("/api/site/community-link")
def public_community_link(db: Session = Depends(get_db)):
    item = db.query(SiteSetting).filter_by(key="youtube_community_url").first()
    return {"url": item.value if item else ""}

class CommunityLinkIn(BaseModel):
    url: str = Field(default="", max_length=500)

@app.get("/api/admin/community-link")
def admin_get_community_link(admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    return public_community_link(db)

@app.put("/api/admin/community-link")
def admin_set_community_link(data: CommunityLinkIn, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    value = data.url.strip()
    if value:
        from urllib.parse import urlparse
        parsed = urlparse(value)
        if parsed.scheme != "https" or parsed.netloc.lower() not in {"youtube.com", "www.youtube.com", "m.youtube.com"}:
            raise HTTPException(status_code=400, detail="একটি সঠিক YouTube Community URL দিন।")
    item = db.query(SiteSetting).filter_by(key="youtube_community_url").first()
    if item:
        item.value = value
    else:
        db.add(SiteSetting(key="youtube_community_url", value=value))
    db.commit()
    return {"url": value, "message": "YouTube Community link saved."}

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
    if tournament.status in ("completed", "cancelled"):
        raise HTTPException(status_code=403, detail="এই Tournament শেষ/বন্ধ। নতুন Payment গ্রহণ করা হচ্ছে না।")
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
    # Publishing final results marks the event completed and closes new registration/payment.
    t.status = "completed"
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
