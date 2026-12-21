import asyncio
import json
import uuid

from fastapi import APIRouter, Depends, Header, Query, Request, Response, status
from fastapi.responses import HTMLResponse, StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.dependencies import (
    get_current_user,
    log_audit_event,
    require_account_membership,
)
from app.core.config import get_settings
from app.core.database import SessionLocal, get_db
from app.core.exceptions import AppError
from app.core.rate_limit import enforce_rate_limit
from app.core.security import utcnow
from app.models import (
    Application,
    ApplicationStatusHistory,
    FileAsset,
    GenerationReport,
    GenerationTask,
    JobDescriptionVersion,
    JobPosting,
    PrimaryResumeVersion,
    Profile,
    TailoredResume,
    TailoredResumeVersion,
    User,
)
from app.schemas.generation import (
    GenerationTaskOut,
    ManualResumeVersionCreateRequest,
    ResumeGenerationCreateRequest,
    TailoredResumeVersionOut,
)
from app.services.diff_service import compute_resume_diff
from app.services.filename_service import build_resume_filename, served_resume_filename
from app.services.match_estimate import display_match_score, estimate_resume_match
from app.services.version_cleanup import (
    delete_older_tailored_resume_versions,
    delete_tailored_resume_version,
)
from app.services.pdf_renderer import (
    load_primary_resume_template,
    render_resume_html,
    render_resume_pdf,
    restore_primary_header_contacts,
)
from app.storage.base import StorageKeyBuilder
from app.storage.factory import get_storage_provider
from app.workers.tasks import generate_tailored_resume_task
from app.workflows.tailoring import resolve_resume_template_version, run_tailoring_workflow

router = APIRouter(tags=["resume-generations"])


def _primary_pdf_bytes(db: Session, primary_ver: PrimaryResumeVersion | None) -> bytes | None:
    if primary_ver is None or primary_ver.original_file_asset_id is None:
        return None
    asset = db.get(FileAsset, primary_ver.original_file_asset_id)
    if asset is None or asset.is_deleted:
        return None
    try:
        return get_storage_provider().get_bytes(asset.object_key)
    except Exception:
        return None


def _resume_for_primary_template(
    db: Session,
    tailored_resume: TailoredResume,
    structured_resume: dict,
) -> dict:
    primary_ver = db.get(PrimaryResumeVersion, tailored_resume.primary_resume_version_id)
    return restore_primary_header_contacts(
        structured_resume,
        primary_raw_text=primary_ver.raw_text if primary_ver else "",
        primary_pdf_bytes=_primary_pdf_bytes(db, primary_ver),
    )


def _job_description_text(db: Session, job: JobPosting | None) -> str:
    if job is None or job.latest_version_id is None:
        return ""
    version = db.get(JobDescriptionVersion, job.latest_version_id)
    return version.cleaned_description if version else ""


def _version_payload(
    ver: TailoredResumeVersion,
    profile: Profile | None,
    job: JobPosting | None,
    job_description: str = "",
) -> dict:
    payload = TailoredResumeVersionOut.model_validate(ver).model_dump()
    payload["download_filename"] = served_resume_filename(
        candidate_name=profile.full_name if profile else "",
        company_name=job.company_name if job else "",
        job_title=job.original_title if job else "",
        version_number=ver.version_number,
        pattern=profile.filename_pattern if profile else None,
        stored_filename=ver.download_filename,
    )
    computed = display_match_score(
        ver.structured_json,
        job_description,
        job.original_title if job else "",
    )
    if computed is not None:
        payload["match_score"] = computed
    return payload


