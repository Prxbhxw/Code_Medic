# CodeMedic AI

A Streamlit workspace for AI debugging, Python syntax checks, and code quality reports, with username/password accounts and private history. The original FastAPI dashboard is also preserved.

## Run locally

Use Python **3.12** (recommended) or 3.13.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run streamlit_app.py
```

On Windows, `start_streamlit_windows.bat` can use an existing environment. Open Streamlit's printed Local URL, normally `http://localhost:8501`.

Copy `.env.example` to `.env` and set `GROQ_API_KEY`, or copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml`. Real credentials must never be committed. Syntax checks and quality reports work **without an API key**.

## Deploy on Streamlit Community Cloud

1. Sign in at [Streamlit Community Cloud](https://share.streamlit.io/) with GitHub.
2. Choose **Create app**, then select:
   - Repository: `Prxbhxw/Code_Medic`
   - Branch: `main`
   - Main file: `streamlit_app.py`
3. In **Advanced settings**, select Python **3.12** and add these secrets:

   ```toml
   GROQ_API_KEY = "your_actual_groq_key"
   GROQ_MODEL = "openai/gpt-oss-120b"

   # Recommended for persistent hosted accounts, conversations, and reports:
   DATABASE_URL = "postgresql+psycopg://USER:PASSWORD@HOST:5432/DATABASE?sslmode=require"
   ```

4. Click **Deploy**, then create your account on the login screen. Tables are created automatically.

Use a PostgreSQL URL supplied by your database host, with its required SSL settings. PostgreSQL pooled URLs are supported. The app accepts `postgres://`, `postgresql://`, and `postgresql+psycopg://` prefixes. URL-encode special characters in database credentials.

**Persistent storage:** Without `DATABASE_URL`, the app uses local `codemedic.db`. Cloud-local storage is ephemeral: accounts, chats, and reports may be lost on restarts or redeployments. Configure external PostgreSQL for durable hosted data. Local account databases are excluded from Git.

Official guides: [Deployment](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app) and [Cloud secrets](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management).

## Features

- **Accounts:** Registration, login, logout, salted PBKDF2-HMAC-SHA256 password hashing (600,000 iterations), login throttling, and revocable server-side sessions. Sessions expire after seven days. A full browser refresh/new Streamlit session may require logging in again.
- **Private history:** Chats and quality reports belong to the authenticated account. Local SQLite deployments reuse compatible FastAPI accounts/history. The first new account receives legacy anonymous local work; subsequent accounts do not.
- **AI Debugger:** Groq or OpenAI, code-file attachments, conversation context, curated debugging knowledge, and clear provider errors.
- **Syntax Checker:** Python syntax errors with line/column numbers and carets, without executing code.
- **Code Quality:** Visible **Generate quality report** button; quality score; maintainability and complexity; security/style findings; severity filters; suggested fixes; JSON download; saved reports. Static reports require no AI API call.
- **AI refactoring:** Optional code improvements grounded in the latest report.
- **Workspace:** Collapsible native Streamlit sidebar, wide layout, and editable code areas.

## Configuration

| Setting | Purpose | Default |
| --- | --- | --- |
| `GROQ_API_KEY` | Server-side Groq credential | Unset |
| `GROQ_MODEL` | Groq model | `openai/gpt-oss-120b` |
| `OPENAI_API_KEY` | Alternative AI provider | Unset |
| `OPENAI_MODEL` | OpenAI model | `gpt-4o-mini` |
| `DATABASE_URL` | SQLite or PostgreSQL account/history store | Local `codemedic.db` |

Use Streamlit app secrets or environment variables. Groq takes precedence when both provider keys are supplied. `.streamlit/config.toml` provides the dark lavender theme and enables XSRF protection.

## Tests

```bash
python -m pytest -q
```

Tests use temporary databases and no real AI calls. Coverage includes authentication, account isolation, chat/analyzer APIs, Streamlit registration/logout, syntax errors, quality report generation, saved-report navigation, and compatibility with existing local accounts. GitHub Actions runs tests on pushes and pull requests.

## Original FastAPI dashboard

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

See [the FastAPI guide](docs/FASTAPI.md). FastAPI uses SQLite; `DATABASE_URL` configures the Streamlit app only. You do **not** need to run or host a separate FastAPI server alongside Streamlit.

## Scope

This simple educational login has no password recovery or email verification. Keep hosting private if only you should use the shared AI key; public registrations can consume its quota. Use HTTPS on the host. Do not submit secrets in chat. Complexity estimates are static heuristics, and AI repairs need independent testing. Submitted code is not executed.
