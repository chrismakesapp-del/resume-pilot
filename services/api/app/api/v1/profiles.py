import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import (
    get_current_user,
    log_audit_event,
    require_account_membership,
    require_profile_access,
)
from app.core.database import get_db
from app.core.exceptions import AppError
from app.models import (
    FileAsset,
    PrimaryResume,
    PrimaryResumeVersion,
    Profile,
    User,
    VerifiedExperience,
)
from app.schemas.account import (
    PrimaryResumeOut,
    PrimaryResumeVersionOut,
    ProfileCreateRequest,
    ProfileOut,
    ProfileUpdateRequest,
    VerifiedExperienceCreate,
    VerifiedExperienceOut,
)
from app.storage.factory import get_storage_provider

router = APIRouter(tags=["profiles"])


def _hydrate_profile(db: Session, profile: Profile) -> ProfileOut:
    out = ProfileOut.model_validate(profile)
    primary = db.execute(
        select(PrimaryResume).where(
            PrimaryResume.profile_id == profile.id,
            PrimaryResume.is_active.is_(True),
        )
    ).scalar_one_or_none()
    if primary:
        p_out = PrimaryResumeOut.model_validate(primary)
        if primary.active_version_id:
            ver = db.get(PrimaryResumeVersion, primary.active_version_id)
            if ver:
                p_out.active_version = PrimaryResumeVersionOut.model_validate(ver)
        out.active_primary_resume = p_out

    exps = db.execute(
        select(VerifiedExperience)
        .where(VerifiedExperience.profile_id == profile.id)
        .order_by(VerifiedExperience.created_at.desc())
    ).scalars().all()
    out.verified_experiences = [VerifiedExperienceOut.model_validate(e) for e in exps]
    return out


