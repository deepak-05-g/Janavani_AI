"""Authentication endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import AuditEvent, User
from ..schemas import LoginRequest, LoginResponse, UserSummary
from ..security import create_access_token, get_current_user, verify_password

router = APIRouter(prefix="/v1/auth", tags=["auth"])


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> LoginResponse:
    username = payload.username.strip()
    user = db.scalar(select(User).where(User.username == username, User.is_active.is_(True)))
    if user is None or not verify_password(payload.password, user.password_hash):
        db.add(
            AuditEvent(
                event_type="auth.login_failed",
                detail=f"Failed login attempt for username '{username}'.",
            )
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password.")

    token, ttl = create_access_token(user)
    db.add(
        AuditEvent(
            event_type="auth.login_success",
            actor_id=user.id,
            detail=f"Authenticated user '{user.username}' ({user.role}).",
        )
    )
    db.commit()
    return LoginResponse(
        access_token=token,
        expires_in=ttl,
        user=UserSummary(
            id=user.id,
            username=user.username,
            display_name=user.display_name,
            role=user.role,
        ),
    )


@router.get("/me", response_model=UserSummary)
def current_profile(user: User = Depends(get_current_user)) -> UserSummary:
    return UserSummary(
        id=user.id,
        username=user.username,
        display_name=user.display_name,
        role=user.role,
    )
