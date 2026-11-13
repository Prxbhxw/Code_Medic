import time
from fastapi.testclient import TestClient
from app.main import app, save_message
from app import auth

PASSWORD = 'Test-only-password-482!'


def register(client, username):
    return client.post('/api/auth/register', json={'username': username, 'password': PASSWORD})


def test_authentication_lifecycle():
    with TestClient(app) as client:
        assert client.get('/', follow_redirects=False).headers['location'] == '/login'
        assert client.get('/api/sessions').status_code == 401
        assert client.post('/api/check-python', json={'code': 'print(1)'}).status_code == 401
        assert client.get('/login').status_code == 200
        result = register(client, 'Alice')
        assert result.status_code == 201
        cookie = result.headers['set-cookie']
        assert 'HttpOnly' in cookie and 'SameSite=strict' in cookie
        assert client.get('/api/auth/me').json()['user']['username'] == 'Alice'
        assert client.get('/').status_code == 200
        token = client.cookies.get(auth.COOKIE)
        assert client.post('/api/auth/logout', json={}).status_code == 200
        assert client.get('/api/auth/me').status_code == 401
        client.cookies.set(auth.COOKIE, token)
        assert client.get('/api/sessions').status_code == 401  # Server revocation, not just cookie deletion.
        client.cookies.clear()
        bad = client.post('/api/auth/login', json={'username': 'Alice', 'password': 'wrong-password'})
        assert bad.status_code == 401
        good = client.post('/api/auth/login', json={'username': 'alice', 'password': PASSWORD})
        assert good.status_code == 200
        with auth.connect() as con:
            user = con.execute('SELECT * FROM users').fetchone()
            assert PASSWORD not in user['password_hash']
            assert auth.verify_password(PASSWORD, user['password_hash'])
            assert con.execute('SELECT token_hash FROM auth_sessions').fetchone()[0] != client.cookies.get(auth.COOKIE)


def test_private_conversations_and_reports():
    with TestClient(app) as alice, TestClient(app) as bob:
        assert register(alice, 'alice').status_code == 201
        assert register(bob, 'bob').status_code == 201
        payload = {'message': 'What is the weather today?', 'session_id': 'private-chat'}
        chat = alice.post('/api/chat', json=payload)
        assert chat.status_code == 200
        assert len(alice.get('/api/sessions').json()['sessions']) == 1
        assert bob.get('/api/sessions').json()['sessions'] == []
        assert bob.get('/api/history/private-chat').status_code == 404
        assert bob.delete('/api/history/private-chat').status_code == 404
        assert bob.post('/api/chat', json=payload).status_code == 404
        assert bob.post('/api/feedback', json={'session_id': 'private-chat', 'message_id': chat.json()['message_id'], 'rating': 1}).status_code == 404
        assert alice.get('/api/dashboard').json()['replies'] == 1
        assert bob.get('/api/dashboard').json()['replies'] == 0
        report = alice.post('/api/code-quality/analyze', json={'code': 'print(1)\n', 'user_id': '2'})
        assert report.status_code == 200
        report_id = report.json()['report_id']
        assert alice.get(f'/api/code-quality/reports/{report_id}').status_code == 200
        assert bob.get(f'/api/code-quality/reports/{report_id}').status_code == 404
        assert bob.get('/api/code-quality/reports').json()['reports'] == []
        assert len(alice.get('/api/code-quality/reports').json()['reports']) == 1
        assert alice.delete('/api/history/private-chat').status_code == 200
        assert alice.get('/api/history/private-chat').json()['messages'] == []


def test_validation_csrf_and_expiry():
    with TestClient(app) as client:
        assert client.post('/api/auth/register', json={'username': 'bad name', 'password': PASSWORD}).status_code == 400
        assert client.post('/api/auth/register', json={'username': 'alice', 'password': 'short'}).status_code == 400
        assert register(client, 'alice').status_code == 201
        assert register(client, 'ALICE').status_code == 409
        assert client.post('/api/auth/logout', json={}, headers={'Origin': 'https://another-site.example'}).status_code == 403
        assert client.post('/api/auth/logout', content='{}', headers={'Content-Type': 'text/plain'}).status_code == 415
        with auth.connect() as con:
            con.execute('UPDATE auth_sessions SET expires_at=?', (time.time() - 1,))
        assert client.get('/api/auth/me').status_code == 401
        assert client.get('/static/index.html', follow_redirects=False).status_code == 303


def test_login_throttling():
    with TestClient(app) as client:
        for _ in range(8):
            assert client.post('/api/auth/login', json={'username': 'unknown', 'password': PASSWORD}).status_code == 401
        assert client.post('/api/auth/login', json={'username': 'unknown', 'password': PASSWORD}).status_code == 429


def test_first_account_receives_legacy_work_only():
    with TestClient(app) as first, TestClient(app) as second:
        save_message('legacy-chat', 'user', 'Old local work')
        assert register(first, 'first').status_code == 201
        assert register(second, 'second').status_code == 201
        assert first.get('/api/history/legacy-chat').json()['messages'][0]['content'] == 'Old local work'
        assert second.get('/api/history/legacy-chat').status_code == 404