@router.post(
    "/resume-generations",
    response_model=GenerationTaskOut,
    status_code=status.HTTP_202_ACCEPTED,
)
def create_resume_generation(
    payload: ResumeGenerationCreateRequest,
    request: Request,
    idempotency_key_header: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    enforce_rate_limit(request, "resume_generation", settings.rate_limit_generation_per_minute)
    require_account_membership(db, current_user, payload.account_id)

    idem_key = payload.idempotency_key or idempotency_key_header
    if idem_key:
        existing_task = db.execute(
            select(GenerationTask).where(
                GenerationTask.account_id == payload.account_id,
                GenerationTask.idempotency_key == idem_key,
            )
        ).scalar_one_or_none()
        if existing_task is not None:
            return GenerationTaskOut.model_validate(existing_task)

    profile = db.execute(
        select(Profile).where(
            Profile.id == payload.profile_id, Profile.account_id == payload.account_id
        )
    ).scalar_one_or_none()
    if profile is None:
        raise AppError("PROFILE_NOT_FOUND", "Profile not found in this account.", status_code=404)

    job = db.execute(
        select(JobPosting).where(
            JobPosting.id == payload.job_posting_id, JobPosting.account_id == payload.account_id
        )
    ).scalar_one_or_none()
    if job is None or job.latest_version_id is None:
        raise AppError("JOB_NOT_FOUND", "Job posting not found in this account.", status_code=404)

    # Resolve or create Application linking profile and job posting
    application: Application | None = None
    if payload.application_id:
        application = db.execute(
            select(Application).where(
                Application.id == payload.application_id,
                Application.account_id == payload.account_id,
                Application.profile_id == profile.id,
            )
        ).scalar_one_or_none()
        if application is None:
            raise AppError("APPLICATION_NOT_FOUND", "Application not found for this profile.", status_code=404)
    else:
        application = db.execute(
            select(Application).where(
                Application.account_id == payload.account_id,
                Application.profile_id == profile.id,
                Application.job_posting_id == job.id,
            )
        ).scalars().first()
        if application is None:
            application = Application(
                account_id=payload.account_id,
                profile_id=profile.id,
                job_posting_id=job.id,
                job_description_version_id=job.latest_version_id,
                application_url=job.original_url,
                status="saved",
            )
            db.add(application)
            db.flush()
            db.add(
                ApplicationStatusHistory(
                    application_id=application.id,
                    from_status=None,
                    to_status="saved",
                    changed_by_user_id=current_user.id,
                    note="Application created during resume tailoring.",
                )
            )

    task = GenerationTask(
        account_id=payload.account_id,
        profile_id=profile.id,
        application_id=application.id,
        idempotency_key=idem_key,
        status="queued",
        current_stage="Queued",
        progress_percent=5,
        input_snapshot_json={
            "prompt_template_id": str(payload.prompt_template_id) if payload.prompt_template_id else None,
            "resume_template_id": str(payload.resume_template_id) if payload.resume_template_id else None,
            "custom_instructions": payload.custom_instructions,
            "preferred_length": payload.preferred_length or profile.preferred_length,
            "provider_override": payload.provider_override,
            "model_override": payload.model_override,
        },
    )
    db.add(task)
    db.flush()

    log_audit_event(
        db,
        action="resume_generation.queued",
        resource_type="generation_task",
        resource_id=task.id,
        account_id=payload.account_id,
        user_id=current_user.id,
        request=request,
        metadata={"profile_id": str(profile.id), "application_id": str(application.id)},
    )
    db.commit()
    db.refresh(task)

    if settings.celery_execution_mode == "eager":
        task = run_tailoring_workflow(db, task.id)
    else:
        async_res = generate_tailored_resume_task.delay(str(task.id))
        task.celery_task_id = async_res.id
        db.commit()
        db.refresh(task)

    return GenerationTaskOut.model_validate(task)


@router.get("/resume-generations/{task_id}", response_model=GenerationTaskOut)
def get_generation_task(
    task_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = db.get(GenerationTask, task_id)
    if task is None:
        raise AppError("TASK_NOT_FOUND", "Generation task not found.", status_code=404)
    require_account_membership(db, current_user, task.account_id)
    return GenerationTaskOut.model_validate(task)


@router.get("/resume-generations/{task_id}/events")
async def stream_generation_events(
    task_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = db.get(GenerationTask, task_id)
    if task is None:
        raise AppError("TASK_NOT_FOUND", "Generation task not found.", status_code=404)
    require_account_membership(db, current_user, task.account_id)

    async def event_generator():
        for _ in range(120):
            session = SessionLocal()
            try:
                fresh = session.get(GenerationTask, task_id)
                if fresh is None:
                    break
                payload = {
                    "id": str(fresh.id),
                    "status": fresh.status,
                    "current_stage": fresh.current_stage,
                    "progress_percent": fresh.progress_percent,
                    "tailored_resume_id": str(fresh.tailored_resume_id) if fresh.tailored_resume_id else None,
                    "tailored_resume_version_id": str(fresh.tailored_resume_version_id) if fresh.tailored_resume_version_id else None,
                    "error_message": fresh.error_message,
                }
                yield f"data: {json.dumps(payload)}\n\n"
                if fresh.status in ("completed", "failed", "cancelled"):
                    break
            finally:
                session.close()
            await asyncio.sleep(0.5)

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.post("/resume-generations/{task_id}/cancel", response_model=GenerationTaskOut)
def cancel_generation_task(
    task_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = db.get(GenerationTask, task_id)
    if task is None:
        raise AppError("TASK_NOT_FOUND", "Generation task not found.", status_code=404)
    require_account_membership(db, current_user, task.account_id)
    if task.status in ("completed", "failed", "cancelled"):
        return GenerationTaskOut.model_validate(task)

    task.cancel_requested = True
    if task.status == "queued":
        task.status = "cancelled"
        task.current_stage = "Cancelled"
        task.completed_at = utcnow()
    db.commit()
    db.refresh(task)
    return GenerationTaskOut.model_validate(task)


@router.get("/tailored-resumes")
def list_tailored_resumes(
    account_id: uuid.UUID = Query(...),
    profile_id: uuid.UUID | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_account_membership(db, current_user, account_id)
    stmt = (
        select(TailoredResume, Profile, Application, JobPosting)
        .join(Profile, Profile.id == TailoredResume.profile_id)
        .join(Application, Application.id == TailoredResume.application_id)
        .join(JobPosting, JobPosting.id == Application.job_posting_id)
        .where(
            TailoredResume.account_id == account_id,
            Application.submitted_resume_version_id.isnot(None),
        )
    )
    if profile_id:
        stmt = stmt.where(TailoredResume.profile_id == profile_id)
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            (TailoredResume.title.ilike(like))
            | (JobPosting.company_name.ilike(like))
            | (JobPosting.original_title.ilike(like))
            | (Profile.full_name.ilike(like))
        )

    rows = db.execute(
        stmt.order_by(TailoredResume.updated_at.desc()).offset(offset).limit(limit)
    ).all()

    items = []
    for tr, prof, app, jp in rows:
        latest_ver = db.get(TailoredResumeVersion, tr.latest_version_id) if tr.latest_version_id else None
        ver_count = db.execute(
            select(func.count(TailoredResumeVersion.id)).where(
                TailoredResumeVersion.tailored_resume_id == tr.id
            )
        ).scalar_one()
        items.append(
            {
                "id": str(tr.id),
                "account_id": str(tr.account_id),
                "profile_id": str(tr.profile_id),
                "profile_name": prof.full_name,
                "profile_label": prof.label,
                "application_id": str(app.id),
                "company_name": jp.company_name,
                "job_title": jp.original_title,
                "title": tr.title,
                "latest_version_id": str(tr.latest_version_id) if tr.latest_version_id else None,
                "latest_version_number": latest_ver.version_number if latest_ver else 0,
                "download_filename": (
                    served_resume_filename(
                        candidate_name=prof.full_name,
                        company_name=jp.company_name,
                        job_title=jp.original_title,
                        version_number=latest_ver.version_number,
                        pattern=prof.filename_pattern,
                        stored_filename=latest_ver.download_filename,
                    )
                    if latest_ver
                    else None
                ),
                "match_score": (
                    display_match_score(
                        latest_ver.structured_json,
                        _job_description_text(db, jp),
                        jp.original_title,
                    )
                    if latest_ver
                    else app.match_score
                ),
                "versions_count": int(ver_count),
                "is_submitted_version": app.submitted_resume_version_id == tr.latest_version_id,
                "created_at": tr.created_at.isoformat(),
                "updated_at": tr.updated_at.isoformat(),
            }
        )
    return {"items": items, "limit": limit, "offset": offset}


@router.get("/tailored-resumes/{tailored_resume_id}")
def get_tailored_resume(
    tailored_resume_id: uuid.UUID,
    version_id: uuid.UUID | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tr = db.get(TailoredResume, tailored_resume_id)
    if tr is None:
        raise AppError("TAILORED_RESUME_NOT_FOUND", "Tailored resume not found.", status_code=404)
    require_account_membership(db, current_user, tr.account_id)

    versions = db.execute(
        select(TailoredResumeVersion)
        .where(TailoredResumeVersion.tailored_resume_id == tr.id)
        .order_by(TailoredResumeVersion.version_number.desc())
    ).scalars().all()

    selected_ver = None
    if version_id:
        selected_ver = next((v for v in versions if v.id == version_id), None)
    if selected_ver is None and versions:
        selected_ver = versions[0]

    report = None
    if selected_ver:
        report = db.execute(
            select(GenerationReport).where(
                GenerationReport.tailored_resume_version_id == selected_ver.id
            )
        ).scalar_one_or_none()

    primary_ver = db.get(PrimaryResumeVersion, tr.primary_resume_version_id)
    diff = (
        compute_resume_diff(primary_ver.structured_json, selected_ver.structured_json)
        if primary_ver and selected_ver
        else None
    )

    app = db.get(Application, tr.application_id)
    jp = db.get(JobPosting, app.job_posting_id) if app else None
    prof = db.get(Profile, tr.profile_id)
    jd_text = _job_description_text(db, jp)
    selected_payload = _version_payload(selected_ver, prof, jp, jd_text) if selected_ver else None
    match_report = (
        estimate_resume_match(
            resume=selected_ver.structured_json,
            job_description=jd_text,
            job_title=jp.original_title if jp else "",
        )
        if selected_ver and jd_text
        else ((report.match_report_json if report else {}) or {})
    )

    return {
        "id": str(tr.id),
        "account_id": str(tr.account_id),
        "profile_id": str(tr.profile_id),
        "profile_name": prof.full_name if prof else "",
        "application_id": str(tr.application_id),
        "company_name": jp.company_name if jp else "",
        "job_title": jp.original_title if jp else "",
        "primary_resume_version_id": str(tr.primary_resume_version_id),
        "primary_resume_structured": primary_ver.structured_json if primary_ver else None,
        "title": tr.title,
        "latest_version_id": str(tr.latest_version_id) if tr.latest_version_id else None,
        "submitted_resume_version_id": str(app.submitted_resume_version_id) if app and app.submitted_resume_version_id else None,
        "selected_version": selected_payload,
        "versions": [_version_payload(v, prof, jp, jd_text) for v in versions],
        "diff": diff,
        "report": {
            "jd_analysis": report.jd_analysis_json if report else {},
            "match_report": match_report,
            "tailoring_strategy": report.tailoring_strategy_json if report else {},
            "validation_report": report.validation_report_json if report else {},
            "requirement_evidence_map": report.requirement_evidence_map_json if report else [],
            "unsupported_gaps": report.unsupported_gaps_json if report else [],
        }
        if selected_ver
        else None,
    }


@router.get("/tailored-resumes/{tailored_resume_id}/download")
def download_tailored_resume(
    tailored_resume_id: uuid.UUID,
    request: Request,
    version_id: uuid.UUID | None = Query(default=None),
    mode: str = Query(default="stream"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tr = db.get(TailoredResume, tailored_resume_id)
    if tr is None:
        raise AppError("TAILORED_RESUME_NOT_FOUND", "Tailored resume not found.", status_code=404)
    require_account_membership(db, current_user, tr.account_id)

    target_ver_id = version_id or tr.latest_version_id
    ver = db.execute(
        select(TailoredResumeVersion).where(
            TailoredResumeVersion.id == target_ver_id,
            TailoredResumeVersion.tailored_resume_id == tr.id,
        )
    ).scalar_one_or_none()
    if ver is None or ver.pdf_file_asset_id is None:
        raise AppError("PDF_NOT_FOUND", "PDF asset not found for this resume version.", status_code=404)

    asset = db.get(FileAsset, ver.pdf_file_asset_id)
    if asset is None or asset.is_deleted:
        raise AppError("PDF_NOT_FOUND", "PDF asset has been deleted.", status_code=404)

    storage = get_storage_provider()
    settings = get_settings()
    profile = db.get(Profile, tr.profile_id)
    app = db.get(Application, tr.application_id)
    job = db.get(JobPosting, app.job_posting_id) if app else None
    filename = served_resume_filename(
        candidate_name=profile.full_name if profile else "",
        company_name=job.company_name if job else "",
        job_title=job.original_title if job else "",
        version_number=ver.version_number,
        pattern=profile.filename_pattern if profile else None,
        stored_filename=ver.download_filename,
    )

    log_audit_event(
        db,
        action="tailored_resume.downloaded",
        resource_type="tailored_resume_version",
        resource_id=ver.id,
        account_id=tr.account_id,
        user_id=current_user.id,
        request=request,
    )
    db.commit()

    if mode == "presigned":
        url = storage.generate_presigned_url(
            asset.object_key,
            download_filename=filename,
            expires_in_seconds=settings.s3_presigned_url_expiry_seconds,
        )
        if url:
            return {"url": url, "filename": filename, "expires_in": settings.s3_presigned_url_expiry_seconds}

    html_template, css_styles = load_primary_resume_template()
    pdf_bytes, _ = render_resume_pdf(
        structured_resume=_resume_for_primary_template(db, tr, ver.structured_json),
        html_template=html_template,
        css_styles=css_styles,
        page_length=ver.page_length,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{filename}"',
            "X-Resume-Filename": filename,
            "X-Resume-Version-Id": str(ver.id),
        },
    )


@router.get("/tailored-resumes/{tailored_resume_id}/preview-html", response_class=HTMLResponse)
def preview_tailored_resume_html(
    tailored_resume_id: uuid.UUID,
    version_id: uuid.UUID | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tr = db.get(TailoredResume, tailored_resume_id)
    if tr is None:
        raise AppError("TAILORED_RESUME_NOT_FOUND", "Tailored resume not found.", status_code=404)
    require_account_membership(db, current_user, tr.account_id)

    ver = db.get(TailoredResumeVersion, version_id or tr.latest_version_id)
    if ver is None or ver.tailored_resume_id != tr.id:
        raise AppError("VERSION_NOT_FOUND", "Tailored resume version not found.", status_code=404)

    html_template, css_styles = load_primary_resume_template()
    html_out = render_resume_html(
        structured_resume=_resume_for_primary_template(db, tr, ver.structured_json),
        html_template=html_template,
        css_styles=css_styles,
        page_length=ver.page_length,
    )
    return HTMLResponse(content=html_out)


@router.post(
    "/tailored-resumes/{tailored_resume_id}/versions",
    response_model=TailoredResumeVersionOut,
    status_code=status.HTTP_201_CREATED,
)
def create_manual_tailored_version(
    tailored_resume_id: uuid.UUID,
    payload: ManualResumeVersionCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a brand-new immutable version from manual user edits and re-render PDF."""
    tr = db.get(TailoredResume, tailored_resume_id)
    if tr is None:
        raise AppError("TAILORED_RESUME_NOT_FOUND", "Tailored resume not found.", status_code=404)
    require_account_membership(db, current_user, tr.account_id)

    profile = db.get(Profile, tr.profile_id)
    app = db.get(Application, tr.application_id)
    job = db.get(JobPosting, app.job_posting_id) if app else None
    if not profile or not app or not job:
        raise AppError("INVALID_STATE", "Associated profile, application, or job not found.", status_code=400)

    template_ver = resolve_resume_template_version(
        db,
        account_id=tr.account_id,
        profile=profile,
        explicit_template_id=payload.resume_template_id,
    )
    page_length = payload.page_length or profile.preferred_length or "2-page"
    structured_dict = payload.structured_resume.model_dump()

    max_ver = db.execute(
        select(func.coalesce(func.max(TailoredResumeVersion.version_number), 0)).where(
            TailoredResumeVersion.tailored_resume_id == tr.id
        )
    ).scalar_one()
    next_version = int(max_ver) + 1

    download_filename = build_resume_filename(
        candidate_name=profile.full_name,
        company_name=job.company_name,
        job_title=job.original_title,
        version_number=next_version,
        pattern=profile.filename_pattern,
    )

    html_template, css_styles = load_primary_resume_template()
    pdf_bytes, _ = render_resume_pdf(
        structured_resume=_resume_for_primary_template(db, tr, structured_dict),
        html_template=html_template,
        css_styles=css_styles,
        page_length=page_length,
    )

    storage = get_storage_provider()
    pdf_key = StorageKeyBuilder.tailored_resume_pdf(
        tr.account_id, tr.profile_id, tr.application_id, tr.id, next_version
    )
    pdf_stored = storage.put_bytes(pdf_key, pdf_bytes, "application/pdf")
    pdf_asset = FileAsset(
        account_id=tr.account_id,
        profile_id=tr.profile_id,
        storage_provider=pdf_stored.provider,
        bucket=pdf_stored.bucket,
        object_key=pdf_stored.object_key,
        filename=download_filename,
        content_type="application/pdf",
        size_bytes=pdf_stored.size_bytes,
        sha256_checksum=pdf_stored.sha256_checksum,
    )
    db.add(pdf_asset)

    json_key = StorageKeyBuilder.tailored_resume_json(
        tr.account_id, tr.profile_id, tr.application_id, tr.id, next_version
    )
    json_bytes = json.dumps(structured_dict, indent=2).encode("utf-8")
    json_stored = storage.put_bytes(json_key, json_bytes, "application/json")
    json_asset = FileAsset(
        account_id=tr.account_id,
        profile_id=tr.profile_id,
        storage_provider=json_stored.provider,
        bucket=json_stored.bucket,
        object_key=json_stored.object_key,
        filename=f"resume_v{next_version:02d}.json",
        content_type="application/json",
        size_bytes=json_stored.size_bytes,
        sha256_checksum=json_stored.sha256_checksum,
    )
    db.add(json_asset)
    db.flush()

    prev = db.get(TailoredResumeVersion, tr.latest_version_id) if tr.latest_version_id else None
    new_ver = TailoredResumeVersion(
        tailored_resume_id=tr.id,
        version_number=next_version,
        source_type="manual_edit",
        structured_json=structured_dict,
        pdf_file_asset_id=pdf_asset.id,
        json_file_asset_id=json_asset.id,
        template_version_id=template_ver.id,
        prompt_version_id=prev.prompt_version_id if prev else None,
        download_filename=download_filename,
        match_score=display_match_score(
            structured_dict,
            _job_description_text(db, job),
            job.original_title,
        ),
        changes_summary_json=[payload.change_note or "Manual edit saved as new immutable version."],
        page_length=page_length,
    )
    db.add(new_ver)
    db.flush()
    tr.latest_version_id = new_ver.id

    log_audit_event(
        db,
        action="tailored_resume.manual_version_created",
        resource_type="tailored_resume_version",
        resource_id=new_ver.id,
        account_id=tr.account_id,
        user_id=current_user.id,
        request=request,
        metadata={"version_number": next_version},
    )
    db.commit()
    db.refresh(new_ver)
    return TailoredResumeVersionOut.model_validate(new_ver)


@router.delete("/tailored-resumes/{tailored_resume_id}/versions/{version_id}")
def delete_tailored_resume_version_route(
    tailored_resume_id: uuid.UUID,
    version_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tr = db.get(TailoredResume, tailored_resume_id)
    if tr is None:
        raise AppError("TAILORED_RESUME_NOT_FOUND", "Tailored resume not found.", status_code=404)
    require_account_membership(db, current_user, tr.account_id)
    result = delete_tailored_resume_version(db, tr, version_id)
    log_audit_event(
        db,
        action="tailored_resume.version_deleted",
        resource_type="tailored_resume_version",
        resource_id=version_id,
        account_id=tr.account_id,
        user_id=current_user.id,
        request=request,
    )
    db.commit()
    return result


@router.delete("/tailored-resumes/{tailored_resume_id}/versions")
def delete_older_tailored_resume_versions_route(
    tailored_resume_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tr = db.get(TailoredResume, tailored_resume_id)
    if tr is None:
        raise AppError("TAILORED_RESUME_NOT_FOUND", "Tailored resume not found.", status_code=404)
    require_account_membership(db, current_user, tr.account_id)
    result = delete_older_tailored_resume_versions(db, tr)
    log_audit_event(
        db,
        action="tailored_resume.older_versions_deleted",
        resource_type="tailored_resume",
        resource_id=tr.id,
        account_id=tr.account_id,
        user_id=current_user.id,
        request=request,
        metadata={"deleted_count": result["deleted_count"]},
    )
    db.commit()
    return result
