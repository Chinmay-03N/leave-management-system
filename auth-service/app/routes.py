import logging
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import UserRegister, UserLogin, UserResponse, TokenResponse
from app import services
from app.jwt_handler import create_access_token

logger = logging.getLogger("auth-service")
router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/register", response_model=UserResponse, status_code=201)
def register(data: UserRegister, db: Session = Depends(get_db)):
    if services.get_user_by_email(db, data.email):
        raise HTTPException(status_code=409, detail="Email already registered")
    user = services.create_user(db, data)
    logger.info(f"User registered: {user.email} ({user.role.value})")
    return user


@router.post("/login", response_model=TokenResponse)
def login(data: UserLogin, db: Session = Depends(get_db)):
    user = services.get_user_by_email(db, data.email)
    if not user or not services.verify_password(data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    token = create_access_token(user.id, user.email, user.role.value)
    logger.info(f"User logged in: {user.email}")
    return TokenResponse(
        access_token=token,
        user=UserResponse(
            id=user.id, email=user.email, full_name=user.full_name,
            role=user.role.value, manager_id=user.manager_id,
            department=user.department, created_at=user.created_at,
        ),
    )


@router.get("/users/me", response_model=UserResponse)
def get_current_user(request: Request, db: Session = Depends(get_db)):
    user_id = request.headers.get("X-User-Id")
    if not user_id:
        raise HTTPException(status_code=401, detail="Not authenticated")
    user = services.get_user_by_id(db, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


@router.get("/users/{user_id}", response_model=UserResponse)
def get_user(user_id: str, request: Request, db: Session = Depends(get_db)):
    role = request.headers.get("X-User-Role", "")
    requester_id = request.headers.get("X-User-Id", "")
    if role != "manager" and requester_id != user_id:
        raise HTTPException(status_code=403, detail="Access denied")
    user = services.get_user_by_id(db, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


@router.get("/users/{manager_id}/team", response_model=list[UserResponse])
def get_team(manager_id: str, request: Request, db: Session = Depends(get_db)):
    role = request.headers.get("X-User-Role", "")
    requester_id = request.headers.get("X-User-Id", "")
    if role != "manager" or requester_id != manager_id:
        raise HTTPException(status_code=403, detail="Access denied")
    return services.get_team_members(db, manager_id)
