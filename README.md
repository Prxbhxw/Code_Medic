# CodeMedic AI

The original custom dashboard: AI debugging, Python syntax checks, quality reports, login, private history, and draggable side panels. One FastAPI service serves both the interface and the API.

## Deploy on Render

1. In [Render](https://dashboard.render.com/), choose **New > Blueprint**.
2. Connect `Prxbhxw/Code_Medic`, select `main`, and use the root `render.yaml`.
3. Enter your `GROQ_API_KEY` when prompted. Review the paid service and disk before confirming deployment.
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
| `GROQ_API_KEY` | Your private Groq key |
| `GROQ_MODEL` | `openai/gpt-oss-120b` |

Python 3.12 is selected by `.python-version`. The proxy flags are for Render's managed HTTPS proxy. Keep the service at one instance while using SQLite. On the first cloud deployment, create a new account; your private local database is never uploaded to GitHub automatically.

Official references: [FastAPI on Render](https://render.com/docs/deploy-fastapi), [persistent disks](https://render.com/docs/disks).

## Run locally

Install Python 3.12, then:

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
# Copy .env.example to .env and add your API key.
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`. On Windows, `start_windows.bat` also starts the site. Local data is saved in `codemedic.db` unless you set `DATABASE_PATH`. The server creates the database directory and tables on startup.

## Features

- Original dark lavender interface, collapsible/draggable side panels, and focus mode.
- Registration, login, logout, hashed passwords, expiring server-side sessions, and account-owned chats/reports.
- AI debugging and refactoring through Groq or OpenAI, code attachments, and conversation context.
- Python syntax checking without executing submitted code.
- Quality scores, complexity/maintainability metrics, security/style findings, suggested fixes, saved reports, and downloads.
- Searchable conversation history and a built-in debugging guide.

## Configuration

Set production secrets in **Render > Environment**, never in source files.

| Variable | Purpose |
| --- | --- |
| `GROQ_API_KEY` | Groq API credential |
| `GROQ_MODEL` | Defaults to `openai/gpt-oss-120b` |
| `OPENAI_API_KEY` | Optional alternative AI credential |
| `OPENAI_MODEL` | Defaults to `gpt-4o-mini` |
| `DATABASE_PATH` | SQLite path; use `/var/data/codemedic.db` on Render |

Groq takes precedence when both provider keys are set. Syntax checks work without an API key. AI debugging and AI-powered recommendations/refactoring require a configured provider. Existing anonymous local work is assigned to the first account created; later accounts cannot read it.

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

This simple account system has no email verification or password recovery. Back up the persistent database and keep the app private if only you should consume the shared AI key. Submitted code is analyzed as text; it is never executed. AI fixes still need independent testing.
