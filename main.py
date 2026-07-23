#!/usr/bin/env python3
"""Resume Optimizer Agent - CLI entrypoint."""

from __future__ import annotations

import argparse
import json
import os
import sys

from dotenv import load_dotenv

load_dotenv()

_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.path.join(_DIR, "output")
DEFAULT_DB_PATH = os.path.join(_DIR, "data", "experiences.json")


INGEST_EXTENSIONS = {".pdf", ".tex", ".txt", ".md", ".html", ".htm", ".rtf"}


def _collect_folder_files(folder: str, recursive: bool = False) -> list[str]:
    """Return resume-like files under folder, sorted by name."""
    if not os.path.isdir(folder):
        raise FileNotFoundError(f"Folder not found: {folder}")

    files: list[str] = []
    if recursive:
        for root, _dirs, names in os.walk(folder):
            for name in names:
                ext = os.path.splitext(name)[1].lower()
                if ext in INGEST_EXTENSIONS:
                    files.append(os.path.join(root, name))
    else:
        for name in os.listdir(folder):
            path = os.path.join(folder, name)
            if not os.path.isfile(path):
                continue
            ext = os.path.splitext(name)[1].lower()
            if ext in INGEST_EXTENSIONS:
                files.append(path)
    return sorted(files)


def _merge_and_save(db_path: str, incoming, source_label: str):
    from db import load_db, merge_db, save_db

    db = load_db(db_path)
    merged = merge_db(db, incoming)
    save_db(merged, db_path)
    print(f"Ingested from: {source_label}")
    print(f"  Projects: {len(merged.projects)}")
    print(f"  Work:     {len(merged.work)}")
    print(f"  Skills:   {len(merged.skills)}")
    return merged


def cmd_ingest(args: argparse.Namespace) -> int:
    from db import load_db, merge_db, save_db

    use_cache = not args.force
    fast = not args.slow

    if args.folder:
        from ingest.cache import get_cached
        from ingest.resume_parser import parse_resume_files_parallel

        try:
            files = _collect_folder_files(args.folder, recursive=args.recursive)
        except FileNotFoundError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        if not files:
            print(
                f"No ingestible files found in {args.folder} "
                f"(supported: {', '.join(sorted(INGEST_EXTENSIONS))})",
                file=sys.stderr,
            )
            return 1

        cached_count = 0
        if use_cache:
            for path in files:
                if get_cached(path):
                    cached_count += 1

        print(f"Found {len(files)} file(s) in {args.folder}")
        if use_cache and cached_count:
            print(f"  {cached_count} unchanged file(s) will load from cache (use --force to reparse)")
        print(f"  Workers: {args.workers}  |  Fast model: {fast}")

        db = load_db(args.db)
        results = parse_resume_files_parallel(
            files,
            workers=args.workers,
            fast=fast,
            use_cache=use_cache,
        )

        ok, failed, cache_hits = 0, 0, 0
        for path, incoming, error, from_cache in results:
            if error:
                failed += 1
                print(f"\nFailed: {path}\n  {error}", file=sys.stderr)
                continue
            label = "cached" if from_cache else "parsed"
            print(f"\nIngested ({label}): {path}")
            db = merge_db(db, incoming)
            ok += 1
            if from_cache:
                cache_hits += 1

        save_db(db, args.db)
        print(f"\nFolder ingest complete: {ok} succeeded, {failed} failed")
        if use_cache and cache_hits:
            print(f"  Cache hits: {cache_hits}")
        print(f"  Projects: {len(db.projects)}")
        print(f"  Work:     {len(db.work)}")
        print(f"  Skills:   {len(db.skills)}")
        print(f"Saved to: {args.db}")
        return 0 if ok > 0 else 1

    if args.linkedin_text:
        from ingest.linkedin_parser import parse_linkedin_text
        with open(args.linkedin_text, "r", encoding="utf-8") as f:
            incoming = parse_linkedin_text(f.read())
        source_label = args.linkedin_text
    elif args.linkedin_export:
        from ingest.linkedin_parser import parse_linkedin_export
        incoming = parse_linkedin_export(args.linkedin_export)
        source_label = args.linkedin_export
    elif args.file:
        from ingest.resume_parser import parse_resume_file
        incoming, from_cache = parse_resume_file(args.file, fast=fast, use_cache=use_cache)
        source_label = args.file
        if from_cache:
            print("(loaded from cache)")
    else:
        print(
            "Error: provide --file, --folder, --linkedin-text, or --linkedin-export",
            file=sys.stderr,
        )
        return 1

    _merge_and_save(args.db, incoming, source_label)
    print(f"Saved to: {args.db}")
    return 0


