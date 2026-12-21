from __future__ import annotations

import uuid

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models import (
    Application,
    FileAsset,
    GenerationReport,
    GenerationTask,
    PrimaryResume,
    PrimaryResumeVersion,
    TailoredResume,
    TailoredResumeVersion,
    UploadEvent,
)
from app.storage.factory import get_storage_provider


def _delete_file_asset_if_unused(db: Session, asset_id: uuid.UUID | None) -> None:
    if asset_id is None:
        return
    still_used = db.execute(
        select(PrimaryResumeVersion.id).where(
            or_(
                PrimaryResumeVersion.original_file_asset_id == asset_id,
                PrimaryResumeVersion.structured_file_asset_id == asset_id,
            )
        )
    ).first()
    if still_used:
        return
    still_used = db.execute(
        select(TailoredResumeVersion.id).where(
            or_(
                TailoredResumeVersion.pdf_file_asset_id == asset_id,
                TailoredResumeVersion.json_file_asset_id == asset_id,
            )
        )
    ).first()
    if still_used:
        return
    asset = db.get(FileAsset, asset_id)
    if asset is None:
        return
    try:
        get_storage_provider().delete_object(asset.object_key)
    except Exception:
        pass
    db.delete(asset)


def delete_primary_resume_version(
    db: Session,
    primary_resume: PrimaryResume,
    version_id: uuid.UUID,
) -> dict:
    versions = db.execute(
        select(PrimaryResumeVersion)
        .where(PrimaryResumeVersion.primary_resume_id == primary_resume.id)
        .order_by(PrimaryResumeVersion.version_number.desc())
    ).scalars().all()
    version = next((item for item in versions if item.id == version_id), None)
    if version is None:
        raise AppError("VERSION_NOT_FOUND", "Primary resume version not found.", status_code=404)
    if len(versions) <= 1:
        raise AppError(
            "LAST_VERSION_DELETE_FORBIDDEN",
            "Keep at least one primary resume version.",
            status_code=400,
        )

    remaining = [item for item in versions if item.id != version.id]
    replacement = remaining[0]
    if primary_resume.active_version_id == version.id:
        primary_resume.active_version_id = replacement.id

    tailored = db.execute(
        select(TailoredResume).where(TailoredResume.primary_resume_version_id == version.id)
    ).scalars().all()
    for resume in tailored:
        resume.primary_resume_version_id = primary_resume.active_version_id or replacement.id

    original_asset_id = version.original_file_asset_id
    structured_asset_id = version.structured_file_asset_id
    db.delete(version)
    db.flush()
    _delete_file_asset_if_unused(db, original_asset_id)
    _delete_file_asset_if_unused(db, structured_asset_id)
    return {
        "status": "deleted",
        "deleted_version_id": str(version_id),
        "active_version_id": str(primary_resume.active_version_id) if primary_resume.active_version_id else None,
    }


def delete_older_primary_resume_versions(db: Session, primary_resume: PrimaryResume) -> dict:
    versions = db.execute(
        select(PrimaryResumeVersion)
        .where(PrimaryResumeVersion.primary_resume_id == primary_resume.id)
        .order_by(PrimaryResumeVersion.version_number.desc())
    ).scalars().all()
    keep_id = primary_resume.active_version_id or (versions[0].id if versions else None)
    deleted = 0
    for version in versions:
        if keep_id and version.id == keep_id:
            continue
        delete_primary_resume_version(db, primary_resume, version.id)
        deleted += 1
    return {"status": "deleted", "deleted_count": deleted, "kept_version_id": str(keep_id) if keep_id else None}


def _submitted_version_ids(db: Session, tailored_resume: TailoredResume) -> set[uuid.UUID]:
    app = db.get(Application, tailored_resume.application_id)
    ids: set[uuid.UUID] = set()
    if app and app.submitted_resume_version_id:
        ids.add(app.submitted_resume_version_id)
    return ids


def delete_tailored_resume_version(
    db: Session,
    tailored_resume: TailoredResume,
    version_id: uuid.UUID,
) -> dict:
    versions = db.execute(
        select(TailoredResumeVersion)
        .where(TailoredResumeVersion.tailored_resume_id == tailored_resume.id)
        .order_by(TailoredResumeVersion.version_number.desc())
    ).scalars().all()
    version = next((item for item in versions if item.id == version_id), None)
    if version is None:
        raise AppError("VERSION_NOT_FOUND", "Tailored resume version not found.", status_code=404)
    if version.id in _submitted_version_ids(db, tailored_resume):
        raise AppError(
            "SUBMITTED_VERSION_DELETE_FORBIDDEN",
            "The submitted resume version cannot be deleted.",
            status_code=400,
        )

    remaining = [item for item in versions if item.id != version.id]
    app = db.get(Application, tailored_resume.application_id)

    db.execute(delete(UploadEvent).where(UploadEvent.tailored_resume_version_id == version.id))
    reports = db.execute(
        select(GenerationReport).where(GenerationReport.tailored_resume_version_id == version.id)
    ).scalars().all()
    for report in reports:
        report.tailored_resume_version_id = None
    tasks = db.execute(
        select(GenerationTask).where(GenerationTask.tailored_resume_version_id == version.id)
    ).scalars().all()
    for task in tasks:
        task.tailored_resume_version_id = remaining[0].id if remaining else None

    pdf_asset_id = version.pdf_file_asset_id
    json_asset_id = version.json_file_asset_id
    db.delete(version)
    db.flush()
    _delete_file_asset_if_unused(db, pdf_asset_id)
    _delete_file_asset_if_unused(db, json_asset_id)

    if not remaining:
        if app and app.active_tailored_resume_id == tailored_resume.id:
            app.active_tailored_resume_id = None
        if app and app.uploaded_resume_version_id == version.id:
            app.uploaded_resume_version_id = None
        db.delete(tailored_resume)
        return {
            "status": "deleted",
            "deleted_version_id": str(version_id),
            "deleted_resume": True,
            "latest_version_id": None,
        }

    if tailored_resume.latest_version_id == version.id:
        tailored_resume.latest_version_id = remaining[0].id
    if app and app.uploaded_resume_version_id == version.id:
        app.uploaded_resume_version_id = tailored_resume.latest_version_id
    return {
        "status": "deleted",
        "deleted_version_id": str(version_id),
        "deleted_resume": False,
        "latest_version_id": str(tailored_resume.latest_version_id) if tailored_resume.latest_version_id else None,
    }


def delete_older_tailored_resume_versions(db: Session, tailored_resume: TailoredResume) -> dict:
    versions = db.execute(
        select(TailoredResumeVersion)
        .where(TailoredResumeVersion.tailored_resume_id == tailored_resume.id)
        .order_by(TailoredResumeVersion.version_number.desc())
    ).scalars().all()
    keep_ids = {tailored_resume.latest_version_id} if tailored_resume.latest_version_id else set()
    keep_ids.update(_submitted_version_ids(db, tailored_resume))
    deleted = 0
    for version in versions:
        if version.id in keep_ids:
            continue
        result = delete_tailored_resume_version(db, tailored_resume, version.id)
        deleted += 1
        if result.get("deleted_resume"):
            break
    return {
        "status": "deleted",
        "deleted_count": deleted,
        "kept_version_ids": [str(item) for item in keep_ids if item],
    }
