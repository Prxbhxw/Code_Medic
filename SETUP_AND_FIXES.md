# CodeMedic AI — corrected launch package

## Windows quick start
1. Extract this ZIP to a normal folder (do not run inside the ZIP).
2. Install Python 3.11 or newer, with the `py` launcher enabled.
3. Double-click **start_windows.bat**. First launch installs dependencies and requires internet access.
4. Open http://127.0.0.1:8000 (the script also opens your browser).
5. Copy `.env.example` to `.env` if not already copied. Put your own **OPENAI_API_KEY** or **GROQ_API_KEY** in `.env` and restart the server to use AI chat. Never commit or share `.env`.
6. Run `run_tests_windows.bat` to run automated tests.

## Diagnostics
- `GET /api/health`: confirms backend and shows whether AI is configured.
- `/docs`: interactive API documentation.
- Without an API key, chat returns a clear 503 error; the Python syntax checker and offline code-quality analysis can still work.
- If dependencies fail to install, confirm internet access and run `py -m pip --version`.
- If port 8000 is busy, stop the existing server or change `--port 8000` in the batch file.

## Changes
- Removed bundled Python virtual environment and caches, which were Windows-specific and should not be redistributed.
- Excluded `.env` and the local database from the shared archive to avoid leaking credentials and private history.
- Added a Windows bootstrap script, a test launcher, and pytest import-path configuration.
- Fixed the chat response for an offline out-of-scope message when no AI provider is configured.
- Corrected the missing-key message to support both OpenAI and Groq.

## Verification note
Python source compiles, but complete integration tests and real AI replies must be verified on a machine with the requirements installed and a valid API key. No API calls are made during packaging.
