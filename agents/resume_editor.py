"""Tailor resume content to a job posting using LLM + pre-ranking."""

from __future__ import annotations

import json

from llm import chat_json, load_prompt
from schemas import ExperienceDB, JobAnalysis, TailoringPlan
from scoring import rank_entries


def tailor_resume(
    job_analysis: JobAnalysis,
    db: ExperienceDB,
    job_description: str,
) -> TailoringPlan:
    ranked = rank_entries(
        db,
        job_description,
        job_keywords=job_analysis.keywords + job_analysis.required_skills,
    )

    prompt_template = load_prompt("tailor_resume.txt")
    prompt = (
        prompt_template
        .replace("{{JOB_ANALYSIS}}", job_analysis.model_dump_json(indent=2))
        .replace("{{RANKED_CANDIDATES}}", json.dumps(ranked, indent=2))
        .replace("{{EXPERIENCE_DB}}", db.model_dump_json(indent=2))
    )

    data = chat_json(
        prompt,
        system="You tailor resumes using only verified database facts. Return valid JSON only.",
    )
    plan = TailoringPlan.model_validate(data)

    # Boost LLM scores with pre-computed relevance where available
    rank_map = {r["id"]: r["relevance_score"] for r in ranked}
    for entry in plan.entries:
        if entry.id in rank_map and entry.relevance_score == 0:
            entry.relevance_score = rank_map[entry.id]

    return plan
