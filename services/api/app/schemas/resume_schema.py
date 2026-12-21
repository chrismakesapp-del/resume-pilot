from pydantic import BaseModel, Field


class ResumeIdentity(BaseModel):
    full_name: str
    email: str | None = None
    phone: str | None = None
    location: str | None = None
    linkedin_url: str | None = None
    github_url: str | None = None
    portfolio_url: str | None = None


class SkillCategory(BaseModel):
    category: str
    skills: list[str] = Field(default_factory=list)


class ResumeProject(BaseModel):
    name: str
    description: str | None = None
    technologies: list[str] = Field(default_factory=list)
    url: str | None = None
    bullets: list[str] = Field(default_factory=list)


class ExperienceEntry(BaseModel):
    company: str
    title: str
    location: str | None = None
    start_date: str
    end_date: str | None = "Present"
    summary: str | None = None
    bullets: list[str] = Field(default_factory=list)
    projects: list[ResumeProject] = Field(default_factory=list)


class EducationEntry(BaseModel):
    institution: str
    degree: str
    field_of_study: str | None = None
    location: str | None = None
    graduation_date: str | None = None
    details: str | None = None


class CertificationEntry(BaseModel):
    name: str
    issuer: str | None = None
    date: str | None = None


class AdditionalSection(BaseModel):
    title: str
    items: list[str] = Field(default_factory=list)


class StructuredResume(BaseModel):
    identity: ResumeIdentity
    headline: str | None = None
    summary: str | None = None
    skill_categories: list[SkillCategory] = Field(default_factory=list)
    experience: list[ExperienceEntry] = Field(default_factory=list)
    projects: list[ResumeProject] = Field(default_factory=list)
    education: list[EducationEntry] = Field(default_factory=list)
    certifications: list[CertificationEntry] = Field(default_factory=list)
    additional_sections: list[AdditionalSection] = Field(default_factory=list)
