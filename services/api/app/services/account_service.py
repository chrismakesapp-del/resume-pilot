import re
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Account, AccountMembership, User


def slugify_account_name(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return f"{slug or 'account'}-{str(uuid.uuid4())[:6]}"


def count_owned_accounts(db: Session, user_id: uuid.UUID) -> int:
    return int(
        db.execute(
            select(func.count(AccountMembership.id)).where(
                AccountMembership.user_id == user_id,
                AccountMembership.role == "owner",
            )
        ).scalar_one()
    )


def get_primary_membership(db: Session, user_id: uuid.UUID) -> AccountMembership | None:
    return db.execute(
        select(AccountMembership)
        .where(AccountMembership.user_id == user_id)
        .order_by(AccountMembership.created_at.asc())
    ).scalars().first()


def ensure_user_account(db: Session, user: User, account_name: str | None = None) -> Account:
    """Guarantee the user has exactly one primary account representing them."""
    membership = get_primary_membership(db, user.id)
    if membership is not None:
        account = db.get(Account, membership.account_id)
        if account is not None:
            return account

    name = (account_name or f"{user.full_name}'s Account").strip() or f"{user.full_name}'s Account"
    account = Account(
        name=name,
        slug=slugify_account_name(name),
        created_by_user_id=user.id,
    )
    db.add(account)
    db.flush()
    db.add(AccountMembership(account_id=account.id, user_id=user.id, role="owner"))
    db.flush()
    return account
