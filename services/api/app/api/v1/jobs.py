import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.auth.dependencies import (
    get_current_user,
    log_audit_event,
    require_account_membership,
)
from app.core.database import get_db
from app.core.exceptions import AppError
from app.models import (
    Application,
    JobDescriptionVersion,
    JobPosting,
    Profile,
    TailoredResume,
    TailoredResumeVersion,
    User,
)
from app.services.match_estimate import display_match_score
from app.schemas.job import (
    JobCreateRequest,
    JobDescriptionVersionOut,
    JobExtractRequest,
    JobExtractResponse,
    JobPostingOut,
)
from app.services.job_extractor import (
    canonicalize_url,
    clean_job_description_text,
    compute_jd_content_hash,
    extract_job_from_html_or_text,
    normalize_job_title,
)

router = APIRouter(prefix="/jobs", tags=["jobs"])


def _hydrate_job(db: Session, job: JobPosting, is_duplicate: bool = False) -> JobPostingOut:
    out = JobPostingOut.model_validate(job)
    out.is_duplicate = is_duplicate
    if job.latest_version_id:
        ver = db.get(JobDescriptionVersion, job.latest_version_id)
        if ver:
            out.latest_version = JobDescriptionVersionOut.model_validate(ver)

    apps = db.execute(
        select(Application, Profile)
        .join(Profile, Profile.id == Application.profile_id)
        .where(
            Application.job_posting_id == job.id,
            Application.submitted_resume_version_id.isnot(None),
        )
        .order_by(Application.created_at.desc())
    ).all()
    jd_text = out.latest_version.cleaned_description if out.latest_version else ""
    existing_applications = []
    for app, prof in apps:
        latest_resume = None
        if app.active_tailored_resume_id:
            tailored = db.get(TailoredResume, app.active_tailored_resume_id)
            if tailored and tailored.latest_version_id:
                latest_resume = db.get(TailoredResumeVersion, tailored.latest_version_id)
        existing_applications.append(
            {
                "application_id": str(app.id),
                "profile_id": str(prof.id),
                "profile_name": prof.full_name,
                "status": app.status,
                "match_score": display_match_score(
                    latest_resume.structured_json if latest_resume else None,
                    jd_text,
                    job.original_title,
                ),
                "created_at": app.created_at.isoformat(),
            }
        )
    out.existing_applications = existing_applications
    return out


def _job_has_confirmed_application(db: Session, job_id) -> bool:
    return (
        db.execute(
            select(Application.id).where(
                Application.job_posting_id == job_id,
                Application.submitted_resume_version_id.isnot(None),
            )
        ).first()
        is not None
    )


@router.post("/extract", response_model=JobExtractResponse)
def extract_job(
    payload: JobExtractRequest,
    current_user: User = Depends(get_current_user),
):
    if not payload.raw_html and not payload.raw_text:
        raise AppError("EMPTY_EXTRACTION_INPUT", "Provide raw_html or raw_text to extract a job posting.", status_code=400)
    extracted = extract_job_from_html_or_text(
        url=payload.url,
        raw_html=payload.raw_html,
        raw_text=payload.raw_text,
        page_title=payload.page_title,
        source_platform=payload.source_platform,
    )
    return JobExtractResponse(**extracted)


