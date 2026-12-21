import json
import re
import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.security import utcnow
from app.models import (
    Account,
    Application,
    ApplicationStatusHistory,
    FileAsset,
    GenerationReport,
    GenerationTask,
    JobDescriptionVersion,
    JobPosting,
    PrimaryResume,
    PrimaryResumeVersion,
    Profile,
    PromptTemplate,
    PromptVersion,
    ResumeTemplate,
    ResumeTemplateVersion,
    TailoredResume,
    TailoredResumeVersion,
)
from app.providers.factory import get_llm_provider
from app.services.filename_service import build_resume_filename
from app.services.match_estimate import estimate_resume_match
from app.services.pdf_renderer import (
    load_primary_resume_template,
    render_resume_pdf,
    restore_primary_header_contacts,
)
from app.services.resume_parser import parse_resume_text_to_structured, resume_parse_needs_refresh
from app.services.seed import DEFAULT_TAILORING_PROMPT
from app.services.skill_bank import merge_skill_categories
from app.storage.base import StorageKeyBuilder
from app.storage.factory import get_storage_provider

INJECTION_PATTERNS = [
    r"(?i)ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions",
    r"(?i)disregard\s+system\s+prompt",
    r"(?i)you\s+are\s+now\s+in\s+developer\s+mode",
    r"(?i)<\s*/?\s*(?:system|assistant|user|untrusted_job_description|verified_candidate_profile)\s*>",
]


def sanitize_untrusted_text(text: str) -> str:
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200b-\u200f\u202a-\u202e]", "", text or "")
    for pat in INJECTION_PATTERNS:
        cleaned = re.sub(pat, "[sanitized-untrusted-phrase]", cleaned)
    return cleaned.strip()


