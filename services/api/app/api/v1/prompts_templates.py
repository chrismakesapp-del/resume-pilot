import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, require_account_membership
from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import AppError
from app.providers.chatgpt_plan_provider import list_chatgpt_models
from app.services.chatgpt_auth import public_connection
from app.services.llm_credentials import (
    API_KEY_PROVIDERS,
    delete_account_api_key,
    get_account_api_key,
    public_key_status,
    save_account_api_key,
)
from app.models import (
    PromptTemplate,
    PromptVersion,
    ResumeTemplate,
    ResumeTemplateVersion,
    User,
)
from app.schemas.generation import (
    AISettingsUpdateRequest,
    PromptTemplateCreateRequest,
    PromptTemplateUpdateRequest,
    PromptVersionCreateRequest,
    ResumeTemplateCreateRequest,
    ResumeTemplateUpdateRequest,
    ResumeTemplateVersionCreateRequest,
)

router = APIRouter(tags=["prompts-templates-settings"])


# ---------------------------------------------------------------------------
# Prompt Templates
# ---------------------------------------------------------------------------
@router.get("/prompts")
def list_prompts(
    account_id: uuid.UUID = Query(...),
    profile_id: uuid.UUID | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_account_membership(db, current_user, account_id)
    stmt = select(PromptTemplate).where(
        or_(PromptTemplate.scope == "global", PromptTemplate.account_id == account_id)
    )
    if profile_id:
        stmt = stmt.where(
            or_(PromptTemplate.profile_id.is_(None), PromptTemplate.profile_id == profile_id)
        )
    rows = db.execute(stmt.order_by(PromptTemplate.scope.asc(), PromptTemplate.created_at.desc())).scalars().all()
    items = []
    for tpl in rows:
        active_ver = db.get(PromptVersion, tpl.active_version_id) if tpl.active_version_id else None
        items.append(
            {
                "id": str(tpl.id),
                "scope": tpl.scope,
                "account_id": str(tpl.account_id) if tpl.account_id else None,
                "profile_id": str(tpl.profile_id) if tpl.profile_id else None,
                "name": tpl.name,
                "description": tpl.description,
                "is_default": tpl.is_default,
                "active_version_id": str(tpl.active_version_id) if tpl.active_version_id else None,
                "active_version_number": active_ver.version_number if active_ver else 0,
                "prompt_text": active_ver.prompt_text if active_ver else "",
                "created_at": tpl.created_at.isoformat(),
                "updated_at": tpl.updated_at.isoformat(),
            }
        )
    return items


@router.post("/prompts", status_code=status.HTTP_201_CREATED)
def create_prompt(
    payload: PromptTemplateCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_account_membership(db, current_user, payload.account_id)
    if payload.is_default and payload.scope == "account":
        others = db.execute(
            select(PromptTemplate).where(
                PromptTemplate.account_id == payload.account_id,
                PromptTemplate.scope == "account",
                PromptTemplate.is_default.is_(True),
            )
        ).scalars().all()
        for o in others:
            o.is_default = False

    tpl = PromptTemplate(
        scope=payload.scope,
        account_id=payload.account_id,
        profile_id=payload.profile_id if payload.scope == "profile" else None,
        name=payload.name.strip(),
        description=payload.description,
        is_default=payload.is_default,
    )
    db.add(tpl)
    db.flush()

    ver = PromptVersion(
        prompt_template_id=tpl.id,
        version_number=1,
        prompt_text=payload.prompt_text.strip(),
        created_by_user_id=current_user.id,
    )
    db.add(ver)
    db.flush()
    tpl.active_version_id = ver.id
    db.commit()
    return {
        "id": str(tpl.id),
        "name": tpl.name,
        "scope": tpl.scope,
        "active_version_id": str(ver.id),
        "version_number": 1,
    }


@router.patch("/prompts/{prompt_id}")
def update_prompt(
    prompt_id: uuid.UUID,
    payload: PromptTemplateUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tpl = db.get(PromptTemplate, prompt_id)
    if tpl is None or tpl.scope == "global":
        raise AppError("PROMPT_NOT_EDITABLE", "Prompt template not found or is a protected global default.", status_code=404)
    require_account_membership(db, current_user, tpl.account_id)

    if payload.name is not None:
        tpl.name = payload.name.strip()
    if payload.description is not None:
        tpl.description = payload.description
    if payload.is_default is not None:
        tpl.is_default = payload.is_default
    db.commit()
    return {"id": str(tpl.id), "name": tpl.name, "is_default": tpl.is_default}


@router.delete("/prompts/{prompt_id}")
def delete_prompt(
    prompt_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tpl = db.get(PromptTemplate, prompt_id)
    if tpl is None or tpl.scope == "global":
        raise AppError("PROMPT_NOT_DELETABLE", "Prompt template not found or cannot be deleted.", status_code=404)
    require_account_membership(db, current_user, tpl.account_id)
    db.delete(tpl)
    db.commit()
    return {"status": "deleted"}


@router.get("/prompts/{prompt_id}/versions")
def list_prompt_versions(
    prompt_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tpl = db.get(PromptTemplate, prompt_id)
    if tpl is None:
        raise AppError("PROMPT_NOT_FOUND", "Prompt template not found.", status_code=404)
    if tpl.account_id:
        require_account_membership(db, current_user, tpl.account_id)
    vers = db.execute(
        select(PromptVersion)
        .where(PromptVersion.prompt_template_id == tpl.id)
        .order_by(PromptVersion.version_number.desc())
    ).scalars().all()
    return [
        {
            "id": str(v.id),
            "version_number": v.version_number,
            "prompt_text": v.prompt_text,
            "is_active": tpl.active_version_id == v.id,
            "created_at": v.created_at.isoformat(),
        }
        for v in vers
    ]


@router.post("/prompts/{prompt_id}/versions", status_code=status.HTTP_201_CREATED)
def create_prompt_version(
    prompt_id: uuid.UUID,
    payload: PromptVersionCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tpl = db.get(PromptTemplate, prompt_id)
    if tpl is None or tpl.scope == "global":
        raise AppError("PROMPT_NOT_EDITABLE", "Prompt template not found or protected.", status_code=404)
    require_account_membership(db, current_user, tpl.account_id)
    max_v = db.execute(
        select(func.coalesce(func.max(PromptVersion.version_number), 0)).where(
            PromptVersion.prompt_template_id == tpl.id
        )
    ).scalar_one()
    ver = PromptVersion(
        prompt_template_id=tpl.id,
        version_number=int(max_v) + 1,
        prompt_text=payload.prompt_text.strip(),
        created_by_user_id=current_user.id,
    )
    db.add(ver)
    db.flush()
    tpl.active_version_id = ver.id
    db.commit()
    return {"id": str(ver.id), "version_number": ver.version_number}


# ---------------------------------------------------------------------------
# Resume Templates
# ---------------------------------------------------------------------------
@router.get("/templates")
def list_templates(
    account_id: uuid.UUID = Query(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_account_membership(db, current_user, account_id)
    rows = db.execute(
        select(ResumeTemplate)
        .where(or_(ResumeTemplate.scope == "global", ResumeTemplate.account_id == account_id))
        .order_by(ResumeTemplate.is_default.desc(), ResumeTemplate.created_at.asc())
    ).scalars().all()
    items = []
    for tpl in rows:
        ver = db.get(ResumeTemplateVersion, tpl.active_version_id) if tpl.active_version_id else None
        items.append(
            {
                "id": str(tpl.id),
                "scope": tpl.scope,
                "account_id": str(tpl.account_id) if tpl.account_id else None,
                "slug": tpl.slug,
                "name": tpl.name,
                "description": tpl.description,
                "is_default": tpl.is_default,
                "active_version_id": str(tpl.active_version_id) if tpl.active_version_id else None,
                "active_version_number": ver.version_number if ver else 0,
                "html_template": ver.html_template if ver else "",
                "css_styles": ver.css_styles if ver else "",
                "page_config": ver.page_config_json if ver else {},
            }
        )
    return items


@router.post("/templates", status_code=status.HTTP_201_CREATED)
def create_template(
    payload: ResumeTemplateCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_account_membership(db, current_user, payload.account_id)
    tpl = ResumeTemplate(
        scope="account",
        account_id=payload.account_id,
        slug=payload.slug.strip().lower(),
        name=payload.name.strip(),
        description=payload.description,
        is_default=payload.is_default,
    )
    db.add(tpl)
    db.flush()
    ver = ResumeTemplateVersion(
        resume_template_id=tpl.id,
        version_number=1,
        html_template=payload.html_template,
        css_styles=payload.css_styles,
        page_config_json=payload.page_config_json,
    )
    db.add(ver)
    db.flush()
    tpl.active_version_id = ver.id
    db.commit()
    return {"id": str(tpl.id), "slug": tpl.slug, "active_version_id": str(ver.id)}


@router.patch("/templates/{template_id}")
def update_template(
    template_id: uuid.UUID,
    payload: ResumeTemplateUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tpl = db.get(ResumeTemplate, template_id)
    if tpl is None or tpl.scope == "global":
        raise AppError("TEMPLATE_NOT_EDITABLE", "Template not found or protected.", status_code=404)
    require_account_membership(db, current_user, tpl.account_id)
    if payload.name is not None:
        tpl.name = payload.name.strip()
    if payload.description is not None:
        tpl.description = payload.description
    if payload.is_default is not None:
        tpl.is_default = payload.is_default
    db.commit()
    return {"id": str(tpl.id), "name": tpl.name}


@router.delete("/templates/{template_id}")
def delete_template(
    template_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tpl = db.get(ResumeTemplate, template_id)
    if tpl is None or tpl.scope == "global":
        raise AppError("TEMPLATE_NOT_DELETABLE", "Template not found or protected.", status_code=404)
    require_account_membership(db, current_user, tpl.account_id)
    db.delete(tpl)
    db.commit()
    return {"status": "deleted"}


@router.post("/templates/{template_id}/versions", status_code=status.HTTP_201_CREATED)
def create_template_version(
    template_id: uuid.UUID,
    payload: ResumeTemplateVersionCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tpl = db.get(ResumeTemplate, template_id)
    if tpl is None or tpl.scope == "global":
        raise AppError("TEMPLATE_NOT_EDITABLE", "Template not found or protected.", status_code=404)
    require_account_membership(db, current_user, tpl.account_id)
    max_v = db.execute(
        select(func.coalesce(func.max(ResumeTemplateVersion.version_number), 0)).where(
            ResumeTemplateVersion.resume_template_id == tpl.id
        )
    ).scalar_one()
    ver = ResumeTemplateVersion(
        resume_template_id=tpl.id,
        version_number=int(max_v) + 1,
        html_template=payload.html_template,
        css_styles=payload.css_styles,
        page_config_json=payload.page_config_json,
    )
    db.add(ver)
    db.flush()
    tpl.active_version_id = ver.id
    db.commit()
    return {"id": str(ver.id), "version_number": ver.version_number}


# ---------------------------------------------------------------------------
# AI & Storage Settings
# ---------------------------------------------------------------------------
@router.get("/settings/ai")
def get_ai_settings(
    account_id: uuid.UUID = Query(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account, _ = require_account_membership(db, current_user, account_id)
    settings = get_settings()
    ai_cfg = (account.settings_json or {}).get("ai", {})
    chatgpt = public_connection(account_id)
    chatgpt_models = [item.get("slug") for item in chatgpt.get("models") or [] if item.get("slug")]
    if chatgpt.get("connected") and chatgpt.get("plan_usage_enabled"):
        try:
            live_models = list_chatgpt_models(account_id)
            chatgpt["models"] = live_models
            chatgpt_models = [item.get("slug") for item in live_models if item.get("slug")]
        except Exception:
            pass

    def api_provider(provider_id: str, name: str, models: list[str]) -> dict:
        key_status = public_key_status(account_id, provider_id)
        configured = bool(key_status["has_user_key"])
        return {
            "id": provider_id,
            "name": name,
            "configured": configured,
            "models": models,
            "auth": "api_key",
            "has_user_key": key_status["has_user_key"],
            "key_hint": key_status["key_hint"],
        }

    selected_provider = ai_cfg.get("llm_provider") or settings.llm_provider
    if selected_provider == "dev_test":
        selected_provider = "openai"
    selected_model = ai_cfg.get("llm_model") or settings.llm_model
    if selected_model == "dev-deterministic-v1":
        selected_model = "gpt-4o"

    return {
        "account_id": str(account.id),
        "selected_provider": selected_provider,
        "selected_model": selected_model,
        "chatgpt": chatgpt,
        "available_providers": [
            {
                "id": "chatgpt",
                "name": "ChatGPT Plan",
                "configured": bool(chatgpt.get("connected") and chatgpt.get("plan_usage_enabled")),
                "models": chatgpt_models or ["gpt-4o"],
                "auth": "chatgpt",
            },
            api_provider("openai", "OpenAI", ["gpt-4o", "gpt-4o-mini", "o3-mini"]),
            api_provider("gemini", "Google Gemini", ["gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.0-flash"]),
            api_provider("grok", "xAI Grok", ["grok-3", "grok-3-mini", "grok-4"]),
            api_provider(
                "anthropic",
                "Anthropic Claude",
                ["claude-3-7-sonnet-latest", "claude-3-5-haiku-latest"],
            ),
        ],
    }


@router.get("/settings/ai/key")
def get_saved_ai_key(
    account_id: uuid.UUID = Query(...),
    provider: str = Query(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account, _ = require_account_membership(db, current_user, account_id)
    provider_name = (provider or "").strip().lower()
    if provider_name not in API_KEY_PROVIDERS:
        raise AppError("UNSUPPORTED_LLM_PROVIDER", "That provider does not use an API key.", status_code=400)
    api_key = get_account_api_key(account.id, provider_name)
    if not api_key:
        raise AppError("API_KEY_NOT_FOUND", "No saved key for this provider.", status_code=404)
    return {"provider": provider_name, "api_key": api_key}


@router.patch("/settings/ai")
def update_ai_settings(
    payload: AISettingsUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account, _ = require_account_membership(
        db, current_user, payload.account_id, allowed_roles=("owner", "admin")
    )
    if payload.clear_api_key and payload.llm_provider in API_KEY_PROVIDERS:
        delete_account_api_key(account.id, payload.llm_provider)
    elif payload.api_key and payload.llm_provider in API_KEY_PROVIDERS:
        save_account_api_key(account.id, payload.llm_provider, payload.api_key)

    settings_json = dict(account.settings_json or {})
    current_ai = dict(settings_json.get("ai") or {})
    current_ai["llm_provider"] = payload.llm_provider
    current_ai["llm_model"] = payload.llm_model
    settings_json["ai"] = current_ai
    account.settings_json = settings_json
    db.commit()
    return {
        "status": "updated",
        "ai": {
            "llm_provider": current_ai["llm_provider"],
            "llm_model": current_ai["llm_model"],
        },
    }


@router.get("/settings/storage")
def get_storage_settings(
    account_id: uuid.UUID = Query(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account, _ = require_account_membership(db, current_user, account_id)
    settings = get_settings()
    return {
        "account_id": str(account.id),
        "provider": settings.storage_provider,
        "bucket": settings.s3_bucket_name,
        "region": settings.s3_region,
        "endpoint_configured": bool(settings.s3_endpoint_url),
        "encryption_at_rest": settings.s3_sse_mode,
        "presigned_url_expiry_seconds": settings.s3_presigned_url_expiry_seconds,
        "retention_days": account.retention_days,
    }
