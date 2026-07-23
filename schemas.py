"""Pydantic models for the resume-agent experience database and agent outputs."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field


def _new_id() -> str:
    return str(uuid4())


class Contact(BaseModel):
    name: str = ""
    email: str = ""
    phone: str = ""
    linkedin: str = ""


class Education(BaseModel):
    id: str = Field(default_factory=_new_id)
    school: str = ""
    degree: str = ""
    dates: str = ""
    details: str = ""


class Project(BaseModel):
    id: str = Field(default_factory=_new_id)
    name: str
    description: str = ""
    skills: list[str] = Field(default_factory=list)
    dates: str = ""
    source: str = "manual"


class WorkExperience(BaseModel):
    id: str = Field(default_factory=_new_id)
    company: str = ""
    title: str
    description: str = ""
    skills: list[str] = Field(default_factory=list)
    dates: str = ""
    source: str = "manual"


class Meta(BaseModel):
    last_updated: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class ExperienceDB(BaseModel):
    contact: Contact = Field(default_factory=Contact)
    education: list[Education] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    work: list[WorkExperience] = Field(default_factory=list)
    meta: Meta = Field(default_factory=Meta)


class JobAnalysis(BaseModel):
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    role_focus: str = "general"
    priority_themes: list[str] = Field(default_factory=list)
    suggested_section_order: list[str] = Field(
        default_factory=lambda: ["skills", "projects", "work", "education"]
    )


class TailoredEntry(BaseModel):
    id: str
    entry_type: Literal["project", "work"]
    relevance_score: float = 0.0
    bullets: list[str] = Field(default_factory=list)
    rationale: str = ""


class TailoringPlan(BaseModel):
    skills: list[str] = Field(default_factory=list)
    entries: list[TailoredEntry] = Field(default_factory=list)
    section_order: list[str] = Field(
        default_factory=lambda: ["skills", "projects", "work", "education"]
    )
    summary: str = ""


class ValidationResult(BaseModel):
    grounded: bool = True
    compile_ok: bool = True
    issues: list[str] = Field(default_factory=list)
    fixed_tex: str | None = None
