import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, log_audit_event
from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.rate_limit import enforce_rate_limit
from app.core.security import (
    create_access_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    utcnow,
    verify_password,
)
from app.models import RefreshToken, User
from app.schemas.auth import (
    AuthTokenResponse,
    LoginRequest,
    LogoutRequest,
    PasswordResetConfirmBody,
    PasswordResetRequestBody,
    RefreshRequest,
    RegisterRequest,
    SessionOut,
    UserOut,
    UserUpdateRequest,
    VerifyEmailRequest,
)
from app.services.account_service import ensure_user_account, get_primary_membership

router = APIRouter(prefix="/auth", tags=["auth"])


def _issue_session_tokens(
    db: Session,
    user: User,
    request: Request,
    device_info: str | None = None,
    family_id: uuid.UUID | None = None,
) -> tuple[str, int, str, RefreshToken]:
    settings = get_settings()
    access_token, expires_in = create_access_token(user.id, user.email)
    raw_refresh = generate_opaque_token(48)
    refresh_row = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(raw_refresh),
        family_id=family_id or uuid.uuid4(),
        device_info=device_info or (request.headers.get("user-agent") or "")[:250],
        ip_address=request.client.host if request.client else None,
        expires_at=utcnow() + timedelta(days=settings.refresh_token_expire_days),
    )
    db.add(refresh_row)
    db.flush()
    return access_token, expires_in, raw_refresh, refresh_row


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    enforce_rate_limit(request, "auth_register", settings.rate_limit_auth_per_minute)

    email = payload.email.lower().strip()
    existing = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if existing is not None:
        raise AppError("EMAIL_ALREADY_REGISTERED", "An account with this email already exists.", status_code=409)

    raw_verify_token = generate_opaque_token(32)
    user = User(
        email=email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        email_verified=False,
        verification_token_hash=hash_token(raw_verify_token),
        verification_token_expires_at=utcnow() + timedelta(hours=24),
    )
    db.add(user)
    db.flush()

    default_account_name = (payload.account_name or f"{user.full_name}'s Account").strip()
    account = ensure_user_account(db, user, default_account_name)

    access_token, expires_in, raw_refresh, _ = _issue_session_tokens(db, user, request)
    log_audit_event(
        db,
        action="user.registered",
        resource_type="user",
        resource_id=user.id,
        account_id=account.id,
        user_id=user.id,
        request=request,
    )
    db.commit()
    db.refresh(user)

    return AuthTokenResponse(
        access_token=access_token,
        refresh_token=raw_refresh,
        expires_in=expires_in,
        user=UserOut.model_validate(user),
        default_account_id=account.id,
        verification_token_preview=raw_verify_token if settings.app_env != "production" else None,
    )


@router.post("/login", response_model=AuthTokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    enforce_rate_limit(request, "auth_login", settings.rate_limit_auth_per_minute)

    email = payload.email.lower().strip()
    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if user is None or not user.is_active or user.deleted_at is not None:
        raise AppError("INVALID_CREDENTIALS", "Invalid email or password.", status_code=401)
    if not verify_password(payload.password, user.password_hash):
        raise AppError("INVALID_CREDENTIALS", "Invalid email or password.", status_code=401)

    access_token, expires_in, raw_refresh, _ = _issue_session_tokens(
        db, user, request, device_info=payload.device_info
    )
    account = ensure_user_account(db, user)
    first_membership = get_primary_membership(db, user.id)

    log_audit_event(
        db,
        action="user.logged_in",
        resource_type="user",
        resource_id=user.id,
        account_id=account.id,
        user_id=user.id,
        request=request,
    )
    db.commit()

    return AuthTokenResponse(
        access_token=access_token,
        refresh_token=raw_refresh,
        expires_in=expires_in,
        user=UserOut.model_validate(user),
        default_account_id=first_membership.account_id if first_membership else account.id,
    )


@router.post("/refresh", response_model=AuthTokenResponse)
def refresh_tokens(payload: RefreshRequest, request: Request, db: Session = Depends(get_db)):
    token_hash = hash_token(payload.refresh_token)
    stored = db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash)
    ).scalar_one_or_none()
    if stored is None:
        raise AppError("INVALID_REFRESH_TOKEN", "Refresh token is invalid.", status_code=401)

    now = utcnow()
    # Reuse detection: if an already-revoked refresh token is presented, revoke its entire family
    if stored.revoked_at is not None:
        family_tokens = db.execute(
            select(RefreshToken).where(
                RefreshToken.family_id == stored.family_id,
                RefreshToken.revoked_at.is_(None),
            )
        ).scalars().all()
        for ft in family_tokens:
            ft.revoked_at = now
        log_audit_event(
            db,
            action="auth.refresh_token_reuse_detected",
            resource_type="refresh_token",
            resource_id=stored.family_id,
            user_id=stored.user_id,
            request=request,
        )
        db.commit()
        raise AppError(
            "REFRESH_TOKEN_REUSED",
            "Refresh token reuse detected. Session family has been revoked; please sign in again.",
            status_code=401,
        )

    expires_at = stored.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=now.tzinfo)
    if expires_at < now:
        stored.revoked_at = now
        db.commit()
        raise AppError("REFRESH_TOKEN_EXPIRED", "Refresh token has expired.", status_code=401)

    user = db.get(User, stored.user_id)
    if user is None or not user.is_active or user.deleted_at is not None:
        raise AppError("UNAUTHORIZED", "User is no longer active.", status_code=401)

    access_token, expires_in, raw_refresh, replacement = _issue_session_tokens(
        db, user, request, device_info=stored.device_info, family_id=stored.family_id
    )
    stored.revoked_at = now
    stored.replaced_by_id = replacement.id

    account = ensure_user_account(db, user)
    first_membership = get_primary_membership(db, user.id)
    db.commit()

    return AuthTokenResponse(
        access_token=access_token,
        refresh_token=raw_refresh,
        expires_in=expires_in,
        user=UserOut.model_validate(user),
        default_account_id=first_membership.account_id if first_membership else account.id,
    )


