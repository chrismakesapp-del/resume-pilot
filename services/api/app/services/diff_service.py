from typing import Any


def compute_resume_diff(
    primary_resume: dict[str, Any],
    tailored_resume: dict[str, Any],
) -> dict[str, Any]:
    """Compute structured differences between a primary resume and a tailored version."""
    p_skills = [
        skill
        for grp in primary_resume.get("skill_categories", [])
        for skill in grp.get("skills", [])
    ]
    t_skills = [
        skill
        for grp in tailored_resume.get("skill_categories", [])
        for skill in grp.get("skills", [])
    ]

    experience_diffs: list[dict[str, Any]] = []
    p_exps = primary_resume.get("experience", [])
    t_exps = tailored_resume.get("experience", [])

    for idx, t_exp in enumerate(t_exps):
        p_exp = p_exps[idx] if idx < len(p_exps) else {}
        p_bullets = p_exp.get("bullets", [])
        t_bullets = t_exp.get("bullets", [])
        experience_diffs.append(
            {
                "company": t_exp.get("company", ""),
                "title": t_exp.get("title", ""),
                "dates": f"{t_exp.get('start_date', '')} – {t_exp.get('end_date', 'Present')}",
                "bullets_changed": p_bullets != t_bullets,
                "primary_bullets": p_bullets,
                "tailored_bullets": t_bullets,
            }
        )

    return {
        "headline": {
            "changed": (primary_resume.get("headline") or "") != (tailored_resume.get("headline") or ""),
            "primary": primary_resume.get("headline"),
            "tailored": tailored_resume.get("headline"),
        },
        "summary": {
            "changed": (primary_resume.get("summary") or "") != (tailored_resume.get("summary") or ""),
            "primary": primary_resume.get("summary"),
            "tailored": tailored_resume.get("summary"),
        },
        "skills": {
            "reordered_or_changed": p_skills != t_skills,
            "primary_order": p_skills,
            "tailored_order": t_skills,
        },
        "experience": experience_diffs,
    }
