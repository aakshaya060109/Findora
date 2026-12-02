
from datetime import datetime, timedelta
from typing import Optional

import jwt
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy.orm import Session
from pwdlib import PasswordHash

import models
from database import engine, get_db


# Create database tables
models.Base.metadata.create_all(bind=engine)

# Create FastAPI application
app = FastAPI(title="Findora API")

# Allow local frontend development servers to access the API
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

password_hash = PasswordHash.recommended()
security = HTTPBearer()

SECRET_KEY = "findora-development-secret-key-change-before-deployment"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60


# ---------------- SCHEMAS ----------------

class UserCreate(BaseModel):
    full_name: str
    student_id: str
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    id: int
    full_name: str
    student_id: str
    email: EmailStr
    role: str

    model_config = ConfigDict(from_attributes=True)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class ItemCreate(BaseModel):
    item_name: str
    category: str
    description: Optional[str] = None
    location: str
    event_date: Optional[str] = None


class ItemResponse(BaseModel):
    id: int
    item_name: str
    category: str
    description: Optional[str]
    location: str
    event_date: Optional[str]
    report_type: str
    status: str
    user_id: int

    model_config = ConfigDict(from_attributes=True)


class ClaimCreate(BaseModel):
    message: str = Field(min_length=5, max_length=1000)


class ClaimResponse(BaseModel):
    id: int
    item_id: int
    user_id: int
    message: str
    status: str
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


# ---------------- AUTHENTICATION ----------------

def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(
        minutes=ACCESS_TOKEN_EXPIRE_MINUTES
    )
    to_encode.update({"exp": expire})

    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    token = credentials.credentials

    try:
        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM]
        )
        user_id = payload.get("sub")

        if user_id is None:
            raise HTTPException(
                status_code=401,
                detail="Invalid authentication token"
            )

        user_id = int(user_id)

    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token"
        )

    user = db.query(models.User).filter(
        models.User.id == user_id
    ).first()

    if user is None:
        raise HTTPException(
            status_code=401,
            detail="User not found"
        )

    return user


# ---------------- REGISTER ----------------

@app.post("/register", response_model=UserResponse)
def register(user: UserCreate, db: Session = Depends(get_db)):

    if db.query(models.User).filter(
        models.User.email == user.email
    ).first():
        raise HTTPException(
            status_code=400,
            detail="Email already registered"
        )

    if db.query(models.User).filter(
        models.User.student_id == user.student_id
    ).first():
        raise HTTPException(
            status_code=400,
            detail="Student ID already registered"
        )

    new_user = models.User(
        full_name=user.full_name,
        student_id=user.student_id,
        email=user.email,
        password=password_hash.hash(user.password),
        role="student"
    )

    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return new_user


# ---------------- LOGIN ----------------

