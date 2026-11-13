"""Keep account and analyzer tests isolated from the user's local workspace."""
import pytest
from app import main, auth
from app.services import code_quality


@pytest.fixture(autouse=True)
def isolated_workspace(tmp_path, monkeypatch):
    database = tmp_path / 'test.db'
    monkeypatch.setattr(main, 'DB', database)
    monkeypatch.setattr(auth, 'DB', database)
    monkeypatch.setattr(code_quality, 'DB_PATH', database)
    monkeypatch.setenv('TESTING', 'true')
    monkeypatch.delenv('GROQ_API_KEY', raising=False)
    monkeypatch.delenv('OPENAI_API_KEY', raising=False)
    monkeypatch.delenv('MYSQL_HOST', raising=False)
