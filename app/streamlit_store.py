"""Account-scoped storage for Streamlit, using SQLite or hosted PostgreSQL."""

import hashlib
import json
import re
import secrets
import time
from datetime import datetime, timezone
from sqlalchemy import (
    create_engine,
    MetaData,
    Table,
    Column,
    Integer,
    String,
    Text,
    Float,
    select,
    insert,
    update,
    delete,
    func,
)
from sqlalchemy.exc import IntegrityError
from app.auth import hash_password, verify_password

metadata = MetaData()
users = Table(
    "users",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("username", String(32), unique=True, nullable=False),
    Column("password_hash", Text, nullable=False),
    Column("created_at", Float, nullable=False),
)
sessions = Table(
    "auth_sessions",
    metadata,
    Column("token_hash", String(64), primary_key=True),
    Column("user_id", Integer, nullable=False),
    Column("expires_at", Float, nullable=False),
)
owners = Table(
    "session_owners",
    metadata,
    Column("session_id", String(80), primary_key=True),
    Column("user_id", Integer, nullable=False, index=True),
)
messages = Table(
    "messages",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("session_id", String(80), nullable=False, index=True),
    Column("role", String(16), nullable=False),
    Column("content", Text, nullable=False),
    Column("timestamp", String(50), nullable=False),
    Column("response_time_ms", Integer),
    Column("feedback", Integer),
)
reports = Table(
    "code_quality_reports",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("user_id", String(80)),
    Column("source_code", Text, nullable=False),
    Column("language", String(30), nullable=False),
    Column("quality_score", Integer, nullable=False),
    Column("maintainability_index", Float, nullable=False),
    Column("total_issues", Integer, nullable=False),
    Column("analysis_json", Text, nullable=False),
    Column("created_at", String(50), nullable=False),
)
attempts = Table(
    "auth_attempts",
    metadata,
    Column("scope", String(64), nullable=False, index=True),
    Column("attempted_at", Float, nullable=False),
)


