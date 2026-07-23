"""LaTeX template filling and PDF compilation."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile

_DIR = os.path.dirname(__file__)
DEFAULT_TEMPLATE_PATH = os.path.join(_DIR, "data", "resume.tex")

SECTION_MARKERS = {
    "skills": ("% BEGIN_SKILLS", "% END_SKILLS"),
    "projects": ("% BEGIN_PROJECTS", "% END_PROJECTS"),
    "work": ("% BEGIN_WORK", "% END_WORK"),
    "education": ("% BEGIN_EDUCATION", "% END_EDUCATION"),
    "contact": ("% BEGIN_CONTACT", "% END_CONTACT"),
}


def latex_escape(text: str) -> str:
    """Escape special LaTeX characters in plain text."""
    replacements = [
        ("\\", r"\textbackslash{}"),
        ("&", r"\&"),
        ("%", r"\%"),
        ("$", r"\$"),
        ("#", r"\#"),
        ("_", r"\_"),
        ("{", r"\{"),
        ("}", r"\}"),
        ("~", r"\textasciitilde{}"),
        ("^", r"\textasciicircum{}"),
    ]
    result = text
    for old, new in replacements:
        result = result.replace(old, new)
    return result


def format_skills_section(skills: list[str]) -> str:
    if not skills:
        return ""
    escaped = [latex_escape(s) for s in skills]
    return r"\textbf{Skills:} " + ", ".join(escaped) + "\n"


def format_bullets(bullets: list[str]) -> str:
    lines = []
    for bullet in bullets:
        lines.append(r"  \item " + latex_escape(bullet))
    if not lines:
        return ""
    return "\\begin{itemize}\n" + "\n".join(lines) + "\n\\end{itemize}\n"


def format_project_entry(name: str, dates: str, bullets: list[str]) -> str:
    header = r"\textbf{" + latex_escape(name) + "}"
    if dates:
        header += r" \hfill \textit{" + latex_escape(dates) + "}"
    return header + "\n" + format_bullets(bullets) + "\n"


def format_work_entry(company: str, title: str, dates: str, bullets: list[str]) -> str:
    header = r"\textbf{" + latex_escape(title) + "}"
    if company:
        header += r" --- " + latex_escape(company)
    if dates:
        header += r" \hfill \textit{" + latex_escape(dates) + "}"
    return header + "\n" + format_bullets(bullets) + "\n"


def format_education_entry(school: str, degree: str, dates: str, details: str) -> str:
    header = r"\textbf{" + latex_escape(school) + "}"
    if degree:
        header += r" --- " + latex_escape(degree)
    if dates:
        header += r" \hfill \textit{" + latex_escape(dates) + "}"
    line = header + "\n"
    if details:
        line += latex_escape(details) + "\n"
    return line + "\n"


def _replace_section(template: str, section: str, content: str) -> str:
    begin, end = SECTION_MARKERS[section]
    begin_idx = template.find(begin)
    end_idx = template.find(end)
    if begin_idx == -1 or end_idx == -1 or end_idx < begin_idx:
        raise ValueError(f"Section markers not found for: {section}")
    before = template[: begin_idx + len(begin)]
    after = template[end_idx:]
    return before + "\n" + content.rstrip() + "\n" + after


def fill_template(
    template: str,
    *,
    contact_name: str = "",
    contact_email: str = "",
    contact_phone: str = "",
    contact_linkedin: str = "",
    skills: list[str] | None = None,
    projects: list[dict] | None = None,
    work: list[dict] | None = None,
    education: list[dict] | None = None,
) -> str:
    """Inject structured content into LaTeX template placeholder regions."""
    result = template

    contact_lines = []
    if contact_name:
        contact_lines.append(r"{\LARGE \textbf{" + latex_escape(contact_name) + "}} \\")
    contact_parts = []
    if contact_email:
        contact_parts.append(latex_escape(contact_email))
    if contact_phone:
        contact_parts.append(latex_escape(contact_phone))
    if contact_linkedin:
        contact_parts.append(latex_escape(contact_linkedin))
    if contact_parts:
        contact_lines.append(" \\quad ".join(contact_parts) + " \\\\")
    result = _replace_section(result, "contact", "\n".join(contact_lines))

    result = _replace_section(result, "skills", format_skills_section(skills or []))

    project_blocks = []
    for proj in projects or []:
        project_blocks.append(
            format_project_entry(
                proj.get("name", ""),
                proj.get("dates", ""),
                proj.get("bullets", []),
            )
        )
    result = _replace_section(result, "projects", "".join(project_blocks))

    work_blocks = []
    for entry in work or []:
        work_blocks.append(
            format_work_entry(
                entry.get("company", ""),
                entry.get("title", ""),
                entry.get("dates", ""),
                entry.get("bullets", []),
            )
        )
    result = _replace_section(result, "work", "".join(work_blocks))

    edu_blocks = []
    for edu in education or []:
        edu_blocks.append(
            format_education_entry(
                edu.get("school", ""),
                edu.get("degree", ""),
                edu.get("dates", ""),
                edu.get("details", ""),
            )
        )
    result = _replace_section(result, "education", "".join(edu_blocks))

    return result


def load_template(path: str | None = None) -> str:
    template_path = path or DEFAULT_TEMPLATE_PATH
    with open(template_path, "r", encoding="utf-8") as f:
        return f.read()


def compile_pdf(
    tex_content: str,
    output_dir: str,
    base_name: str = "tailored_resume",
    compiler: str | None = None,
) -> tuple[str, str]:
    """
    Compile LaTeX to PDF. Returns (tex_path, pdf_path).
    Raises RuntimeError on compilation failure.
    """
    compiler = compiler or os.getenv("LATEX_COMPILER", "pdflatex")
    os.makedirs(output_dir, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmpdir:
        tex_path = os.path.join(tmpdir, f"{base_name}.tex")
        with open(tex_path, "w", encoding="utf-8") as f:
            f.write(tex_content)

        cmd = [compiler, "-interaction=nonstopmode", "-halt-on-error", f"{base_name}.tex"]
        log_parts = []
        for _ in range(2):
            proc = subprocess.run(
                cmd,
                cwd=tmpdir,
                capture_output=True,
                text=True,
            )
            log_parts.append(proc.stdout + proc.stderr)
            if proc.returncode != 0:
                raise RuntimeError(
                    f"LaTeX compilation failed:\n{log_parts[-1][-2000:]}"
                )

        pdf_src = os.path.join(tmpdir, f"{base_name}.pdf")
        if not os.path.exists(pdf_src):
            raise RuntimeError("LaTeX did not produce a PDF file.")

        final_tex = os.path.join(output_dir, f"{base_name}.tex")
        final_pdf = os.path.join(output_dir, f"{base_name}.pdf")
        shutil.copy(tex_path, final_tex)
        shutil.copy(pdf_src, final_pdf)
        return final_tex, final_pdf
