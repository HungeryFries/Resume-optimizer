"""Analyze job descriptions to extract hiring signals."""

from __future__ import annotations

from llm import chat_json, load_prompt
from schemas import JobAnalysis


def analyze_job(job_description: str, company: str = "") -> JobAnalysis:
    prompt_template = load_prompt("analyze_job.txt")
    job_text = job_description
    if company:
        job_text = f"Company: {company}\n\n{job_description}"
    prompt = prompt_template.replace("{{JOB_DESCRIPTION}}", job_text)
    data = chat_json(prompt, system="You extract structured data from job postings.")
    return JobAnalysis.model_validate(data)
