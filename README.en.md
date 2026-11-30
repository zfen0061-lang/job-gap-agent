# Job Gap Agent

[![License: PolyForm Noncommercial 1.0.0](https://img.shields.io/badge/license-PolyForm%20Noncommercial%201.0.0-397664)](LICENSE)
[![Project quality](https://github.com/zfen0061-lang/job-gap-agent/actions/workflows/quality.yml/badge.svg?branch=main)](https://github.com/zfen0061-lang/job-gap-agent/actions/workflows/quality.yml)

[简体中文](README.md) · [V3.4 desktop and mobile walkthrough](docs/v34-user-guide.md) · [Architecture and LangGraph diagrams](docs/architecture-v1.0.md) · [V2.1 release notes](docs/release-v2.1.0.md) · [Changelog](CHANGELOG.md) · [Product walkthrough](docs/v33-product.md)

Job Gap Agent runs on your computer. Import a resume, confirm the experience you want to use, then search employer sources or paste a job description. Review the evidence and eligibility, tailor a resume and track your applications.

**The career workspace needs no account or API key.** Public job search depends on the sources available at the time. Check the employer link before applying. The demo uses fictional profiles and job descriptions.

![Career workspace walkthrough with fictional data](docs/assets/v33/walkthrough.gif)

Built with Python, Flask, vanilla JavaScript, LangGraph, Pydantic and SQLite. Optional extensions use DeepSeek, Brave Search or Playwright. [Noncommercial license](LICENSE)

## Run on Windows

Install 64-bit Python 3.12 or 3.13 and enable the PATH option in the Windows installer. Open a new PowerShell window. Install Git for the clone command, or download and extract the project ZIP and open its directory. [Python for Windows](https://www.python.org/downloads/windows/)

```powershell
git clone https://github.com/zfen0061-lang/job-gap-agent.git
cd job-gap-agent
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe agent.py --offline
.\.venv\Scripts\python.exe web_app.py
```

Open [the local workspace](http://127.0.0.1:8767/). Import and confirm your experience, open the career search, and choose employer search or paste a job description. The first-run guide also offers a fictional profile and job descriptions. The demo works offline and stores its records separately.

Open **Settings** to follow the nine-step tutorial or configure your own DeepSeek account. The resume manager can keep an optional local copy of the original and start tailoring from a previously viewed job or a pasted job description. [V3.4.1 guide and data handling](docs/v341-user-experience.md)

Keep the terminal open while using the app. Press `Ctrl+C` in that terminal to stop it. If PowerShell cannot find Python, reopen it and check `Get-Command python`. If the port is already in use, check whether you previously started the app. The server is intended for loopback access from your own machine.

On macOS and Linux use `python3 -m venv .venv`, then `./.venv/bin/python -m pip install -r requirements.txt` and `./.venv/bin/python web_app.py`. The CLI sample is available via `python agent.py --offline`.

## A typical workflow

1. Import a resume or project document and confirm the facts you want the workspace to use.
2. Search, or provide a job description. Open the exact job and career evidence behind a match.
3. Save the job, track your application, and generate a job-specific resume.
4. Review line edits, compare or restore versions, and export DOCX or PDF.
5. Check skill and project evidence gaps, then track learning and practice.

Native-layout export requires LibreOffice and Poppler. If a PDF loses text or layout during conversion, the app offers guidance to use the original Word file or generate a standard layout. [Conversion and verification](docs/p0-4-de-development.md)

## Optional DeepSeek setup

The example profile, local editing, and tailored resume generation from an existing job description work without a key. To enable legacy analysis and the DeepSeek-backed search sources, copy the template and add your own `DEEPSEEK_API_KEY` to the local `.env` file, then restart the app.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Keep keys out of commits, screenshots and feedback. The legacy job check can send submitted resume and job text to DeepSeek. [Configuration details](README.md#搜索真实岗位)

## Design and data

Flask serves the local workspace and vanilla JavaScript UI. Separate SQLite stores hold career facts, public job snapshots and application history, and resume versions and learning progress. LangGraph runs job-specific generation and evidence checks locally. The legacy job check can send submitted text to DeepSeek after configuration. Demo searches use bundled fictional JDs. Saved feedback stays local until you choose to submit feedback yourself.

The company registry separates verified recruiting entry points from candidate leads. Recommendations check job-level evidence and disclosed eligibility separately from the registry. The job description or recruiting API supplies the role's location. [V2.1 registry verification](docs/company-registry-v21-verification.md) · [Data sources](docs/DATA-SOURCES.md)

Open **企业目录** from the career workspace or job search page to browse 473 companies. Search by Chinese or English name and combine industry, category, market, grade, region and verification filters. JavaScript-rendered public job pages may require the optional browser dependency. Install it with `python -m pip install -r requirements-browser.txt`. The reader can use Chrome already on the computer. To install the bundled Chromium, run `python -m playwright install chromium --only-shell`. The application displays the original job link and reason when a page cannot be read.

The Web app stores local data under `private/`. Command-line reports and optional checkpoints default to `reports/`. To back up, stop the app and copy the folders you want to keep to a protected location. To restore, keep a copy of the current data, validate the backup in a separate folder, then replace only the selected databases while the app is stopped. [Backup and recovery](docs/release-v1.0.md#数据与兼容)

Run `python -B -m unittest discover -v` and `python -B evals.py --db path/to/test.sqlite3`. [Release checks and backup procedure](docs/release-v1.0.md)

## Evidence, workflow, and registry coverage

Import PDF, TXT, DOCX, Markdown or a public GitHub repository into a local profile. Review candidate facts and source lines. Repository files can support technical statements. Personal contributions require confirmation. Candidate evidence separates demonstrated skills, self-reported skills and gaps. Education, cohort, location and availability are reviewed separately against the job text. The app ranks up to ten jobs with evidence.

The CLI LangGraph workflow shares validation and retry logic across `--target`, `--job-url` and `--jobs-file`. Use an optional SQLite checkpoint to resume work. Tailored resumes preserve evidence references, support line-level decisions and version restore, and export DOCX or selectable-text PDF. Applications and feedback are managed locally. Job applications are submitted by the user. [Workflow and SQLite storage](docs/architecture-v1.0.md)

The V3 workspace covers 12 academic groups and 29 career directions. Review, remove or choose directions and correct the detected major in the job search page. The ranking shows six separate evidence dimensions and labels hard-condition conflicts and unknowns. Transferable skills and suggested projects link back to the job text and confirmed facts.

The local V3.2 registry covers 473 companies. It enables 363 verified employer channels, retains 86 pending and lists 24 with no confirmed recruiting page. Company grades are S/A/B 1/353/9, across 387 recruiting hosts. The app separates job availability, job text and employer entry points. Recommendations explain fit, stretch and transferable opportunities, with conflicts shown separately. Unreadable jobs retain the original link and support pasting job text. [V3.1 verification and compatibility](docs/v31-acceptance.md)

Open **我的求职竞争力** to compare confirmed career facts against a job description. The diagnosis shows six dimensions, evidence-backed directions, application advice and a 30-, 60- or 90-day action plan. Job cards can pass a locally saved description to this page and on to resume tailoring. The score describes evidence coverage for the selected job. Diagnosis runs locally and can save a summary to `career-diagnoses.sqlite3` alongside the profile database.

## Optional public search

Official recruitment sources can run without a search key. For additional indexed discovery in the career workspace, set BRAVE_SEARCH_API_KEY in the existing local .env file or the process environment, then restart the app. DEEPSEEK_API_KEY still configures the existing DeepSeek features and supports the legacy search integration when Brave is unconfigured. Indexed search sends curated role terms and recruitment scopes. Original employer pages must confirm job details and availability. For inaccessible pages, open the official link or paste the original JD. [Brave Search setup](https://api-dashboard.search.brave.com/app/documentation/web-search/get-started)

## Requirements and known limits

Node.js is required for the full JavaScript test. Install LibreOffice and Poppler for native-layout checks. On Windows, `Get-Command node,pdftoppm` checks the relevant command paths, and `RESUME_SOFFICE` can select the LibreOffice executable. Scanned or complex PDFs may require the original DOCX. Some recruiting sites may require manual reading.

## Job freshness and final preview

Job freshness uses the most recent successful check. Open a saved job to recheck the official page and see whether its description changed. Preferences and job feedback stay on the local machine. Resume preview uses the same fact and layout checks as export. Layout-preserving mode requires LibreOffice and Poppler. [Release notes and known limits](docs/release-v3.3.0.md)

## License and commercial licensing

Job Gap Agent is source available under the PolyForm Noncommercial License 1.0.0, a noncommercial source license outside the OSI open source license list. Commercial licensing is separate for uses beyond the license's permissions. Dependencies retain their own licenses. [Full license](LICENSE) · [Commercial licensing](docs/COMMERCIAL-LICENSING.md) · [Third-party licenses](docs/THIRD-PARTY-LICENSES.md) · [Project identifiers](docs/TRADEMARKS.md)
