"""LinkedIn profile parsing (phase 2).

Supports pasted profile text and official LinkedIn data export JSON.
No live LinkedIn scraping - users must provide text or export files.
"""

from __future__ import annotations

import json
import os
import zipfile

from llm import chat_json
from schemas import ExperienceDB, WorkExperience

LINKEDIN_EXTRACT_PROMPT = """You are a LinkedIn profile parser. Extract structured experience data.

Return ONLY valid JSON matching this schema:
{
  "contact": { "name": "", "email": "", "phone": "", "linkedin": "" },
  "education": [{ "school": "", "degree": "", "dates": "", "details": "" }],
  "skills": ["skill1"],
  "projects": [{ "name": "", "description": "", "skills": [], "dates": "" }],
  "work": [{ "company": "", "title": "", "description": "", "skills": [], "dates": "" }]
}

Rules:
- Extract only information present in the profile text.
- Do not invent data.

Profile text:
{{PROFILE_TEXT}}
"""


def parse_linkedin_text(text: str) -> ExperienceDB:
    """Parse pasted LinkedIn profile text via LLM."""
    if not text.strip():
        raise ValueError("No profile text provided.")
    prompt = LINKEDIN_EXTRACT_PROMPT.replace("{{PROFILE_TEXT}}", text[:12000])
    data = chat_json(prompt, system="You parse LinkedIn profiles. Return valid JSON only.")
    db = ExperienceDB.model_validate(data)
    for proj in db.projects:
        proj.source = "linkedin"
    for entry in db.work:
        entry.source = "linkedin"
    return db


def parse_linkedin_export(path: str) -> ExperienceDB:
    """
    Parse LinkedIn official data export (ZIP containing JSON files).
    Falls back to LLM text extraction if structure is unrecognized.
    """
    if path.lower().endswith(".zip"):
        return _parse_export_zip(path)
    if path.lower().endswith(".json"):
        return _parse_export_json_file(path)
    with open(path, "r", encoding="utf-8") as f:
        return parse_linkedin_text(f.read())


def _parse_export_json_file(path: str) -> ExperienceDB:
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return _parse_export_dict(data)


def _parse_export_dict(data: dict) -> ExperienceDB:
    db = ExperienceDB()
    positions = data.get("positions", data.get("Positions", []))
    if isinstance(positions, list):
        for pos in positions:
            if isinstance(pos, dict):
                db.work.append(WorkExperience(
                    company=pos.get("companyName", pos.get("company", "")),
                    title=pos.get("title", pos.get("Title", "")),
                    description=pos.get("description", ""),
                    dates=_format_dates(pos),
                    source="linkedin_export",
                ))

    skills = data.get("skills", data.get("Skills", []))
    if isinstance(skills, list):
        for skill in skills:
            name = skill if isinstance(skill, str) else skill.get("name", "")
            if name:
                db.skills.append(name)

    if db.work or db.skills:
        return db

    return parse_linkedin_text(json.dumps(data, indent=2)[:12000])


def _parse_export_zip(path: str) -> ExperienceDB:
    from db import merge_db

    with zipfile.ZipFile(path, "r") as zf:
        json_files = [n for n in zf.namelist() if n.endswith(".json")]
        if not json_files:
            raise ValueError("No JSON files found in LinkedIn export ZIP.")
        combined = ExperienceDB()
        for name in json_files:
            with zf.open(name) as f:
                data = json.load(f)
            partial = _parse_export_dict(data)
            combined = merge_db(combined, partial)
        return combined


def _format_dates(pos: dict) -> str:
    start = pos.get("startDate", pos.get("startedOn", ""))
    end = pos.get("endDate", pos.get("endedOn", "Present"))
    if isinstance(start, dict):
        start = f"{start.get('month', '')}/{start.get('year', '')}"
    if isinstance(end, dict):
        end = f"{end.get('month', '')}/{end.get('year', '')}" if end else "Present"
    if start and end:
        return f"{start} -- {end}"
    return str(start or end or "")
