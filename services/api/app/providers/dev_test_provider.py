import re
from copy import deepcopy
from typing import Any

from app.providers.base import LLMProvider, LLMResult

KNOWN_TECH_SKILLS = [
    "Python", "TypeScript", "JavaScript", "Go", "Rust", "Java", "C++", "C#", "SQL",
    "FastAPI", "Django", "Flask", "React", "Next.js", "Node.js", "GraphQL", "REST",
    "PostgreSQL", "MySQL", "MongoDB", "Redis", "Elasticsearch", "Snowflake", "Kafka",
    "AWS", "GCP", "Azure", "Docker", "Kubernetes", "Terraform", "CI/CD", "GitHub Actions",
    "PyTorch", "TensorFlow", "LangChain", "LLM", "RAG", "Machine Learning", "MLOps",
    "Celery", "Playwright", "Tailwind CSS", "Microservices", "Distributed Systems",
    "Linux", "Security", "OAuth", "JWT", "S3", "MinIO", "Spark", "Airflow", "dbt",
]


def _extract_skills_from_text(text: str) -> list[str]:
    lowered = text.lower()
    found: list[str] = []
    for skill in KNOWN_TECH_SKILLS:
        pattern = r"(?<![a-z0-9])" + re.escape(skill.lower()) + r"(?![a-z0-9])"
        if re.search(pattern, lowered):
            found.append(skill)
    return found


def _extract_years(text: str) -> int | None:
    match = re.search(r"(\d+)\+?\s+years?\s+(?:of\s+)?experience", text, flags=re.IGNORECASE)
    return int(match.group(1)) if match else None


