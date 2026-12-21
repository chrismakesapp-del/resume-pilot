import json
import uuid

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.dependencies import (
    get_current_user,
    log_audit_event,
    require_account_membership,
    require_profile_access,
)
from app.core.database import get_db
from app.core.exceptions import AppError
from app.models import FileAsset, PrimaryResume, PrimaryResumeVersion, User
from app.schemas.account import (
    ActivatePrimaryResumeRequest,
    PrimaryResumeOut,
    PrimaryResumeVersionOut,
    PrimaryResumeVersionUpdateRequest,
)
from app.services.resume_parser import (
    extract_resume_text,
    parse_resume_text_to_structured,
    validate_resume_upload,
)
from app.services.skill_bank import merge_skill_categories
from app.services.version_cleanup import (
    delete_older_primary_resume_versions,
    delete_primary_resume_version,
)
from app.storage.base import StorageKeyBuilder, compute_sha256
from app.storage.factory import get_storage_provider

router = APIRouter(tags=["primary-resumes"])


def _require_primary_resume(
    db: Session, user: User, primary_resume_id: uuid.UUID
) -> PrimaryResume:
    pr = db.get(PrimaryResume, primary_resume_id)
    if pr is None:
        raise AppError("PRIMARY_RESUME_NOT_FOUND", "Primary resume not found.", status_code=404)
    require_account_membership(db, user, pr.account_id)
    return pr


