"""Rank experience entries against a job description using keyword overlap."""

from __future__ import annotations

import re

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from schemas import ExperienceDB, Project, WorkExperience


def _clean(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = re.sub(r"\s+", " ", text)
    return text.strip().lower()


def _entry_text_project(proj: Project) -> str:
    return _clean(f"{proj.name} {proj.description} {' '.join(proj.skills)}")


def _entry_text_work(entry: WorkExperience) -> str:
    return _clean(
        f"{entry.title} {entry.company} {entry.description} {' '.join(entry.skills)}"
    )


def rank_entries(
    db: ExperienceDB, job_text: str, job_keywords: list[str] | None = None
) -> list[dict]:
    """
    Score projects and work entries against job description.
    Returns list of dicts sorted by score descending.
    """
    candidates: list[dict] = []

    for proj in db.projects:
        candidates.append({
            "id": proj.id,
            "entry_type": "project",
            "name": proj.name,
            "text": _entry_text_project(proj),
        })

    for entry in db.work:
        candidates.append({
            "id": entry.id,
            "entry_type": "work",
            "name": f"{entry.title} @ {entry.company}".strip(" @"),
            "text": _entry_text_work(entry),
        })

    if not candidates:
        return []

    job_clean = _clean(job_text)
    if job_keywords:
        job_clean += " " + " ".join(job_keywords)

    corpus = [job_clean] + [c["text"] for c in candidates]
    vectorizer = TfidfVectorizer(
        ngram_range=(1, 2),
        min_df=1,
        stop_words="english",
        max_features=5000,
    )
    matrix = vectorizer.fit_transform(corpus)
    scores = cosine_similarity(matrix[0:1], matrix[1:]).flatten()

    for i, cand in enumerate(candidates):
        cand["relevance_score"] = round(float(scores[i]), 4)

    candidates.sort(key=lambda x: x["relevance_score"], reverse=True)
    return candidates
