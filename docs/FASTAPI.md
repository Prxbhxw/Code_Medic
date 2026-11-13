# CodeMedic AI — AI-Powered Software Debugging and Code Repair Agent

A full-stack, domain-customized OpenAI chatbot built for an AI course project. FastAPI + vanilla HTML/CSS/JS + SQLite. No LangChain, LlamaIndex or no-code tools.

## Local accounts

Open the site and choose **Create account**. Use a username with 3–32 letters, numbers, or underscores, and a password with at least 8 characters. Registration logs you in immediately. Use **Log out** in the header to end your session.

Accounts, password hashes, and revocable sessions are stored in the local SQLite database. Passwords use salted PBKDF2-HMAC-SHA256 with 600,000 iterations ([OWASP guidance](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)). Sessions last seven days, use HttpOnly / SameSite cookies, and are revoked on logout. HTTPS connections also set the Secure cookie flag. Login attempts are throttled, and cross-site write requests are rejected.

Chats and quality reports are scoped to the authenticated account on the server. Existing anonymous local chats and SQLite reports are assigned only to the first account created. Later accounts start with their own empty workspace. There is no email verification or password-reset flow in this simple local system.

## Quick start (Windows PowerShell / VS Code)

```powershell
cd CodeMedic_AI
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and replace `replace_with_your_openai_api_key` with your **own** OpenAI API key. API usage may incur charges. Then:

```powershell
python -m uvicorn app.main:app --reload
```

Open **http://127.0.0.1:8000**. API documentation: **http://127.0.0.1:8000/docs**.

If PowerShell blocks activation, skip it and run `.venv\Scripts\python.exe -m pip install -r requirements.txt` and `.venv\Scripts\python.exe -m uvicorn app.main:app --reload`.

Linux/macOS: `python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt && cp .env.example .env`, then edit `.env` and run `uvicorn app.main:app --reload`.

## Project structure

```
CodeMedic_AI/
  app/main.py                  FastAPI endpoints, OpenAI call, prompt assembly, SQLite, memory
  static/index.html            Chat interface
  static/styles.css            Dark-themed responsive UI
  static/app.js                Chat requests, session storage, feedback, syntax checker
  knowledge/debugging_guide.md Separate original domain knowledge base
  tests/test_app.py            Automated non-API endpoint tests
  .env.example                 Configuration template (copy to .env)
  .gitignore                   Excludes .env and local databases
  requirements.txt             Python dependencies
  README.md                    Setup and demonstration guide
```

## Four required customization layers

1. **Persona:** CodeMedic AI, a patient, precise software debugging assistant. Explains likely causes, suggests minimal fixes, verification steps and prevention tips.
2. **Custom knowledge:** `knowledge/debugging_guide.md` is loaded on startup and appended to the system prompt. Covers Python, Java, JavaScript, SQL, APIs, Git, testing, safety and FAQs. Edit the file and restart to update the knowledge base.
3. **Scope control:** Prompt restricts answers to programming and debugging. A narrow deterministic check also declines some unambiguously unrelated queries.
4. **Safety and honesty:** Prompt instructs the model to admit missing knowledge, distinguish hypotheses from verified facts, avoid fabricated execution claims, redact secrets and escalate production/security risks. **Note:** LLM scope/knowledge compliance is best-effort; the deterministic guard only covers known off-topic phrases. Test refusal and uncertainty behavior in the demo.

## Mandatory requirements checklist

| # | Requirement | Implementation / demo |
|---|---|---|
| 1 | Web chat interface | `static/index.html`, send a message and see reply |
| 2 | Python backend + OpenAI | `app/main.py`, `AsyncOpenAI.chat.completions.create` |
| 3 | Four-layer system prompt | `SYSTEM` in `app/main.py` |
| 4 | Separate knowledge file | `knowledge/debugging_guide.md` read at startup |
| 5 | Conversation memory | Prior turns loaded from SQLite and sent with each API request; last 10 exchanges |
| 6 | Out-of-scope handling | Prompt + deterministic refusal for clear examples, e.g. 'What's the weather?' |
| 7 | 'I don't know' | Prompt explicitly requires this for unsupported KB facts; demo using an unknown proprietary API version |
| 8 | Error handling | Empty message 400, missing key 503, rate limit 429, timeout 504, connection 502, provider error 502 |
| 9 | Secure API key | `.env` loaded server-side; `.gitignore` excludes it; no frontend key |
| 10 | SQLite logging | `codemedic.db` messages table: UTC timestamp, role, response time, feedback |

**Optional additions:** Feedback buttons stored in SQLite; Python syntax-check tool using `ast.parse` (no code execution); conversation restore on page refresh. RAG, streaming, and multilingual support are not implemented.

## Demo script

1. Start the server and show the responsive UI.
2. Ask: `Why does print([1, 2][2]) raise IndexError?` and review the suggested repair.
3. Follow up: `Show a safer version of that code` to demonstrate conversation memory.
4. Ask: `What's the weather today?` to demonstrate off-topic refusal.
5. Ask: `What is the exact undocumented behavior of ProprietaryWidgetSDK version 91.4?` to demonstrate uncertainty (model compliance may vary; verify).
6. Paste `def hello(\n print('hi')` into the Python syntax checker to show a syntax error without executing it.
7. Click 👍/👎 on an assistant response and refresh to show saved feedback.
8. Open SQLite and run `SELECT id, session_id, role, timestamp, response_time_ms, feedback FROM messages ORDER BY id DESC LIMIT 10;`.
9. Remove the key temporarily (and restart) to show a clear configuration error; do not reveal the real key.
10. Explain `knowledge/debugging_guide.md`, the system prompt, session memory and `.gitignore`.

## Architecture

```
Browser (HTML/CSS/JS)
   | POST /api/chat (message + session UUID)
   v
FastAPI (Python)
   |-- validate input and scope
   |-- read prior turns from SQLite
   |-- assemble SYSTEM + separate Markdown knowledge + history + user message
   |-- call OpenAI API securely with .env key
   |-- store user/assistant messages, UTC timestamps, latency
   v
Browser displays reply + feedback buttons
```

## Endpoints

- `GET /api/health` — health and KB status
- `POST /api/chat` — `{"message":"Explain TypeError","session_id":"optional-uuid"}`
- `GET /api/history/{session_id}` — recent stored messages
- `POST /api/feedback` — `{"session_id":"...","message_id":1,"rating":1}`
- `POST /api/check-python` — `{"code":"print('hello')"}`; syntax only

## Automated tests

Run `python -m pytest -q`. Tests do not call OpenAI. A real API key and internet access are needed to verify live AI replies. For faculty evaluation, test the complete system with a valid key before the demonstration.

## Privacy, security, and limitations

The SQLite file is local and contains account records and conversation text. Do not put passwords, private data, API keys, or secrets into the chat. Login protects workspace APIs and checks ownership of chats and quality reports. This remains an educational local application without email verification, password recovery, or a data-retention policy. Public hosting requires HTTPS and further deployment review. The syntax checker parses Python but never executes it. LLM answers may be inaccurate and must be tested. This implementation loads the full KB in the system prompt rather than using embedding-based RAG.

## Knowledge references

The knowledge base is original educational material compiled for this project using standard programming language concepts. If your team adds text or facts from external websites, record the URL, author/site and access date in the knowledge file and project report. Official documentation to consult includes `docs.python.org`, `docs.oracle.com/javase`, `developer.mozilla.org`, `sqlite.org/docs.html`, and `fastapi.tiangolo.com`.
