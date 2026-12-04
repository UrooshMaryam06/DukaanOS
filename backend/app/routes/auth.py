import hashlib
import secrets
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Header, status
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.database.database import SessionLocal
from app.database.models import Product, Order, Supplier, PurchaseOrder
from app.database.models_v2 import User, Shop, Customer, CashPosition, Policy

router = APIRouter(prefix="/api/auth", tags=["auth"])

# In-memory fast token session store (persisted across requests)
# Token -> {"user_id": int, "shop_id": int, "expires": datetime}
ACTIVE_SESSIONS: Dict[str, Dict[str, Any]] = {}

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()

def create_session(user_id: int, shop_id: int) -> str:
    token = secrets.token_hex(32)
    ACTIVE_SESSIONS[token] = {
        "user_id": user_id,
        "shop_id": shop_id,
        "expires": datetime.utcnow() + timedelta(days=7)
    }
    return token

def get_current_user(authorization: Optional[str] = Header(None), db: Session = Depends(get_db)):
    if not authorization:
        # Default fallback to demo shop owner for frictionless evaluation
        user = db.query(User).filter_by(email="ahmed@dukaanos.pk").first()
        if user:
            return user
        raise HTTPException(status_code=401, detail="Authentication required")
    
    token = authorization.replace("Bearer ", "").strip()
    session_data = ACTIVE_SESSIONS.get(token)
    if not session_data or session_data["expires"] < datetime.utcnow():
        # Check if demo token
        if token == "demo-token-ahmed":
            user = db.query(User).filter_by(email="ahmed@dukaanos.pk").first()
            if user:
                return user
        raise HTTPException(status_code=401, detail="Invalid or expired session token")
    
    user = db.get(User, session_data["user_id"])
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user


class SignupIn(BaseModel):
    full_name: str
    phone: str
    email: str
    password: str
    shop_name: str
    shop_type: Optional[str] = "Kiryana"
    city: Optional[str] = "Islamabad"
    initial_cash: Optional[float] = 86000.0

SignupRequest = SignupIn

class LoginIn(BaseModel):
    email: str
    password: str

LoginRequest = LoginIn


class OnboardShopIn(BaseModel):
    initial_cash: Optional[float] = 86000.0
    load_demo_data: Optional[bool] = True


@router.post("/signup")
def signup(body: SignupIn, db: Session = Depends(get_db)):
    existing = db.query(User).filter_by(email=body.email).first()
    if existing:
        raise HTTPException(status_code=400, detail="An account with this email already exists")

    # 1. Create Shop
    shop = Shop(
        name=body.shop_name,
        shop_type=body.shop_type or "Kiryana",
        city=body.city or "Islamabad",
        phone=body.phone,
        currency="PKR"
    )
    db.add(shop)
    db.flush()

    # 2. Create User
    user = User(
        full_name=body.full_name,
        email=body.email,
        phone=body.phone,
        password_hash=hash_password(body.password),
        shop_id=shop.id
    )
    db.add(user)
    db.flush()

    # 3. Create initial Cash Position
    cp = CashPosition(shop_id=shop.id, cash_on_hand=body.initial_cash or 50000.0)
    db.add(cp)

    db.commit()
    token = create_session(user.id, shop.id)
    return {
        "status": "success",
        "token": token,
        "user": {"id": user.id, "name": user.full_name, "full_name": user.full_name, "email": user.email},
        "shop": {"id": shop.id, "name": shop.name, "type": shop.shop_type, "city": shop.city}
    }


@router.post("/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    pwd_hash = hash_password(body.password)
    user = db.query(User).filter_by(email=body.email, password_hash=pwd_hash).first()
    if not user:
        raise HTTPException(status_code=401, detail="Invalid email or password")

    shop = db.get(Shop, user.shop_id) if user.shop_id else None
    token = create_session(user.id, shop.id if shop else 1)
    return {
        "status": "success",
        "token": token,
        "user": {"id": user.id, "name": user.full_name, "full_name": user.full_name, "email": user.email},
        "shop": {"id": shop.id if shop else 1, "name": shop.name if shop else "My Dukaan", "type": shop.shop_type if shop else "Kiryana", "city": shop.city if shop else "Pakistan"}
    }


@router.post("/demo-login")
def demo_login(db: Session = Depends(get_db)):
    """1-click instant login for DevFest judges to explore Ahmed General Store (Islamabad)."""
    user = db.query(User).filter_by(email="ahmed@dukaanos.pk").first()
    shop = db.query(Shop).filter_by(name="Ahmed General Store").first()
    
    if not user or not shop:
        from app.database.seed import seed
        seed(force_refresh=True)
        user = db.query(User).filter_by(email="ahmed@dukaanos.pk").first()
        shop = db.query(Shop).filter_by(name="Ahmed General Store").first()

    token = create_session(user.id if user else 1, shop.id if shop else 1)
    ACTIVE_SESSIONS["demo-token-ahmed"] = {
        "user_id": user.id if user else 1,
        "shop_id": shop.id if shop else 1,
        "expires": datetime.utcnow() + timedelta(days=30)
    }
    return {
        "status": "success",
        "token": token,
        "user": {"id": user.id if user else 1, "name": user.full_name if user else "Ahmed", "full_name": user.full_name if user else "Ahmed", "email": user.email if user else "ahmed@dukaanos.pk"},
        "shop": {"id": shop.id if shop else 1, "name": shop.name if shop else "Ahmed General Store", "type": "Kiryana & Wholesale", "city": "Islamabad"}
    }


@router.get("/me")
def get_current_profile(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    shop = db.get(Shop, current_user.shop_id) if current_user.shop_id else None
    cp = db.query(CashPosition).filter_by(shop_id=shop.id if shop else 1).first()
    return {
        "user": {
            "id": current_user.id,
            "full_name": current_user.full_name,
            "email": current_user.email,
            "phone": current_user.phone
        },
        "shop": {
            "id": shop.id if shop else 1,
            "name": shop.name if shop else "Ahmed General Store",
            "type": shop.shop_type if shop else "Kiryana & Wholesale",
            "city": shop.city if shop else "Islamabad",
            "cash_on_hand": cp.cash_on_hand if cp else 86000.0
        }
    }


@router.post("/logout")
def logout(authorization: Optional[str] = Header(None)):
    if authorization:
        token = authorization.replace("Bearer ", "").strip()
        ACTIVE_SESSIONS.pop(token, None)
    return {"status": "ok", "message": "Successfully logged out"}
