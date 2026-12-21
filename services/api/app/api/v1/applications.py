import json
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy import or_, select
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
    Application,
    ApplicationStatusHistory,
    GenerationReport,
    InterviewRecord,
    JobDescriptionVersion,
    JobPosting,
    PrimaryResumeVersion,
    Profile,
    TailoredResume,
    TailoredResumeVersion,
    UploadEvent,
    User,
)
from app.services.filename_service import served_resume_filename
from app.services.match_estimate import display_match_score, estimate_resume_match
from app.schemas.application import (
    ApplicationCreateRequest,
    ApplicationSummaryOut,
    ApplicationUpdateRequest,
    ConfirmSubmissionRequest,
    InterviewCreateRequest,
    InterviewOut,
    StatusHistoryOut,
    UploadEventCreateRequest,
    UploadEventOut,
)

router = APIRouter(prefix="/applications", tags=["applications"])


def _require_application(db: Session, user: User, application_id: uuid.UUID) -> Application:
    app = db.get(Application, application_id)
    if app is None:
        raise AppError("APPLICATION_NOT_FOUND", "Application not found.", status_code=404)
    require_account_membership(db, user, app.account_id)
    return app


def _build_interview_topics(
    jd_analysis: dict,
    match_report: dict,
    submitted_structured: dict | None,
) -> list[dict]:
    topics: list[dict] = []
    strong = match_report.get("strong_matches", [])
    gaps = match_report.get("missing_qualifications", [])

    for skill in strong[:5]:
        topics.append(
            {
                "category": "Verified Technical Strength",
                "topic": f"Deep dive on {skill}",
                "guidance": f"Prepare concrete architecture decisions and measurable outcomes from your verified experience using {skill}.",
            }
        )
    if submitted_structured:
        for exp in submitted_structured.get("experience", [])[:2]:
            topics.append(
                {
                    "category": "Experience Walkthrough",
                    "topic": f"{exp.get('title')} at {exp.get('company')}",
                    "guidance": "Walk through scope, tradeoffs, and verified metrics listed on your submitted resume.",
                }
            )
    for gap in gaps[:3]:
        topics.append(
            {
                "category": "Qualification Gap Framing",
                "topic": f"Addressing ramp-up on {gap}",
                "guidance": f"Be transparent that {gap} is not directly on your resume; connect adjacent verified foundations cleanly without overstating experience.",
            }
        )
    return topics