class Store:
    def __init__(self, url):
        if url.startswith(("postgres://", "postgresql://")):
            url = "postgresql+psycopg://" + url.split("://", 1)[1]
        kwargs = (
            {"connect_args": {"check_same_thread": False, "timeout": 20}}
            if url.startswith("sqlite:")
            else {}
        )
        self.engine = create_engine(url, pool_pre_ping=True, **kwargs)
        metadata.create_all(self.engine)

    @staticmethod
    def _digest(value):
        return hashlib.sha256(value.encode()).hexdigest()

    def register(self, username, password):
        username = username.strip().lower()
        if not re.fullmatch(r"[a-zA-Z0-9_]{3,32}", username):
            raise ValueError(
                "Use 3–32 letters, numbers, or underscores for your username."
            )
        if not 8 <= len(password) <= 128:
            raise ValueError("Use a password with 8–128 characters.")
        encoded = hash_password(password)
        try:
            with self.engine.begin() as con:
                if con.execute(
                    select(users.c.id).where(
                        func.lower(users.c.username) == username.lower()
                    )
                ).first():
                    raise ValueError("This username is already taken.")
                user_id = con.execute(
                    insert(users).values(
                        username=username, password_hash=encoded, created_at=time.time()
                    )
                ).inserted_primary_key[0]
                if (
                    con.execute(select(func.count()).select_from(users)).scalar_one()
                    == 1
                ):
                    legacy_ids = (
                        con.execute(select(messages.c.session_id).distinct())
                        .scalars()
                        .all()
                    )
                    for session_id in legacy_ids:
                        if not con.execute(
                            select(owners.c.user_id).where(
                                owners.c.session_id == session_id
                            )
                        ).first():
                            con.execute(
                                insert(owners).values(
                                    session_id=session_id, user_id=user_id
                                )
                            )
                    con.execute(
                        update(reports)
                        .where(reports.c.user_id.is_(None))
                        .values(user_id=str(user_id))
                    )
        except IntegrityError:
            raise ValueError("This username is already taken.") from None
        return self._new_session(user_id)

    def login(self, username, password):
        if not 1 <= len(password) <= 128:
            raise ValueError("Incorrect username or password.")
        username = username.strip().lower()
        scope = self._digest("streamlit-login:" + username)
        now = time.time()
        with self.engine.begin() as con:
            con.execute(delete(attempts).where(attempts.c.attempted_at < now - 600))
            count = con.execute(
                select(func.count())
                .select_from(attempts)
                .where(attempts.c.scope == scope)
            ).scalar_one()
            if count >= 8:
                raise ValueError(
                    "Too many login attempts. Please try again in 10 minutes."
                )
            con.execute(insert(attempts).values(scope=scope, attempted_at=now))
            row = (
                con.execute(
                    select(users).where(func.lower(users.c.username) == username)
                )
                .mappings()
                .first()
            )
        dummy = "pbkdf2_sha256$600000$" + "00" * 16 + "$" + "00" * 32
        valid = verify_password(password, row["password_hash"] if row else dummy)
        if not row or not valid:
            raise ValueError("Incorrect username or password.")
        with self.engine.begin() as con:
            con.execute(delete(attempts).where(attempts.c.scope == scope))
        return self._new_session(row["id"])

    def _new_session(self, user_id):
        token = secrets.token_urlsafe(32)
        with self.engine.begin() as con:
            con.execute(delete(sessions).where(sessions.c.expires_at <= time.time()))
            con.execute(
                insert(sessions).values(
                    token_hash=self._digest(token),
                    user_id=user_id,
                    expires_at=time.time() + 604800,
                )
            )
        return token

    def user(self, token):
        if not token:
            return None
        with self.engine.connect() as con:
            row = (
                con.execute(
                    select(users.c.id, users.c.username)
                    .join(sessions, sessions.c.user_id == users.c.id)
                    .where(
                        sessions.c.token_hash == self._digest(token),
                        sessions.c.expires_at > time.time(),
                    )
                )
                .mappings()
                .first()
            )
        return dict(row) if row else None

    def logout(self, token):
        with self.engine.begin() as con:
            con.execute(
                delete(sessions).where(sessions.c.token_hash == self._digest(token))
            )

    def list_chats(self, user_id):
        with self.engine.connect() as con:
            rows = (
                con.execute(
                    select(
                        messages.c.session_id,
                        func.min(messages.c.id).label("first_id"),
                        func.max(messages.c.id).label("last_id"),
                    )
                    .join(owners, owners.c.session_id == messages.c.session_id)
                    .where(owners.c.user_id == user_id)
                    .group_by(messages.c.session_id)
                    .order_by(func.max(messages.c.id).desc())
                    .limit(50)
                )
                .mappings()
                .all()
            )
            result = []
            for row in rows:
                title = con.execute(
                    select(messages.c.content).where(messages.c.id == row["first_id"])
                ).scalar_one()
                result.append(
                    {
                        "session_id": row["session_id"],
                        "title": title[:90].replace("\n", " "),
                    }
                )
        return result

    def history(self, user_id, session_id):
        with self.engine.connect() as con:
            owner = con.execute(
                select(owners.c.user_id).where(owners.c.session_id == session_id)
            ).scalar_one_or_none()
            if owner is not None and owner != user_id:
                raise ValueError("Conversation not found.")
            rows = (
                con.execute(
                    select(messages)
                    .where(messages.c.session_id == session_id)
                    .order_by(messages.c.id.desc())
                    .limit(100)
                )
                .mappings()
                .all()
                if owner == user_id
                else []
            )
        return [dict(row) for row in reversed(rows)]

    def save_exchange(self, user_id, session_id, prompt, reply, elapsed):
        with self.engine.begin() as con:
            owner = con.execute(
                select(owners.c.user_id).where(owners.c.session_id == session_id)
            ).scalar_one_or_none()
            if owner is None:
                if con.execute(
                    select(messages.c.id)
                    .where(messages.c.session_id == session_id)
                    .limit(1)
                ).first():
                    raise ValueError("Conversation not found.")
                con.execute(
                    insert(owners).values(session_id=session_id, user_id=user_id)
                )
            elif owner != user_id:
                raise ValueError("Conversation not found.")
            now = datetime.now(timezone.utc).isoformat()
            con.execute(
                insert(messages),
                [
                    {
                        "session_id": session_id,
                        "role": "user",
                        "content": prompt,
                        "timestamp": now,
                        "response_time_ms": None,
                    },
                    {
                        "session_id": session_id,
                        "role": "assistant",
                        "content": reply,
                        "timestamp": now,
                        "response_time_ms": elapsed,
                    },
                ],
            )

    def save_report(self, user_id, source, analysis):
        with self.engine.begin() as con:
            return con.execute(
                insert(reports).values(
                    user_id=str(user_id),
                    source_code=source,
                    language="python",
                    quality_score=analysis["quality_score"],
                    maintainability_index=analysis["maintainability_index"],
                    total_issues=analysis["total_issues"],
                    analysis_json=json.dumps(analysis),
                    created_at=datetime.now(timezone.utc).isoformat(),
                )
            ).inserted_primary_key[0]

    def list_reports(self, user_id):
        with self.engine.connect() as con:
            return [
                dict(row)
                for row in con.execute(
                    select(reports.c.id, reports.c.quality_score, reports.c.created_at)
                    .where(reports.c.user_id == str(user_id))
                    .order_by(reports.c.id.desc())
                    .limit(50)
                ).mappings()
            ]

    def report(self, user_id, report_id):
        with self.engine.connect() as con:
            row = (
                con.execute(
                    select(reports).where(
                        reports.c.id == report_id, reports.c.user_id == str(user_id)
                    )
                )
                .mappings()
                .first()
            )
        if not row:
            raise ValueError("Report not found.")
        return {
            "id": row["id"],
            "source": row["source_code"],
            "analysis": json.loads(row["analysis_json"]),
        }
