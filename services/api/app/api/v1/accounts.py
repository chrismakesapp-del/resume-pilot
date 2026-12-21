import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.dependencies import (
    get_current_user,
    log_audit_event,
    require_account_membership,
)
from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.security import utcnow
from app.models import (
    Account,
    AccountMembership,
    Application,
    AuditLog,
    FileAsset,
    GenerationTask,
    InterviewRecord,
    JobDescriptionVersion,
    JobPosting,
    Profile,
    TailoredResume,
    TailoredResumeVersion,
    User,
)
from app.schemas.account import AccountCreateRequest, AccountOut, AccountUpdateRequest
from app.services.match_estimate import display_match_score
from app.services.account_service import (
    count_owned_accounts,
    ensure_user_account,
    slugify_account_name,
)
from app.storage.factory import get_storage_provider

router = APIRouter(prefix="/accounts", tags=["accounts"])


@router.get("", response_model=list[AccountOut])
def list_accounts(
    include_archived: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ensure_user_account(db, current_user)
    db.commit()
    stmt = (
        select(Account, AccountMembership.role)
        .join(AccountMembership, AccountMembership.account_id == Account.id)
        .where(AccountMembership.user_id == current_user.id)
    )
    if not include_archived:
        stmt = stmt.where(Account.is_archived.is_(False))
    stmt = stmt.order_by(Account.created_at.asc())

    rows = db.execute(stmt).all()
    results: list[AccountOut] = []
    for account, role in rows:
        item = AccountOut.model_validate(account)
        item.role = role
        results.append(item)
    return results


@router.post("", response_model=AccountOut, status_code=status.HTTP_201_CREATED)
def create_account(
    payload: AccountCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if count_owned_accounts(db, current_user.id) >= 1:
        raise AppError(
            "ACCOUNT_ALREADY_EXISTS",
            "Each user has one account. Create additional professional profiles instead of additional accounts.",
            status_code=409,
        )

    account = Account(
        name=payload.name.strip(),
        slug=slugify_account_name(payload.name),
        created_by_user_id=current_user.id,
        retention_days=payload.retention_days,
    )
    db.add(account)
    db.flush()

    membership = AccountMembership(account_id=account.id, user_id=current_user.id, role="owner")
    db.add(membership)

    log_audit_event(
        db,
        action="account.created",
        resource_type="account",
        resource_id=account.id,
        account_id=account.id,
        user_id=current_user.id,
        request=request,
    )
    db.commit()
    db.refresh(account)
    out = AccountOut.model_validate(account)
    out.role = "owner"
    return out


@router.get("/{account_id}", response_model=AccountOut)
def get_account(
    account_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account, membership = require_account_membership(db, current_user, account_id)
    out = AccountOut.model_validate(account)
    out.role = membership.role
    return out


@router.patch("/{account_id}", response_model=AccountOut)
def update_account(
    account_id: uuid.UUID,
    payload: AccountUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account, membership = require_account_membership(
        db, current_user, account_id, allowed_roles=("owner", "admin")
    )
    if payload.name is not None:
        account.name = payload.name.strip()
    if payload.is_archived is not None:
        if payload.is_archived and count_owned_accounts(db, current_user.id) <= 1:
            raise AppError(
                "SOLE_ACCOUNT_ARCHIVE_FORBIDDEN",
                "Your account represents your user identity and cannot be archived.",
                status_code=400,
            )
        account.is_archived = payload.is_archived
    if payload.retention_days is not None:
        account.retention_days = payload.retention_days
    if payload.settings_json is not None:
        merged = dict(account.settings_json or {})
        merged.update(payload.settings_json)
        account.settings_json = merged

    log_audit_event(
        db,
        action="account.updated",
        resource_type="account",
        resource_id=account.id,
        account_id=account.id,
        user_id=current_user.id,
        request=request,
    )
    db.commit()
    db.refresh(account)
    out = AccountOut.model_validate(account)
    out.role = membership.role
    return out


@router.delete("/{account_id}")
def delete_account(
    account_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account, _ = require_account_membership(db, current_user, account_id, allowed_roles=("owner",))
    if count_owned_accounts(db, current_user.id) <= 1:
        raise AppError(
            "SOLE_ACCOUNT_DELETE_FORBIDDEN",
            "Your account represents your user identity. Delete the user from settings to remove it.",
            status_code=400,
        )
    storage = get_storage_provider()
    assets = db.execute(select(FileAsset).where(FileAsset.account_id == account.id)).scalars().all()
    for asset in assets:
        try:
            storage.delete_object(asset.object_key)
        except Exception:
            pass

    log_audit_event(
        db,
        action="account.deleted",
        resource_type="account",
        resource_id=account.id,
        account_id=None,
        user_id=current_user.id,
        request=request,
    )
    db.delete(account)
    db.commit()
    return {"status": "deleted", "account_id": str(account_id)}


@router.get("/{account_id}/dashboard")
def get_account_dashboard(
    account_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_account_membership(db, current_user, account_id)

    total_profiles = db.execute(
        select(func.count(Profile.id)).where(
            Profile.account_id == account_id, Profile.is_archived.is_(False)
        )
    ).scalar_one()

    tracked_application = Application.submitted_resume_version_id.isnot(None)
    total_generated_resumes = db.execute(
        select(func.count(TailoredResumeVersion.id))
        .join(TailoredResume, TailoredResume.id == TailoredResumeVersion.tailored_resume_id)
        .join(Application, Application.id == TailoredResume.application_id)
        .where(TailoredResume.account_id == account_id, tracked_application)
    ).scalar_one()

    total_applications = db.execute(
        select(func.count(Application.id)).where(
            Application.account_id == account_id, tracked_application
        )
    ).scalar_one()

    week_ago = utcnow() - timedelta(days=7)
    applications_this_week = db.execute(
        select(func.count(Application.id)).where(
            Application.account_id == account_id,
            tracked_application,
            Application.applied_at >= week_ago,
        )
    ).scalar_one()

    upcoming_interviews_rows = db.execute(
        select(InterviewRecord, Application, JobPosting)
        .join(Application, Application.id == InterviewRecord.application_id)
        .join(JobPosting, JobPosting.id == Application.job_posting_id)
        .where(InterviewRecord.account_id == account_id, tracked_application)
        .order_by(InterviewRecord.scheduled_at.asc())
        .limit(10)
    ).all()
    upcoming_interviews = [
        {
            "id": str(iv.id),
            "application_id": str(app.id),
            "company_name": jp.company_name,
            "job_title": jp.original_title,
            "round_name": iv.round_name,
            "scheduled_at": iv.scheduled_at.isoformat() if iv.scheduled_at else None,
        }
        for iv, app, jp in upcoming_interviews_rows
    ]

    status_rows = db.execute(
        select(Application.status, func.count(Application.id))
        .where(Application.account_id == account_id, tracked_application)
        .group_by(Application.status)
    ).all()
    status_distribution = {st: int(cnt) for st, cnt in status_rows}

    recent_gen_rows = db.execute(
        select(GenerationTask, Application, JobPosting, Profile)
        .join(Application, Application.id == GenerationTask.application_id)
        .join(JobPosting, JobPosting.id == Application.job_posting_id)
        .join(Profile, Profile.id == GenerationTask.profile_id)
        .where(GenerationTask.account_id == account_id, tracked_application)
        .order_by(GenerationTask.created_at.desc())
        .limit(8)
    ).all()
    recent_generations = []
    for t, app, jp, prof in recent_gen_rows:
        latest_resume = None
        if app.active_tailored_resume_id:
            tailored = db.get(TailoredResume, app.active_tailored_resume_id)
            if tailored and tailored.latest_version_id:
                latest_resume = db.get(TailoredResumeVersion, tailored.latest_version_id)
        jd_version = (
            db.get(JobDescriptionVersion, app.job_description_version_id)
            if app.job_description_version_id
            else None
        )
        recent_generations.append(
            {
                "task_id": str(t.id),
                "application_id": str(app.id),
                "tailored_resume_id": str(t.tailored_resume_id) if t.tailored_resume_id else None,
                "company_name": jp.company_name,
                "job_title": jp.original_title,
                "profile_name": prof.full_name,
                "status": t.status,
                "progress_percent": t.progress_percent,
                "match_score": display_match_score(
                    latest_resume.structured_json if latest_resume else None,
                    jd_version.cleaned_description if jd_version else "",
                    jp.original_title,
                ),
                "provider": t.provider_name,
                "model": t.model_name,
                "created_at": t.created_at.isoformat(),
            }
        )

    recent_activity_rows = db.execute(
        select(AuditLog)
        .where(AuditLog.account_id == account_id)
        .order_by(AuditLog.created_at.desc())
        .limit(12)
    ).scalars().all()
    recent_activity = [
        {
            "id": str(a.id),
            "action": a.action,
            "resource_type": a.resource_type,
            "resource_id": a.resource_id,
            "created_at": a.created_at.isoformat(),
        }
        for a in recent_activity_rows
    ]

    return {
        "kpis": {
            "total_profiles": int(total_profiles),
            "total_generated_resumes": int(total_generated_resumes),
            "total_applications": int(total_applications),
            "applications_this_week": int(applications_this_week),
            "upcoming_interviews_count": len(upcoming_interviews),
        },
        "status_distribution": status_distribution,
        "upcoming_interviews": upcoming_interviews,
        "recent_generations": recent_generations,
        "recent_activity": recent_activity,
    }
