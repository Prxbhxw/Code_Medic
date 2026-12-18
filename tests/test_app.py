import os
import uuid
from fastapi.testclient import TestClient
from app.main import app


def test_health():
    with TestClient(app) as client:
        assert client.post('/api/auth/register', json={'username': 'testuser', 'password': 'Test-only-password-482!'}).status_code == 201
        response = client.get('/api/health')
        assert response.status_code == 200
        assert response.json()['knowledge_loaded']


def test_empty_input():
    with TestClient(app) as client:
        assert client.post('/api/auth/register', json={'username': 'testuser', 'password': 'Test-only-password-482!'}).status_code == 201
        response = client.post('/api/chat', json={'message': '  '})
        assert response.status_code == 400


def test_out_of_scope_and_history():
    with TestClient(app) as client:
        assert client.post('/api/auth/register', json={'username': 'testuser', 'password': 'Test-only-password-482!'}).status_code == 201
        session = str(uuid.uuid4())
        response = client.post('/api/chat', json={'message': 'What is the weather today?', 'session_id': session})
        assert response.status_code == 200
        assert 'software debugging' in response.json()['reply']
        history = client.get('/api/history/' + session).json()['messages']
        assert len(history) == 2
        assert history[1]['response_time_ms'] >= 0
        message_id = response.json()['message_id']
        assert client.post('/api/feedback', json={'session_id':session,'message_id':message_id,'rating':1}).status_code == 200
        assert client.get('/api/history/' + session).json()['messages'][1]['feedback'] == 1


def test_python_syntax_checker():
    with TestClient(app) as client:
        assert client.post('/api/auth/register', json={'username': 'testuser', 'password': 'Test-only-password-482!'}).status_code == 201
        assert client.post('/api/check-python', json={'code':'print(123)'}).json()['valid']
        assert not client.post('/api/check-python', json={'code':'def broken('}).json()['valid']


def test_missing_key(monkeypatch):
    monkeypatch.setenv('TESTING', 'true')
    monkeypatch.delenv('OPENAI_API_KEY', raising=False)
    monkeypatch.delenv('GROQ_API_KEY', raising=False)
    with TestClient(app) as client:
        assert client.post('/api/auth/register', json={'username': 'testuser', 'password': 'Test-only-password-482!'}).status_code == 201
        response = client.post('/api/chat', json={'message':'Explain Python TypeError'})
        assert response.status_code == 200
        assert 'TypeError' in response.json()['reply']


# ── Code Quality Analyzer Tests ───────────────────────────

def test_code_quality_clean():
    clean_code = """def add_numbers(a: int, b: int) -> int:
    \"\"\"Calculates sum of two integers.\"\"\"
    return a + b
"""
    with TestClient(app) as client:
        assert client.post('/api/auth/register', json={'username': 'testuser', 'password': 'Test-only-password-482!'}).status_code == 201
        res = client.post('/api/code-quality/analyze', json={'code': clean_code, 'language': 'python'})
        assert res.status_code == 200
        data = res.json()
        assert data['quality_score'] >= 85
        assert data['quality_grade'] in ('Excellent', 'Good')
        assert data['maintainability_index'] > 60
        assert 'complexity_metrics' in data


def test_code_quality_issues_detected():
    bad_code = """def badFunction(x, cache=[]):
    temp = 100
    if x > 0:
        if x > 5:
            if x > 10:
                if x > 15:
                    print('Too nested')
    try:
        eval('x + 1')
    except:
        pass
    return x
"""
    with TestClient(app) as client:
        assert client.post('/api/auth/register', json={'username': 'testuser', 'password': 'Test-only-password-482!'}).status_code == 201
        res = client.post('/api/code-quality/analyze', json={'code': bad_code, 'language': 'python'})
        assert res.status_code == 200
        data = res.json()
        assert data['quality_score'] < 85
        assert data['total_issues'] > 0
        severities = [i['severity'] for i in data['detected_issues']]
        assert 'Critical' in severities or 'High' in severities


def test_code_quality_empty_and_syntax():
    with TestClient(app) as client:
        assert client.post('/api/auth/register', json={'username': 'testuser', 'password': 'Test-only-password-482!'}).status_code == 201
        # Empty input
        res1 = client.post('/api/code-quality/analyze', json={'code': '   ', 'language': 'python'})
        assert res1.status_code == 400

        # Invalid syntax
        res2 = client.post('/api/code-quality/analyze', json={'code': 'def invalid(:\n    pass', 'language': 'python'})
        assert res2.status_code == 422
        assert 'SyntaxError' in res2.json()['detail']


def test_code_quality_unsupported_language():
    with TestClient(app) as client:
        assert client.post('/api/auth/register', json={'username': 'testuser', 'password': 'Test-only-password-482!'}).status_code == 201
        res = client.post('/api/code-quality/analyze', json={'code': 'public class Foo {}', 'language': 'java'})
        assert res.status_code == 400
        assert 'not supported' in res.json()['detail']


def test_code_quality_reports_listing():
    with TestClient(app) as client:
        assert client.post('/api/auth/register', json={'username': 'testuser', 'password': 'Test-only-password-482!'}).status_code == 201
        res = client.get('/api/code-quality/reports')
        assert res.status_code == 200
        assert 'reports' in res.json()
