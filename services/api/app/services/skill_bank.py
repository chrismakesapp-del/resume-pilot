from __future__ import annotations

from typing import Any

ADDITIONAL_SKILLS_CATEGORY = "Additional verified skills"


def _as_category_list(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        return []
    categories: list[dict[str, Any]] = []
    for item in raw:
        if isinstance(item, str):
            skill = item.strip()
            if skill:
                categories.append({"category": ADDITIONAL_SKILLS_CATEGORY, "skills": [skill]})
            continue
        if not isinstance(item, dict):
            continue
        category = str(item.get("category") or ADDITIONAL_SKILLS_CATEGORY).strip() or ADDITIONAL_SKILLS_CATEGORY
        skills = [str(skill).strip() for skill in (item.get("skills") or []) if str(skill).strip()]
        if skills:
            categories.append({"category": category, "skills": skills})
    return categories


def flatten_skills(categories: Any) -> list[str]:
    seen: set[str] = set()
    skills: list[str] = []
    for category in _as_category_list(categories):
        for skill in category["skills"]:
            key = skill.lower()
            if key in seen:
                continue
            seen.add(key)
            skills.append(skill)
    return skills


def merge_skill_categories(existing: Any, incoming: Any) -> list[dict[str, Any]]:
    """Keep previously verified extra skills when a primary resume is re-parsed."""
    merged = _as_category_list(incoming)
    seen = {skill.lower() for skill in flatten_skills(merged)}
    extras = [skill for skill in flatten_skills(existing) if skill.lower() not in seen]
    if extras:
        additional = next((cat for cat in merged if cat["category"] == ADDITIONAL_SKILLS_CATEGORY), None)
        if additional is None:
            merged.append({"category": ADDITIONAL_SKILLS_CATEGORY, "skills": extras})
        else:
            additional["skills"].extend(extras)
    return merged


def build_verified_skill_bank(
    *,
    profile_skills: Any,
    primary_resume: dict[str, Any] | None = None,
    verified_experiences: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    bank = merge_skill_categories(profile_skills, (primary_resume or {}).get("skill_categories") or [])
    experience_skills = [
        skill
        for experience in verified_experiences or []
        for skill in (experience.get("skills") or experience.get("skills_json") or [])
        if str(skill).strip()
    ]
    if experience_skills:
        bank = merge_skill_categories(
            [{"category": ADDITIONAL_SKILLS_CATEGORY, "skills": [str(skill).strip() for skill in experience_skills]}],
            bank,
        )
    return bank