@router.get("")
def list_applications(
    account_id: uuid.UUID = Query(...),
    profile_id: uuid.UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None),
    skill: str | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    resume_version: int | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_account_membership(db, current_user, account_id)

    stmt = (
        select(Application, Profile, JobPosting, JobDescriptionVersion)
        .join(Profile, Profile.id == Application.profile_id)
        .join(JobPosting, JobPosting.id == Application.job_posting_id)
        .join(JobDescriptionVersion, JobDescriptionVersion.id == Application.job_description_version_id)
        .where(
            Application.account_id == account_id,
            Application.submitted_resume_version_id.isnot(None),
        )
    )

    if profile_id:
        stmt = stmt.where(Application.profile_id == profile_id)
    if status_filter:
        stmt = stmt.where(Application.status == status_filter)
    if date_from:
        stmt = stmt.where(Application.created_at >= date_from)
    if date_to:
        stmt = stmt.where(Application.created_at <= date_to)
    if q and q.strip():
        term = q.strip()
        like = f"%{term}%"
        stmt = stmt.where(
            or_(
                JobPosting.company_name.ilike(like),
                JobPosting.original_title.ilike(like),
                JobPosting.normalized_title.ilike(like),
                JobPosting.original_url.ilike(like),
                Profile.full_name.ilike(like),
                Profile.label.ilike(like),
                JobDescriptionVersion.cleaned_description.ilike(like),
                Application.notes.ilike(like),
            )
        )
    if skill and skill.strip():
        skill_like = f"%{skill.strip()}%"
        stmt = stmt.where(JobDescriptionVersion.cleaned_description.ilike(skill_like))

    all_rows = db.execute(stmt.order_by(Application.updated_at.desc())).all()

    items: list[ApplicationSummaryOut] = []
    for app, prof, jp, jdv in all_rows:
        ver_query = (
            select(TailoredResumeVersion.version_number)
            .join(TailoredResume, TailoredResume.id == TailoredResumeVersion.tailored_resume_id)
            .where(TailoredResume.application_id == app.id)
        )
        ver_nums = [int(v) for v in db.execute(ver_query).scalars().all()]
        latest_resume = None
        if app.active_tailored_resume_id:
            tailored = db.get(TailoredResume, app.active_tailored_resume_id)
            if tailored and tailored.latest_version_id:
                latest_resume = db.get(TailoredResumeVersion, tailored.latest_version_id)
        match_score = display_match_score(
            latest_resume.structured_json if latest_resume else None,
            jdv.cleaned_description if jdv else "",
            jp.original_title,
        )
        if resume_version is not None and resume_version not in ver_nums:
            continue
        items.append(
            ApplicationSummaryOut(
                id=app.id,
                account_id=app.account_id,
                profile_id=app.profile_id,
                profile_name=prof.full_name,
                profile_label=prof.label,
                job_posting_id=jp.id,
                company_name=jp.company_name,
                job_title=jp.original_title,
                location=jp.location,
                salary_range=jp.salary_range,
                work_mode=jp.work_mode,
                source_platform=jp.source_platform,
                job_url=jp.original_url,
                application_url=app.application_url,
                status=app.status,
                match_score=match_score,
                active_tailored_resume_id=app.active_tailored_resume_id,
                uploaded_resume_version_id=app.uploaded_resume_version_id,
                submitted_resume_version_id=app.submitted_resume_version_id,
                resume_versions_count=len(ver_nums),
                applied_at=app.applied_at,
                interview_at=app.interview_at,
                notes=app.notes,
                created_at=app.created_at,
                updated_at=app.updated_at,
            )
        )

    total = len(items)
    paged = items[offset : offset + limit]
    return {"items": [i.model_dump() for i in paged], "total": total, "limit": limit, "offset": offset}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_application(
    payload: ApplicationCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_account_membership(db, current_user, payload.account_id)

    profile = db.execute(
        select(Profile).where(
            Profile.id == payload.profile_id, Profile.account_id == payload.account_id
        )
    ).scalar_one_or_none()
    if profile is None:
        raise AppError("PROFILE_NOT_FOUND", "Profile not found in account.", status_code=404)

    job = db.execute(
        select(JobPosting).where(
            JobPosting.id == payload.job_posting_id, JobPosting.account_id == payload.account_id
        )
    ).scalar_one_or_none()
    if job is None or job.latest_version_id is None:
        raise AppError("JOB_NOT_FOUND", "Job posting not found in account.", status_code=404)

    jd_ver_id = payload.job_description_version_id or job.latest_version_id
    app = Application(
        account_id=payload.account_id,
        profile_id=profile.id,
        job_posting_id=job.id,
        job_description_version_id=jd_ver_id,
        application_url=payload.application_url or job.original_url,
        notes=payload.notes,
        recruiter_info_json=payload.recruiter_info_json,
        status="saved",
    )
    db.add(app)
    db.flush()
    db.add(
        ApplicationStatusHistory(
            application_id=app.id,
            from_status=None,
            to_status="saved",
            changed_by_user_id=current_user.id,
            note="Application saved.",
        )
    )
    log_audit_event(
        db,
        action="application.created",
        resource_type="application",
        resource_id=app.id,
        account_id=payload.account_id,
        user_id=current_user.id,
        request=request,
    )
    db.commit()
    db.refresh(app)
    return {"id": str(app.id), "status": app.status}


@router.get("/{application_id}")
def get_application_detail(
    application_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    app = _require_application(db, current_user, application_id)
    profile = db.get(Profile, app.profile_id)
    job = db.get(JobPosting, app.job_posting_id)
    jd_ver = db.get(JobDescriptionVersion, app.job_description_version_id)

    tailored_resumes = db.execute(
        select(TailoredResume).where(TailoredResume.application_id == app.id)
    ).scalars().all()
    versions_list = []
    for tr in tailored_resumes:
        vers = db.execute(
            select(TailoredResumeVersion)
            .where(TailoredResumeVersion.tailored_resume_id == tr.id)
            .order_by(TailoredResumeVersion.version_number.desc())
        ).scalars().all()
        for v in vers:
            versions_list.append(
                {
                    "id": str(v.id),
                    "tailored_resume_id": str(tr.id),
                    "primary_resume_version_id": str(tr.primary_resume_version_id),
                    "version_number": v.version_number,
                    "source_type": v.source_type,
                    "download_filename": served_resume_filename(
                        candidate_name=profile.full_name if profile else "",
                        company_name=job.company_name if job else "",
                        job_title=job.original_title if job else "",
                        version_number=v.version_number,
                        pattern=profile.filename_pattern if profile else None,
                        stored_filename=v.download_filename,
                    ),
                    "match_score": display_match_score(
                        v.structured_json,
                        jd_ver.cleaned_description if jd_ver else "",
                        job.original_title if job else "",
                    ),
                    "changes_summary": v.changes_summary_json,
                    "is_uploaded": app.uploaded_resume_version_id == v.id,
                    "is_submitted": app.submitted_resume_version_id == v.id,
                    "created_at": v.created_at.isoformat(),
                }
            )

    upload_events = db.execute(
        select(UploadEvent)
        .where(UploadEvent.application_id == app.id)
        .order_by(UploadEvent.uploaded_at.desc())
    ).scalars().all()

    history = db.execute(
        select(ApplicationStatusHistory)
        .where(ApplicationStatusHistory.application_id == app.id)
        .order_by(ApplicationStatusHistory.changed_at.desc())
    ).scalars().all()

    interviews = db.execute(
        select(InterviewRecord)
        .where(InterviewRecord.application_id == app.id)
        .order_by(InterviewRecord.scheduled_at.asc())
    ).scalars().all()

    return {
        "id": str(app.id),
        "account_id": str(app.account_id),
        "profile_id": str(app.profile_id),
        "profile": {
            "id": str(profile.id),
            "label": profile.label,
            "full_name": profile.full_name,
            "email": profile.email,
            "headline": profile.headline,
        }
        if profile
        else None,
        "job_posting": {
            "id": str(job.id),
            "company_name": job.company_name,
            "original_title": job.original_title,
            "normalized_title": job.normalized_title,
            "location": job.location,
            "salary_range": job.salary_range,
            "employment_type": job.employment_type,
            "work_mode": job.work_mode,
            "source_platform": job.source_platform,
            "original_url": job.original_url,
            "canonical_url": job.canonical_url,
            "external_job_id": job.external_job_id,
        }
        if job
        else None,
        "job_description_snapshot": {
            "id": str(jd_ver.id),
            "version_number": jd_ver.version_number,
            "cleaned_description": jd_ver.cleaned_description,
            "raw_description": jd_ver.raw_description,
            "extraction_method": jd_ver.extraction_method,
            "extraction_confidence": jd_ver.extraction_confidence,
            "extracted_at": jd_ver.extracted_at.isoformat(),
        }
        if jd_ver
        else None,
        "status": app.status,
        "application_url": app.application_url,
        "active_tailored_resume_id": str(app.active_tailored_resume_id) if app.active_tailored_resume_id else None,
        "uploaded_resume_version_id": str(app.uploaded_resume_version_id) if app.uploaded_resume_version_id else None,
        "submitted_resume_version_id": str(app.submitted_resume_version_id) if app.submitted_resume_version_id else None,
        "match_score": display_match_score(
            next(
                (
                    version.structured_json
                    for tr in tailored_resumes
                    if tr.latest_version_id
                    for version in [db.get(TailoredResumeVersion, tr.latest_version_id)]
                    if version
                ),
                None,
            ),
            jd_ver.cleaned_description if jd_ver else "",
            job.original_title if job else "",
        ),
        "applied_at": app.applied_at.isoformat() if app.applied_at else None,
        "interview_at": app.interview_at.isoformat() if app.interview_at else None,
        "notes": app.notes,
        "recruiter_info": app.recruiter_info_json,
        "tailored_resume_versions": versions_list,
        "upload_events": [UploadEventOut.model_validate(u).model_dump() for u in upload_events],
        "status_history": [StatusHistoryOut.model_validate(h).model_dump() for h in history],
        "interviews": [InterviewOut.model_validate(i).model_dump() for i in interviews],
        "created_at": app.created_at.isoformat(),
        "updated_at": app.updated_at.isoformat(),
    }


@router.patch("/{application_id}")
def update_application(
    application_id: uuid.UUID,
    payload: ApplicationUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    app = _require_application(db, current_user, application_id)
    if payload.status is not None and payload.status != app.status:
        db.add(
            ApplicationStatusHistory(
                application_id=app.id,
                from_status=app.status,
                to_status=payload.status,
                changed_by_user_id=current_user.id,
                note=payload.status_note or f"Status updated to {payload.status}.",
            )
        )
        app.status = payload.status
        if payload.status == "applied" and app.applied_at is None:
            app.applied_at = utcnow()
    if payload.application_url is not None:
        app.application_url = payload.application_url
    if payload.interview_at is not None:
        app.interview_at = payload.interview_at
    if payload.notes is not None:
        app.notes = payload.notes
    if payload.recruiter_info_json is not None:
        app.recruiter_info_json = payload.recruiter_info_json

    log_audit_event(
        db,
        action="application.updated",
        resource_type="application",
        resource_id=app.id,
        account_id=app.account_id,
        user_id=current_user.id,
        request=request,
        metadata={"status": app.status},
    )
    db.commit()
    db.refresh(app)
    return {"id": str(app.id), "status": app.status, "updated_at": app.updated_at.isoformat()}


@router.get("/{application_id}/history")
def get_application_history(
    application_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    app = _require_application(db, current_user, application_id)
    statuses = db.execute(
        select(ApplicationStatusHistory)
        .where(ApplicationStatusHistory.application_id == app.id)
        .order_by(ApplicationStatusHistory.changed_at.desc())
    ).scalars().all()
    uploads = db.execute(
        select(UploadEvent)
        .where(UploadEvent.application_id == app.id)
        .order_by(UploadEvent.uploaded_at.desc())
    ).scalars().all()
    return {
        "status_history": [StatusHistoryOut.model_validate(s).model_dump() for s in statuses],
        "upload_events": [UploadEventOut.model_validate(u).model_dump() for u in uploads],
    }


@router.post("/{application_id}/upload-events", response_model=UploadEventOut, status_code=status.HTTP_201_CREATED)
def record_upload_event(
    application_id: uuid.UUID,
    payload: UploadEventCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Record an upload attempt from the Chrome extension.
    Note: Recording an upload NEVER marks the application as 'applied' automatically.
    """
    app = _require_application(db, current_user, application_id)

    ver = db.execute(
        select(TailoredResumeVersion)
        .join(TailoredResume, TailoredResume.id == TailoredResumeVersion.tailored_resume_id)
        .where(
            TailoredResumeVersion.id == payload.tailored_resume_version_id,
            TailoredResume.application_id == app.id,
            TailoredResume.profile_id == app.profile_id,
        )
    ).scalar_one_or_none()
    if ver is None:
        raise AppError(
            "VERSION_MISMATCH",
            "Tailored resume version does not belong to this application and profile.",
            status_code=400,
        )

    event = UploadEvent(
        account_id=app.account_id,
        profile_id=app.profile_id,
        application_id=app.id,
        tailored_resume_version_id=ver.id,
        target_url=payload.target_url,
        platform=payload.platform,
        adapter_name=payload.adapter_name,
        status=payload.status,
        verification_method=payload.verification_method,
        details_json=payload.details_json,
    )
    db.add(event)

    if payload.status == "verified":
        app.uploaded_resume_version_id = ver.id
        app.application_url = payload.target_url
        if app.status in ("saved", "resume_generated"):
            db.add(
                ApplicationStatusHistory(
                    application_id=app.id,
                    from_status=app.status,
                    to_status="resume_uploaded",
                    changed_by_user_id=current_user.id,
                    note=f"Resume v{ver.version_number:02d} verified uploaded via {payload.adapter_name}. Submission still requires confirmation.",
                )
            )
            app.status = "resume_uploaded"

    log_audit_event(
        db,
        action="application.upload_event_recorded",
        resource_type="upload_event",
        resource_id=app.id,
        account_id=app.account_id,
        user_id=current_user.id,
        request=request,
        metadata={"status": payload.status, "platform": payload.platform},
    )
    db.commit()
    db.refresh(event)
    return UploadEventOut.model_validate(event)


@router.post("/{application_id}/confirm-submission")
def confirm_submission(
    application_id: uuid.UUID,
    payload: ConfirmSubmissionRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Explicitly confirm application submission and lock the exact submitted resume version."""
    app = _require_application(db, current_user, application_id)
    ver = db.execute(
        select(TailoredResumeVersion)
        .join(TailoredResume, TailoredResume.id == TailoredResumeVersion.tailored_resume_id)
        .where(
            TailoredResumeVersion.id == payload.tailored_resume_version_id,
            TailoredResume.application_id == app.id,
            TailoredResume.profile_id == app.profile_id,
        )
    ).scalar_one_or_none()
    if ver is None:
        raise AppError(
            "VERSION_MISMATCH",
            "Specified resume version does not belong to this application.",
            status_code=400,
        )

    prev_status = app.status
    app.submitted_resume_version_id = ver.id
    app.applied_at = utcnow()
    if payload.application_url:
        app.application_url = payload.application_url
    app.status = "applied"

    db.add(
        ApplicationStatusHistory(
            application_id=app.id,
            from_status=prev_status,
            to_status="applied",
            changed_by_user_id=current_user.id,
            note=payload.note or f"Confirmed submission with resume v{ver.version_number:02d} ({ver.download_filename}).",
        )
    )
    log_audit_event(
        db,
        action="application.submission_confirmed",
        resource_type="application",
        resource_id=app.id,
        account_id=app.account_id,
        user_id=current_user.id,
        request=request,
        metadata={"submitted_resume_version_id": str(ver.id)},
    )
    db.commit()
    return {
        "id": str(app.id),
        "status": app.status,
        "submitted_resume_version_id": str(ver.id),
        "applied_at": app.applied_at.isoformat(),
    }


@router.get("/{application_id}/interview-prep")
def get_interview_prep_workspace(
    application_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    app = _require_application(db, current_user, application_id)
    profile = db.get(Profile, app.profile_id)
    job = db.get(JobPosting, app.job_posting_id)
    jd_ver = db.get(JobDescriptionVersion, app.job_description_version_id)

    tr = db.get(TailoredResume, app.active_tailored_resume_id) if app.active_tailored_resume_id else None
    all_versions = (
        db.execute(
            select(TailoredResumeVersion)
            .where(TailoredResumeVersion.tailored_resume_id == tr.id)
            .order_by(TailoredResumeVersion.version_number.desc())
        ).scalars().all()
        if tr
        else []
    )

    submitted_ver = (
        db.get(TailoredResumeVersion, app.submitted_resume_version_id)
        if app.submitted_resume_version_id
        else (all_versions[0] if all_versions else None)
    )
    primary_ver = db.get(PrimaryResumeVersion, tr.primary_resume_version_id) if tr else None

    report = None
    if submitted_ver:
        report = db.execute(
            select(GenerationReport).where(
                GenerationReport.tailored_resume_version_id == submitted_ver.id
            )
        ).scalar_one_or_none()
    if report is None and all_versions:
        for v in all_versions:
            report = db.execute(
                select(GenerationReport).where(GenerationReport.tailored_resume_version_id == v.id)
            ).scalar_one_or_none()
            if report:
                break

    history = db.execute(
        select(ApplicationStatusHistory)
        .where(ApplicationStatusHistory.application_id == app.id)
        .order_by(ApplicationStatusHistory.changed_at.asc())
    ).scalars().all()

    interviews = db.execute(
        select(InterviewRecord)
        .where(InterviewRecord.application_id == app.id)
        .order_by(InterviewRecord.scheduled_at.asc())
    ).scalars().all()

    jd_analysis = report.jd_analysis_json if report else {}
    match_report = (
        estimate_resume_match(
            resume=submitted_ver.structured_json,
            job_description=jd_ver.cleaned_description if jd_ver else "",
            job_title=job.original_title if job else "",
        )
        if submitted_ver and jd_ver
        else (report.match_report_json if report else {})
    )
    gaps = report.unsupported_gaps_json if report else []
    topics = _build_interview_topics(
        jd_analysis, match_report, submitted_ver.structured_json if submitted_ver else None
    )

    return {
        "application": {
            "id": str(app.id),
            "status": app.status,
            "applied_at": app.applied_at.isoformat() if app.applied_at else None,
            "interview_at": app.interview_at.isoformat() if app.interview_at else None,
            "notes": app.notes,
            "recruiter_info": app.recruiter_info_json,
            "match_score": display_match_score(
                submitted_ver.structured_json if submitted_ver else None,
                jd_ver.cleaned_description if jd_ver else "",
                job.original_title if job else "",
            ),
            "score_disclaimer": "Internal estimate based on verified resume-to-JD evidence; not an official ATS score.",
        },
        "profile": {
            "id": str(profile.id),
            "full_name": profile.full_name,
            "label": profile.label,
        }
        if profile
        else None,
        "job_posting": {
            "company_name": job.company_name,
            "original_title": job.original_title,
            "location": job.location,
            "salary_range": job.salary_range,
            "source_platform": job.source_platform,
            "original_url": job.original_url,
            "cleaned_description": jd_ver.cleaned_description if jd_ver else "",
            "extracted_at": jd_ver.extracted_at.isoformat() if jd_ver else None,
        }
        if job
        else None,
        "confirmed_submitted_resume": {
            "id": str(submitted_ver.id),
            "tailored_resume_id": str(submitted_ver.tailored_resume_id),
            "version_number": submitted_ver.version_number,
            "is_confirmed_submitted": app.submitted_resume_version_id == submitted_ver.id,
            "download_filename": served_resume_filename(
                candidate_name=profile.full_name if profile else "",
                company_name=job.company_name if job else "",
                job_title=job.original_title if job else "",
                version_number=submitted_ver.version_number,
                pattern=profile.filename_pattern if profile else None,
                stored_filename=submitted_ver.download_filename,
            ),
            "structured_json": submitted_ver.structured_json,
        }
        if submitted_ver
        else None,
        "all_generated_versions": [
            {
                "id": str(v.id),
                "version_number": v.version_number,
                "source_type": v.source_type,
                "download_filename": served_resume_filename(
                    candidate_name=profile.full_name if profile else "",
                    company_name=job.company_name if job else "",
                    job_title=job.original_title if job else "",
                    version_number=v.version_number,
                    pattern=profile.filename_pattern if profile else None,
                    stored_filename=v.download_filename,
                ),
                "match_score": display_match_score(
                    v.structured_json,
                    jd_ver.cleaned_description if jd_ver else "",
                    job.original_title if job else "",
                ),
                "is_submitted": app.submitted_resume_version_id == v.id,
                "created_at": v.created_at.isoformat(),
            }
            for v in all_versions
        ],
        "primary_resume_used": {
            "version_id": str(primary_ver.id),
            "version_number": primary_ver.version_number,
            "original_filename": primary_ver.original_filename,
        }
        if primary_ver
        else None,
        "job_requirements": jd_analysis,
        "match_analysis": match_report,
        "qualification_gaps": gaps,
        "likely_interview_topics": topics,
        "timeline": [StatusHistoryOut.model_validate(h).model_dump() for h in history],
        "interviews": [InterviewOut.model_validate(i).model_dump() for i in interviews],
    }


@router.get("/{application_id}/interview-prep/package")
def download_interview_prep_package(
    application_id: uuid.UUID,
    format: str = Query(default="markdown", pattern="^(markdown|json)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    data = get_interview_prep_workspace(application_id, current_user=current_user, db=db)
    company = (data.get("job_posting") or {}).get("company_name", "Company").replace(" ", "_")
    title = (data.get("job_posting") or {}).get("original_title", "Role").replace(" ", "_")

    if format == "json":
        return Response(
            content=json.dumps(data, indent=2, default=str),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="InterviewPrep_{company}_{title}.json"'},
        )

    jp = data.get("job_posting") or {}
    sub = data.get("confirmed_submitted_resume") or {}
    match = data.get("match_analysis") or {}
    gaps = data.get("qualification_gaps") or []
    topics = data.get("likely_interview_topics") or []

    md_lines = [
        f"# Interview Preparation Package: {jp.get('company_name')} — {jp.get('original_title')}",
        "",
        f"- **Status**: {data['application']['status']}",
        f"- **Internal Match Estimate**: {data['application']['match_score']}% (Not an official ATS score)",
        f"- **Submitted Resume**: {sub.get('download_filename', 'N/A')} (v{sub.get('version_number', '-')})",
        f"- **Job URL**: {jp.get('original_url', 'N/A')}",
        "",
        "## Original Job Description",
        jp.get("cleaned_description", ""),
        "",
        "## Strong Verified Matches",
        *[f"- {s}" for s in match.get("strong_matches", [])],
        "",
        "## Qualification Gaps (Prepare Honest Framing)",
        *([f"- {g}" for g in gaps] or ["- None identified."]),
        "",
        "## Likely Interview Topics (Grounded in Verified Resume)",
        *[f"- **{t['topic']}** ({t['category']}): {t['guidance']}" for t in topics],
        "",
        "## Application Notes",
        data["application"].get("notes") or "_No notes recorded._",
    ]
    return Response(
        content="\n".join(md_lines),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="InterviewPrep_{company}_{title}.md"'},
    )


@router.post("/{application_id}/interviews", response_model=InterviewOut, status_code=status.HTTP_201_CREATED)
def schedule_interview(
    application_id: uuid.UUID,
    payload: InterviewCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    app = _require_application(db, current_user, application_id)
    record = InterviewRecord(
        account_id=app.account_id,
        application_id=app.id,
        round_name=payload.round_name.strip(),
        scheduled_at=payload.scheduled_at,
        interviewer_info=payload.interviewer_info,
        notes=payload.notes,
    )
    db.add(record)
    if payload.scheduled_at:
        app.interview_at = payload.scheduled_at
    if app.status in ("saved", "resume_generated", "resume_uploaded", "applied"):
        db.add(
            ApplicationStatusHistory(
                application_id=app.id,
                from_status=app.status,
                to_status="interview_scheduled",
                changed_by_user_id=current_user.id,
                note=f"Interview scheduled: {payload.round_name}",
            )
        )
        app.status = "interview_scheduled"
    db.commit()
    db.refresh(record)
    return InterviewOut.model_validate(record)
