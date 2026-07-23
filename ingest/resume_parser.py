"""Parse resumes (PDF, tex, txt, md) into structured experience data."""

from __future__ import annotations

import io
import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed

from llm import chat_json, load_prompt
from schemas import ExperienceDB

try:
    from bs4 import BeautifulSoup
except ImportError:
    BeautifulSoup = None

_SECTION_KEYWORDS = (
    "experience",
    "employment",
    "work history",
    "professional experience",
    "projects",
    "project experience",
    "education",
    "skills",
    "technical skills",
    "certifications",
    "summary",
    "profile",
    "objective",
)

_MAX_EXTRACT_CHARS = int(os.getenv("INGEST_MAX_CHARS", "8000"))


def _decode_text(data: bytes) -> str:
    for enc in ("utf-8", "utf-8-sig", "latin-1", "cp1252"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="ignore")


def extract_text_from_file(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    with open(path, "rb") as f:
        data = f.read()
    return extract_text_from_bytes(data, path)


def extract_text_from_bytes(data: bytes, filename: str) -> str:
    ext = os.path.splitext(filename or "")[1].lower()
    if ext == ".pdf":
        try:
            import pdfplumber
        except ImportError:
            raise ValueError("PDF support requires pdfplumber. Run: pip install pdfplumber")
        parts = []
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for page in pdf.pages:
                parts.append(page.extract_text() or "")
        return "\n".join(parts)
    if ext in (".html", ".htm") and BeautifulSoup is not None:
        soup = BeautifulSoup(_decode_text(data), "html.parser")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        return soup.get_text("\n", strip=True)
    return _decode_text(data)


def prepare_resume_text(text: str, max_chars: int | None = None) -> str:
    """Trim and prioritize resume sections to reduce LLM tokens."""
    max_chars = max_chars or _MAX_EXTRACT_CHARS
    text = re.sub(r"[ \t]+\n", "\n", text.strip())
    text = re.sub(r"\n{3,}", "\n\n", text)
    if len(text) <= max_chars:
        return text

    lower = text.lower()
    chunks: list[str] = []
    for keyword in _SECTION_KEYWORDS:
        idx = lower.find(keyword)
        if idx != -1:
            start = max(0, idx - 40)
            end = min(len(text), idx + 2200)
            chunks.append(text[start:end])

    if chunks:
        combined = "\n\n".join(dict.fromkeys(chunks))
        if len(combined) > 200:
            return combined[:max_chars]

    return text[:max_chars]


def parse_resume_text(text: str, *, fast: bool = False) -> ExperienceDB:
    """Use LLM to extract structured experience data from resume text."""
    if not text.strip():
        raise ValueError("No text content found in document.")
    prompt_template = load_prompt("extract_experience.txt")
    prepared = prepare_resume_text(text)
    prompt = prompt_template.replace("{{DOCUMENT_TEXT}}", prepared)
    data = chat_json(
        prompt,
        system="You extract structured resume data. Return valid JSON only.",
        fast=fast,
    )
    return ExperienceDB.model_validate(data)


def parse_resume_file(
    path: str, *, fast: bool = False, use_cache: bool = True
) -> tuple[ExperienceDB, bool]:
    from ingest.cache import get_cached, store_cached

    if use_cache:
        cached = get_cached(path)
        if cached and "data" in cached:
            db = ExperienceDB.model_validate(cached["data"])
            for proj in db.projects:
                if not proj.source:
                    proj.source = os.path.basename(path)
            for entry in db.work:
                if not entry.source:
                    entry.source = os.path.basename(path)
            return db, True

    text = extract_text_from_file(path)
    source = os.path.basename(path)
    db = parse_resume_text(text, fast=fast)
    for proj in db.projects:
        proj.source = source
    for entry in db.work:
        entry.source = source

    if use_cache:
        store_cached(path, db.model_dump())

    return db, False


def parse_resume_files_parallel(
    paths: list[str],
    *,
    workers: int = 3,
    fast: bool = True,
    use_cache: bool = True,
) -> list[tuple[str, ExperienceDB | None, str | None, bool]]:
    """
    Parse multiple resumes concurrently.
    Returns list of (path, db_or_none, error_or_none, from_cache).
    """
    if not paths:
        return []

    workers = max(1, min(workers, len(paths)))

    def _run(path: str) -> tuple[ExperienceDB, bool]:
        return parse_resume_file(path, fast=fast, use_cache=use_cache)

    if workers == 1:
        results = []
        for path in paths:
            try:
                db, cached = _run(path)
                results.append((path, db, None, cached))
            except Exception as exc:
                results.append((path, None, str(exc), False))
        return results

    results: list[tuple[str, ExperienceDB | None, str | None, bool]] = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        future_map = {pool.submit(_run, path): path for path in paths}
        for future in as_completed(future_map):
            path = future_map[future]
            try:
                db, cached = future.result()
                results.append((path, db, None, cached))
            except Exception as exc:
                results.append((path, None, str(exc), False))

    order = {p: i for i, p in enumerate(paths)}
    results.sort(key=lambda item: order[item[0]])
    return results