@router.post("/logout")
def logout(
    payload: LogoutRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    now = utcnow()
    if payload.refresh_token:
        stored = db.execute(
            select(RefreshToken).where(
                RefreshToken.token_hash == hash_token(payload.refresh_token),
                RefreshToken.user_id == current_user.id,
            )
        ).scalar_one_or_none()
        if stored:
            family_tokens = db.execute(
                select(RefreshToken).where(
                    RefreshToken.family_id == stored.family_id,
                    RefreshToken.revoked_at.is_(None),
                )
            ).scalars().all()
            for ft in family_tokens:
                ft.revoked_at = now
    else:
        active = db.execute(
            select(RefreshToken).where(
                RefreshToken.user_id == current_user.id,
                RefreshToken.revoked_at.is_(None),
            )
        ).scalars().all()
        for ft in active:
            ft.revoked_at = now

    log_audit_event(
        db,
        action="user.logged_out",
        resource_type="user",
        resource_id=current_user.id,
        user_id=current_user.id,
        request=request,
    )
    db.commit()
    return {"status": "logged_out"}


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return UserOut.model_validate(current_user)


@router.patch("/me", response_model=UserOut)
def update_me(
    payload: UserUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()
    if payload.new_password:
        if not payload.current_password or not verify_password(payload.current_password, current_user.password_hash):
            raise AppError("INVALID_PASSWORD", "Current password is incorrect.", status_code=400)
        current_user.password_hash = hash_password(payload.new_password)

    log_audit_event(
        db,
        action="user.updated",
        resource_type="user",
        resource_id=current_user.id,
        user_id=current_user.id,
        request=request,
    )
    db.commit()
    db.refresh(current_user)
    return UserOut.model_validate(current_user)


@router.delete("/me")
def delete_me(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    current_user.is_active = False
    current_user.deleted_at = utcnow()
    active_tokens = db.execute(
        select(RefreshToken).where(
            RefreshToken.user_id == current_user.id,
            RefreshToken.revoked_at.is_(None),
        )
    ).scalars().all()
    for t in active_tokens:
        t.revoked_at = utcnow()

    log_audit_event(
        db,
        action="user.deleted",
        resource_type="user",
        resource_id=current_user.id,
        user_id=current_user.id,
        request=request,
    )
    db.commit()
    return {"status": "deleted"}


@router.post("/verify-email")
def verify_email(payload: VerifyEmailRequest, db: Session = Depends(get_db)):
    token_hash = hash_token(payload.token)
    user = db.execute(select(User).where(User.verification_token_hash == token_hash)).scalar_one_or_none()
    if user is None:
        raise AppError("INVALID_VERIFICATION_TOKEN", "Verification token is invalid.", status_code=400)
    user.email_verified = True
    user.verification_token_hash = None
    user.verification_token_expires_at = None
    db.commit()
    return {"status": "verified"}


@router.post("/password-reset/request")
def request_password_reset(payload: PasswordResetRequestBody, db: Session = Depends(get_db)):
    settings = get_settings()
    user = db.execute(select(User).where(User.email == payload.email.lower().strip())).scalar_one_or_none()
    preview = None
    if user is not None and user.is_active:
        raw_reset = generate_opaque_token(32)
        user.reset_token_hash = hash_token(raw_reset)
        user.reset_token_expires_at = utcnow() + timedelta(hours=2)
        db.commit()
        if settings.app_env != "production":
            preview = raw_reset
    return {
        "status": "reset_requested",
        "reset_token_preview": preview,
    }


@router.post("/password-reset/confirm")
def confirm_password_reset(payload: PasswordResetConfirmBody, db: Session = Depends(get_db)):
    user = db.execute(
        select(User).where(User.reset_token_hash == hash_token(payload.token))
    ).scalar_one_or_none()
    if user is None:
        raise AppError("INVALID_RESET_TOKEN", "Password reset token is invalid.", status_code=400)
    now = utcnow()
    exp = user.reset_token_expires_at
    if exp is not None:
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=now.tzinfo)
        if exp < now:
            raise AppError("RESET_TOKEN_EXPIRED", "Password reset token has expired.", status_code=400)

    user.password_hash = hash_password(payload.new_password)
    user.reset_token_hash = None
    user.reset_token_expires_at = None
    db.commit()
    return {"status": "password_reset_complete"}


@router.get("/sessions", response_model=list[SessionOut])
def list_sessions(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(
        select(RefreshToken)
        .where(RefreshToken.user_id == current_user.id, RefreshToken.revoked_at.is_(None))
        .order_by(RefreshToken.created_at.desc())
    ).scalars().all()
    return [SessionOut.model_validate(r) for r in rows]


@router.delete("/sessions/{session_id}")
def revoke_session(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    token = db.execute(
        select(RefreshToken).where(
            RefreshToken.id == session_id, RefreshToken.user_id == current_user.id
        )
    ).scalar_one_or_none()
    if token is None:
        raise AppError("SESSION_NOT_FOUND", "Session not found.", status_code=404)
    token.revoked_at = utcnow()
    db.commit()
    return {"status": "revoked"}