@router.get("/accounts/{account_id}/profiles", response_model=list[ProfileOut])
def list_profiles(
    account_id: uuid.UUID,
    include_archived: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_account_membership(db, current_user, account_id)
    stmt = select(Profile).where(Profile.account_id == account_id)
    if not include_archived:
        stmt = stmt.where(Profile.is_archived.is_(False))
    stmt = stmt.order_by(Profile.is_default.desc(), Profile.created_at.asc())
    profiles = db.execute(stmt).scalars().all()
    return [_hydrate_profile(db, p) for p in profiles]


@router.post(
    "/accounts/{account_id}/profiles",
    response_model=ProfileOut,
    status_code=status.HTTP_201_CREATED,
)
def create_profile(
    account_id: uuid.UUID,
    payload: ProfileCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_account_membership(db, current_user, account_id)

    existing_count = db.execute(
        select(Profile.id).where(Profile.account_id == account_id)
    ).all()
    should_be_default = payload.is_default or len(existing_count) == 0

    if should_be_default:
        others = db.execute(
            select(Profile).where(Profile.account_id == account_id, Profile.is_default.is_(True))
        ).scalars().all()
        for other in others:
            other.is_default = False

    profile = Profile(
        account_id=account_id,
        label=payload.label.strip(),
        full_name=payload.full_name.strip(),
        email=payload.email.strip(),
        phone=payload.phone,
        location=payload.location,
        linkedin_url=payload.linkedin_url,
        github_url=payload.github_url,
        portfolio_url=payload.portfolio_url,
        headline=payload.headline,
        summary=payload.summary,
        employment_history_json=payload.employment_history_json,
        education_json=payload.education_json,
        certifications_json=payload.certifications_json,
        technical_skills_json=payload.technical_skills_json,
        projects_json=payload.projects_json,
        career_preferences_json=payload.career_preferences_json,
        target_roles_json=payload.target_roles_json,
        default_prompt_id=payload.default_prompt_id,
        default_template_id=payload.default_template_id,
        preferred_length=payload.preferred_length,
        filename_pattern=payload.filename_pattern,
        is_default=should_be_default,
    )
    db.add(profile)
    db.flush()

    log_audit_event(
        db,
        action="profile.created",
        resource_type="profile",
        resource_id=profile.id,
        account_id=account_id,
        user_id=current_user.id,
        request=request,
    )
    db.commit()
    db.refresh(profile)
    return _hydrate_profile(db, profile)


@router.get("/profiles/{profile_id}", response_model=ProfileOut)
def get_profile(
    profile_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile, _, _ = require_profile_access(db, current_user, profile_id)
    return _hydrate_profile(db, profile)


@router.patch("/profiles/{profile_id}", response_model=ProfileOut)
def update_profile(
    profile_id: uuid.UUID,
    payload: ProfileUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile, account, _ = require_profile_access(db, current_user, profile_id)
    updates = payload.model_dump(exclude_unset=True)

    if updates.get("is_default") is True:
        others = db.execute(
            select(Profile).where(
                Profile.account_id == account.id,
                Profile.id != profile.id,
                Profile.is_default.is_(True),
            )
        ).scalars().all()
        for other in others:
            other.is_default = False

    for field, value in updates.items():
        setattr(profile, field, value)

    log_audit_event(
        db,
        action="profile.updated",
        resource_type="profile",
        resource_id=profile.id,
        account_id=account.id,
        user_id=current_user.id,
        request=request,
    )
    db.commit()
    db.refresh(profile)
    return _hydrate_profile(db, profile)


@router.post("/profiles/{profile_id}/duplicate", response_model=ProfileOut, status_code=status.HTTP_201_CREATED)
def duplicate_profile(
    profile_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    src, account, _ = require_profile_access(db, current_user, profile_id)
    clone = Profile(
        account_id=account.id,
        label=f"{src.label} (Copy)",
        full_name=src.full_name,
        email=src.email,
        phone=src.phone,
        location=src.location,
        linkedin_url=src.linkedin_url,
        github_url=src.github_url,
        portfolio_url=src.portfolio_url,
        headline=src.headline,
        summary=src.summary,
        employment_history_json=list(src.employment_history_json),
        education_json=list(src.education_json),
        certifications_json=list(src.certifications_json),
        technical_skills_json=list(src.technical_skills_json),
        projects_json=list(src.projects_json),
        career_preferences_json=dict(src.career_preferences_json),
        target_roles_json=list(src.target_roles_json),
        default_prompt_id=src.default_prompt_id,
        default_template_id=src.default_template_id,
        preferred_length=src.preferred_length,
        filename_pattern=src.filename_pattern,
        is_default=False,
        is_archived=False,
    )
    db.add(clone)
    db.flush()

    log_audit_event(
        db,
        action="profile.duplicated",
        resource_type="profile",
        resource_id=clone.id,
        account_id=account.id,
        user_id=current_user.id,
        request=request,
        metadata={"source_profile_id": str(src.id)},
    )
    db.commit()
    db.refresh(clone)
    return _hydrate_profile(db, clone)


@router.delete("/profiles/{profile_id}")
def delete_profile(
    profile_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile, account, _ = require_profile_access(db, current_user, profile_id)
    storage = get_storage_provider()
    assets = db.execute(select(FileAsset).where(FileAsset.profile_id == profile.id)).scalars().all()
    for asset in assets:
        try:
            storage.delete_object(asset.object_key)
        except Exception:
            pass

    log_audit_event(
        db,
        action="profile.deleted",
        resource_type="profile",
        resource_id=profile.id,
        account_id=account.id,
        user_id=current_user.id,
        request=request,
    )
    db.delete(profile)
    db.commit()
    return {"status": "deleted", "profile_id": str(profile_id)}


@router.get("/profiles/{profile_id}/verified-experiences", response_model=list[VerifiedExperienceOut])
def list_verified_experiences(
    profile_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile, _, _ = require_profile_access(db, current_user, profile_id)
    rows = db.execute(
        select(VerifiedExperience)
        .where(VerifiedExperience.profile_id == profile.id)
        .order_by(VerifiedExperience.created_at.desc())
    ).scalars().all()
    return [VerifiedExperienceOut.model_validate(r) for r in rows]


@router.post(
    "/profiles/{profile_id}/verified-experiences",
    response_model=VerifiedExperienceOut,
    status_code=status.HTTP_201_CREATED,
)
def add_verified_experience(
    profile_id: uuid.UUID,
    payload: VerifiedExperienceCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile, account, _ = require_profile_access(db, current_user, profile_id)
    exp = VerifiedExperience(
        account_id=account.id,
        profile_id=profile.id,
        category=payload.category,
        title=payload.title.strip(),
        organization=payload.organization,
        date_range=payload.date_range,
        description=payload.description.strip(),
        skills_json=payload.skills_json,
        is_verified=payload.is_verified,
    )
    db.add(exp)
    db.commit()
    db.refresh(exp)
    return VerifiedExperienceOut.model_validate(exp)


@router.delete("/profiles/{profile_id}/verified-experiences/{exp_id}")
def delete_verified_experience(
    profile_id: uuid.UUID,
    exp_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile, _, _ = require_profile_access(db, current_user, profile_id)
    exp = db.execute(
        select(VerifiedExperience).where(
            VerifiedExperience.id == exp_id, VerifiedExperience.profile_id == profile.id
        )
    ).scalar_one_or_none()
    if exp is None:
        raise AppError("EXPERIENCE_NOT_FOUND", "Verified experience not found.", status_code=404)
    db.delete(exp)
    db.commit()
    return {"status": "deleted"}
