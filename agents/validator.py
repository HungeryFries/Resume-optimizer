"""Validate tailoring plan grounding and optionally fix LaTeX issues."""

from __future__ import annotations

from llm import chat_json, load_prompt
from schemas import ExperienceDB, TailoringPlan, ValidationResult


def _check_grounding_local(plan: TailoringPlan, db: ExperienceDB) -> list[str]:
    """Fast local check: every entry ID must exist in the database."""
    issues = []
    valid_ids = {p.id for p in db.projects} | {w.id for w in db.work}
    for entry in plan.entries:
        if entry.id not in valid_ids:
            issues.append(f"Unknown entry ID: {entry.id}")
        if not entry.bullets:
            issues.append(f"Entry {entry.id} has no bullets")
    return issues


def validate_plan(
    plan: TailoringPlan,
    db: ExperienceDB,
    latex_error: str = "",
) -> ValidationResult:
    local_issues = _check_grounding_local(plan, db)

    prompt_template = load_prompt("validate_resume.txt")
    prompt = (
        prompt_template
        .replace("{{TAILORING_PLAN}}", plan.model_dump_json(indent=2))
        .replace("{{EXPERIENCE_DB}}", db.model_dump_json(indent=2))
        .replace("{{LATEX_ERROR}}", latex_error or "None")
    )

    try:
        data = chat_json(
            prompt,
            system="You validate resume content for factual grounding. Return valid JSON only.",
        )
    except Exception as exc:
        # Gemini free tier often returns 503 under load — keep local grounding checks
        print(f"  Validator LLM unavailable ({exc.__class__.__name__}); using local checks only.")
        return ValidationResult(
            grounded=not local_issues,
            compile_ok=not latex_error,
            issues=local_issues + [
                f"LLM validation skipped due to API error: {exc}"
            ],
        )

    result = ValidationResult(
        grounded=data.get("grounded", True),
        compile_ok=data.get("compile_ok", True),
        issues=list(data.get("issues", [])) + local_issues,
    )

    fixed_bullets = data.get("fixed_bullets", {})
    if fixed_bullets:
        for entry in plan.entries:
            if entry.id in fixed_bullets:
                entry.bullets = fixed_bullets[entry.id]

    if local_issues:
        result.grounded = False

    return result
