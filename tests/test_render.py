import json
import os
from pathlib import Path
import subprocess
import sys

import yaml
from fastapi.testclient import TestClient
from app.main import app
from app import auth

ROOT = Path(__file__).resolve().parent.parent


def test_all_storage_uses_configured_persistent_path(tmp_path):
    target = tmp_path / 'persistent' / 'codemedic.db'
    script = '''import json
from app import main, auth
from app.services import code_quality
from app.database import connect
with connect() as con:
    con.execute("CREATE TABLE deployment_probe (id INTEGER)")
print(json.dumps([str(main.DB), str(auth.DB), str(code_quality.DB_PATH)]))
'''
    environment = dict(os.environ, DATABASE_PATH=str(target), TESTING='true')
    result = subprocess.run([sys.executable, '-c', script], cwd=ROOT, env=environment,
                            capture_output=True, text=True, check=True)
    assert json.loads(result.stdout) == [str(target.resolve())] * 3
    assert target.exists()


def test_accounts_chats_and_reports_survive_restart():
    with TestClient(app) as first:
        assert first.post('/api/auth/register', json={'username': 'persistent_user', 'password': 'Persistent-test-password!'}).status_code == 201
        token = first.cookies.get(auth.COOKIE)
        assert first.post('/api/chat', json={'session_id': 'retained-chat', 'message': 'What is the weather today?'}).status_code == 200
        report = first.post('/api/code-quality/analyze', json={'code': 'print(1)\n'})
        assert report.status_code == 200
        report_id = report.json()['report_id']
    with TestClient(app) as restarted:
        restarted.cookies.set(auth.COOKIE, token)
        assert restarted.get('/api/auth/me').json()['user']['username'] == 'persistent_user'
        assert len(restarted.get('/api/history/retained-chat').json()['messages']) == 2
        assert restarted.get(f'/api/code-quality/reports/{report_id}').status_code == 200


def test_https_login_and_same_origin_writes(monkeypatch):
    monkeypatch.setenv('RENDER', 'true')
    with TestClient(app, base_url='https://codemedic.onrender.com') as client:
        headers = {'Origin': 'https://codemedic.onrender.com'}
        response = client.post('/api/auth/register', json={'username': 'secure_user', 'password': 'Secure-test-password!'}, headers=headers)
        assert response.status_code == 201
        assert 'Secure' in response.headers['set-cookie']
        assert response.headers['strict-transport-security'] == 'max-age=31536000'
        assert client.get('/api/auth/me').status_code == 200
        assert client.post('/api/check-python', json={'code': 'print(1)'}, headers=headers).status_code == 200
        assert client.post('/api/check-python', json={'code': 'print(1)'}, headers={'Origin': 'http://codemedic.onrender.com'}).status_code == 403


def test_render_blueprint_and_original_assets():
    blueprint = yaml.safe_load((ROOT / 'render.yaml').read_text(encoding='utf-8-sig'))
    service = blueprint['services'][0]
    assert service['runtime'] == 'python'
    assert service['branch'] == 'main'
    assert service['type'] == 'web'
    assert 'uvicorn app.main:app' in service['startCommand']
    assert '$PORT' in service['startCommand']
    assert service['healthCheckPath'] == '/api/health'
    settings = {value['key']: value for value in service['envVars']}
    path = settings['DATABASE_PATH']['value']
    assert path.startswith(service['disk']['mountPath'] + '/')
    assert 'GROQ_API_KEY' not in settings
    assert service['buildCommand'] == 'pip install -r requirements.txt'
    assert 'streamlit' not in (ROOT / 'requirements.txt').read_text().lower()
    assert not (ROOT / 'streamlit_app.py').exists()
    with TestClient(app) as client:
        for path in ('/login', '/styles.css', '/app.js', '/static/dashboard.css', '/static/evidence.js', '/static/login.css', '/static/login.js', '/static/dashboard-art.svg'):
            assert client.get(path).status_code == 200
