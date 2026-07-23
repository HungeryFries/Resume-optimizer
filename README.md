# Resume Optimizer Agent

Tailor LaTeX resumes to job descriptions using a structured experience database and a 3-agent LLM pipeline.

## Quick Start

```powershell
cd c:\Users\Brayden\Git_Repos\resume-agent
pip install -r requirements.txt
copy .env.example .env
# Edit .env — add your GEMINI_API_KEY from https://aistudio.google.com

# 1. Load your experience from resumes
python main.py ingest --folder "C:\path\to\your\resumes"

# 2. Check what was stored
python main.py show-db

# 3. Tailor a resume to a job
python main.py tailor --job job.txt --company "Company Name"

# 4. Open the PDF
start output\tailored_resume.pdf
```

For each new job application, you only need step 3 (and step 4). Re-run `ingest` only when you add new resumes or experiences.

---

## How to Use

### Step 1: One-time setup

**Install Python dependencies:**

```powershell
cd c:\Users\Brayden\Git_Repos\resume-agent
pip install -r requirements.txt
```

**Configure your API key** — copy `.env.example` to `.env` and add your Gemini key:

```env
LLM_PROVIDER=gemini
GEMINI_API_KEY=your-key-here
GEMINI_MODEL=gemini-flash-latest
```

Get a free key at [aistudio.google.com](https://aistudio.google.com) (no credit card required).

**Install MiKTeX** for PDF output: [miktex.org/download](https://miktex.org/download)

On first compile, MiKTeX may prompt to install missing packages (e.g. `titlesec`) — choose **Install**.

---

### Step 2: Load your experience data

Your experience is stored in `data/experiences.json`. You can populate it by ingesting resumes or editing the file directly.

#### Ingest a folder of resumes (recommended)

```powershell
python main.py ingest --folder "C:\Users\Brayden\Resumes"
```

Include subfolders:

```powershell
python main.py ingest --folder "C:\path\to\resumes" --recursive
```

#### Ingest a single file

```powershell
python main.py ingest --file "C:\path\to\resume.pdf"
```

Also works with `.tex`, `.txt`, `.md`, `.html`, `.htm`, `.rtf`.

#### Ingest LinkedIn data

```powershell
# Pasted profile text (copy from browser into a .txt file)
python main.py ingest --linkedin-text profile.txt

# Official LinkedIn data export
python main.py ingest --linkedin-export linkedin_export.zip
```

#### View what's stored

```powershell
python main.py show-db
python main.py show-db --json
```

#### Ingest speed tips

- Folder ingest runs **in parallel** (default 3 workers; use `--workers 4` for more)
- Unchanged files are **cached** in `data/.ingest_cache.json` — re-runs are near-instant
- Use `--force` to reparse everything
- Default ingest uses a faster lite Gemini model; add `--slow` for higher quality
- If you hit rate limits on the free tier, try `--workers 1`

```powershell
python main.py ingest --folder "C:\path\to\resumes" --workers 4
python main.py ingest --folder "C:\path\to\resumes" --force
```

**Note:** Scanned/image-only PDFs cannot be parsed (no extractable text). Re-export as a text-based PDF or paste content into a `.txt` file.

---

### Step 3: Tailor a resume to a job

Save the job posting to a text file (e.g. `job.txt`), then run:

```powershell
python main.py tailor --job job.txt --company "MDA Space"
```

Or pass the job text directly:

```powershell
python main.py tailor --job "Software Engineer Intern - Python, MATLAB, embedded systems..."
```

**What happens:**

1. **Job Analyzer** — extracts required skills, keywords, and themes from the posting
2. **Resume Editor** — picks your most relevant projects/work and rewrites bullets to match
3. **Validator** — checks that every bullet is grounded in your database
4. **LaTeX compiler** — builds the PDF

**Outputs** (in `output/`):

| File | Purpose |
|---|---|
| `tailored_resume.pdf` | Submit this with your application |
| `tailored_resume.tex` | Editable LaTeX source |
| `tailoring_report.json` | What was selected and why |

**Open the PDF:**

```powershell
start output\tailored_resume.pdf
```

**Skip PDF** (LaTeX not installed):

```powershell
python main.py tailor --job job.txt --skip-pdf
```

---

### Step 4: Typical workflow per job application

```powershell
cd c:\Users\Brayden\Git_Repos\resume-agent
python main.py tailor --job "path or paste job description" --company "Company Name"
start output\tailored_resume.pdf
```

You only need to re-run `ingest` when you add new resumes or experiences.

---

### Optional commands

```powershell
# Re-ingest everything (ignore cache)
python main.py ingest --folder "C:\path\to\resumes" --force

# Delete one entry from the database (get ID from show-db)
python main.py delete --id <entry-uuid>

# Edit contact info, projects, skills manually
# Open: data\experiences.json

# Customize resume layout
# Open: data\resume.tex
```

---

## Features

- **Experience database** (`data/experiences.json`) stores projects, work history, skills, and contact info
- **Non-destructive merge** — ingesting new resumes adds or updates entries; nothing is deleted unless you explicitly run `delete`
- **3-agent pipeline** — job analyzer, resume editor, validator
- **LaTeX source + PDF output** — editable `.tex` files compiled to submission-ready PDFs
- **LinkedIn import** — paste profile text or use official data export (no live scraping)
- **Parallel folder ingest** with caching for fast re-runs

## Project Structure

```
resume-agent/
├── main.py                  # CLI entrypoint
├── .env.example
├── requirements.txt
├── db.py                    # JSON store + merge logic
├── llm.py                   # Provider-agnostic LLM client
├── latex_compiler.py        # pdflatex/tectonic wrapper
├── schemas.py               # Pydantic models
├── scoring.py               # TF-IDF pre-ranking
├── ingest/
│   ├── resume_parser.py
│   ├── cache.py
│   └── linkedin_parser.py
├── agents/
│   ├── job_analyzer.py
│   ├── resume_editor.py
│   └── validator.py
├── prompts/
├── data/
│   ├── resume.tex
│   ├── experiences.json
│   └── .ingest_cache.json
└── output/
```

## LLM Provider Setup

### Gemini (recommended, free)

1. Go to [aistudio.google.com](https://aistudio.google.com) and create an API key
2. Set in `.env`:

```env
LLM_PROVIDER=gemini
GEMINI_API_KEY=your-key-here
GEMINI_MODEL=gemini-flash-latest
```

The free tier allows roughly ~1,500 requests/day — enough for hundreds of resume tailors (each run uses 3 API calls).

**Note:** Do not enable billing on your Google AI Studio project if you want to stay on the free tier.

### Ollama (local, offline, free)

1. Install [Ollama](https://ollama.com)
2. `ollama pull llama3.2`
3. Set in `.env`:

```env
LLM_PROVIDER=ollama
OLLAMA_MODEL=llama3.2
```

Requires ~8GB RAM for small models; 16GB+ recommended.

### Paid options (optional)

```env
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-...
```

```env
LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=sk-ant-...
```

## LaTeX Setup

**Windows:** [MiKTeX](https://miktex.org/download)

**macOS:** `brew install --cask mactex`

**Linux:** `sudo apt install texlive-latex-base texlive-latex-extra`

Set compiler in `.env`:

```env
LATEX_COMPILER=pdflatex
```

Or use [Tectonic](https://tectonic-typesetting.github.io/):

```env
LATEX_COMPILER=tectonic
```

## Merge Behavior

When ingesting new data:

| Scenario | Behavior |
|---|---|
| New project/work | Appended with a new ID |
| Similar name (85%+ match) | Skills merged (union), description kept if longer |
| Skills overlap | Union only — existing skills never removed |
| Contact info | Fills empty fields only |
| Delete | Only via explicit `delete --id` command |

## Agent Pipeline

1. **Job Analyzer** — extracts required/preferred skills, keywords, and themes from the job description
2. **Resume Editor** — pre-ranks entries with TF-IDF, then LLM selects and rewrites bullets grounded in your database
3. **Validator** — checks that every bullet traces to a database entry; retries LaTeX fixes on compile failure

## LaTeX Template

The template uses placeholder regions:

```latex
% BEGIN_SKILLS
% END_SKILLS
% BEGIN_PROJECTS
% END_PROJECTS
% BEGIN_WORK
% END_WORK
```

Customize `data/resume.tex` for your layout. The agent fills these sections programmatically — it does not free-edit the full document.

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `LLM_PROVIDER` | `gemini` | `gemini`, `ollama`, `openai`, or `anthropic` |
| `GEMINI_API_KEY` | — | Google AI Studio API key (free tier) |
| `GEMINI_MODEL` | `gemini-flash-latest` | Gemini model for tailoring |
| `INGEST_GEMINI_MODEL` | `gemini-flash-lite-latest` | Faster model for resume ingest |
| `INGEST_WORKERS` | `3` | Parallel workers for folder ingest |
| `INGEST_MAX_CHARS` | `8000` | Max chars sent to LLM per resume |
| `OLLAMA_BASE_URL` | `http://localhost:11434/v1` | Ollama OpenAI-compatible endpoint |
| `OLLAMA_MODEL` | `llama3.2` | Ollama model name |
| `OPENAI_API_KEY` | — | OpenAI API key (paid) |
| `ANTHROPIC_API_KEY` | — | Anthropic API key (paid) |
| `OPENAI_MODEL` | `gpt-4o` | OpenAI model override |
| `ANTHROPIC_MODEL` | `claude-sonnet-4-20250514` | Anthropic model override |
| `LATEX_COMPILER` | `pdflatex` | `pdflatex` or `tectonic` |

## Future Integration

This project is standalone. To connect with [job_scraper](../job_scraper), call `python main.py tailor` when applying to a job and store the output PDF path alongside the application record.
#   R e s u m e - o p t i m i z e r  
 