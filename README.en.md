# Job Gap Agent V2.1

[![License: PolyForm Noncommercial 1.0.0](https://img.shields.io/badge/license-PolyForm%20Noncommercial%201.0.0-397664)](LICENSE)

[简体中文](README.md) · [Architecture and LangGraph diagrams](docs/architecture-v1.0.md) · [V2.1 release notes](docs/release-v2.1.0.md)

![Workflow with a fictional career profile](docs/assets/v1-walkthrough.gif)

Job Gap Agent is a local, LLM-assisted job search tool. It helps you organize career evidence, find jobs, understand skill gaps, tailor resumes and track applications. It uses Python, Flask, vanilla JavaScript, LangGraph, Pydantic, SQLite and optional DeepSeek and Playwright integrations. The source is available under noncommercial terms.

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

Open [the local workspace](http://127.0.0.1:8767/career). The first-run guide includes a fictional profile and job descriptions. The demo works offline and stores the profile, job snapshots, versions, applications and feedback separately.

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

Open **企业目录** from the home or job search page to browse all 201 companies. Search by Chinese or English name and combine industry, category, market, grade and verification filters. JavaScript-rendered public job pages require the optional browser dependency. Install it with `python -m pip install -r requirements-browser.txt`. The reader can use Chrome already on the computer. To install the bundled Chromium, run `python -m playwright install chromium --only-shell`. The application displays the original job link and reason when a page cannot be read.

The Web app stores local data under `private/`. Command-line reports and optional checkpoints default to `reports/`. To back up, stop the app and copy the folders you want to keep to a protected location. To restore, keep a copy of the current data, validate the backup in a separate folder, then replace only the selected databases while the app is stopped. [Backup and recovery](docs/release-v1.0.md#数据与兼容)

Run `python -B -m unittest discover -v` and `python -B evals.py --db path/to/test.sqlite3`. [Release checks and backup procedure](docs/release-v1.0.md)

## Evidence, workflow, and registry coverage

Import PDF, TXT, DOCX, Markdown or a public GitHub repository into a local profile. Review candidate facts and source lines. Repository files can support technical statements. Personal contributions require confirmation. Candidate evidence separates demonstrated skills, self-reported skills and gaps. Education, cohort, location and availability are reviewed separately against the job text. The app ranks up to ten jobs with evidence.

The CLI LangGraph workflow shares validation and retry logic across `--target`, `--job-url` and `--jobs-file`. Use an optional SQLite checkpoint to resume work. Tailored resumes preserve evidence references, support line-level decisions and version restore, and export DOCX or selectable-text PDF. Applications and feedback are managed locally. Job applications are submitted by the user. [Workflow and SQLite storage](docs/architecture-v1.0.md)

V2.1 covers 201 companies. It enables 151 sources, retains 37 pending and lists 13 with no confirmed recruiting page. Company grades are S/A/B 1/142/8, across 174 recruiting hosts. Company entry-point verification and job verification are separate. Follow the employer page for individual job availability. When a job is unreadable, the app shows the original link and accepts pasted job text. The public sample jobs are marked `SYNTHETIC`.

## Requirements and known limits

Node.js is required for the full JavaScript test. Install LibreOffice and Poppler for native-layout checks. On Windows, `Get-Command node,pdftoppm` checks the relevant command paths, and `RESUME_SOFFICE` can select the LibreOffice executable. Scanned or complex PDFs may require the original DOCX. Some recruiting sites may require manual reading.

## License and commercial licensing

Job Gap Agent is source available under the PolyForm Noncommercial License 1.0.0, a noncommercial source license outside the OSI open source license list. Commercial licensing is separate for uses beyond the license's permissions. Dependencies retain their own licenses. [Full license](LICENSE) · [Commercial licensing](docs/COMMERCIAL-LICENSING.md) · [Third-party licenses](docs/THIRD-PARTY-LICENSES.md) · [Project identifiers](docs/TRADEMARKS.md)