def cmd_show_db(args: argparse.Namespace) -> int:
    from db import load_db

    db = load_db(args.db)
    if args.json:
        print(db.model_dump_json(indent=2))
    else:
        print(f"Contact: {db.contact.name or '(not set)'}")
        print(f"Skills ({len(db.skills)}): {', '.join(db.skills[:15])}")
        print(f"\nProjects ({len(db.projects)}):")
        for p in db.projects:
            print(f"  [{p.id[:8]}] {p.name} - {', '.join(p.skills[:5])}")
        print(f"\nWork ({len(db.work)}):")
        for w in db.work:
            label = w.title
            if w.company:
                label += f" @ {w.company}"
            print(f"  [{w.id[:8]}] {label} - {', '.join(w.skills[:5])}")
        print(f"\nLast updated: {db.meta.last_updated}")
    return 0


def cmd_delete(args: argparse.Namespace) -> int:
    from db import delete_by_id, load_db, save_db

    db = load_db(args.db)
    if delete_by_id(db, args.id):
        save_db(db, args.db)
        print(f"Deleted entry: {args.id}")
        return 0
    print(f"Entry not found: {args.id}", file=sys.stderr)
    return 1


def _plan_to_latex_sections(plan, db):
    """Convert tailoring plan into fill_template kwargs."""
    from db import get_entry_by_id

    projects = []
    work = []
    for entry in plan.entries:
        source = get_entry_by_id(db, entry.id)
        if source is None:
            continue
        if entry.entry_type == "project":
            projects.append({
                "name": source.name,
                "dates": source.dates,
                "bullets": entry.bullets,
            })
        elif entry.entry_type == "work":
            work.append({
                "company": source.company,
                "title": source.title,
                "dates": source.dates,
                "bullets": entry.bullets,
            })

    education = [
        {
            "school": e.school,
            "degree": e.degree,
            "dates": e.dates,
            "details": e.details,
        }
        for e in db.education
    ]

    return {
        "contact_name": db.contact.name,
        "contact_email": db.contact.email,
        "contact_phone": db.contact.phone,
        "contact_linkedin": db.contact.linkedin,
        "skills": plan.skills,
        "projects": projects,
        "work": work,
        "education": education,
    }


