# CodeMedic AI

The original custom dashboard: AI debugging, Python syntax checks, quality reports, login, private history, and draggable side panels. One FastAPI service serves both the interface and the API.

## Streamlit

Use repository `Prxbhxw/Code_Medic`, branch `main`, entry point `streamlit_app.py` and Python 3.12. The Streamlit app runs independently of Uvicorn. For local use run these commands from the repository root.

```bash
python -m pip install -r requirements.txt
python -m streamlit run streamlit_app.py
```

Chat, syntax checks and quality reports work without API credentials. Enable optional cloud chat by setting `CODEMEDIC_CLOUD="1"` and a provider key in Streamlit secrets, then enabling the sidebar switch. Quality analysis and repairs run on the app server. For a hosted deployment the app server receives your submitted code even with external AI disabled.

Streamlit uses SQLite by default. For durable hosted accounts and history set `DATABASE_URL` to a PostgreSQL connection URL in Streamlit secrets. Local files on a hosted instance may be lost on redeployment. Never commit secrets or database files.

## Deploy on Render

1. In [Render](https://dashboard.render.com/), choose **New > Blueprint**.
2. Connect `Prxbhxw/Code_Medic`, select `main`, and use the root `render.yaml`.
3. Review the paid service and disk before confirming deployment.
4. Open the resulting HTTPS URL and create an account.

The Blueprint installs Python dependencies, starts the app on Render's assigned port, checks `/api/health`, and mounts a 1 GB disk at `/var/data`. Accounts, sessions, chats, feedback, and quality reports all use `/var/data/codemedic.db`.

**Cost:** This setup uses a paid web service and persistent disk. Render's free services cannot attach a persistent disk; using a free service without persistent storage can lose accounts and history after restarts or deploys. The repository does not create or pay for a service until you approve deployment in Render.

For manual Web Service setup, use:

| Setting | Value |
| --- | --- |
| Runtime | Python 3 |
| Branch | `main` |
| Root directory | Leave blank |
| Build command | `pip install -r requirements.txt` |
| Start command | `python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips='*'` |
| Health check | `/api/health` |
| Persistent disk mount | `/var/data` |
| `DATABASE_PATH` | `/var/data/codemedic.db` |

Python 3.12 is selected by `.python-version`. The proxy flags are for Render's managed HTTPS proxy. Keep the service at one instance while using SQLite. On the first cloud deployment, create a new account; your private local database is never uploaded to GitHub automatically.

Official references: [FastAPI on Render](https://render.com/docs/deploy-fastapi), [persistent disks](https://render.com/docs/disks).

## Run locally

Install Python 3.12, then:

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
# Local analysis needs no .env or provider key.
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`. On Windows, `start_windows.bat` also starts the site. Local data is saved in `codemedic.db` unless you set `DATABASE_PATH`. The server creates the database directory and tables on startup.

## Features

- Original dark lavender interface, collapsible/draggable side panels, and focus mode.
- Registration, login, logout, hashed passwords, expiring server-side sessions, and account-owned chats/reports.
- Local Python debugging, code attachments and saved reasoning trees.
- Python syntax checking without executing submitted code.
- Quality scores, complexity/maintainability metrics, security/style findings, suggested fixes, saved reports, and downloads.
- Searchable conversation history and a built-in debugging guide.

## Offline repair

Try **Code Quality → Zero division → Generate quality report** or paste Python into chat. The server uses the Python compiler, AST checks, Ruff, Pyflakes, pycodestyle and Radon. It never executes the submitted program. First installation requires the dependencies. Subsequent runs can start directly with the virtual environment's Python and Uvicorn.

The repair engine tries missing colons, final delimiters and simple assignment typos in conditions. A direct integer zero-divisor call to a simple quotient function can produce a proposed guard returning `None`. Check that choice with callers. Ruff applies its safe fixes. The candidate is compiled and rescanned. Initial metrics use the first compilable source. Unresolved syntax errors stop analysis.

The forward tree follows observations to findings and suggested actions. The backward tree starts from checks and traces supporting evidence. Expand the JSON section to inspect ordered `label` and `children` nodes under `repair.forward` and `repair.backward` in SQLite's `code_quality_reports.analysis_json`. The visual trees cover up to 100 findings. The report lists all detected smells. Contradictions cover specific compiler errors or literal operations under the stated assumptions. Scores and lint warnings cannot establish program correctness.

## Configuration

Set production secrets in **Render > Environment**, never in source files.

| Variable | Purpose |
| --- | --- |
| `GROQ_API_KEY` | Groq API credential |
| `GROQ_MODEL` | Defaults to `openai/gpt-oss-120b` |
| `OPENAI_API_KEY` | Optional alternative AI credential |
| `OPENAI_MODEL` | Defaults to `gpt-4o-mini` |
| `DATABASE_PATH` | SQLite path; use `/var/data/codemedic.db` on Render |

Each page starts in **Local · API off** mode. Click the switch and confirm to send chat history and recommendation samples to a configured provider. Switch off or reload to return to local mode. The loopback desktop server offers this option when a key exists. Set `CODEMEDIC_CLOUD=0` to disable it entirely. Public deployments require `CODEMEDIC_CLOUD=1` to offer the switch. Repairs stay local. Existing anonymous local work is assigned to the first account created; later accounts cannot read it.

## Tests

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

Tests use temporary databases and do not call live AI providers. They cover authentication, account isolation, code analysis, HTTPS cookies, persistence across application restarts, and the Render configuration. GitHub Actions runs the suite on pushes and pull requests.

## Files

- `app/`: FastAPI, accounts, shared database access, and code analysis.
- `static/`: the original HTML, styles, JavaScript, and dashboard artwork.
- `knowledge/`: the debugging reference used by the assistant.
- `tests/`: isolated functional and deployment checks.
- `render.yaml`: hosting configuration; `requirements.txt`: runtime packages.

This simple account system has no email verification or password recovery. Back up the persistent database. Test proposed changes independently.