@router.post(
    "/profiles/{profile_id}/primary-resumes",
    response_model=PrimaryResumeOut,
    status_code=status.HTTP_201_CREATED,
)
async def upload_primary_resume(
    profile_id: uuid.UUID,
    request: Request,
    file: UploadFile = File(...),
    title: str = Form(default="Primary Resume"),
    confirm_immediately: bool = Form(default=True),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile, account, _ = require_profile_access(db, current_user, profile_id)
    data = await file.read()
    filename = file.filename or "resume.pdf"
    ext = validate_resume_upload(filename, file.content_type, data)
    raw_text = extract_resume_text(ext, data)

    structured = parse_resume_text_to_structured(
        raw_text,
        fallback_identity={
            "full_name": profile.full_name,
            "email": profile.email,
            "phone": profile.phone,
            "location": profile.location,
            "linkedin_url": profile.linkedin_url,
            "github_url": profile.github_url,
            "portfolio_url": profile.portfolio_url,
            "headline": profile.headline,
            "summary": profile.summary,
        },
    )
    structured_dict = structured.model_dump()

    # Reuse existing PrimaryResume header for this profile so version history increments cleanly
    primary_resume = db.execute(
        select(PrimaryResume).where(
            PrimaryResume.account_id == account.id,
            PrimaryResume.profile_id == profile.id,
            PrimaryResume.is_active.is_(True),
        )
    ).scalar_one_or_none()
    if primary_resume is None:
        primary_resume = PrimaryResume(
            account_id=account.id,
            profile_id=profile.id,
            title=title.strip() or "Primary Resume",
            is_active=True,
        )
        db.add(primary_resume)
        db.flush()

    max_ver = db.execute(
        select(func.coalesce(func.max(PrimaryResumeVersion.version_number), 0)).where(
            PrimaryResumeVersion.primary_resume_id == primary_resume.id
        )
    ).scalar_one()
    next_version_number = int(max_ver) + 1
    version_id = uuid.uuid4()

    storage = get_storage_provider()
    orig_key = StorageKeyBuilder.primary_resume_original(account.id, profile.id, version_id, ext)
    orig_content_type = (
        "application/pdf"
        if ext == ".pdf"
        else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    orig_stored = storage.put_bytes(orig_key, data, orig_content_type)
    orig_asset = FileAsset(
        account_id=account.id,
        profile_id=profile.id,
        storage_provider=orig_stored.provider,
        bucket=orig_stored.bucket,
        object_key=orig_stored.object_key,
        filename=filename,
        content_type=orig_stored.content_type,
        size_bytes=orig_stored.size_bytes,
        sha256_checksum=orig_stored.sha256_checksum,
    )
    db.add(orig_asset)

    struct_bytes = json.dumps(structured_dict, indent=2).encode("utf-8")
    struct_key = StorageKeyBuilder.primary_resume_structured(account.id, profile.id, version_id)
    struct_stored = storage.put_bytes(struct_key, struct_bytes, "application/json")
    struct_asset = FileAsset(
        account_id=account.id,
        profile_id=profile.id,
        storage_provider=struct_stored.provider,
        bucket=struct_stored.bucket,
        object_key=struct_stored.object_key,
        filename="structured.json",
        content_type=struct_stored.content_type,
        size_bytes=struct_stored.size_bytes,
        sha256_checksum=struct_stored.sha256_checksum,
    )
    db.add(struct_asset)
    db.flush()

    version = PrimaryResumeVersion(
        id=version_id,
        primary_resume_id=primary_resume.id,
        version_number=next_version_number,
        original_filename=filename,
        original_file_asset_id=orig_asset.id,
        structured_file_asset_id=struct_asset.id,
        raw_text=raw_text,
        structured_json=structured_dict,
        parse_status="parsed",
        is_confirmed=confirm_immediately,
        content_sha256=compute_sha256(data),
    )
    db.add(version)
    db.flush()

    primary_resume.active_version_id = version.id

    # Keep profile structured fields synchronized with confirmed primary resume
    if not profile.headline and structured.headline:
        profile.headline = structured.headline
    if not profile.summary and structured.summary:
        profile.summary = structured.summary
    if structured.experience:
        profile.employment_history_json = [e.model_dump() for e in structured.experience]
    if structured.education:
        profile.education_json = [e.model_dump() for e in structured.education]
    if structured.certifications:
        profile.certifications_json = [c.model_dump() for c in structured.certifications]
    if structured.skill_categories:
        profile.technical_skills_json = merge_skill_categories(
            profile.technical_skills_json,
            [s.model_dump() for s in structured.skill_categories],
        )
    if structured.projects:
        profile.projects_json = [p.model_dump() for p in structured.projects]

    log_audit_event(
        db,
        action="primary_resume.uploaded",
        resource_type="primary_resume",
        resource_id=primary_resume.id,
        account_id=account.id,
        user_id=current_user.id,
        request=request,
        metadata={"profile_id": str(profile.id), "version_number": next_version_number},
    )
    db.commit()
    db.refresh(primary_resume)
    db.refresh(version)

    out = PrimaryResumeOut.model_validate(primary_resume)
    out.active_version = PrimaryResumeVersionOut.model_validate(version)
    return out


@router.get("/profiles/{profile_id}/primary-resumes", response_model=list[PrimaryResumeOut])
def list_primary_resumes(
    profile_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile, _, _ = require_profile_access(db, current_user, profile_id)
    rows = db.execute(
        select(PrimaryResume)
        .where(PrimaryResume.profile_id == profile.id)
        .order_by(PrimaryResume.is_active.desc(), PrimaryResume.created_at.desc())
    ).scalars().all()
    results: list[PrimaryResumeOut] = []
    for pr in rows:
        item = PrimaryResumeOut.model_validate(pr)
        if pr.active_version_id:
            ver = db.get(PrimaryResumeVersion, pr.active_version_id)
            if ver:
                item.active_version = PrimaryResumeVersionOut.model_validate(ver)
        results.append(item)
    return results


@router.get("/primary-resumes/{primary_resume_id}/versions", response_model=list[PrimaryResumeVersionOut])
def list_primary_resume_versions(
    primary_resume_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pr = _require_primary_resume(db, current_user, primary_resume_id)
    versions = db.execute(
        select(PrimaryResumeVersion)
        .where(PrimaryResumeVersion.primary_resume_id == pr.id)
        .order_by(PrimaryResumeVersion.version_number.desc())
    ).scalars().all()
    return [PrimaryResumeVersionOut.model_validate(v) for v in versions]


@router.delete("/primary-resumes/{primary_resume_id}/versions/{version_id}")
def delete_primary_resume_version_route(
    primary_resume_id: uuid.UUID,
    version_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pr = _require_primary_resume(db, current_user, primary_resume_id)
    result = delete_primary_resume_version(db, pr, version_id)
    log_audit_event(
        db,
        action="primary_resume.version_deleted",
        resource_type="primary_resume_version",
        resource_id=version_id,
        account_id=pr.account_id,
        user_id=current_user.id,
        request=request,
    )
    db.commit()
    return result


@router.delete("/primary-resumes/{primary_resume_id}/versions")
def delete_older_primary_resume_versions_route(
    primary_resume_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pr = _require_primary_resume(db, current_user, primary_resume_id)
    result = delete_older_primary_resume_versions(db, pr)
    log_audit_event(
        db,
        action="primary_resume.older_versions_deleted",
        resource_type="primary_resume",
        resource_id=pr.id,
        account_id=pr.account_id,
        user_id=current_user.id,
        request=request,
        metadata={"deleted_count": result["deleted_count"]},
    )
    db.commit()
    return result


@router.patch(
    "/primary-resumes/{primary_resume_id}/versions/{version_id}",
    response_model=PrimaryResumeVersionOut,
)
def review_and_confirm_primary_resume_version(
    primary_resume_id: uuid.UUID,
    version_id: uuid.UUID,
    payload: PrimaryResumeVersionUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Save user-corrected structured resume as a new confirmed version (preserving historical versions)."""
    pr = _require_primary_resume(db, current_user, primary_resume_id)
    src_ver = db.execute(
        select(PrimaryResumeVersion).where(
            PrimaryResumeVersion.id == version_id,
            PrimaryResumeVersion.primary_resume_id == pr.id,
        )
    ).scalar_one_or_none()
    if src_ver is None:
        raise AppError("VERSION_NOT_FOUND", "Primary resume version not found.", status_code=404)

    max_ver = db.execute(
        select(func.coalesce(func.max(PrimaryResumeVersion.version_number), 0)).where(
            PrimaryResumeVersion.primary_resume_id == pr.id
        )
    ).scalar_one()
    new_ver_num = int(max_ver) + 1
    new_ver_id = uuid.uuid4()

    structured_dict = payload.structured_resume.model_dump()
    struct_bytes = json.dumps(structured_dict, indent=2).encode("utf-8")
    storage = get_storage_provider()
    struct_key = StorageKeyBuilder.primary_resume_structured(pr.account_id, pr.profile_id, new_ver_id)
    stored = storage.put_bytes(struct_key, struct_bytes, "application/json")
    struct_asset = FileAsset(
        account_id=pr.account_id,
        profile_id=pr.profile_id,
        storage_provider=stored.provider,
        bucket=stored.bucket,
        object_key=stored.object_key,
        filename="structured.json",
        content_type="application/json",
        size_bytes=stored.size_bytes,
        sha256_checksum=stored.sha256_checksum,
    )
    db.add(struct_asset)
    db.flush()

    new_version = PrimaryResumeVersion(
        id=new_ver_id,
        primary_resume_id=pr.id,
        version_number=new_ver_num,
        original_filename=src_ver.original_filename,
        original_file_asset_id=src_ver.original_file_asset_id,
        structured_file_asset_id=struct_asset.id,
        raw_text=src_ver.raw_text,
        structured_json=structured_dict,
        parse_status="confirmed",
        is_confirmed=payload.is_confirmed,
        content_sha256=compute_sha256(struct_bytes),
    )
    db.add(new_version)
    db.flush()
    pr.active_version_id = new_version.id

    log_audit_event(
        db,
        action="primary_resume.version_confirmed",
        resource_type="primary_resume_version",
        resource_id=new_version.id,
        account_id=pr.account_id,
        user_id=current_user.id,
        request=request,
    )
    db.commit()
    db.refresh(new_version)
    return PrimaryResumeVersionOut.model_validate(new_version)


@router.post("/primary-resumes/{primary_resume_id}/activate", response_model=PrimaryResumeOut)
def activate_primary_resume(
    primary_resume_id: uuid.UUID,
    payload: ActivatePrimaryResumeRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pr = _require_primary_resume(db, current_user, primary_resume_id)

    # Deactivate other PrimaryResume headers for this profile
    others = db.execute(
        select(PrimaryResume).where(
            PrimaryResume.profile_id == pr.profile_id, PrimaryResume.id != pr.id
        )
    ).scalars().all()
    for other in others:
        other.is_active = False
    pr.is_active = True

    if payload.version_id:
        ver = db.execute(
            select(PrimaryResumeVersion).where(
                PrimaryResumeVersion.id == payload.version_id,
                PrimaryResumeVersion.primary_resume_id == pr.id,
            )
        ).scalar_one_or_none()
        if ver is None:
            raise AppError("VERSION_NOT_FOUND", "Specified primary resume version not found.", status_code=404)
        pr.active_version_id = ver.id

    log_audit_event(
        db,
        action="primary_resume.activated",
        resource_type="primary_resume",
        resource_id=pr.id,
        account_id=pr.account_id,
        user_id=current_user.id,
        request=request,
    )
    db.commit()
    db.refresh(pr)

    out = PrimaryResumeOut.model_validate(pr)
    if pr.active_version_id:
        active_ver = db.get(PrimaryResumeVersion, pr.active_version_id)
        if active_ver:
            out.active_version = PrimaryResumeVersionOut.model_validate(active_ver)
    return out
