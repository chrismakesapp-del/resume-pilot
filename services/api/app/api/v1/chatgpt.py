import uuid
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, require_account_membership
from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import AppError
from app.models import Account, User
from app.providers.chatgpt_plan_provider import list_chatgpt_models
from app.services.chatgpt_auth import (
    complete_chatgpt_callback,
    disconnect_chatgpt,
    public_connection,
    start_chatgpt_authorization,
)

router = APIRouter(tags=["chatgpt"])
callback_router = APIRouter(tags=["chatgpt-callback"])


class ChatGPTConnectRequest(BaseModel):
    account_id: uuid.UUID
    reconnect: bool = False
    request_plan_usage: bool = True


class ChatGPTAccountRequest(BaseModel):
    account_id: uuid.UUID


def _select_chatgpt_provider(db: Session, account: Account, models: list[dict[str, str]]) -> None:
    settings_json = dict(account.settings_json or {})
    current = dict(settings_json.get("ai") or {})
    selected_model = current.get("llm_model")
    model_slugs = [item["slug"] for item in models if item.get("slug")]
    if not selected_model or (model_slugs and selected_model not in model_slugs):
        selected_model = model_slugs[0] if model_slugs else (selected_model or "gpt-4o")
    current["llm_provider"] = "chatgpt"
    current["llm_model"] = selected_model
    settings_json["ai"] = current
    account.settings_json = settings_json
    db.commit()


@router.get("/chatgpt/connection")
def get_chatgpt_connection(
    account_id: uuid.UUID = Query(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_account_membership(db, current_user, account_id)
    status = public_connection(account_id)
    if status["connected"] and status["plan_usage_enabled"]:
        try:
            models = list_chatgpt_models(account_id)
            status["models"] = models
        except Exception:
            pass
    return status


@router.post("/chatgpt/connect")
def connect_chatgpt(
    payload: ChatGPTConnectRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_account_membership(db, current_user, payload.account_id, allowed_roles=("owner", "admin"))
    authorize_url = start_chatgpt_authorization(
        account_id=payload.account_id,
        user_id=current_user.id,
        reconnect=payload.reconnect,
        request_plan_usage=payload.request_plan_usage,
    )
    return {
        "authorize_url": authorize_url,
        "redirect_uri": get_settings().chatgpt_redirect_uri,
    }


@router.post("/chatgpt/disconnect")
def disconnect_chatgpt_account(
    payload: ChatGPTAccountRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_account_membership(db, current_user, payload.account_id, allowed_roles=("owner", "admin"))
    return disconnect_chatgpt(payload.account_id)


def _settings_redirect(result: str, message: str | None = None) -> str:
    base = get_settings().public_web_url.rstrip("/")
    url = f"{base}/settings/ai?chatgpt={quote(result)}"
    if message:
        url += f"&chatgpt_error={quote(message)}"
    return url


@callback_router.get("/auth/callback")
def chatgpt_oauth_callback(request: Request, db: Session = Depends(get_db)):
    query = {key: value for key, value in request.query_params.items()}
    try:
        result = complete_chatgpt_callback(query)
        account_id = uuid.UUID(result["account_id"])
        account = db.get(Account, account_id)
        connection = result["connection"]
        if account is not None and connection.get("plan_usage_enabled"):
            models: list[dict[str, str]] = []
            try:
                models = list_chatgpt_models(account_id)
            except AppError:
                models = connection.get("models") or []
            _select_chatgpt_provider(db, account, models)
        return RedirectResponse(_settings_redirect("connected"), status_code=302)
    except AppError as exc:
        return RedirectResponse(_settings_redirect("error", exc.message), status_code=302)
    except Exception:
        return HTMLResponse(
            "<html><body><p>ChatGPT sign-in could not be completed. Return to ResumePilot AI settings and try again.</p></body></html>",
            status_code=400,
        )