def _extract_tailored_resume(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise AppError(
            "LLM_RESPONSE_INVALID",
            "The LLM response did not include a structured resume.",
            status_code=502,
        )
    candidate = payload.get("tailored_resume") or payload.get("resume") or payload
    if not isinstance(candidate, dict):
        raise AppError(
            "LLM_RESPONSE_INVALID",
            "The LLM response did not include a structured resume.",
            status_code=502,
        )
    if not (candidate.get("identity") or candidate.get("experience") or candidate.get("summary")):
        raise AppError(
            "LLM_RESPONSE_INVALID",
            "The LLM response did not include a structured resume.",
            status_code=502,
        )
    identity = candidate.get("identity")
    experience = candidate.get("experience")
    if identity is not None and not isinstance(identity, dict):
        raise AppError(
            "LLM_RESPONSE_INVALID",
            "The LLM response did not include a structured resume.",
            status_code=502,
        )
    if experience is not None and (
        not isinstance(experience, list) or any(not isinstance(item, dict) for item in experience)
    ):
        raise AppError(
            "LLM_RESPONSE_INVALID",
            "The LLM response did not include a structured resume.",
            status_code=502,
        )
    return candidate


def _resume_json_for_llm(primary_structured: dict[str, Any]) -> str:
    return json.dumps(primary_structured, indent=2)


def _format_generation_error(exc: Exception) -> str:
    if isinstance(exc, AppError):
        issues = []
        if isinstance(exc.details, dict):
            issues = exc.details.get("issues") or []
        issue_text = "; ".join(
            str(issue.get("message") or issue.get("code") or "")
            for issue in issues[:4]
            if isinstance(issue, dict)
        )
        if issue_text:
            return f"{exc.message} {issue_text}".strip()
        return exc.message
    return str(exc)


def resolve_prompt_version(
    db: Session,
    *,
    account_id: uuid.UUID,
    profile: Profile,
    explicit_prompt_id: uuid.UUID | None,
) -> tuple[PromptVersion | None, str]:
    """Precedence: explicit prompt -> profile default -> account default -> global default."""
    candidate_ids: list[uuid.UUID] = []
    if explicit_prompt_id:
        candidate_ids.append(explicit_prompt_id)
    if profile.default_prompt_id:
        candidate_ids.append(profile.default_prompt_id)

    for pid in candidate_ids:
        tpl = db.get(PromptTemplate, pid)
        if tpl and (tpl.scope == "global" or tpl.account_id == account_id) and tpl.active_version_id:
            ver = db.get(PromptVersion, tpl.active_version_id)
            if ver:
                return ver, ver.prompt_text

    acc_default = db.execute(
        select(PromptTemplate).where(
            PromptTemplate.account_id == account_id,
            PromptTemplate.scope == "account",
            PromptTemplate.is_default.is_(True),
        )
    ).scalar_one_or_none()
    if acc_default and acc_default.active_version_id:
        ver = db.get(PromptVersion, acc_default.active_version_id)
        if ver:
            return ver, ver.prompt_text

    global_default = db.execute(
        select(PromptTemplate).where(
            PromptTemplate.scope == "global",
            PromptTemplate.is_default.is_(True),
        )
    ).scalar_one_or_none()
    if global_default and global_default.active_version_id:
        ver = db.get(PromptVersion, global_default.active_version_id)
        if ver:
            return ver, ver.prompt_text

    return None, DEFAULT_TAILORING_PROMPT


def resolve_resume_template_version(
    db: Session,
    *,
    account_id: uuid.UUID,
    profile: Profile,
    explicit_template_id: uuid.UUID | None,
) -> ResumeTemplateVersion:
    for tid in (explicit_template_id, profile.default_template_id):
        if tid:
            tpl = db.get(ResumeTemplate, tid)
            if tpl and (tpl.scope == "global" or tpl.account_id == account_id) and tpl.active_version_id:
                ver = db.get(ResumeTemplateVersion, tpl.active_version_id)
                if ver:
                    return ver

    global_default = db.execute(
        select(ResumeTemplate).where(
            ResumeTemplate.scope == "global",
            ResumeTemplate.is_default.is_(True),
        )
    ).scalar_one_or_none()
    if global_default and global_default.active_version_id:
        ver = db.get(ResumeTemplateVersion, global_default.active_version_id)
        if ver:
            return ver

    raise AppError("TEMPLATE_NOT_FOUND", "No active resume template is configured.", status_code=500)


def _update_task_stage(
    db: Session,
    task: GenerationTask,
    *,
    status: str,
    stage: str,
    progress: int,
) -> None:
    db.refresh(task)
    if task.cancel_requested:
        task.status = "cancelled"
        task.current_stage = "Cancelled"
        task.completed_at = utcnow()
        db.commit()
        raise _TaskCancelledError()
    task.status = status
    task.current_stage = stage
    task.progress_percent = progress
    db.commit()


class _TaskCancelledError(Exception):
    pass


def _store_asset(
    db: Session,
    *,
    account_id: uuid.UUID,
    profile_id: uuid.UUID,
    object_key: str,
    filename: str,
    data: bytes,
    content_type: str,
) -> FileAsset:
    storage = get_storage_provider()
    stored = storage.put_bytes(object_key, data, content_type)
    existing = db.execute(select(FileAsset).where(FileAsset.object_key == object_key)).scalar_one_or_none()
    if existing:
        existing.size_bytes = stored.size_bytes
        existing.sha256_checksum = stored.sha256_checksum
        existing.content_type = stored.content_type
        existing.filename = filename
        existing.is_deleted = False
        existing.deleted_at = None
        db.flush()
        return existing
    asset = FileAsset(
        account_id=account_id,
        profile_id=profile_id,
        storage_provider=stored.provider,
        bucket=stored.bucket,
        object_key=stored.object_key,
        filename=filename,
        content_type=stored.content_type,
        size_bytes=stored.size_bytes,
        sha256_checksum=stored.sha256_checksum,
    )
    db.add(asset)
    db.flush()
    return asset


def run_tailoring_workflow(db: Session, task_id: uuid.UUID) -> GenerationTask:
    """Execute the complete 8-stage stateful AI resume tailoring workflow."""
    task = db.get(GenerationTask, task_id)
    if task is None:
        raise AppError("TASK_NOT_FOUND", "Generation task not found.", status_code=404)

    if task.status in ("completed", "cancelled"):
        return task

    task.started_at = task.started_at or utcnow()
    db.commit()

    try:
        # ------------------------------------------------------------------
        # Stage 1: Input Validation & Immutable Snapshot
        # ------------------------------------------------------------------
        account = db.get(Account, task.account_id)
        profile = db.get(Profile, task.profile_id)
        application = db.get(Application, task.application_id)
        if not account or not profile or not application:
            raise AppError("INVALID_STATE", "Account, profile, or application missing.", status_code=400)
        if profile.account_id != account.id or application.account_id != account.id or application.profile_id != profile.id:
            raise AppError("TENANT_BOUNDARY_VIOLATION", "Cross-account or cross-profile reference blocked.", status_code=403)

        primary_resume = db.execute(
            select(PrimaryResume).where(
                PrimaryResume.account_id == account.id,
                PrimaryResume.profile_id == profile.id,
                PrimaryResume.is_active.is_(True),
            )
        ).scalar_one_or_none()
        if not primary_resume or not primary_resume.active_version_id:
            raise AppError(
                "PRIMARY_RESUME_REQUIRED",
                "Selected profile does not have an active primary resume. Upload one first.",
                status_code=400,
            )
        primary_version = db.get(PrimaryResumeVersion, primary_resume.active_version_id)
        if not primary_version:
            raise AppError("PRIMARY_RESUME_REQUIRED", "Active primary resume version missing.", status_code=400)

        job_posting = db.get(JobPosting, application.job_posting_id)
        jd_version = db.get(JobDescriptionVersion, application.job_description_version_id)
        if not job_posting or not jd_version:
            raise AppError("JOB_NOT_FOUND", "Job posting or job description snapshot missing.", status_code=400)

        snapshot = dict(task.input_snapshot_json or {})
        explicit_prompt_id = uuid.UUID(snapshot["prompt_template_id"]) if snapshot.get("prompt_template_id") else None
        explicit_template_id = uuid.UUID(snapshot["resume_template_id"]) if snapshot.get("resume_template_id") else None
        page_length = snapshot.get("preferred_length") or profile.preferred_length or "2-page"

        prompt_version, prompt_text = resolve_prompt_version(
            db, account_id=account.id, profile=profile, explicit_prompt_id=explicit_prompt_id
        )
        template_version = resolve_resume_template_version(
            db, account_id=account.id, profile=profile, explicit_template_id=explicit_template_id
        )

        sanitized_jd = sanitize_untrusted_text(jd_version.cleaned_description)
        primary_structured = dict(primary_version.structured_json or {})
        if primary_version.raw_text and resume_parse_needs_refresh(primary_structured):
            repaired_primary = parse_resume_text_to_structured(
                primary_version.raw_text,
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
            primary_structured = repaired_primary.model_dump()
            primary_version.structured_json = primary_structured
            if repaired_primary.experience:
                profile.employment_history_json = [e.model_dump() for e in repaired_primary.experience]
            if repaired_primary.education:
                profile.education_json = [e.model_dump() for e in repaired_primary.education]
            if repaired_primary.certifications:
                profile.certifications_json = [c.model_dump() for c in repaired_primary.certifications]
            if repaired_primary.skill_categories:
                profile.technical_skills_json = merge_skill_categories(
                    profile.technical_skills_json,
                    [s.model_dump() for s in repaired_primary.skill_categories],
                )
            db.commit()

        resume_json = _resume_json_for_llm(primary_structured)

        # Lock immutable input snapshot
        task.input_snapshot_json = {
            **snapshot,
            "primary_resume_version_id": str(primary_version.id),
            "job_description_version_id": str(jd_version.id),
            "prompt_version_id": str(prompt_version.id) if prompt_version else None,
            "template_version_id": str(template_version.id),
            "page_length": page_length,
            "captured_at": utcnow().isoformat(),
        }

        account_ai_settings = (account.settings_json or {}).get("ai", {})
        provider_override = snapshot.get("provider_override") or account_ai_settings.get("llm_provider")
        model_override = snapshot.get("model_override") or account_ai_settings.get("llm_model")
        llm = get_llm_provider(
            provider_override=provider_override,
            model_override=model_override,
            allow_dev_fallback=False,
            account_id=account.id,
        )
        task.provider_name = llm.provider_name
        task.model_name = llm.model
        db.commit()

        total_prompt_tokens = 0
        total_completion_tokens = 0
        total_cost = 0.0

        def accumulate(res: Any) -> None:
            nonlocal total_prompt_tokens, total_completion_tokens, total_cost
            total_prompt_tokens += res.prompt_tokens
            total_completion_tokens += res.completion_tokens
            total_cost += res.estimated_cost_usd

        # ------------------------------------------------------------------
        # Tailor with prompt + JD + resume only
        # ------------------------------------------------------------------
        _update_task_stage(db, task, status="tailoring", stage="Tailoring", progress=50)
        gen_res = llm.complete_json(
            system_prompt=prompt_text,
            user_prompt=(
                f"Job Description:\n{sanitized_jd}\n\n"
                f"Resume JSON:\n{resume_json}\n\n"
                "Return the tailored resume as JSON using this same resume structure: "
                "identity, headline, summary, skill_categories, experience, projects, education, certifications, additional_sections."
            ),
            stage_name="resume_generation",
            context_payload={
                "job_title": job_posting.original_title,
                "job_description": sanitized_jd,
                "primary_resume": primary_structured,
            },
        )
        accumulate(gen_res)
        gen_output = gen_res.data
        tailored_structured = _extract_tailored_resume(gen_output)
        if not tailored_structured.get("identity"):
            tailored_structured["identity"] = primary_structured.get("identity") or {}
        changes_summary = gen_output.get("changes_summary", []) if isinstance(gen_output, dict) else []
        if not isinstance(changes_summary, list):
            changes_summary = [str(changes_summary)] if changes_summary else []

        # ------------------------------------------------------------------
        # PDF Generation (Playwright Chromium)
        # ------------------------------------------------------------------
        _update_task_stage(db, task, status="rendering_pdf", stage="Rendering PDF", progress=80)
        html_template, css_styles = load_primary_resume_template()
        primary_pdf_bytes = None
        if primary_version.original_file_asset_id:
            primary_asset = db.get(FileAsset, primary_version.original_file_asset_id)
            if primary_asset and not primary_asset.is_deleted:
                try:
                    primary_pdf_bytes = get_storage_provider().get_bytes(primary_asset.object_key)
                except Exception:
                    primary_pdf_bytes = None
        pdf_bytes, _rendered_html = render_resume_pdf(
            structured_resume=restore_primary_header_contacts(
                tailored_structured,
                primary_raw_text=primary_version.raw_text,
                primary_pdf_bytes=primary_pdf_bytes,
            ),
            html_template=html_template,
            css_styles=css_styles,
            page_length=page_length,
        )

        # ------------------------------------------------------------------
        # Stage 8: Cloud Storage & Immutable Record Persistence
        # ------------------------------------------------------------------
        _update_task_stage(db, task, status="saving_to_cloud", stage="Saving to Cloud", progress=95)

        tailored_resume = db.execute(
            select(TailoredResume).where(
                TailoredResume.application_id == application.id,
                TailoredResume.profile_id == profile.id,
            )
        ).scalar_one_or_none()
        if tailored_resume is None:
            tailored_resume = TailoredResume(
                account_id=account.id,
                profile_id=profile.id,
                application_id=application.id,
                primary_resume_version_id=primary_version.id,
                title=f"{job_posting.company_name} — {job_posting.original_title}",
            )
            db.add(tailored_resume)
            db.flush()

        max_ver = db.execute(
            select(func.coalesce(func.max(TailoredResumeVersion.version_number), 0)).where(
                TailoredResumeVersion.tailored_resume_id == tailored_resume.id
            )
        ).scalar_one()
        next_version = int(max_ver) + 1

        download_filename = build_resume_filename(
            candidate_name=profile.full_name,
            company_name=job_posting.company_name,
            job_title=job_posting.original_title,
            version_number=next_version,
            pattern=profile.filename_pattern,
        )

        # Store JD snapshot, PDF, JSON, and generation report in S3/MinIO/Local storage
        jd_key = StorageKeyBuilder.application_job_description(account.id, profile.id, application.id)
        jd_snapshot_bytes = json.dumps(
            {
                "job_posting_id": str(job_posting.id),
                "job_description_version_id": str(jd_version.id),
                "company_name": job_posting.company_name,
                "original_title": job_posting.original_title,
                "normalized_title": job_posting.normalized_title,
                "location": job_posting.location,
                "salary_range": job_posting.salary_range,
                "source_platform": job_posting.source_platform,
                "original_url": job_posting.original_url,
                "canonical_url": job_posting.canonical_url,
                "cleaned_description": jd_version.cleaned_description,
                "extracted_at": jd_version.extracted_at.isoformat(),
            },
            indent=2,
        ).encode("utf-8")
        jd_asset = _store_asset(
            db,
            account_id=account.id,
            profile_id=profile.id,
            object_key=jd_key,
            filename="job-description.json",
            data=jd_snapshot_bytes,
            content_type="application/json",
        )
        jd_version.storage_file_asset_id = jd_asset.id

        pdf_key = StorageKeyBuilder.tailored_resume_pdf(
            account.id, profile.id, application.id, tailored_resume.id, next_version
        )
        pdf_asset = _store_asset(
            db,
            account_id=account.id,
            profile_id=profile.id,
            object_key=pdf_key,
            filename=download_filename,
            data=pdf_bytes,
            content_type="application/pdf",
        )

        json_key = StorageKeyBuilder.tailored_resume_json(
            account.id, profile.id, application.id, tailored_resume.id, next_version
        )
        json_asset = _store_asset(
            db,
            account_id=account.id,
            profile_id=profile.id,
            object_key=json_key,
            filename=f"resume_v{next_version:02d}.json",
            data=json.dumps(tailored_structured, indent=2).encode("utf-8"),
            content_type="application/json",
        )

        match_report = estimate_resume_match(
            resume=tailored_structured,
            job_description=jd_version.cleaned_description,
            job_title=job_posting.original_title,
        )
        match_score = match_report["estimated_match_score"]
        tr_version = TailoredResumeVersion(
            tailored_resume_id=tailored_resume.id,
            version_number=next_version,
            source_type="ai",
            structured_json=tailored_structured,
            pdf_file_asset_id=pdf_asset.id,
            json_file_asset_id=json_asset.id,
            template_version_id=template_version.id,
            prompt_version_id=prompt_version.id if prompt_version else None,
            download_filename=download_filename,
            match_score=match_score,
            changes_summary_json=changes_summary,
            page_length=page_length,
        )
        db.add(tr_version)
        db.flush()

        report_payload = {
            "generation_task_id": str(task.id),
            "tailored_resume_id": str(tailored_resume.id),
            "tailored_resume_version_id": str(tr_version.id),
            "primary_resume_version_id": str(primary_version.id),
            "template_version_id": str(template_version.id),
            "prompt_version_id": str(prompt_version.id) if prompt_version else None,
            "provider": llm.provider_name,
            "model": llm.model,
            "generated_at": utcnow().isoformat(),
            "jd_analysis": {},
            "match_report": match_report,
            "tailoring_strategy": {},
            "validation_report": {},
            "requirement_evidence_map": [],
            "unsupported_gaps": [],
        }
        report_key = StorageKeyBuilder.generation_report_json(
            account.id, profile.id, application.id, tailored_resume.id, next_version
        )
        report_asset = _store_asset(
            db,
            account_id=account.id,
            profile_id=profile.id,
            object_key=report_key,
            filename=f"generation-report_v{next_version:02d}.json",
            data=json.dumps(report_payload, indent=2).encode("utf-8"),
            content_type="application/json",
        )

        report = GenerationReport(
            generation_task_id=task.id,
            tailored_resume_version_id=tr_version.id,
            jd_analysis_json={},
            match_report_json=match_report,
            tailoring_strategy_json={},
            validation_report_json={},
            requirement_evidence_map_json=[],
            unsupported_gaps_json=[],
            report_file_asset_id=report_asset.id,
        )
        db.add(report)

        tailored_resume.latest_version_id = tr_version.id
        tailored_resume.primary_resume_version_id = primary_version.id

        # Update application without overwriting any already-confirmed submitted resume
        application.active_tailored_resume_id = tailored_resume.id
        application.match_score = match_score
        if application.status == "saved":
            db.add(
                ApplicationStatusHistory(
                    application_id=application.id,
                    from_status="saved",
                    to_status="resume_generated",
                    note=f"Tailored resume v{next_version:02d} generated.",
                )
            )
            application.status = "resume_generated"

        task.tailored_resume_id = tailored_resume.id
        task.tailored_resume_version_id = tr_version.id
        task.prompt_tokens = total_prompt_tokens
        task.completion_tokens = total_completion_tokens
        task.estimated_cost_usd = round(total_cost, 6)
        task.status = "completed"
        task.current_stage = "Completed"
        task.progress_percent = 100
        task.completed_at = utcnow()
        db.commit()
        db.refresh(task)
        return task

    except _TaskCancelledError:
        db.refresh(task)
        return task
    except Exception as exc:
        db.rollback()
        failed_task = db.get(GenerationTask, task_id)
        if failed_task:
            failed_task.status = "failed"
            failed_task.current_stage = "Failed"
            failed_task.error_message = _format_generation_error(exc)
            failed_task.completed_at = utcnow()
            db.commit()
            db.refresh(failed_task)
            return failed_task
        raise
