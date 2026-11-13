"""Local accounts, password hashes, and revocable server-side sessions."""
import hashlib
import hmac
import re
import secrets
import sqlite3
import time
from pathlib import Path
from contextlib import contextmanager

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel, Field

DB = Path(__file__).resolve().parent.parent / 'codemedic.db'
COOKIE = 'codemedic_session'
SESSION_SECONDS = 7 * 24 * 60 * 60
ITERATIONS = 600_000
router = APIRouter(tags=['Accounts'])


@contextmanager
def connect():
    con = sqlite3.connect(DB, timeout=10)
    con.row_factory = sqlite3.Row
    try:
        with con:
            yield con
    finally:
        con.close()


def init_auth_db():
    with connect() as con:
        con.executescript('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_hash TEXT NOT NULL, created_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS auth_sessions (
                token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL,
                expires_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS session_owners (
                session_id TEXT PRIMARY KEY, user_id INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS auth_attempts (scope TEXT NOT NULL, attempted_at REAL NOT NULL);
            CREATE INDEX IF NOT EXISTS idx_auth_attempts ON auth_attempts(scope, attempted_at);
            CREATE INDEX IF NOT EXISTS idx_session_owner ON session_owners(user_id);
        ''')


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), ITERATIONS).hex()
    return f'pbkdf2_sha256${ITERATIONS}${salt}${digest}'


def verify_password(password, stored):
    _, iterations, salt, expected = stored.split('$')
    actual = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), int(iterations)).hex()
    return hmac.compare_digest(actual, expected)


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def current_user(request):
    token = request.cookies.get(COOKIE, '')
    if not token or len(token) > 200:
        return None
    with connect() as con:
        row = con.execute('''SELECT u.id, u.username FROM users u JOIN auth_sessions s
            ON s.user_id=u.id WHERE s.token_hash=? AND s.expires_at>?''',
            (token_hash(token), time.time())).fetchone()
    return dict(row) if row else None


def issue_session(request, response, user_id):
    token = secrets.token_urlsafe(32)
    now = time.time()
    with connect() as con:
        con.execute('DELETE FROM auth_sessions WHERE expires_at<=?', (now,))
        # Replace this browser's prior session instead of leaving it valid.
        con.execute('DELETE FROM auth_sessions WHERE token_hash=?', (token_hash(request.cookies.get(COOKIE, '')),))
        con.execute('INSERT INTO auth_sessions VALUES (?,?,?)', (token_hash(token), user_id, now + SESSION_SECONDS))
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True,
                        secure=request.url.scheme == 'https', samesite='strict', path='/')
    response.headers['Cache-Control'] = 'no-store'


class Credentials(BaseModel):
    username: str = Field(min_length=1, max_length=32)
    password: str = Field(min_length=1, max_length=128)


def rate_limit(request, action, username=''):
    host = request.client.host if request.client else 'local'
    scope = token_hash(f'{action}:{host}:{username.casefold()}')
    now = time.time()
    with connect() as con:
        con.execute('BEGIN IMMEDIATE')
        con.execute('DELETE FROM auth_attempts WHERE attempted_at<?', (now - 600,))
        count = con.execute('SELECT COUNT(*) FROM auth_attempts WHERE scope=?', (scope,)).fetchone()[0]
        if count >= 8:
            raise HTTPException(429, 'Too many attempts. Please try again in 10 minutes.')
        con.execute('INSERT INTO auth_attempts VALUES (?,?)', (scope, now))
    return scope


@router.get('/login', include_in_schema=False)
def login_page(request: Request):
    if current_user(request):
        return RedirectResponse('/', status_code=303)
    return FileResponse(Path(__file__).resolve().parent.parent / 'static/login.html',
                        headers={'Cache-Control': 'no-store'})


@router.post('/api/auth/register', status_code=201)
def register(payload: Credentials, request: Request, response: Response):
    username = payload.username.strip()
    if not re.fullmatch(r'[a-zA-Z0-9_]{3,32}', username):
        raise HTTPException(400, 'Use 3–32 letters, numbers, or underscores for your username.')
    if len(payload.password) < 8:
        raise HTTPException(400, 'Choose a password with at least 8 characters.')
    rate_limit(request, 'register')
    password_hash = hash_password(payload.password)
    try:
        with connect() as con:
            con.execute('BEGIN IMMEDIATE')
            first_account = con.execute('SELECT COUNT(*) FROM users').fetchone()[0] == 0
            user_id = con.execute('INSERT INTO users(username,password_hash,created_at) VALUES (?,?,?)',
                                  (username, password_hash, time.time())).lastrowid
            # Keep pre-login local work available to the first account only.
            if first_account:
                con.execute('INSERT OR IGNORE INTO session_owners SELECT DISTINCT session_id, ? FROM messages', (user_id,))
                if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='code_quality_reports'").fetchone():
                    con.execute('UPDATE code_quality_reports SET user_id=? WHERE user_id IS NULL', (str(user_id),))
    except sqlite3.IntegrityError:
        raise HTTPException(409, 'This username is already taken.')
    issue_session(request, response, user_id)
    return {'user': {'id': user_id, 'username': username}}


@router.post('/api/auth/login')
def login(payload: Credentials, request: Request, response: Response):
    scope = rate_limit(request, 'login', payload.username.strip())
    rate_limit(request, 'login-ip')
    with connect() as con:
        user = con.execute('SELECT * FROM users WHERE username=?', (payload.username.strip(),)).fetchone()
    dummy = f'pbkdf2_sha256${ITERATIONS}$' + ('00' * 16) + '$' + ('00' * 32)
    valid = verify_password(payload.password, user['password_hash'] if user else dummy)
    if not user or not valid:
        raise HTTPException(401, 'Incorrect username or password.')
    with connect() as con:
        con.execute('DELETE FROM auth_attempts WHERE scope=?', (scope,))
    issue_session(request, response, user['id'])
    return {'user': {'id': user['id'], 'username': user['username']}}


@router.get('/api/auth/me')
def me(request: Request):
    user = current_user(request)
    if not user:
        raise HTTPException(401, 'Please log in to continue.')
    return {'user': user}


@router.post('/api/auth/logout')
def logout(request: Request, response: Response):
    with connect() as con:
        con.execute('DELETE FROM auth_sessions WHERE token_hash=?', (token_hash(request.cookies.get(COOKIE, '')),))
    response.delete_cookie(COOKIE, path='/', httponly=True, samesite='strict')
    response.headers['Cache-Control'] = 'no-store'
    return {'logged_out': True}


def check_chat_owner(session_id, user_id, create=False):
    with connect() as con:
        if create:
            # Legacy sessions are never silently adopted by a later account.
            con.execute('''INSERT OR IGNORE INTO session_owners(session_id,user_id)
                SELECT ?, ? WHERE NOT EXISTS(SELECT 1 FROM messages WHERE session_id=?)''',
                (session_id, user_id, session_id))
        row = con.execute('SELECT user_id FROM session_owners WHERE session_id=?', (session_id,)).fetchone()
        if (row and row['user_id'] != user_id) or (not row and con.execute('SELECT 1 FROM messages WHERE session_id=?', (session_id,)).fetchone()):
            raise HTTPException(404, 'Conversation not found.')
