import uuid
from typing import Any

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.security import decode_access_token
from app.models import Account, AccountMembership, AuditLog, Profile, User

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or not credentials.credentials:
        raise AppError("UNAUTHORIZED", "Authentication credentials were not provided.", status_code=401)
    try:
        payload = decode_access_token(credentials.credentials)
        user_id = uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise AppError("INVALID_TOKEN", "Invalid or expired access token.", status_code=401) from exc

    user = db.get(User, user_id)
    if user is None or not user.is_active or user.deleted_at is not None:
        raise AppError("UNAUTHORIZED", "User account is inactive or no longer exists.", status_code=401)
    return user


def require_account_membership(
    db: Session,
    user: User,
    account_id: uuid.UUID,
    allowed_roles: tuple[str, ...] = ("owner", "admin", "member"),
) -> tuple[Account, AccountMembership]:
    stmt = (
        select(Account, AccountMembership)
        .join(AccountMembership, AccountMembership.account_id == Account.id)
        .where(
            Account.id == account_id,
            AccountMembership.user_id == user.id,
        )
    )
    row = db.execute(stmt).first()
    if row is None:
        raise AppError("ACCOUNT_NOT_FOUND", "Account not found or access denied.", status_code=404)
    account, membership = row
    if membership.role not in allowed_roles:
        raise AppError("FORBIDDEN", "Insufficient role permissions for this account.", status_code=403)
    return account, membership


def require_profile_access(
    db: Session,
    user: User,
    profile_id: uuid.UUID,
    allowed_roles: tuple[str, ...] = ("owner", "admin", "member"),
) -> tuple[Profile, Account, AccountMembership]:
    stmt = (
        select(Profile, Account, AccountMembership)
        .join(Account, Account.id == Profile.account_id)
        .join(AccountMembership, AccountMembership.account_id == Account.id)
        .where(
            Profile.id == profile_id,
            AccountMembership.user_id == user.id,
        )
    )
    row = db.execute(stmt).first()
    if row is None:
        raise AppError("PROFILE_NOT_FOUND", "Profile not found or access denied.", status_code=404)
    profile, account, membership = row
    if membership.role not in allowed_roles:
        raise AppError("FORBIDDEN", "Insufficient permissions for this profile.", status_code=403)
    return profile, account, membership


def log_audit_event(
    db: Session,
    *,
    action: str,
    resource_type: str,
    resource_id: str | uuid.UUID | None = None,
    account_id: uuid.UUID | None = None,
    user_id: uuid.UUID | None = None,
    request: Request | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    """Persist sanitized audit log entry (never store raw resumes, tokens, or secrets)."""
    ip_address = request.client.host if request and request.client else None
    user_agent = request.headers.get("user-agent") if request else None
    entry = AuditLog(
        account_id=account_id,
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id else None,
        ip_address=ip_address,
        user_agent=user_agent[:500] if user_agent else None,
        metadata_json=metadata or {},
    )
    db.add(entry)
