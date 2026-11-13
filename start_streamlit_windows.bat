@echo off
cd /d "%~dp0"
if exist .venv-win\Scripts\python.exe (
  .venv-win\Scripts\python.exe -m streamlit run streamlit_app.py
) else if exist .venv\Scripts\python.exe (
  .venv\Scripts\python.exe -m streamlit run streamlit_app.py
) else (
  python -m streamlit run streamlit_app.py
)
