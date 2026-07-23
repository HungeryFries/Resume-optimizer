"""JSON experience database with non-destructive merge semantics."""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone

from rapidfuzz import fuzz

from schemas import (
    Contact,
    Education,
    ExperienceDB,
    Project,
    WorkExperience,
)

_DIR = os.path.dirname(__file__)
DEFAULT_DB_PATH = os.path.join(_DIR, "data", "experiences.json")

MATCH_THRESHOLD = 85


def _normalize_name(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _canonical_skill(skill: str) -> str:
    """Normalize skill casing while preserving common acronyms."""
    s = skill.strip()
    if not s:
        return s
    upper_acronyms = {
        "c++", "c#", "c", "opencv", "fpga", "pcb", "aws", "gcp", "sql",
        "api", "rest", "gpu", "cpu", "ui", "ux", "iot", "matlab", "ltspice",
    }
    low = s.lower()
    if low in upper_acronyms:
        mapping = {
            "c++": "C++", "c#": "C#", "c": "C", "opencv": "OpenCV",
            "fpga": "FPGA", "pcb": "PCB", "aws": "AWS", "gcp": "GCP",
            "sql": "SQL", "api": "API", "rest": "REST", "gpu": "GPU",
            "cpu": "CPU", "ui": "UI", "ux": "UX", "iot": "IoT",
            "matlab": "MATLAB", "ltspice": "LTSpice",
        }
        return mapping.get(low, s.upper())
    return s[0].upper() + s[1:] if len(s) > 1 else s.upper()


def merge_skills(existing: list[str], incoming: list[str]) -> list[str]:
    """Union skills with normalized casing; never remove existing."""
    seen: dict[str, str] = {}
    for skill in existing + incoming:
        if not skill or not skill.strip():
            continue
        key = skill.strip().lower()
        if key not in seen:
            seen[key] = _canonical_skill(skill)
    return list(seen.values())


def _find_project_match(
    projects: list[Project], incoming: Project
) -> Project | None:
    target = _normalize_name(incoming.name)
    best: Project | None = None
    best_score = 0
    for proj in projects:
        score = fuzz.ratio(_normalize_name(proj.name), target)
        if score >= MATCH_THRESHOLD and score > best_score:
            best = proj
            best_score = score
    return best


def _find_work_match(
    work: list[WorkExperience], incoming: WorkExperience
) -> WorkExperience | None:
    target = _normalize_name(f"{incoming.company} {incoming.title}")
    best: WorkExperience | None = None
    best_score = 0
    for entry in work:
        label = _normalize_name(f"{entry.company} {entry.title}")
        score = fuzz.ratio(label, target)
        if score >= MATCH_THRESHOLD and score > best_score:
            best = entry
            best_score = score
    return best


def _merge_description(existing: str, incoming: str) -> str:
    if not existing.strip():
        return incoming.strip()
    if not incoming.strip():
        return existing.strip()
    return incoming if len(incoming) > len(existing) else existing


def merge_project(existing: Project, incoming: Project) -> Project:
    return Project(
        id=existing.id,
        name=existing.name or incoming.name,
        description=_merge_description(existing.description, incoming.description),
        skills=merge_skills(existing.skills, incoming.skills),
        dates=existing.dates or incoming.dates,
        source=existing.source if existing.source != "manual" else incoming.source,
    )


def merge_work(existing: WorkExperience, incoming: WorkExperience) -> WorkExperience:
    return WorkExperience(
        id=existing.id,
        company=existing.company or incoming.company,
        title=existing.title or incoming.title,
        description=_merge_description(existing.description, incoming.description),
        skills=merge_skills(existing.skills, incoming.skills),
        dates=existing.dates or incoming.dates,
        source=existing.source if existing.source != "manual" else incoming.source,
    )


def merge_contact(existing: Contact, incoming: Contact) -> Contact:
    return Contact(
        name=existing.name or incoming.name,
        email=existing.email or incoming.email,
        phone=existing.phone or incoming.phone,
        linkedin=existing.linkedin or incoming.linkedin,
    )


def merge_db(existing: ExperienceDB, incoming: ExperienceDB) -> ExperienceDB:
    """Merge incoming data into existing DB without deleting entries."""
    result = existing.model_copy(deep=True)
    result.contact = merge_contact(result.contact, incoming.contact)
    result.skills = merge_skills(result.skills, incoming.skills)

    for proj in incoming.projects:
        match = _find_project_match(result.projects, proj)
        if match:
            idx = result.projects.index(match)
            result.projects[idx] = merge_project(match, proj)
        else:
            result.projects.append(proj)

    for entry in incoming.work:
        match = _find_work_match(result.work, entry)
        if match:
            idx = result.work.index(match)
            result.work[idx] = merge_work(match, entry)
        else:
            result.work.append(entry)

    for edu in incoming.education:
        target = _normalize_name(edu.school)
        matched = False
        for i, existing_edu in enumerate(result.education):
            if fuzz.ratio(_normalize_name(existing_edu.school), target) >= MATCH_THRESHOLD:
                result.education[i] = Education(
                    id=existing_edu.id,
                    school=existing_edu.school or edu.school,
                    degree=existing_edu.degree or edu.degree,
                    dates=existing_edu.dates or edu.dates,
                    details=_merge_description(existing_edu.details, edu.details),
                )
                matched = True
                break
        if not matched:
            result.education.append(edu)

    result.meta.last_updated = datetime.now(timezone.utc).isoformat()
    return result


def load_db(path: str | None = None) -> ExperienceDB:
    db_path = path or DEFAULT_DB_PATH
    if not os.path.exists(db_path):
        return ExperienceDB()
    with open(db_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return ExperienceDB.model_validate(data)


def save_db(db: ExperienceDB, path: str | None = None) -> None:
    db_path = path or DEFAULT_DB_PATH
    db.meta.last_updated = datetime.now(timezone.utc).isoformat()
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    with open(db_path, "w", encoding="utf-8") as f:
        json.dump(db.model_dump(), f, indent=2, ensure_ascii=False)
        f.write("\n")


def delete_by_id(db: ExperienceDB, entry_id: str) -> bool:
    """Explicit opt-in delete by entry ID."""
    for collection_name in ("projects", "work", "education"):
        collection = getattr(db, collection_name)
        for i, item in enumerate(collection):
            if item.id == entry_id:
                collection.pop(i)
                return True
    return False


def get_entry_by_id(db: ExperienceDB, entry_id: str) -> Project | WorkExperience | Education | None:
    for item in db.projects + db.work + db.education:
        if item.id == entry_id:
            return item
    return None
