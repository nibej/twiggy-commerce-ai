
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from typing import Literal
import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pwdlib import PasswordHash
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.models import User, UserProfile


router = APIRouter()
bearer_scheme = HTTPBearer()

password_hasher = PasswordHash.recommended()


# -------------------------
# Request and response schemas
# -------------------------

class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=150)
    phone: str | None = None
    city: str = Field(min_length=2, max_length=80)
    address_line: str | None = None
    postal_code: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    diet: str = "nonveg"
    allergens: list[str] = Field(default_factory=list)
    default_budget: int = Field(default=500, gt=0)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str

class EvalTokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(min_length=2, max_length=80)
    budget: int = Field(default=500, gt=0)

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"

class EvalTokenResponse(BaseModel):
    token: str

class ProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    phone: str | None = None
    city: str | None = Field(default=None, min_length=2, max_length=80)
    address_line: str | None = None
    postal_code: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    diet: str | None = None
    allergens: list[str] | None = None
    default_budget: int | None = Field(default=None, gt=0)


class ProfileResponse(BaseModel):
    full_name: str
    email: EmailStr
    phone: str | None
    city: str
    address_line: str | None
    postal_code: str | None
    latitude: float | None
    longitude: float | None
    diet: str
    allergens: list[str]
    default_budget: int


# -------------------------
# Authentication helpers
# -------------------------

def create_access_token(user_id: str) -> str:
    expires_at = datetime.now(timezone.utc) + timedelta(
        minutes=settings.access_token_expire_minutes
    )

    payload = {
        "sub": user_id,
        "exp": expires_at,
        "iat": datetime.now(timezone.utc),
    }

    return jwt.encode(
        payload,
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:

    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication token",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )

        user_id = payload.get("sub")

        if not user_id:
            raise credentials_error

    except jwt.InvalidTokenError:
        raise credentials_error

    user = db.get(User, user_id)

    if user is None or not user.is_active:
        raise credentials_error

    return user


# -------------------------
# Registration
# -------------------------

@router.post(
    "/auth/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    request: RegisterRequest,
    db: Session = Depends(get_db),
):
    allowed_diets = {"veg", "nonveg", "jain", "eggetarian"}

    if request.diet not in allowed_diets:
        raise HTTPException(
            status_code=422,
            detail=f"Diet must be one of {sorted(allowed_diets)}",
        )

    email = str(request.email).lower()

    existing_user = db.scalar(
        select(User).where(User.email == email)
    )

    if existing_user:
        raise HTTPException(
            status_code=409,
            detail="Email address is already registered",
        )

    user = User(
        id=str(uuid4()),
        email=email,
        password_hash=password_hasher.hash(request.password),
    )

    profile = UserProfile(
        user_id=user.id,
        full_name=request.full_name,
        phone=request.phone,
        city=request.city,
        address_line=request.address_line,
        postal_code=request.postal_code,
        latitude=request.latitude,
        longitude=request.longitude,
        diet=request.diet,
        allergens=[a.strip().lower() for a in request.allergens],
        default_budget=request.default_budget,
    )

    try:
        db.add(user)
        db.add(profile)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return TokenResponse(access_token=create_access_token(user.id))


# -------------------------
# Login
# -------------------------

@router.post("/auth/login", response_model=TokenResponse)
def login(
    request: LoginRequest,
    db: Session = Depends(get_db),
):
    email = str(request.email).lower()

    user = db.scalar(
        select(User).where(User.email == email)
    )

    if (
        user is None
        or not user.is_active
        or not password_hasher.verify(
            request.password,
            user.password_hash,
        )
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return TokenResponse(access_token=create_access_token(user.id))

# -------------------------
# Evaluation token
# -------------------------

@router.post(
    "/eval/token",
    response_model=EvalTokenResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_eval_token(
    request: EvalTokenRequest,
    db: Session = Depends(get_db),
):
    user_id = str(uuid4())

    # Generate a unique internal email and random password.
    # Evaluation users do not need normal login credentials.
    email = f"eval-{user_id}@twiggy.test"
    random_password = str(uuid4())

    user = User(
        id=user_id,
        email=email,
        password_hash=password_hasher.hash(random_password),
    )

    profile = UserProfile(
        user_id=user_id,
        full_name="Evaluation User",
        city=request.city.strip(),
        diet=request.diet,
        allergens=[
            allergen.strip().lower()
            for allergen in request.allergens
            if allergen.strip()
        ],
        default_budget=request.budget,
    )

    try:
        db.add(user)
        db.add(profile)
        db.commit()

    except Exception:
        db.rollback()
        raise

    token = create_access_token(user_id)

    return EvalTokenResponse(token=token)

# -------------------------
# User profile
# -------------------------

@router.get("/profile", response_model=ProfileResponse)
def get_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = db.get(UserProfile, current_user.id)

    if profile is None:
        raise HTTPException(status_code=404, detail="Profile not found")

    return ProfileResponse(
        email=current_user.email,
        **{
            key: getattr(profile, key)
            for key in ProfileResponse.model_fields
            if key != "email"
        },
    )


@router.put("/profile", response_model=ProfileResponse)
def update_profile(
    request: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = db.get(UserProfile, current_user.id)

    if profile is None:
        raise HTTPException(status_code=404, detail="Profile not found")

    updates = request.model_dump(exclude_unset=True)

    if "diet" in updates and updates["diet"] is not None:
        if updates["diet"] not in {"veg", "nonveg", "jain", "eggetarian"}:
            raise HTTPException(status_code=422, detail="Invalid diet preference")

    if "allergens" in updates and updates["allergens"] is not None:
        updates["allergens"] = [
            allergen.strip().lower()
            for allergen in updates["allergens"]
        ]

    for key, value in updates.items():
        setattr(profile, key, value)

    db.commit()
    db.refresh(profile)

    return ProfileResponse(
        email=current_user.email,
        **{
            key: getattr(profile, key)
            for key in ProfileResponse.model_fields
            if key != "email"
        },
    )