def cmd_tailor(args: argparse.Namespace) -> int:
    from agents.job_analyzer import analyze_job
    from agents.resume_editor import tailor_resume
    from agents.validator import validate_plan
    from db import load_db
    from latex_compiler import compile_pdf, fill_template, load_template

    if os.path.isfile(args.job):
        with open(args.job, "r", encoding="utf-8") as f:
            job_description = f.read()
    else:
        job_description = args.job

    db = load_db(args.db)
    output_dir = args.output or OUTPUT_DIR
    os.makedirs(output_dir, exist_ok=True)

    print("Analyzing job description...")
    job_analysis = analyze_job(job_description, company=args.company or "")

    print("Tailoring resume content...")
    plan = tailor_resume(job_analysis, db, job_description)

    print("Validating grounding...")
    validation = validate_plan(plan, db)
    if validation.issues:
        print("Validation issues:")
        for issue in validation.issues:
            print(f"  - {issue}")

    template = load_template(args.template)
    sections = _plan_to_latex_sections(plan, db)
    tex_content = fill_template(template, **sections)

    report = {
        "job_analysis": job_analysis.model_dump(),
        "tailoring_plan": plan.model_dump(),
        "validation": validation.model_dump(),
        "company": args.company or "",
    }

    tex_path = os.path.join(output_dir, "tailored_resume.tex")
    with open(tex_path, "w", encoding="utf-8") as f:
        f.write(tex_content)

    if not args.skip_pdf:
        print("Compiling PDF...")
        try:
            tex_path, pdf_path = compile_pdf(
                tex_content,
                output_dir,
                base_name="tailored_resume",
            )
            print(f"PDF: {pdf_path}")
        except RuntimeError as exc:
            print(f"LaTeX compile failed: {exc}")
            print("Retrying with validator fix...")
            validation = validate_plan(plan, db, latex_error=str(exc))
            sections = _plan_to_latex_sections(plan, db)
            tex_content = fill_template(template, **sections)
            with open(tex_path, "w", encoding="utf-8") as f:
                f.write(tex_content)
            try:
                tex_path, pdf_path = compile_pdf(
                    tex_content,
                    output_dir,
                    base_name="tailored_resume",
                )
                print(f"PDF (after fix): {pdf_path}")
            except RuntimeError as exc2:
                print(f"PDF compilation still failed: {exc2}", file=sys.stderr)
                report["validation"]["compile_ok"] = False
                report["validation"]["issues"].append(str(exc2))
    else:
        print(f"LaTeX: {tex_path}")

    report_path = os.path.join(output_dir, "tailoring_report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
        f.write("\n")

    print(f"Report: {report_path}")
    print("Done.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Resume Optimizer Agent - tailor LaTeX resumes to job descriptions.",
    )
    parser.add_argument(
        "--db",
        default=DEFAULT_DB_PATH,
        help="Path to experiences.json",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_ingest = sub.add_parser("ingest", help="Ingest resume or LinkedIn data into DB")
    p_ingest.add_argument("--file", help="Resume file (.pdf, .tex, .txt, .md)")
    p_ingest.add_argument(
        "--folder",
        help="Folder of resumes to ingest (.pdf, .tex, .txt, .md, ...)",
    )
    p_ingest.add_argument(
        "--recursive",
        action="store_true",
        help="With --folder, also scan subfolders",
    )
    p_ingest.add_argument(
        "--workers",
        type=int,
        default=int(os.getenv("INGEST_WORKERS", "3")),
        help="Parallel workers for --folder ingest (default: 3)",
    )
    p_ingest.add_argument(
        "--force",
        action="store_true",
        help="Reparse all files, ignoring ingest cache",
    )
    p_ingest.add_argument(
        "--slow",
        action="store_true",
        help="Use full-quality model for ingest (slower than default fast mode)",
    )
    p_ingest.add_argument("--linkedin-text", help="Pasted LinkedIn profile text file")
    p_ingest.add_argument("--linkedin-export", help="LinkedIn data export (.zip or .json)")
    p_ingest.set_defaults(func=cmd_ingest)

    p_show = sub.add_parser("show-db", help="Display experience database")
    p_show.add_argument("--json", action="store_true", help="Output raw JSON")
    p_show.set_defaults(func=cmd_show_db)

    p_del = sub.add_parser("delete", help="Delete an entry by ID (opt-in only)")
    p_del.add_argument("--id", required=True, help="Entry UUID to delete")
    p_del.set_defaults(func=cmd_delete)

    p_tailor = sub.add_parser("tailor", help="Tailor resume to a job description")
    p_tailor.add_argument("--job", required=True, help="Job description text or path to .txt file")
    p_tailor.add_argument("--company", default="", help="Company name (optional)")
    p_tailor.add_argument(
        "--template",
        default=os.path.join(_DIR, "data", "resume.tex"),
        help="LaTeX template path",
    )
    p_tailor.add_argument("--output", default=OUTPUT_DIR, help="Output directory")
    p_tailor.add_argument("--skip-pdf", action="store_true", help="Skip PDF compilation")
    p_tailor.set_defaults(func=cmd_tailor)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