@router.post("", response_model=JobPostingOut, status_code=status.HTTP_201_CREATED)
def create_or_match_job(
    payload: JobCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_account_membership(db, current_user, payload.account_id)

    cleaned = payload.cleaned_description or clean_job_description_text(payload.raw_description)
    norm_title = payload.normalized_title or normalize_job_title(payload.original_title)
    canonical = canonicalize_url(payload.canonical_url or payload.original_url)
    content_hash = compute_jd_content_hash(payload.company_name, norm_title, cleaned)
    inferred = extract_job_from_html_or_text(
        url=payload.original_url,
        raw_text=cleaned,
        page_title=payload.original_title,
        source_platform=payload.source_platform,
    )
    location = payload.location or inferred.get("location")
    salary_range = payload.salary_range or inferred.get("salary_range")
    work_mode = payload.work_mode or inferred.get("work_mode")
    employment_type = payload.employment_type or inferred.get("employment_type")

    # Duplicate detection by external_job_id, canonical_url, or normalized content_hash within account
    dup_conditions = [JobPosting.content_hash == content_hash]
    if payload.external_job_id:
        dup_conditions.append(JobPosting.external_job_id == payload.external_job_id)
    if canonical:
        dup_conditions.append(JobPosting.canonical_url == canonical)

    existing = db.execute(
        select(JobPosting)
        .where(JobPosting.account_id == payload.account_id, or_(*dup_conditions))
        .order_by(JobPosting.created_at.asc())
    ).scalars().first()

    if existing is not None:
        # If JD text was edited or updated, create a new immutable JD version snapshot
        latest_ver = (
            db.get(JobDescriptionVersion, existing.latest_version_id)
            if existing.latest_version_id
            else None
        )
        if latest_ver is None or latest_ver.content_hash != content_hash:
            max_ver = db.execute(
                select(func.coalesce(func.max(JobDescriptionVersion.version_number), 0)).where(
                    JobDescriptionVersion.job_posting_id == existing.id
                )
            ).scalar_one()
            new_ver = JobDescriptionVersion(
                job_posting_id=existing.id,
                version_number=int(max_ver) + 1,
                raw_description=payload.raw_description,
                cleaned_description=cleaned,
                extraction_method=payload.extraction_method,
                extraction_confidence=payload.extraction_confidence,
                content_hash=content_hash,
            )
            db.add(new_ver)
            db.flush()
            existing.latest_version_id = new_ver.id
            existing.content_hash = content_hash
        existing.company_name = payload.company_name.strip()
        existing.original_title = payload.original_title.strip()
        existing.normalized_title = norm_title
        if location:
            existing.location = location
        if salary_range:
            existing.salary_range = salary_range
        if employment_type:
            existing.employment_type = employment_type
        if work_mode:
            existing.work_mode = work_mode
        if payload.source_platform:
            existing.source_platform = payload.source_platform
        db.commit()
        db.refresh(existing)
        return _hydrate_job(
            db,
            existing,
            is_duplicate=_job_has_confirmed_application(db, existing.id),
        )

    job = JobPosting(
        account_id=payload.account_id,
        company_name=payload.company_name.strip(),
        original_title=payload.original_title.strip(),
        normalized_title=norm_title,
        location=location,
        salary_range=salary_range,
        employment_type=employment_type,
        work_mode=work_mode,
        source_platform=payload.source_platform,
        original_url=payload.original_url,
        canonical_url=canonical,
        external_job_id=payload.external_job_id,
        content_hash=content_hash,
    )
    db.add(job)
    db.flush()

    ver = JobDescriptionVersion(
        job_posting_id=job.id,
        version_number=1,
        raw_description=payload.raw_description,
        cleaned_description=cleaned,
        extraction_method=payload.extraction_method,
        extraction_confidence=payload.extraction_confidence,
        content_hash=content_hash,
    )
    db.add(ver)
    db.flush()
    job.latest_version_id = ver.id

    log_audit_event(
        db,
        action="job.created",
        resource_type="job_posting",
        resource_id=job.id,
        account_id=payload.account_id,
        user_id=current_user.id,
        request=request,
    )
    db.commit()
    db.refresh(job)
    return _hydrate_job(db, job, is_duplicate=False)


@router.get("/search", response_model=list[JobPostingOut])
def search_jobs(
    account_id: uuid.UUID = Query(...),
    q: str = Query(default=""),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_account_membership(db, current_user, account_id)
    confirmed_job_ids = select(Application.job_posting_id).where(
        Application.account_id == account_id,
        Application.submitted_resume_version_id.isnot(None),
    )
    stmt = (
        select(JobPosting)
        .outerjoin(JobDescriptionVersion, JobDescriptionVersion.id == JobPosting.latest_version_id)
        .where(JobPosting.account_id == account_id, JobPosting.id.in_(confirmed_job_ids))
    )
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                JobPosting.company_name.ilike(like),
                JobPosting.original_title.ilike(like),
                JobPosting.normalized_title.ilike(like),
                JobPosting.location.ilike(like),
                JobPosting.original_url.ilike(like),
                JobDescriptionVersion.cleaned_description.ilike(like),
            )
        )
    jobs = db.execute(
        stmt.order_by(JobPosting.created_at.desc()).offset(offset).limit(limit)
    ).scalars().all()
    return [_hydrate_job(db, j) for j in jobs]


@router.get("/{job_id}", response_model=JobPostingOut)
def get_job(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = db.get(JobPosting, job_id)
    if job is None:
        raise AppError("JOB_NOT_FOUND", "Job posting not found.", status_code=404)
    require_account_membership(db, current_user, job.account_id)
    return _hydrate_job(db, job)