@app.post("/login")
def login(user: LoginRequest, db: Session = Depends(get_db)):

    db_user = db.query(models.User).filter(
        models.User.email == user.email
    ).first()

    if not db_user or not password_hash.verify(
        user.password,
        db_user.password
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    token = create_access_token({"sub": str(db_user.id)})

    return {
        "access_token": token,
        "token_type": "bearer"
    }


# ---------------- CURRENT USER ----------------

@app.get("/me", response_model=UserResponse)
def get_profile(
    current_user: models.User = Depends(get_current_user)
):
    return current_user


# ---------------- REPORT LOST ITEM ----------------

@app.post("/items/lost", response_model=ItemResponse)
def report_lost(
    item: ItemCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    new_item = models.Item(
        item_name=item.item_name,
        category=item.category,
        description=item.description,
        location=item.location,
        event_date=item.event_date,
        report_type="lost",
        status="open",
        user_id=current_user.id
    )

    db.add(new_item)
    db.commit()
    db.refresh(new_item)

    return new_item


# ---------------- REPORT FOUND ITEM ----------------

@app.post("/items/found", response_model=ItemResponse)
def report_found(
    item: ItemCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    new_item = models.Item(
        item_name=item.item_name,
        category=item.category,
        description=item.description,
        location=item.location,
        event_date=item.event_date,
        report_type="found",
        status="open",
        user_id=current_user.id
    )

    db.add(new_item)
    db.commit()
    db.refresh(new_item)

    return new_item


# ---------------- SEARCH ITEMS ----------------

@app.get("/items", response_model=list[ItemResponse])
def search_items(
    report_type: Optional[str] = None,
    category: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    query = db.query(models.Item).filter(
        models.Item.status == "open"
    )

    if report_type:
        query = query.filter(
            models.Item.report_type == report_type
        )

    if category:
        query = query.filter(
            models.Item.category == category
        )

    return query.order_by(
        models.Item.created_at.desc()
    ).all()


# ---------------- MY REPORTS ----------------

@app.get("/my-reports", response_model=list[ItemResponse])
def my_reports(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    return db.query(models.Item).filter(
        models.Item.user_id == current_user.id
    ).order_by(
        models.Item.created_at.desc()
    ).all()


# ---------------- CLAIM AN ITEM ----------------

@app.post(
    "/items/{item_id}/claim",
    response_model=ClaimResponse,
    status_code=201
)
def claim_item(
    item_id: int,
    claim: ClaimCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    item = db.query(models.Item).filter(
        models.Item.id == item_id
    ).first()

    if item is None:
        raise HTTPException(404, "Item not found")

    if item.report_type != "found":
        raise HTTPException(
            400, "Only found items can be claimed"
        )

    if item.status != "open":
        raise HTTPException(
            400, "This item is no longer available"
        )

    if item.user_id == current_user.id:
        raise HTTPException(
            400, "You cannot claim your own report"
        )

    existing_claim = db.query(models.Claim).filter(
        models.Claim.item_id == item_id,
        models.Claim.user_id == current_user.id,
        models.Claim.status == "pending"
    ).first()

    if existing_claim:
        raise HTTPException(
            409, "You have already submitted a pending claim"
        )

    if not claim.message.strip():
        raise HTTPException(
            400, "Claim message cannot be empty"
        )

    new_claim = models.Claim(
        item_id=item_id,
        user_id=current_user.id,
        message=claim.message.strip(),
        status="pending"
    )

    db.add(new_claim)
    db.commit()
    db.refresh(new_claim)

    return new_claim


# ---------------- MY CLAIMS ----------------

@app.get("/my-claims", response_model=list[ClaimResponse])
def my_claims(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    return db.query(models.Claim).filter(
        models.Claim.user_id == current_user.id
    ).order_by(
        models.Claim.created_at.desc()
    ).all()


# ---------------- VIEW CLAIMS FOR MY ITEMS ----------------

@app.get(
    "/items/{item_id}/claims",
    response_model=list[ClaimResponse]
)
def view_item_claims(
    item_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    item = db.query(models.Item).filter(
        models.Item.id == item_id
    ).first()

    if item is None:
        raise HTTPException(404, "Item not found")

    if item.user_id != current_user.id:
        raise HTTPException(
            403, "You can only view claims for your own items"
        )

    return db.query(models.Claim).filter(
        models.Claim.item_id == item_id
    ).order_by(
        models.Claim.created_at.desc()
    ).all()


# ---------------- APPROVE CLAIM ----------------

@app.put(
    "/claims/{claim_id}/approve",
    response_model=ClaimResponse
)
def approve_claim(
    claim_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    claim = db.query(models.Claim).filter(
        models.Claim.id == claim_id
    ).first()

    if claim is None:
        raise HTTPException(404, "Claim not found")

    item = db.query(models.Item).filter(
        models.Item.id == claim.item_id
    ).first()

    if item is None or item.user_id != current_user.id:
        raise HTTPException(
            403, "You cannot manage this claim"
        )

    if claim.status != "pending" or item.status != "open":
        raise HTTPException(
            400, "This claim can no longer be approved"
        )

    claim.status = "approved"
    item.status = "resolved"

    other_claims = db.query(models.Claim).filter(
        models.Claim.item_id == item.id,
        models.Claim.id != claim.id,
        models.Claim.status == "pending"
    ).all()

    for other_claim in other_claims:
        other_claim.status = "rejected"

    db.commit()
    db.refresh(claim)

    return claim


# ---------------- REJECT CLAIM ----------------

@app.put(
    "/claims/{claim_id}/reject",
    response_model=ClaimResponse
)
def reject_claim(
    claim_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    claim = db.query(models.Claim).filter(
        models.Claim.id == claim_id
    ).first()

    if claim is None:
        raise HTTPException(404, "Claim not found")

    item = db.query(models.Item).filter(
        models.Item.id == claim.item_id
    ).first()

    if item is None or item.user_id != current_user.id:
        raise HTTPException(
            403, "You cannot manage this claim"
        )

    if claim.status != "pending":
        raise HTTPException(
            400, "This claim has already been reviewed"
        )

    claim.status = "rejected"

    db.commit()
    db.refresh(claim)

    return claim
