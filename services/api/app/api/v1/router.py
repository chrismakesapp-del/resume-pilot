from fastapi import APIRouter

from app.api.v1 import (
    accounts,
    applications,
    auth,
    chatgpt,
    generations,
    jobs,
    primary_resumes,
    profiles,
    prompts_templates,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(accounts.router)
api_router.include_router(profiles.router)
api_router.include_router(primary_resumes.router)
api_router.include_router(jobs.router)
api_router.include_router(generations.router)
api_router.include_router(applications.router)
api_router.include_router(prompts_templates.router)
api_router.include_router(chatgpt.router)