class DevelopmentTestLLMProvider(LLMProvider):
    """
    Deterministic, clearly identified local development & automated testing provider.
    Used when external API credentials (Grok / OpenAI / Anthropic) are not configured.
    Strictly adheres to ResumePilot AI factual integrity constraints: never fabricates
    employers, titles, dates, metrics, or unsupported skills.
    """

    provider_name = "dev_test"

    def __init__(self, model: str = "dev-deterministic-v1") -> None:
        super().__init__(model=model)

    def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        stage_name: str,
        context_payload: dict[str, Any] | None = None,
    ) -> LLMResult:
        ctx = context_payload or {}
        prompt_tokens = max(50, len(system_prompt.split()) + len(user_prompt.split()))

        if stage_name == "jd_analysis":
            data = self._analyze_jd(ctx)
        elif stage_name == "resume_matching":
            data = self._match_resume(ctx)
        elif stage_name == "tailoring_strategy":
            data = self._build_strategy(ctx)
        elif stage_name == "resume_generation":
            data = self._generate_tailored_resume(ctx)
        elif stage_name == "resume_repair":
            data = self._repair_resume(ctx)
        else:
            data = {"status": "ok", "stage": stage_name}

        completion_tokens = max(40, len(str(data).split()))
        return LLMResult(
            data=data,
            provider=self.provider_name,
            model=self.model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            estimated_cost_usd=0.0,
        )

    def _analyze_jd(self, ctx: dict[str, Any]) -> dict[str, Any]:
        jd_text = str(ctx.get("job_description", ""))
        title = str(ctx.get("job_title", ""))
        skills = _extract_skills_from_text(f"{title}\n{jd_text}")
        mid = max(1, (len(skills) * 2) // 3)
        required = skills[:mid]
        preferred = skills[mid:]

        languages = [s for s in skills if s in {"Python", "TypeScript", "JavaScript", "Go", "Rust", "Java", "C++", "SQL"}]
        frameworks = [s for s in skills if s in {"FastAPI", "Django", "Flask", "React", "Next.js", "Node.js", "PyTorch", "TensorFlow"}]
        cloud = [s for s in skills if s in {"AWS", "GCP", "Azure", "Docker", "Kubernetes", "Terraform", "S3"}]

        lines = [ln.strip(" -•*\t") for ln in jd_text.splitlines() if len(ln.strip()) > 25]
        responsibilities = lines[:6] if lines else [f"Deliver core engineering outcomes for {title}."]
        lowered = jd_text.lower()
        seniority = (
            "staff" if "staff" in lowered or "principal" in lowered
            else "senior" if "senior" in lowered or "lead" in lowered
            else "mid"
        )
        leadership = [
            item for item in [
                "Technical mentorship and architecture reviews" if "mentor" in lowered or "architect" in lowered else None,
                "Cross-functional stakeholder alignment" if "cross-functional" in lowered or "product" in lowered else None,
            ]
            if item
        ]
        education = ["Bachelor's degree in Computer Science or equivalent experience"] if "bachelor" in lowered or "degree" in lowered else []
        certs = [c for c in ["AWS Certified", "CKA", "CISSP"] if c.lower() in lowered]

        return {
            "required_technical_skills": required,
            "preferred_technical_skills": preferred,
            "required_years_experience": _extract_years(jd_text),
            "required_domain_knowledge": [title] if title else [],
            "core_responsibilities": responsibilities,
            "seniority_expectations": seniority,
            "leadership_requirements": leadership,
            "cloud_technologies": cloud,
            "programming_languages": languages,
            "frameworks": frameworks,
            "educational_requirements": education,
            "certifications": certs,
            "important_ats_keywords": skills[:15],
        }

    def _match_resume(self, ctx: dict[str, Any]) -> dict[str, Any]:
        jd_analysis = ctx.get("jd_analysis", {})
        resume = ctx.get("primary_resume", {})
        verified_extra = ctx.get("verified_experiences", [])
        verified_skill_bank = ctx.get("verified_skill_bank", [])

        resume_blob = (
            str(resume).lower()
            + " "
            + str(verified_extra).lower()
            + " "
            + str(verified_skill_bank).lower()
        )
        required = jd_analysis.get("required_technical_skills", [])
        preferred = jd_analysis.get("preferred_technical_skills", [])

        strong_matches: list[str] = []
        missing_qualifications: list[str] = []
        partial_matches: list[str] = []
        evidence_map: list[dict[str, str]] = []

        for skill in required:
            if skill.lower() in resume_blob:
                strong_matches.append(skill)
                evidence_map.append({
                    "requirement": skill,
                    "status": "supported",
                    "evidence": f"Verified in candidate's primary resume / confirmed experience ({skill}).",
                })
            else:
                missing_qualifications.append(skill)
                evidence_map.append({
                    "requirement": skill,
                    "status": "gap",
                    "evidence": "Not present in verified candidate profile; intentionally omitted from resume.",
                })

        for skill in preferred:
            if skill.lower() in resume_blob:
                strong_matches.append(skill)
                evidence_map.append({
                    "requirement": skill,
                    "status": "supported_preferred",
                    "evidence": f"Verified preferred skill present in profile ({skill}).",
                })
            else:
                partial_matches.append(f"Preferred skill not explicitly listed: {skill}")

        total_req = max(1, len(required))
        matched_req = len([s for s in required if s in strong_matches])
        base_score = 45.0 + (matched_req / total_req) * 45.0
        pref_bonus = min(8.0, len([s for s in preferred if s in strong_matches]) * 2.0)
        score = round(min(98.0, max(35.0, base_score + pref_bonus)), 1)

        relevant_projects = [p.get("name", "") for p in resume.get("projects", []) if p.get("name")]
        for exp in resume.get("experience", []):
            for p in exp.get("projects", []):
                if p.get("name"):
                    relevant_projects.append(p["name"])

        return {
            "estimated_match_score": score,
            "score_disclaimer": "Internal estimate based on verified resume-to-JD evidence; not an official ATS score.",
            "strong_matches": strong_matches,
            "partial_matches": partial_matches,
            "missing_qualifications": missing_qualifications,
            "relevant_projects": relevant_projects[:6],
            "relevant_accomplishments": [
                b for exp in resume.get("experience", []) for b in exp.get("bullets", [])[:2]
            ][:6],
            "transferable_experience": [
                exp.get("title", "") for exp in resume.get("experience", []) if exp.get("title")
            ][:4],
            "supported_keywords": strong_matches,
            "potential_hard_blockers": missing_qualifications[:3],
            "requirement_evidence_map": evidence_map,
        }

    def _build_strategy(self, ctx: dict[str, Any]) -> dict[str, Any]:
        jd_analysis = ctx.get("jd_analysis", {})
        match_report = ctx.get("match_report", {})
        resume = ctx.get("primary_resume", {})
        supported = match_report.get("strong_matches", [])

        return {
            "emphasized_experiences": [
                f"{exp.get('title', '')} at {exp.get('company', '')}"
                for exp in resume.get("experience", [])[:3]
            ],
            "prioritized_skills": supported,
            "relevant_projects": match_report.get("relevant_projects", []),
            "summary_angle": (
                f"Highlight verified strengths in {', '.join(supported[:5])}"
                if supported
                else "Highlight verified core engineering ownership and measurable delivery."
            ),
            "terminology_alignments": supported[:8],
            "target_seniority": jd_analysis.get("seniority_expectations", "senior"),
        }

    def _generate_tailored_resume(self, ctx: dict[str, Any]) -> dict[str, Any]:
        primary = deepcopy(ctx.get("primary_resume", {}))
        job_title = str(ctx.get("job_title", "")).strip()
        jd_analysis = ctx.get("jd_analysis") or self._analyze_jd(
            {"job_title": job_title, "job_description": ctx.get("job_description", "")}
        )
        match_report = ctx.get("match_report") or self._match_resume(
            {
                "jd_analysis": jd_analysis,
                "primary_resume": primary,
                "verified_experiences": [],
                "verified_skill_bank": [],
            }
        )
        supported = match_report.get("strong_matches", [])
        supported_lower = {s.lower() for s in supported}

        # Reorder skills within existing categories so JD-matched verified skills appear first
        for cat in primary.get("skill_categories", []):
            skills = list(cat.get("skills", []))
            cat["skills"] = [
                s for _, s in sorted(
                    enumerate(skills),
                    key=lambda pair: (0 if pair[1].lower() in supported_lower else 1, pair[0]),
                )
            ]

        # Reorder bullets within each experience so bullets mentioning supported JD keywords rank first
        reordered_count = 0
        for exp in primary.get("experience", []):
            bullets = list(exp.get("bullets", []))
            scored = sorted(
                enumerate(bullets),
                key=lambda pair: (
                    -sum(1 for kw in supported_lower if kw in pair[1].lower()),
                    pair[0],
                ),
            )
            new_bullets = [b for _, b in scored]
            if new_bullets != bullets:
                reordered_count += 1
            exp["bullets"] = new_bullets

        # Refine summary factually without adding unsupported claims
        original_summary = (primary.get("summary") or "").strip()
        if supported:
            focus_clause = f"Proven hands-on expertise aligned with {job_title or 'target role'} requirements including {', '.join(supported[:5])}."
            if focus_clause.lower() not in original_summary.lower():
                primary["summary"] = (
                    f"{original_summary} {focus_clause}".strip()
                    if original_summary
                    else focus_clause
                )

        # Preserve headline by default unless custom instructions explicitly ask
        changes_summary = [
            f"Prioritized {len(supported)} verified JD-aligned skills across technical skill groups.",
            f"Reordered experience bullets across {reordered_count} role(s) to surface the highest-relevance accomplishments first.",
            "Tailored the professional summary using strictly verified skills and preserved identity, employers, titles, dates, education, and certifications.",
        ]
        if match_report.get("missing_qualifications"):
            changes_summary.append(
                f"Flagged {len(match_report['missing_qualifications'])} unsupported JD qualification(s) as explicit gaps rather than fabricating experience."
            )

        return {
            "tailored_resume": primary,
            "changes_summary": changes_summary,
            "requirement_evidence_map": match_report.get("requirement_evidence_map", []),
            "unsupported_qualifications": match_report.get("missing_qualifications", []),
            "jd_focus_keywords": jd_analysis.get("important_ats_keywords", []),
        }

    def _repair_resume(self, ctx: dict[str, Any]) -> dict[str, Any]:
        # Deterministic repair: restore any modified immutable identity/employer/date/title fields from primary
        primary = deepcopy(ctx.get("primary_resume", {}))
        candidate = deepcopy(ctx.get("candidate_resume", primary))
        candidate["identity"] = primary.get("identity", candidate.get("identity", {}))
        candidate["education"] = primary.get("education", [])
        candidate["certifications"] = primary.get("certifications", [])

        primary_exps = primary.get("experience", [])
        repaired_exps = []
        for idx, p_exp in enumerate(primary_exps):
            c_exp = candidate.get("experience", [])[idx] if idx < len(candidate.get("experience", [])) else p_exp
            repaired_exps.append({
                "company": p_exp["company"],
                "title": p_exp["title"],
                "location": p_exp.get("location"),
                "start_date": p_exp["start_date"],
                "end_date": p_exp.get("end_date"),
                "summary": c_exp.get("summary", p_exp.get("summary")),
                "bullets": [
                    bullet
                    for bullet in dict.fromkeys(c_exp.get("bullets") or p_exp.get("bullets", []))
                    if re.search(r"[A-Za-z0-9]", bullet or "")
                ],
                "projects": p_exp.get("projects", []),
            })
        candidate["experience"] = repaired_exps
        return {"tailored_resume": candidate}
